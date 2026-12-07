# ⑦ Dashboard entry point. Run from the repo root:   streamlit run app/app.py
#
# Streamlit runs this file top to bottom on every click and turns each st.* call into part of the web page
# (it ships its own JavaScript front end; everything here is Python). Each page lives in its own file and is
# listed in the sidebar; data.py is the only file that fetches data.
# Needs: `gcloud auth application-default login` once (DuckDB reads GCS with your Google login), .env with GCS_BUCKET.
import streamlit as st

import overview

st.set_page_config(page_title="Why bad reviews?", layout="wide")
st.sidebar.markdown("**Why do customers give bad reviews?**")
st.sidebar.caption("Amazon Reviews 2023. Low-star = 1 or 2 stars. Beauty and Health are analysed in depth; "
                   "8 more categories are shown for comparison.")

pages = [st.Page(overview.render, title="Overview", url_path="overview")]   # more pages are added as they are built
st.navigation(pages, position="sidebar").run()
