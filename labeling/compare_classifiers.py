# ⑤ AI step, distillation model choice, run locally: which cheap classifier copies DeepSeek's tags best?
#
# The first Spark run (hashed words + word pairs, 500k features) memorized rare phrases: it almost never said "yes"
# on new reviews (recall 0.05-0.3). Training data is only 5,461 reviews, so settings are compared here in seconds
# instead of on Dataproc (1.5 h per try). The winner's settings then go back into spark/distill_tags.py.
#
# Same test set for every method: the first 100 label reviews per category x tier, ordered by md5(review_id + seed).
# Three ways to turn a review into numbers, each followed by one logistic regression per tag:
#   words        TF-IDF of words that appear in >= 3 reviews (a vocabulary of a few thousand, not 260k hash buckets)
#   words+pairs  the same plus word pairs ("not work") in >= 3 reviews
#   sentences    split at . , ; ! ? -> MiniLM vector per piece -> per review: max and mean over its pieces
#                (max keeps the one complaining sentence from being diluted; MiniLM reads only 256 tokens at once)
# For each tag, 5-fold cross-validation on the training part picks the penalty C and the yes/no threshold;
# rare tags are weighted up fully (class_weight="balanced"). The test set is used once, at the end.
#
# --extra adds the extra DeepSeek-labeled reviews (build_label_extra.py) to the TRAINING part only; same test set.
#
# Reads   data/label_sample.jsonl, data/labels_beauty.jsonl, data/labels_health.jsonl
#         --extra: data/label_extra.jsonl, data/labels_extra_beauty.jsonl, data/labels_extra_health.jsonl
# Writes  data/review_sentence_vectors.npz (cache), data/classifier_comparison[_extra].json
import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--extra", action="store_true")
EXTRA = ap.parse_args().extra
SEED, TEST_PER_CELL = "32030", 100
GRID_C = [0.5, 2, 8]                              # inverse penalty: small C = strong regularization
THRESHOLDS = np.arange(0.05, 0.96, 0.05)
CATS = {"Beauty_and_Personal_Care": "beauty", "Health_and_Household": "health"}

read = lambda path: [json.loads(line) for line in open(path)]
sample = {r["review_id"]: r for r in read(ROOT / "data/label_sample.jsonl")}
if EXTRA:
    sample |= {r["review_id"]: r for r in read(ROOT / "data/label_extra.jsonl")}

def doc(r):          # the text DeepSeek saw, cut the same way
    return " ".join(x for x in [(r.get("product_title") or "")[:200], r.get("title") or "", (r.get("text") or "")[:2000]] if x)

def pieces(r):       # review title + short pieces of the text
    parts = [r.get("title") or ""] + re.split(r"[.,;!?\n]+", (r.get("text") or "")[:2000])
    return [s.strip() for s in parts if len(s.strip()) >= 3] or ["(empty)"]

cache = ROOT / "data/review_sentence_vectors.npz"
emb = {}                                          # review_id -> vector, from earlier runs
if cache.exists():
    z = np.load(cache)
    emb = dict(zip(z["ids"], z["vecs"]))
ids = [i for i in sample if i not in emb]         # only reviews without a vector yet
if ids:
    from sentence_transformers import SentenceTransformer
    per_review = [pieces(sample[i]) for i in ids]
    flat = [s for ps in per_review for s in ps]
    print(f"embedding {len(flat):,} pieces of {len(ids):,} reviews")
    v = SentenceTransformer("all-MiniLM-L6-v2").encode(flat, batch_size=256, normalize_embeddings=True,
                                                       show_progress_bar=True)
    vecs, k = [], 0
    for ps in per_review:
        block, k = v[k:k + len(ps)], k + len(ps)
        vecs.append(np.concatenate([block.max(0), block.mean(0)]))
    emb |= dict(zip(ids, vecs))
    np.savez(cache, ids=np.array(list(emb)), vecs=np.array(list(emb.values())))

def fit_and_test(Xtr, ytr, Xte, yte):
    """Pick C and threshold by cross-validation on the training part, then score the test set once."""
    cv, best = StratifiedKFold(5, shuffle=True, random_state=32030), (-1.0, None, None)
    for C in GRID_C:
        prob = cross_val_predict(LogisticRegression(C=C, class_weight="balanced", max_iter=3000), Xtr, ytr,
                                 cv=cv, method="predict_proba")[:, 1]
        f, t = max((f1_score(ytr, prob >= t, zero_division=0), t) for t in THRESHOLDS)
        if f > best[0]:
            best = (f, C, t)
    _, C, t = best
    said = LogisticRegression(C=C, class_weight="balanced", max_iter=3000).fit(Xtr, ytr).predict_proba(Xte)[:, 1] >= t
    return {"C": C, "threshold": round(float(t), 2), "said": int(said.sum()), "hit": int((said & (yte == 1)).sum()),
            "f1": round(f1_score(yte, said, zero_division=0), 3)}

results = []
for cat, short in CATS.items():
    labels = read(ROOT / f"data/labels_{short}.jsonl") + (read(ROOT / f"data/labels_extra_{short}.jsonl") if EXTRA else [])
    tags = sorted(t for t in labels[0]["tags"] if t != "other")
    rows = [(sample[l["review_id"]], l) for l in labels]
    test = set()
    for tier in ["bad", "mid", "good"]:
        ids = sorted((s["review_id"] for s, _ in rows if s["split"] == "label" and s["tier"] == tier),
                     key=lambda i: hashlib.md5((i + SEED).encode()).hexdigest())
        test |= set(ids[:TEST_PER_CELL])
    is_test = np.array([s["review_id"] in test for s, _ in rows])
    Y = {t: np.array([int(l["tags"].get(t) is not None) for _, l in rows]) for t in tags}
    texts = [doc(s) for s, _ in rows]
    X = {}
    for name, ngrams in [("words", (1, 1)), ("words+pairs", (1, 2))]:
        vec = TfidfVectorizer(min_df=3, ngram_range=ngrams).fit([x for x, te in zip(texts, is_test) if not te])
        X[name] = vec.transform(texts)
        print(f"{short} {name}: vocabulary {len(vec.vocabulary_):,}")
    X["sentences"] = np.array([emb[s["review_id"]] for s, _ in rows])

    print(f"\n{cat}: {(~is_test).sum():,} train, {is_test.sum()} test\n"
          f"{'tag':<20}{'true':>5}  " + "  ".join(f"{m:>22}" for m in X) + "   (F1, said)")
    for t in tags:
        y, line = Y[t], f"{t:<20}{Y[t][is_test].sum():>5}  "
        for name, M in X.items():
            r = fit_and_test(M[~is_test], y[~is_test], M[is_test], y[is_test])
            results.append({"category": cat, "tag": t, "method": name, "test_true": int(y[is_test].sum()), **r})
            line += f"{r['f1']:>16.2f}  {r['said']:>4}  "
        print(line)

json.dump(results, open(ROOT / f"data/classifier_comparison{'_extra' if EXTRA else ''}.json", "w"), indent=1)
