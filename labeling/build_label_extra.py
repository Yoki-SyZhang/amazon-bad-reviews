# ⑤ AI step, distillation: pick extra low-star reviews for DeepSeek to label, as more TRAINING data for the
# classifier (never for testing).
#
# The classifiers miss rare complaints (container_leak, poor_value_price, ...): the train set has only a few dozen
# examples of each, so they learn one wording ("leak") and miss the others ("half empty", "spilled"). More examples
# of those complaints help most. Per category:
#   targeted  up to --per-tag reviews whose text has a hint word for each weak tag (a hint only picks candidates;
#             DeepSeek still decides the tags, so a hit can turn out to be a different complaint or none)
#   random    the rest, up to --per-category, from all remaining candidates (keeps the usual complaints in the mix)
# Candidates: 1-2 star reviews with >= 20 characters in data/review_sample (on disk already, from the Atlas load),
# minus the 5,461 already labeled. These were picked by helpful votes, so they read a bit longer than average; that is
# fine for training. The test set (600 random label reviews) stays as it is, so F1 stays unbiased.
#
# Reads   data/review_sample/reviews.jsonl, data/review_sample/products.jsonl, data/label_sample.jsonl
# Writes  data/label_extra.jsonl   same fields as label_sample.jsonl, split = "extra", picked_by = tag or "random"
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PER_CATEGORY, PER_TAG, SEED = 2500, 200, 32030
HINTS = {   # weak tags (F1 < 0.6 in the first comparison) -> words that often come with that complaint
    "container_leak": r"leak|spill|pump|lid|cap |seal|half empty|all over",
    "poor_value_price": r"price|priced|expensive|overpriced|cost|\$\d|for the money|cheaper",
    "return_problem": r"return|refund|exchange|customer service",
    "hard_to_use": r"difficult|hard to|impossible to|instructions|confusing|swallow|can't open|cannot open",
    "cheap_material": r"flimsy|cheaply made|plastic|thin |fell apart|poor quality",
    "listing_mismatch": r"picture|description|described|advertised|listing|says |smaller than|different",
    "bad_texture": r"greasy|sticky|gritty|clump|oily|texture|consistency|runny|chalky",         # Beauty only
    "skin_hair_damage": r"rash|burn|itch|breakout|broke me out|allerg|irritat|redness|hair loss",  # Beauty only
    "inaccurate_reading": r"reading|accura|measure|thermometer|monitor|oximeter|glucose|scale",  # Health only
}
ONLY = {"Beauty_and_Personal_Care": {"inaccurate_reading"}, "Health_and_Household": {"bad_texture", "skin_hair_damage"}}

labeled = {json.loads(line)["review_id"] for line in open(ROOT / "data/label_sample.jsonl")}
products = {p["_id"]: p for p in map(json.loads, open(ROOT / "data/review_sample/products.jsonl"))}

pool = {}   # category -> candidate rows, in the same shape as label_sample.jsonl
for line in open(ROOT / "data/review_sample/reviews.jsonl"):
    r = json.loads(line)
    if r["rating"] > 2 or len(r.get("text") or "") < 20 or r["_id"] in labeled:
        continue
    p = products[r["parent_asin"]]
    cats = p.get("categories") or []
    pool.setdefault(r["category"], []).append({
        "review_id": r["_id"], "split": "extra", "category": r["category"], "subcat": p["subcat"],
        "tier_group": p["tier_group"], "tier": r["tier"], "parent_asin": r["parent_asin"], "rating": r["rating"],
        "year_month": r["year_month"], "helpful_vote": r["helpful_vote"], "title": r["title"],
        "text": r["text"][:2000], "product_title": (p.get("title") or "")[:200],
        "product_path": " > ".join(cats[-2:])})   # last two category levels, as in build_label_sample

rng, out = random.Random(SEED), []
for cat in sorted(pool):
    cands = sorted(pool[cat], key=lambda r: r["review_id"])
    rng.shuffle(cands)                            # fixed order: same picks on every run
    chosen = {}
    for tag, pattern in HINTS.items():
        if tag in ONLY[cat]:
            continue
        hits = [r for r in cands if r["review_id"] not in chosen and re.search(pattern, f"{r['title']} {r['text']}".lower())]
        for r in hits[:PER_TAG]:
            chosen[r["review_id"]] = {**r, "picked_by": tag}
    for r in cands:                               # fill up with random reviews
        if len(chosen) >= PER_CATEGORY:
            break
        chosen.setdefault(r["review_id"], {**r, "picked_by": "random"})
    out += chosen.values()
    print(f"{cat}: {len(cands):,} candidates -> {len(chosen):,} picked",
          dict(Counter(r["picked_by"] for r in chosen.values())), dict(Counter(r["tier"] for r in chosen.values())))

with open(ROOT / "data/label_extra.jsonl", "w") as f:
    for r in out:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"wrote {len(out):,} reviews to data/label_extra.jsonl")
