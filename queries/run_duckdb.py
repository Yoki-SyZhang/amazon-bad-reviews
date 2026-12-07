# ③ Run one DuckDB query from queries/duckdb/ on the Parquet files in GCS, in place: nothing is downloaded first.
#
#   python queries/run_duckdb.py q01                     # by number
#   python queries/run_duckdb.py q01 --root data/lake    # the same SQL on a local copy (to compare speed)
#
# The dashboard imports run() instead, so a chart shows exactly what this command prints.
# Each .sql file names its input as '{root}/gold/...'; {root} becomes GCS_BUCKET from .env (gs://...).
# Reading gs:// uses your own Google login (run `gcloud auth application-default login` once): there is no
# storage key in the repo or in .env.
import argparse
import logging
import os
import time
from pathlib import Path

import duckdb
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")


def run(query, root=None):
    """Run queries/duckdb/<query>_*.sql. Returns (result table, file name, seconds the query took)."""
    root = (root or os.environ.get("GCS_BUCKET") or "").rstrip("/")
    if not root:
        raise ValueError("set GCS_BUCKET in .env or pass root")
    files = sorted((HERE / "duckdb").glob(f"{query}_*.sql"))
    if len(files) != 1:
        raise ValueError(f"expected one file queries/duckdb/{query}_*.sql, found {len(files)}")
    sql = files[0].read_text().replace("{root}", root).strip().rstrip(";")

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
    a = p.parse_args()
    result, name, secs = run(a.query, a.root)
    print(f"{name}, reading {'GCS' if (a.root or os.environ['GCS_BUCKET']).startswith('gs://') else a.root}")
    result.show(max_rows=a.rows, max_width=250)
    print(f"{result.count('*').fetchall()[0][0]:,} rows in {secs:.1f} s")
