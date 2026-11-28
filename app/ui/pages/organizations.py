"""Təşkilatlar — dəvət olunmuş təşkilatlar (API vasitəsilə SQLite-dan)."""

import streamlit as st

from app.ui import api_client
from app.ui.components.layout import empty_state, page_header, show_api_error

COLUMNS = {
    "organization_id": "ID",
    "organization_name": "Təşkilat",
    "invited_contact_email": "Dəvət ünvanı",
    "email_domain": "Domen",
    "invitation_thread_id": "Dəvət yazışması",
}

page_header("Təşkilatlar", "Tədbirə dəvət olunmuş təşkilatlar. Mənbə: SQLite bazası (API vasitəsilə).")

result = api_client.list_organizations()
if not result.ok:
    show_api_error(result.error)
else:
    items = result.data["items"]
    st.caption(f"Cəmi: {result.data['total']} təşkilat (uydurma demo məlumatlar).")
    if not items:
        empty_state("Bazada hələ təşkilat yoxdur. Demo təşkilatları yükləmək üçün: "
                    "`python -m app.bootstrap`")
    else:
        rows = [{label: item[key] for key, label in COLUMNS.items()} for item in items]
        st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("Təşkilatların cavab statusları hələ göstərilmir — məktubların emalı Phase 5-də "
               "hazırlanacaq.")
