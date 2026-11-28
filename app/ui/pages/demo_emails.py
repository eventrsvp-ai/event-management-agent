"""Demo e-poçtlar — 10 sintetik mənbə məktub (API vasitəsilə)."""

import streamlit as st

from app.ui import api_client
from app.ui.components.layout import (empty_state, page_header, show_api_error,
                                      synthetic_data_note)

page_header("Demo e-poçtlar", "Test üçün hazırlanmış sintetik cavab məktubları "
            "(azərbaycan, ingilis və rus dillərində).")
synthetic_data_note()

result = api_client.list_demo_emails()
if not result.ok:
    show_api_error(result.error)
else:
    st.caption(f"Cəmi: {result.data['total']} məktub. Analiz nəticələri burada göstərilmir.")
    if not result.data["items"]:
        empty_state("Demo məktub tapılmadı. `data/demo/emails.json` faylını yoxlayın.")
    for email in result.data["items"]:
        title = f"{email['provider_message_id']} · {email.get('subject') or '(mövzu yoxdur)'}"
        with st.expander(title, icon=":material/mail:"):
            sender_col, date_col, thread_col = st.columns(3)
            sender_col.markdown(f"**Göndərən:** `{email['sender_email']}`")
            date_col.markdown(f"**Tarix:** {email['received_at']}")
            thread_col.markdown(f"**Yazışma:** `{email.get('thread_id') or '—'}`")
            with st.container(border=True):
                st.text(email["body"])  # plain text: email content is never rendered as markdown
