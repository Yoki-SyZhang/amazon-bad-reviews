# ⑦ Dashboard entry point. Run from the repo root:   streamlit run app/app.py
#
# Streamlit runs this file top to bottom on every click and turns each st.* call into part of the web page
# (it ships its own JavaScript front end; everything here is Python). Each page lives in its own file and is
# listed in the sidebar; data.py is the only file that fetches data.
# Needs: `gcloud auth application-default login` once (DuckDB reads GCS with your Google login), .env with GCS_BUCKET;
# the Chat page also needs Node.js and MONGODB_URI_CHAT, DEEPSEEK_API_KEY in .env.
import streamlit as st

import chat
import complaints
import overview
import product

st.set_page_config(page_title="Why bad reviews?", layout="wide")


pages = [st.Page(overview.render, title="Overview", url_path="overview"),
         st.Page(complaints.render, title="Category", url_path="category"),
         st.Page(product.render, title="Product", url_path="product"),
         st.Page(chat.render, title="Chat", url_path="chat")]
page = st.navigation(pages, position="sidebar")
# One line above the page list. Streamlit puts everything written to the sidebar below the list, so a CSS rule adds it.
st.html("<style>[data-testid='stSidebarNav']::before {content: 'Bad review Dashboard'; display: block;"
        " font-size: 1.25rem; font-weight: 700; padding: 0 0 12px 16px}</style>")
page.run()
