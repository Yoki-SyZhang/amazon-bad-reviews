# ⑤ AI step, label check: draw 100 labeled reviews for a person to check by hand.
#
# Drawn from the label split only (the reviews that answer Q1; the prompt was never tuned on them),
# stratified: about 17 per category x tier. The person does not label from scratch: they read each review
# with DeepSeek's tags and write down
#   wrong_tags   tags that should not be there          -> tag-level precision
#   missed_tags  tags that are missing                  -> miss rate
# using the tag names in taxonomy.md (each category has its own list), separated by commas; leave both empty if the
# tags are right.
#
# Reads   data/labels_beauty.jsonl, data/labels_health.jsonl, data/label_sample.jsonl
# Writes  data/audit_100.csv   (open in Excel / Numbers, fill in the last three columns)
import argparse
import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=100)
p.add_argument("--seed", type=int, default=32030)
a = p.parse_args()

sample = {r["review_id"]: r for r in map(json.loads, open(ROOT / "data/label_sample.jsonl"))}
labels = [r for c in ["beauty", "health"] for r in map(json.loads, open(ROOT / f"data/labels_{c}.jsonl"))
          if r["split"] == "label"]
cells = sorted({(r["category"], r["tier"]) for r in labels})        # 2 categories x 3 tiers = 6 cells
rng = random.Random(a.seed)
picked = []
for i, cell in enumerate(cells):                                      # 100 / 6: four cells get 17, two get 16
    k = a.n // len(cells) + (i < a.n % len(cells))
    picked += rng.sample(sorted((r for r in labels if (r["category"], r["tier"]) == cell), key=lambda r: r["review_id"]), k)
rng.shuffle(picked)                                                   # mixed order: the checker does not see the tier pattern

with open(ROOT / "data/audit_100.csv", "w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig: Excel shows emoji/accents
    w = csv.writer(f)
    w.writerow(["n", "review_id", "category", "tier", "product", "title", "text", "deepseek_tags", "wrong_tags", "missed_tags", "note"])
    for n, r in enumerate(picked, 1):
        s = sample[r["review_id"]]
        tags = "\n".join(f"{t}: {q}" for t, q in r["tags"].items() if q) or "(no tag)"
        w.writerow([n, r["review_id"], s["category"], s["tier"], s["product_title"], s["title"], s["text"].replace("<br />", "\n"), tags, "", "", ""])
print(f"wrote {len(picked)} reviews to data/audit_100.csv, {sum(sum(v is not None for v in r['tags'].values()) for r in picked)} tags to check")
