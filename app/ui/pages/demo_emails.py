"""Demo e-poçtlar — 10 sintetik mənbə məktub (API vasitəsilə)."""

import streamlit as st

from app.ui import api_client, labels
from app.ui.components.layout import (PAGE_PROCESSING, empty_state, page_header, plain_text,
                                      show_api_error, status_badge, synthetic_data_note)

page_header("Demo e-poçtlar", "Test üçün hazırlanmış sintetik cavab məktubları "
            "(azərbaycan, ingilis və rus dillərində).")
synthetic_data_note()

with st.spinner("Demo məktublar yüklənir…"):
    result = api_client.list_demo_emails()
    stored = api_client.list_emails() if result.ok and result.data.get("processed") else None

if not result.ok:
    show_api_error(result.error)
else:
    # Processing state of each demo email, taken only from emails stored in the database
    states = ({item["provider_message_id"]: item["processing_state"]
               for item in stored.data["items"] if item["source"] == "demo"}
              if stored is not None and stored.ok else {})
    if result.data.get("processed"):
        st.caption(f"Cəmi: {result.data['total']} məktub. Demo məktublar emal edilib — "
                   "ətraflı nəticələr «Emal vəziyyəti» səhifəsindədir.")
        st.page_link(PAGE_PROCESSING, label="Emal vəziyyətinə bax", icon=":material/sync:")
        if stored is not None and not stored.ok:
            show_api_error("Emal vəziyyəti yüklənmədi: " + stored.error)
    else:
        st.caption(f"Cəmi: {result.data['total']} məktub. Demo məktublar hələ emal edilməyib.")
    if not result.data["items"]:
        empty_state("Demo məktub tapılmadı. `data/demo/emails.json` faylını yoxlayın.")
    for email in result.data["items"]:
        # Email fields are untrusted: escape them so Markdown (links, images, icons) is not rendered
        subject = plain_text(email.get("subject") or "(mövzu yoxdur)")
        title = f"{plain_text(email['provider_message_id'])} · {subject}"
        with st.expander(title, icon=":material/mail:"):
            sender_col, date_col, thread_col = st.columns(3)
            sender_col.markdown(f"**Göndərən:** {plain_text(email['sender_email'])}")
            date_col.markdown(f"**Tarix:** {plain_text(email['received_at'])}")
            thread_col.markdown(f"**Yazışma:** {plain_text(email.get('thread_id') or '—')}")
            state = states.get(email["provider_message_id"])
            if state is not None:
                status_badge(labels.processing_state(state))
            with st.container(border=True):
                st.text(email["body"])  # plain text: email content is never rendered as markdown
