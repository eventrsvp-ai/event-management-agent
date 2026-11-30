"""Yoxlama növbəsi — əl ilə baxış tələb edən məktublar və cavablar (yalnız baxış).

Növbə `/api/v1/review-queue` cavabından götürülür. Bu mərhələdə interfeysdən düzəliş və ya
yenidən emal etmək mümkün deyil (tam idarəetmə paneli Phase 7-dədir).
"""

import streamlit as st

from app.ui import api_client, labels
from app.ui.components.layout import empty_state, page_header, read_only_note, show_api_error

page_header("Yoxlama növbəsi", "Sistemin avtomatik qərar vermədiyi və insanın baxmalı olduğu "
            "məktublar və cavablar.")
read_only_note("Bu səhifə yalnız baxış üçündür: buradan cavabı dəyişmək, təsdiqləmək və ya "
               "məktubu yenidən emal etmək mümkün deyil (Phase 7).")

with st.spinner("Növbə yüklənir…"):
    result = api_client.get_review_queue()

if not result.ok:
    show_api_error(result.error)
else:
    queue = result.data
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Cəmi", queue["total"], icon=":material/rule:", border=True)
    col2.metric("Məktublar", len(queue["emails"]), icon=":material/mail:", border=True)
    col3.metric("Cavablar", len(queue["organizations"]), icon=":material/apartment:", border=True)
    col4.metric("Alınmayan emallar", len(queue["failed"]), icon=":material/error:", border=True)

    if queue["total"] == 0:
        empty_state("Növbə boşdur — hazırda əl ilə yoxlama tələb edən element yoxdur.")
    else:
        st.subheader("Cavablar")
        st.caption("Təşkilatın cari cavabında əl ilə yoxlama bayrağı qoyulub.")
        if queue["organizations"]:
            st.dataframe(
                [{"ID": item["organization_id"], "Təşkilat": item["organization_name"],
                  "Versiya": item["current_version_number"],
                  "Səbəblər": labels.review_reasons(item["organization_review_reasons"]),
                  "Versiyanın səbəbləri": labels.review_reasons(item["version_review_reasons"])}
                 for item in queue["organizations"]],
                hide_index=True, width="stretch")
        else:
            empty_state("Yoxlama tələb edən cavab yoxdur.")

        st.subheader("Məktublar")
        st.caption("Məktub emal edilib, amma nəticə avtomatik yazılmayıb.")
        if queue["emails"]:
            st.dataframe(
                [{"ID": item["email_id"], "Məktub": item["provider_message_id"],
                  "Təşkilat": item["matched_organization_id"] or "Tapılmadı",
                  "Uyğunlaşdırma": labels.match_method(item["match_method"]),
                  "Səbəblər": labels.review_reasons(item["review_reasons"]),
                  "Alınıb": labels.timestamp(item["received_at"])}
                 for item in queue["emails"]],
                hide_index=True, width="stretch")
        else:
            empty_state("Yoxlama tələb edən məktub yoxdur.")

        st.subheader("Alınmayan emallar")
        st.caption("Emal texniki səbəbdən başa çatmayıb; məktub yenidən emal edilə bilər.")
        if queue["failed"]:
            st.dataframe(
                [{"ID": item["email_id"], "Məktub": item["provider_message_id"],
                  "Təşkilat": item["matched_organization_id"] or "—",
                  "Mənbə": labels.email_source(item["source"]),
                  "Alınıb": labels.timestamp(item["received_at"])}
                 for item in queue["failed"]],
                hide_index=True, width="stretch")
        else:
            empty_state("Alınmayan emal yoxdur.")
