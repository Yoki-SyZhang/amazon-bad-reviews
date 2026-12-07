# ③ Run one DuckDB query from queries/duckdb/ on the Parquet files in GCS, in place: nothing is downloaded first.
#
#   python queries/run_duckdb.py q01                     # by number
#   python queries/run_duckdb.py q01 --root data/lake    # the same SQL on a local copy (to compare speed)
#   python queries/run_duckdb.py q18 --param category=Health_and_Household --param asin=B0...   # a query with inputs
#
# The dashboard imports run() instead, so a chart shows exactly what this command prints.
# Each .sql file names its input as '{root}/gold/...'; {root} becomes GCS_BUCKET from .env (gs://...).
# Reading gs:// uses your own Google login (run `gcloud auth application-default login` once): there is no
# storage key in the repo or in .env.
# A query with inputs (one product, ...) names them '{asin}' etc.; each is replaced by its value.
import argparse
import logging
import os
import re
import time
from pathlib import Path

import duckdb
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")


def run(query, root=None, params=None):
    """Run queries/duckdb/<query>_*.sql with its inputs (params, a dict). Returns (result table, file name, seconds)."""
    root = (root or os.environ.get("GCS_BUCKET") or "").rstrip("/")
    if not root:
        raise ValueError("set GCS_BUCKET in .env or pass root")
    files = sorted((HERE / "duckdb").glob(f"{query}_*.sql"))
    if len(files) != 1:
        raise ValueError(f"expected one file queries/duckdb/{query}_*.sql, found {len(files)}")
    sql = files[0].read_text().replace("{root}", root).strip().rstrip(";")
    for name, value in (params or {}).items():     # values sit inside '...': doubling ' keeps a value plain text
        sql = sql.replace("{" + name + "}", str(value).replace("'", "''"))
    if missing := re.findall(r"\{([a-z_]+)\}", sql):
        raise ValueError(f"{files[0].name} needs --param for: {', '.join(sorted(set(missing)))}")

    con = duckdb.connect()
    if root.startswith("gs://"):
        import gcsfs
        con.register_filesystem(gcsfs.GCSFileSystem(token="google_default"))   # DuckDB reads gs:// through gcsfs
        logging.getLogger("asyncio").setLevel(logging.CRITICAL)   # hide "Task was destroyed" from read-ahead left at exit
    t = time.time()
    con.execute(f"CREATE TEMP TABLE result AS\n{sql}")     # run to the end first, so the time is only the query
    return con.table("result"), files[0].name, time.time() - t


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("query", help="query number, e.g. q01")
    p.add_argument("--root", help="folder that holds gold/ and silver/ (default: GCS_BUCKET from .env)")
    p.add_argument("--rows", type=int, default=40, help="how many result rows to print")
    p.add_argument("--param", action="append", default=[], help="an input of the query, name=value (repeatable)")
    a = p.parse_args()
    result, name, secs = run(a.query, a.root, dict(x.split("=", 1) for x in a.param))
    print(f"{name}, reading {'GCS' if (a.root or os.environ['GCS_BUCKET']).startswith('gs://') else a.root}")
    result.show(max_rows=a.rows, max_width=250)
    print(f"{result.count('*').fetchall()[0][0]:,} rows in {secs:.1f} s")
