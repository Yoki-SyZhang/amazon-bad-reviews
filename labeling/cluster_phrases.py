# ⑤ AI step, tag search: group the complaint phrases of ONE category and name each group.
#
# Beauty and Health are clustered separately: mixed together, clusters tend to form around product types
# ("nail tools", "supplements") instead of problems, and each category has complaints the other does not.
#   1. turn every phrase into a vector with a small local model (sentence-transformers, free, runs on a Mac)
#      -> phrases that mean the same thing ("broke after a week", "fell apart quickly") get close vectors
#   2. KMeans splits this category's vectors into k groups (clusters)
#   3. DeepSeek reads 10 phrases of each cluster (6 closest to its center + 4 random), names it, and says
#      whether it is one of the 6 shared tags (same in both categories) or a candidate category-specific tag
# The clusters are a starting point: merging them into tags is done by hand (taxonomy.md).
#
# Reads   data/phrases.jsonl, data/label_sample.jsonl (for category and tier), labeling/prompts/name_cluster.txt
# Writes  data/phrase_vectors.npz            vectors of all distinct phrases (cache: embedding is the slow part)
#         data/clusters_<category>.jsonl     one line = one cluster: name, definition, shared_tag, size, examples
#         data/phrase_clusters_<category>.jsonl  one line = one phrase of one review, with its cluster id
#
#   python labeling/cluster_phrases.py --category beauty
#   python labeling/cluster_phrases.py --category health
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from openai import OpenAI
from sentence_transformers import SentenceTransformer
from sklearn.cluster import KMeans

ROOT = Path(__file__).resolve().parent.parent
CATS = {"beauty": "Beauty_and_Personal_Care", "health": "Health_and_Household"}
p = argparse.ArgumentParser()
p.add_argument("--category", required=True, choices=CATS)
p.add_argument("--k", type=int, default=25)               # number of clusters; more than the final tags on purpose
p.add_argument("--model", default="all-MiniLM-L6-v2")     # small English embedding model (~90 MB download, once)
p.add_argument("--seed", type=int, default=32030)
a = p.parse_args()
D, CAT = ROOT / "data", CATS[a.category]

# ---- one row per (review, phrase) of this category, with the review's tier
meta = {r["review_id"]: r for r in map(json.loads, open(D / "label_sample.jsonl"))}
rows = [{"review_id": r["review_id"], "phrase": ph.lower(), "tier": meta[r["review_id"]]["tier"]}
        for r in map(json.loads, open(D / "phrases.jsonl")) if meta[r["review_id"]]["category"] == CAT
        for ph in r["complaints"]]
phrases = sorted({r["phrase"] for r in rows})
print(f"{CAT}: {len(rows):,} phrases from {len({r['review_id'] for r in rows}):,} reviews, {len(phrases):,} distinct")

# ---- 1. vectors: the cache holds every distinct phrase of both categories; take this category's rows
all_ph = sorted({ph.lower() for r in map(json.loads, open(D / "phrases.jsonl")) for ph in r["complaints"]})
cache = D / "phrase_vectors.npz"
if cache.exists() and (c := np.load(cache))["phrases"].tolist() == all_ph and str(c["model"]) == a.model:
    X_all = c["X"]
else:
    X_all = SentenceTransformer(a.model).encode(all_ph, batch_size=128, normalize_embeddings=True, show_progress_bar=True)
    np.savez(cache, X=X_all, phrases=np.array(all_ph), model=a.model)
pos = {ph: i for i, ph in enumerate(all_ph)}
X = X_all[[pos[ph] for ph in phrases]]

# ---- 2. KMeans (vectors have length 1, so distance here ranks the same as cosine similarity)
km = KMeans(n_clusters=a.k, n_init=10, random_state=a.seed).fit(X)
cl = dict(zip(phrases, km.labels_.tolist()))
dist = np.linalg.norm(X - km.cluster_centers_[km.labels_], axis=1)
for r in rows:
    r["cluster"] = cl[r["phrase"]]

# ---- 3. per cluster: size, reviews, examples; then let DeepSeek name it
rng = np.random.default_rng(a.seed)
n_reviews = len({r["review_id"] for r in rows})
clusters = []
for k in range(a.k):
    idx = np.where(km.labels_ == k)[0]
    near = [phrases[i] for i in idx[np.argsort(dist[idx])][:6]]
    rest = [phrases[i] for i in idx if phrases[i] not in near]
    revs = {r["review_id"]: r["tier"] for r in rows if r["cluster"] == k}    # a review counts once per cluster
    clusters.append({"cluster": k, "n_phrases": int(len(idx)), "n_reviews": len(revs),
                     "review_share": round(len(revs) / n_reviews, 4),
                     "bad_share": round(sum(t == "bad" for t in revs.values()) / len(revs), 3),
                     "near": near, "random": rng.choice(rest, min(4, len(rest)), replace=False).tolist()})

load_dotenv(ROOT / ".env")
client = OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com", max_retries=5)
SYSTEM = (ROOT / "labeling/prompts/name_cluster.txt").read_text().replace("{category}", CAT.replace("_", " ").lower())

def name(c):
    resp = client.chat.completions.create(
        model="deepseek-chat", temperature=0, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": "\n".join(f"- {x}" for x in c["near"] + c["random"])}])
    return {**c, **json.loads(resp.choices[0].message.content)}

with ThreadPoolExecutor(8) as pool:
    clusters = sorted(pool.map(name, clusters), key=lambda c: -c["n_reviews"])
for fname, data in [(f"clusters_{a.category}.jsonl", clusters), (f"phrase_clusters_{a.category}.jsonl", rows)]:
    with open(D / fname, "w") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in data)

# bad_share is only a hint (compare with the category's overall share); the real tier comparison comes from labeling.
tiers = [r["tier"] for r in meta.values() if r["split"] == "discovery" and r["category"] == CAT]
print(f"all {CAT} discovery reviews: bad_share {tiers.count('bad') / len(tiers):.3f}\n")
print(f"{'#':>3} {'reviews':>7} {'share':>6} {'bad':>5}  {'shared_tag':<17} coh    name / typical phrases")
for c in clusters:
    print(f"{c['cluster']:>3} {c['n_reviews']:>7} {c['review_share']:>6.1%} {c['bad_share']:>5.2f}  "
          f"{c['shared_tag'] or '-':<17} {c['coherence']:<6} {c['name']}: {'; '.join(c['near'][:3])}"
          + (f"\n{'':>50}mixed: {c['mixed_note']}" if c["mixed_note"] else ""))
