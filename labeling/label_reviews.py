# ⑤ AI step: label each sampled low-star review of ONE category with the complaint types in taxonomy.md.
#
# DeepSeek answers every type for every review: a short quote from the review if the complaint is there, else null.
# Every type is considered (fewer missed tags), and every tag needs a quote, which code checks against the review
# (a quote that is not in the review title or text is dropped). Non-null = 1 for the Q1 shares and the Spark classifier.
# The prompt is built from three files: label_reviews.txt (shared types and rules, identical for both categories)
# + tags_<category>.txt (that category's own types) + an output example made from the tag list below.
#
# Reads   data/label_sample.jsonl (--extra: data/label_extra.jsonl), labeling/prompts/label_reviews.txt + tags_<category>.txt,
#         DEEPSEEK_API_KEY from .env
# Writes  data/labels_<category>.jsonl      one line = one review: tags {type: quote or null}, dropped quotes, tokens
#         data/labels_dev_<category>.jsonl  --dev N: N discovery reviews to tune the prompt on (rewritten every run)
#         data/labels_extra_<category>.jsonl  --extra: more training data for the classifier (build_label_extra.py)
#
#   python labeling/label_reviews.py --category beauty --dev 30   # tune the prompt
#   python labeling/label_reviews.py --category beauty            # all reviews of the category, cached by review_id
#   python labeling/label_reviews.py --category beauty --extra    # the extra training reviews, same prompt
import argparse
import html
import json
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
CATS = {"beauty": "Beauty_and_Personal_Care", "health": "Health_and_Household"}
SHARED = ["not_effective", "poor_durability", "poor_value_price", "listing_mismatch", "cheap_material", "hard_to_use",
          "bad_smell", "container_leak", "shipping_problem", "return_problem"]
ONLY = {"beauty": ["skin_hair_damage", "bad_texture"],
        "health": ["side_effect", "bad_taste", "poor_fit", "inaccurate_reading"]}
p = argparse.ArgumentParser()
p.add_argument("--category", required=True, choices=CATS)
p.add_argument("--dev", type=int, default=0)       # >0: only N random discovery reviews, to a separate file, no cache
p.add_argument("--extra", action="store_true")     # label data/label_extra.jsonl instead (training data only)
p.add_argument("--workers", type=int, default=16)
p.add_argument("--seed", type=int, default=32030)
# USD per 1M tokens. Check https://api-docs.deepseek.com/quick_start/pricing before a full run.
p.add_argument("--price-in-hit", type=float, default=0.028)
p.add_argument("--price-in-miss", type=float, default=0.28)
p.add_argument("--price-out", type=float, default=0.42)
a = p.parse_args()
CAT, TAGS = CATS[a.category], SHARED + ONLY[a.category] + ["other"]

# ---- the prompt: shared part + this category's types + an output example with exactly this category's keys
P = ROOT / "labeling/prompts"
example = json.dumps({t: ("broke after two weeks" if t == "poor_durability" else None) for t in TAGS})
SYSTEM = ((P / "label_reviews.txt").read_text().replace("{category}", CAT.replace("_", " ").lower())
          .replace("{category_types}", (P / f"tags_{a.category}.txt").read_text().strip()).replace("{example}", example))
missing = [t for t in TAGS[:-1] if f"- {t}:" not in SYSTEM]
assert not missing, f"tags without a definition in the prompt: {missing}"

load_dotenv(ROOT / ".env")
client = OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com", max_retries=5, timeout=60)

src = "label_extra" if a.extra else "label_sample"
reviews = [r for r in map(json.loads, open(ROOT / f"data/{src}.jsonl")) if r["category"] == CAT]
if a.dev:
    reviews = random.Random(a.seed).sample([r for r in reviews if r["split"] == "discovery"], a.dev)
    out = ROOT / f"data/labels_dev_{a.category}.jsonl"
    out.unlink(missing_ok=True)
else:
    out = ROOT / f"data/labels{'_extra' if a.extra else ''}_{a.category}.jsonl"
done = {json.loads(line)["review_id"] for line in open(out)} if out.exists() else set()
todo = [r for r in reviews if r["review_id"] not in done]
print(f"{CAT}: {len(reviews)} reviews, {len(done)} already cached, {len(todo)} to send, {len(TAGS)} types")

def norm(s):   # compare quotes loosely: case, HTML escapes (&#34;), line breaks (<br />), curly quotes, extra spaces
    s = re.sub(r"<br\s*/?>", " ", html.unescape(s).lower()).replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip(" .!?,")

def label(r):
    words = f"Title: {r['title']}\nReview: {r['text']}"                  # the customer's words: quotes must come from here
    msg = f"Product: {r['product_title']}\nCategory: {r['product_path']}\n{words}"
    for attempt in range(3):          # retry if the answer is not every key with text-or-null
        resp = client.chat.completions.create(
            model="deepseek-chat", temperature=0, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}])
        try:
            ans = json.loads(resp.choices[0].message.content)
            if set(TAGS) <= set(ans) and all(ans[t] is None or isinstance(ans[t], str) for t in TAGS):
                break
        except json.JSONDecodeError:
            pass
    else:
        raise ValueError("no valid JSON after 3 tries")
    tags, dropped = {}, {}
    for t in TAGS:                    # keep a quote only if it really is in the review title or text
        q = (ans[t] or "").strip()
        ok = q and norm(q) in norm(words)
        tags[t] = q if ok else None
        if q and not ok:
            dropped[t] = q
    u = resp.usage
    hit = getattr(u, "prompt_cache_hit_tokens", 0) or 0
    return {"review_id": r["review_id"], "split": r["split"], "category": r["category"], "tier": r["tier"],
            "tags": tags, "dropped": dropped, "in_hit": hit, "in_miss": u.prompt_tokens - hit, "out": u.completion_tokens}

failed, t0 = [], time.time()
with open(out, "a") as f, ThreadPoolExecutor(a.workers) as pool:
    futures = {pool.submit(label, r): r["review_id"] for r in todo}
    for i, fut in enumerate(as_completed(futures), 1):
        try:
            row = fut.result()
        except Exception as e:                       # keep going; the review is retried on the next run
            failed.append(futures[fut])
            print(f"  failed {futures[fut]}: {type(e).__name__}: {e}")
            continue
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        if i % 500 == 0:
            print(f"  {i}/{len(todo)}  {time.time() - t0:.0f}s")

# ---- summary over everything in the output file
rows = [json.loads(line) for line in open(out)]
cost = sum(r["in_hit"] * a.price_in_hit + r["in_miss"] * a.price_in_miss + r["out"] * a.price_out for r in rows) / 1e6
n_drop = sum(len(r["dropped"]) for r in rows)
n_tag = sum(v is not None for r in rows for v in r["tags"].values())
print(f"\nthis run: {len(todo) - len(failed)} ok, {len(failed)} failed (rerun to retry), {time.time() - t0:.0f}s")
print(f"{len(rows)} reviews, {n_tag} tags kept, {n_drop} dropped (quote not in review: {n_drop / max(n_tag + n_drop, 1):.1%}), "
      f"{sum(not any(r['tags'].values()) for r in rows)} with no tag, about ${cost:.3f}")
for split in sorted({r["split"] for r in rows}):
    s = [r for r in rows if r["split"] == split]
    print(f"\n{split} ({len(s)} reviews): share with each tag")
    for t in TAGS:
        print(f"  {t:<22} {sum(r['tags'][t] is not None for r in s) / len(s):6.1%}")
