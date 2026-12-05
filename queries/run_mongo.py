# ④ Run one MongoDB query from queries/mongo/ on Atlas, as the read-only user.
#
#   python queries/run_mongo.py q08
#
# Each .js file is one mongosh statement, db.<collection>.aggregate([...]), so it can also be pasted into mongosh
# as it is. Inside the brackets the pipeline is written as strict JSON (quoted keys, no trailing commas), which lets
# Python read it after the // comments are removed.
# Prints the result rows and how long Atlas took (results fetched, printing not included).
#
# Reads   MONGODB_URI_READONLY, MONGODB_DB from .env
import argparse
import json
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")
p = argparse.ArgumentParser()
p.add_argument("query", help="query number, e.g. q08")
p.add_argument("--rows", type=int, default=60, help="how many result rows to print")
a = p.parse_args()

files = sorted((HERE / "mongo").glob(f"{a.query}_*.js"))
if len(files) != 1:
    raise SystemExit(f"expected one file queries/mongo/{a.query}_*.js, found {len(files)}")
code = "\n".join(re.sub(r"\s*//.*$", "", line) for line in files[0].read_text().splitlines())
m = re.fullmatch(r"\s*db\.(\w+)\.aggregate\((.*)\)\s*;?\s*", code, re.S)
if not m:
    raise SystemExit("the file must hold one statement: db.<collection>.aggregate([...])")
collection, pipeline = m.group(1), json.loads(m.group(2))

db = MongoClient(os.environ["MONGODB_URI_READONLY"])[os.environ["MONGODB_DB"]]
print(f"{files[0].name}, collection {collection}, {len(pipeline)} stages")
t = time.time()
rows = list(db[collection].aggregate(pipeline))
secs = time.time() - t

cols = list(dict.fromkeys(k for r in rows for k in r))          # every field, in first-seen order
show = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)
width = {c: max([len(c)] + [len(show(r.get(c, ""))) for r in rows[:a.rows]]) for c in cols}
print("  ".join(c.ljust(width[c]) for c in cols))
for r in rows[:a.rows]:
    print("  ".join(show(r.get(c, "")).ljust(width[c]) for c in cols))
print(f"{len(rows):,} rows in {secs:.1f} s" + (f" (first {a.rows} shown)" if len(rows) > a.rows else ""))
