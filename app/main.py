"""Streamlit entry point with multipage navigation (D12).

Run from the project root (the FastAPI service should run in another terminal):
    .venv\\Scripts\\python.exe -m streamlit run app/main.py

Pages call the API through app/ui/api_client.py; they never access the
database or the analyzer directly.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:  # `streamlit run` puts only app/ on sys.path
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st  # noqa: E402

from app.ui.components.layout import (APP_NAME, PAGE_ABOUT, PAGE_DEMO_EMAILS,  # noqa: E402
                                      PAGE_HOME, PAGE_ORGANIZATIONS, PAGE_PROCESSING,
                                      PAGE_REVIEW_QUEUE, app_footer)

st.set_page_config(page_title=APP_NAME, page_icon=":material/mail:", layout="wide")

from app import embedded_api  # noqa: E402

# Single-process hosting (EMBEDDED_API=1): serve the API in this process; no-op otherwise.
if embedded_api.enabled() and not embedded_api.ensure_started():
    st.error("Daxili API işə düşmədi. Səhifəni yeniləyin və ya serverin jurnalına baxın.")

navigation = st.navigation(
    [
        st.Page(PAGE_HOME, title="Ana səhifə", icon=":material/home:", default=True),
        st.Page(PAGE_ORGANIZATIONS, title="Təşkilatlar", icon=":material/apartment:"),
        st.Page(PAGE_DEMO_EMAILS, title="Demo e-poçtlar", icon=":material/mail:"),
        st.Page(PAGE_PROCESSING, title="Emal vəziyyəti", icon=":material/sync:"),
        st.Page(PAGE_REVIEW_QUEUE, title="Yoxlama növbəsi", icon=":material/rule:"),
        st.Page(PAGE_ABOUT, title="Sistem haqqında", icon=":material/info:"),
    ],
    position="top",
)
navigation.run()
app_footer()
