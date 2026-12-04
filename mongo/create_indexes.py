# ④ Ordinary (B-tree) indexes on the Atlas sample, with explain() before and after each one.
#
# Each index is made for a query the dashboard or the Chat tab will run:
#   reviews  {parent_asin, rating}         one product's low-star reviews (product page)
#   reviews  {category, tier, rating}      how many low-star reviews in one category x tier (Chat tab counts)
#   products {category, tier}              the products of one category x tier (overview page)
# For each query the script drops the index if it exists, runs explain (full scan), builds the index and runs
# explain again, then prints: plan stages, documents and index keys examined, rows returned, server time.
# Rerunning gives the same result.
#
# Reads   Atlas collections products, reviews; MONGODB_URI, MONGODB_DB from .env (a user that can write)
# Writes  the three indexes above
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import OperationFailure

ROOT = Path(__file__).resolve().parent.parent
RUNS = 3                                          # take the fastest of 3 runs: one run is noisy on a shared cluster

load_dotenv(ROOT / ".env")
db = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB"]]
asin = db.products.find_one(sort=[("_id", 1)])["_id"]   # a fixed, real product for the product-page query
low = {"$lte": 2}                                 # 1-2 stars = a bad review

TESTS = [  # (collection, index keys, what the query is for, the command to explain)
    ("reviews", [("parent_asin", 1), ("rating", 1)], "one product's 1-2 star reviews, most helpful first",
     {"find": "reviews", "filter": {"parent_asin": asin, "rating": low}, "sort": {"helpful_vote": -1}}),
    ("reviews", [("category", 1), ("tier", 1), ("rating", 1)], "count 1-2 star reviews of Health, bad tier",
     {"count": "reviews", "query": {"category": "Health_and_Household", "tier": "bad", "rating": low}}),
    ("products", [("category", 1), ("tier", 1)], "Health products in the bad tier",
     {"find": "products", "filter": {"category": "Health_and_Household", "tier": "bad"}}),
]

def stages(plan):
    """All stage names in a plan tree, e.g. ['FETCH', 'IXSCAN']; the plan nests stages inside each other."""
    found = []
    if isinstance(plan, dict):
        if "stage" in plan:
            found.append(plan["stage"])
        for v in plan.values():
            found += stages(v)
    elif isinstance(plan, list):
        for v in plan:
            found += stages(v)
    return found

def explain(cmd):
    runs = [db.command({"explain": cmd, "verbosity": "executionStats"}) for _ in range(RUNS)]
    best = min(runs, key=lambda r: r["executionStats"]["executionTimeMillis"])
    s = best["executionStats"]
    return (" > ".join(stages(best["queryPlanner"]["winningPlan"])), s["totalDocsExamined"],
            s["totalKeysExamined"], s["nReturned"], s["executionTimeMillis"])

index_mb = lambda: db.command("dbStats")["indexSize"] / 1024 ** 2
print(f"product used for the product-page query: {asin}; indexes now {index_mb():.1f} MB\n")
print(f"{'query':<52} {'':<7} {'plan':<26} {'docs seen':>10} {'keys seen':>10} {'returned':>9} {'ms':>6}")

for coll, keys, what, cmd in TESTS:
    name = "_".join(f"{k}_{d}" for k, d in keys)  # the name Mongo gives by default, e.g. parent_asin_1_rating_1
    try:
        db[coll].drop_index(name)                 # start without the index so "before" is a real full scan
    except OperationFailure:
        pass                                      # it did not exist yet
    before = explain(cmd)
    db[coll].create_index(keys, name=name)
    after = explain(cmd)
    for label, (plan, docs, ks, n, ms) in [("before", before), ("after", after)]:
        print(f"{what if label == 'before' else '':<52} {label:<7} {plan:<26} {docs:>10,} {ks:>10,} {n:>9,} {ms:>6}")
    print(f"{'':<52} index  {coll}.{name}")

print(f"\nindexes now {index_mb():.1f} MB (M0 limit 512 MB for data + indexes)")
