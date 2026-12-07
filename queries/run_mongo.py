# ④ Run one MongoDB query from queries/mongo/ on Atlas, as the read-only user.
#
#   python queries/run_mongo.py q08
#   python queries/run_mongo.py q20 --param asin=B0...    # a query with inputs
#
# Each .js file is one mongosh statement, db.<collection>.aggregate([...]), so it can also be pasted into mongosh
# as it is. Inside the brackets the pipeline is written as strict JSON (quoted keys, no trailing commas), which lets
# Python read it after the // comments are removed. A query with inputs names them "{asin}" etc.
# The dashboard imports run() instead, so a page shows exactly what this command prints.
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
_db = None


def run(query, params=None):
    """Run queries/mongo/<query>_*.js with its inputs (params, a dict). Returns (rows, file name, seconds)."""
    global _db
    files = sorted((HERE / "mongo").glob(f"{query}_*.js"))
    if len(files) != 1:
        raise ValueError(f"expected one file queries/mongo/{query}_*.js, found {len(files)}")
    code = "\n".join(re.sub(r"\s*//.*$", "", line) for line in files[0].read_text().splitlines())
    for name, value in (params or {}).items():     # json.dumps escapes quotes, so a value stays one JSON string
        code = code.replace("{" + name + "}", json.dumps(str(value))[1:-1])
    if missing := re.findall(r'"\{([a-z_]+)\}"', code):
        raise ValueError(f"{files[0].name} needs --param for: {', '.join(sorted(set(missing)))}")
    m = re.fullmatch(r"\s*db\.(\w+)\.aggregate\((.*)\)\s*;?\s*", code, re.S)
    if not m:
        raise ValueError("the file must hold one statement: db.<collection>.aggregate([...])")
    collection, pipeline = m.group(1), json.loads(m.group(2))
    if _db is None:                                # one connection for the whole run (or the whole app)
        _db = MongoClient(os.environ["MONGODB_URI_READONLY"])[os.environ["MONGODB_DB"]]
    t = time.time()
    rows = list(_db[collection].aggregate(pipeline))
    return rows, f"{files[0].name}, collection {collection}, {len(pipeline)} stages", time.time() - t


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("query", help="query number, e.g. q08")
    p.add_argument("--rows", type=int, default=60, help="how many result rows to print")
    p.add_argument("--param", action="append", default=[], help="an input of the query, name=value (repeatable)")
    a = p.parse_args()
    rows, name, secs = run(a.query, dict(x.split("=", 1) for x in a.param))
    print(name)
    if any(isinstance(v, (list, dict)) for r in rows for v in r.values()):   # nested result: print it as JSON
        print(json.dumps(rows, indent=1, ensure_ascii=False, default=str))
    else:
        cols = list(dict.fromkeys(k for r in rows for k in r))      # every field, in first-seen order
        show = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)
        width = {c: max([len(c)] + [len(show(r.get(c, ""))) for r in rows[:a.rows]]) for c in cols}
        print("  ".join(c.ljust(width[c]) for c in cols))
        for r in rows[:a.rows]:
            print("  ".join(show(r.get(c, "")).ljust(width[c]) for c in cols))
    print(f"{len(rows):,} rows in {secs:.1f} s" + (f" (first {a.rows} shown)" if len(rows) > a.rows else ""))
