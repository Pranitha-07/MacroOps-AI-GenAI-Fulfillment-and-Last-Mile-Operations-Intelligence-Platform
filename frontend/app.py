"""Streamlit entry point: page setup, sidebar filters and navigation.

Why it exists: one place for things every page shares. Run: streamlit run frontend/app.py
"""
import os
import sys
from pathlib import Path

import streamlit as st

# Streamlit only adds frontend/ to the import path, so add the project root to reach backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ui  # noqa: E402  (must come after the path line above)

st.set_page_config(page_title="MacroOps AI", page_icon="📦", layout="wide")

# On Streamlit Cloud the key arrives as a "secret"; copy it to the env var the backend reads.
try:
    if "GEMINI_API_KEY" in st.secrets:
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass  # no secrets file: the app works without a key

pages = [
    st.Page("pages/dashboard.py", title="Operations Dashboard", default=True),
    st.Page("pages/sla_monitoring.py", title="SLA Monitoring"),
    st.Page("pages/exception_management.py", title="Exception Management"),
    st.Page("pages/predictive.py", title="Predictive Intelligence"),
    st.Page("pages/copilot_chat.py", title="AI Operations Copilot"),
    st.Page("pages/frontline.py", title="Frontline Assistant"),
]
page = st.navigation(pages)
ui.sidebar_filters()
page.run()
