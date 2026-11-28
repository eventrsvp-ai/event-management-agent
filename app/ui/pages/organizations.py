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
COLUMN_CONFIG = {
    "ID": st.column_config.TextColumn("ID", width="small"),
    "Təşkilat": st.column_config.TextColumn("Təşkilat", width="medium"),
    "Dəvət ünvanı": st.column_config.TextColumn("Dəvət ünvanı", width="medium"),
    "Domen": st.column_config.TextColumn("Domen", width="medium"),
    "Dəvət yazışması": st.column_config.TextColumn("Dəvət yazışması", width="small"),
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
        col1, col2 = st.columns(2)
        col1.metric("Dəvət olunmuş təşkilatlar", len(items), icon=":material/apartment:",
                    border=True)
        col2.metric("Fərqli e-poçt domenləri", len({item["email_domain"] for item in items}),
                    icon=":material/alternate_email:", border=True)
        rows = [{label: item[key] for key, label in COLUMNS.items()} for item in items]
        st.dataframe(rows, hide_index=True, width="stretch", column_config=COLUMN_CONFIG)
    st.caption("Təşkilatların cavab statusları hələ göstərilmir — məktubların emalı Phase 5-də "
               "hazırlanacaq.")
