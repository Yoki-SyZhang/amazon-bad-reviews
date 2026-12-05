# ③ Run one DuckDB query from queries/duckdb/ on the Parquet files in GCS, in place: nothing is downloaded first.
#
#   python queries/run_duckdb.py q01                     # by number
#   python queries/run_duckdb.py q01 --root data/lake    # the same SQL on a local copy (to compare speed)
#
# Each .sql file names its input as '{root}/gold/...'; {root} becomes GCS_BUCKET from .env (gs://...).
# Reading gs:// uses your own Google login (run `gcloud auth application-default login` once): there is no
# storage key in the repo or in .env.
# Prints the result and how long the query took to compute (printing not included).
import argparse
import logging
import os
import time
from pathlib import Path

import duckdb
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")
p = argparse.ArgumentParser()
p.add_argument("query", help="query number, e.g. q01")
p.add_argument("--root", default=os.environ.get("GCS_BUCKET"), help="folder that holds gold/ and silver/ "
                                                                     "(default: GCS_BUCKET from .env)")
p.add_argument("--rows", type=int, default=40, help="how many result rows to print")
a = p.parse_args()
if not a.root:
    raise SystemExit("set GCS_BUCKET in .env or pass --root")

files = sorted((HERE / "duckdb").glob(f"{a.query}_*.sql"))
if len(files) != 1:
    raise SystemExit(f"expected one file queries/duckdb/{a.query}_*.sql, found {len(files)}")
sql = files[0].read_text().replace("{root}", a.root.rstrip("/")).strip().rstrip(";")

con = duckdb.connect()
on_gcs = a.root.startswith("gs://")
if on_gcs:
    import gcsfs
    con.register_filesystem(gcsfs.GCSFileSystem(token="google_default"))   # DuckDB reads gs:// through gcsfs
    logging.getLogger("asyncio").setLevel(logging.CRITICAL)   # hide "Task was destroyed" from read-ahead left at exit

print(f"{files[0].name}, reading {'GCS' if on_gcs else a.root}")
t = time.time()
con.execute(f"CREATE TEMP TABLE result AS\n{sql}")     # run to the end first, so the time is only the query
secs = time.time() - t
con.sql("FROM result").show(max_rows=a.rows, max_width=250)
print(f"{con.sql('SELECT count(*) FROM result').fetchall()[0][0]:,} rows in {secs:.1f} s")
