# ⑦ Dashboard: the only file that fetches data. Pages call duck("q10") and get a pandas table back.
#
# It runs the query files in queries/ with the same function as the command line, so a chart shows exactly
# what `python queries/run_duckdb.py q10` prints. Nothing is computed twice:
#   - st.cache_data keeps each result in memory. A query runs the first time a page needs it after the app
#     starts (a few seconds, reading GCS); every later click reuses the result. Restarting the app clears it.
#   - pages filter these tables (a month, a category) in pandas instead of running the query again.
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "queries"))   # so Python finds run_duckdb.py
from run_duckdb import run as run_duckdb   # noqa: E402  (import after the path is set)


@st.cache_data(show_spinner="Running the query on the files in GCS...")
def duck(query):
    """Run queries/duckdb/<query>_*.sql and return the result as a pandas table."""
    result, name, secs = run_duckdb(query)
    return result.df()
