# ⑤ AI step, part 1 of the tag search: split each discovery review into complaint phrases.
#
# No categories are given to the model: it rewrites every complaint as a short phrase, and the phrases are
# clustered later (cluster_phrases.py). One review can give several phrases, so a review that complains about
# both the smell and a rash counts toward both.
#
# Reads   data/label_sample.jsonl (split = discovery), labeling/prompts/extract_phrases.txt, DEEPSEEK_API_KEY from .env
# Writes  data/phrases.jsonl   one line = one review: review_id, complaints, tokens used
#
# Results are cached by review_id: a rerun only sends the reviews that are not in phrases.jsonl yet,
# so a crash or Ctrl-C costs nothing. Test first:  python labeling/extract_phrases.py --limit 20
import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser()
p.add_argument("--input", default=ROOT / "data/label_sample.jsonl")
p.add_argument("--out", default=ROOT / "data/phrases.jsonl")
p.add_argument("--split", default="discovery")
p.add_argument("--limit", type=int, default=None)   # only the first N reviews (for a test run)
p.add_argument("--workers", type=int, default=16)   # requests in flight at the same time
p.add_argument("--model", default="deepseek-chat")
# USD per 1M tokens. Check https://api-docs.deepseek.com/quick_start/pricing before a full run.
p.add_argument("--price-in-hit", type=float, default=0.028)   # input tokens that hit DeepSeek's cache (the shared prompt)
p.add_argument("--price-in-miss", type=float, default=0.28)
p.add_argument("--price-out", type=float, default=0.42)
a = p.parse_args()

load_dotenv(ROOT / ".env")
client = OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com",
                max_retries=5, timeout=60)        # the library waits and retries on rate limits / server errors
SYSTEM = (ROOT / "labeling/prompts/extract_phrases.txt").read_text()

reviews = [r for r in map(json.loads, open(a.input)) if r["split"] == a.split][:a.limit]
out = Path(a.out)
done = {json.loads(line)["review_id"] for line in open(out)} if out.exists() else set()
todo = [r for r in reviews if r["review_id"] not in done]
print(f"{len(reviews)} {a.split} reviews, {len(done)} already cached, {len(todo)} to send")


def extract(r):
    user = f"Title: {r['title']}\nReview: {r['text']}"
    for attempt in range(3):          # retry if the answer is not the JSON we asked for
        resp = client.chat.completions.create(
            model=a.model, temperature=0, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}])
        try:
            phrases = json.loads(resp.choices[0].message.content)["complaints"]
            if isinstance(phrases, list) and all(isinstance(x, str) for x in phrases):
                break
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    else:
        raise ValueError("no valid JSON after 3 tries")
    u = resp.usage
    hit = getattr(u, "prompt_cache_hit_tokens", 0) or 0    # DeepSeek-specific field
    return {"review_id": r["review_id"], "complaints": [x.strip() for x in phrases if x.strip()],
            "in_hit": hit, "in_miss": u.prompt_tokens - hit, "out": u.completion_tokens}


failed, t0 = [], time.time()
with open(out, "a") as f, ThreadPoolExecutor(a.workers) as pool:
    futures = {pool.submit(extract, r): r["review_id"] for r in todo}
    for i, fut in enumerate(as_completed(futures), 1):
        try:
            row = fut.result()
        except Exception as e:                       # keep going; the review is retried on the next run
            failed.append(futures[fut])
            print(f"  failed {futures[fut]}: {type(e).__name__}: {e}")
            continue
        f.write(json.dumps(row, ensure_ascii=False) + "\n")   # only this (main) thread writes the file
        f.flush()                                            # written right away, so the cache survives a crash
        if i % 200 == 0:
            print(f"  {i}/{len(todo)}  {time.time() - t0:.0f}s")

# ---- summary over everything cached so far (this run + earlier runs)
rows = [json.loads(line) for line in open(out)] if out.exists() else []
n = [len(r["complaints"]) for r in rows]
tok = {k: sum(r[k] for r in rows) for k in ("in_hit", "in_miss", "out")}
cost = (tok["in_hit"] * a.price_in_hit + tok["in_miss"] * a.price_in_miss + tok["out"] * a.price_out) / 1e6
print(f"\nthis run: {len(todo) - len(failed)} ok, {len(failed)} failed (rerun to retry), {time.time() - t0:.0f}s")
if rows:
    print(f"cached: {len(rows)} reviews, {sum(n)} phrases, {sum(n) / len(rows):.2f} per review, "
          f"{n.count(0)} with no complaint")
    print(f"tokens: input {tok['in_hit']:,} cache hit + {tok['in_miss']:,} miss, output {tok['out']:,}  "
          f"-> about ${cost:.3f}")
    for r in rows[:5]:
        print("  ", r["complaints"])
