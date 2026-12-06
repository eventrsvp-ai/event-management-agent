"""Emal vəziyyəti — məktublar qutusu: saxlanmış məktublar, emal vəziyyəti və jurnal (API vasitəsilə).

Phase 7 (#38): axtarış və filtrlər API-nin `/emails` parametrləri ilə işləyir (vəziyyət,
təşkilata bağlılıq, yoxlama səbəbi). Məktubun mətni yalnız `st.text` ilə göstərilir.

MVP tələbi 2: «Demo qutusunu oxu və emal et» düyməsi API-nin `/actions/process-demo-inbox`
əməliyyatını çağırır (yeni məktublar qəbul edilir, əvvəl alınmayanlar bir dəfə yenidən yoxlanılır).
Jurnalda yalnız addım, nəticə və vaxt göstərilir (API AI çıxışını və xəta mətnini vermir).
"""

from collections import Counter

import streamlit as st

from app.ui import api_client, labels
from app.ui.components.layout import (PAGE_REVIEW_QUEUE, empty_state, page_header, plain_text,
                                      show_api_error, status_badge)

COLUMN_CONFIG = {
    "ID": st.column_config.NumberColumn("ID", width="small"),
    "Məktub": st.column_config.TextColumn("Məktub", width="small"),
    "Vəziyyət": st.column_config.TextColumn("Vəziyyət", width="medium"),
    "Göndərən": st.column_config.TextColumn("Göndərən", width="medium"),
    "Mövzu": st.column_config.TextColumn("Mövzu", width="large"),
    "Təşkilat": st.column_config.TextColumn("Təşkilat", width="small"),
    "Uyğunlaşdırma": st.column_config.TextColumn("Uyğunlaşdırma", width="medium"),
    "Alınıb": st.column_config.TextColumn("Alınıb", width="medium"),
}
DONE_STATES = {"APPLIED", "NO_CHANGE", "DUPLICATE_CONTENT"}
ATTENTION_STATES = {"NEEDS_REVIEW", "FAILED"}


def _show_email_detail(email_id: int) -> None:
    with st.spinner("Məktub yüklənir…"):
        detail = api_client.get_email(email_id)
    if not detail.ok:
        show_api_error(detail.error)
        return
    email = detail.data
    status_badge(labels.processing_state(email["processing_state"]))
    left, right = st.columns(2)
    left.markdown(f"**Göndərən:** {plain_text(email['sender_email'])}  \n"
                  f"**Mövzu:** {plain_text(email['subject'] or '(mövzu yoxdur)')}  \n"
                  f"**Alınıb:** {labels.timestamp(email['received_at'])}")
    duplicate = email["duplicate_of_email_id"]
    right.markdown(f"**Təşkilat:** {plain_text(email['matched_organization_id'] or '—')}  \n"
                   f"**Uyğunlaşdırma:** {labels.match_method(email['match_method'])}  \n"
                   f"**Təkrarı olduğu məktub:** {duplicate if duplicate is not None else '—'}")

    st.markdown("**Emal jurnalı**")
    st.dataframe([{"Addım": labels.log_step(log["step"]), "Nəticə": labels.log_result(log["result"]),
                   "Vaxt": labels.timestamp(log["created_at"])} for log in email["processing_logs"]],
                 hide_index=True, width="stretch")
    with st.expander("Məktubun mətni", icon=":material/mail:"):
        with st.container(border=True):
            st.text(email["body"])  # plain text: email content is never rendered as Markdown


page_header("Emal vəziyyəti", "Bazada saxlanmış məktublar və onların emal vəziyyəti. "
            "Vaxtlar Bakı vaxtı ilə.")

INBOX_MESSAGE_KEY = "demo_inbox_message"

with st.container(border=True):
    st.markdown(":material/inbox: **Demo qutusu**")
    st.caption("Sintetik demo qutusundakı yeni cavabları oxuyur və AI ilə emal edir. Artıq qəbul "
               "edilmiş məktublar təkrar yazılmır; əvvəl alınmayanlar (məs. AI limiti) yenidən "
               "yoxlanılır. Bir neçə dəqiqə çəkə bilər.")
    message = st.session_state.pop(INBOX_MESSAGE_KEY, None)
    if message:
        (st.success if message[0] else st.warning)(message[1])
    if st.button("Demo qutusunu oxu və emal et", icon=":material/sync:", type="primary"):
        with st.spinner("Məktublar oxunur və emal edilir…"):
            run = api_client.process_demo_inbox()
        if not run.ok:
            show_api_error(run.error)
        else:
            data = run.data
            parts = [f"{labels.processing_state(code)[0]}: {count}"
                     for code, count in sorted(data["states"].items())]
            text = (f"Yeni məktub: {data['new_emails']}, yenidən yoxlanılan: {data['retried']}. "
                    + ("; ".join(parts) if parts else "Emal ediləcək yeni məktub yoxdur."))
            if not data["ai_configured"]:
                text += " AI konfiqurasiya edilməyib — yeni məktublar «Alınmadı» kimi qaldı."
            st.session_state[INBOX_MESSAGE_KEY] = (data["states"].get("FAILED", 0) == 0, text)
            st.rerun()

with st.spinner("Məktublar yüklənir…"):
    result = api_client.list_emails()

if not result.ok:
    show_api_error(result.error)
elif not result.data["items"]:
    empty_state("Bazada hələ emal edilmiş məktub yoxdur. Məktublar emal edildikdən sonra "
                "onların vəziyyəti burada görünəcək.")
else:
    items = result.data["items"]
    states = Counter(item["processing_state"] for item in items)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Məktublar", len(items), icon=":material/mail:", border=True)
    col2.metric("Emal başa çatıb", sum(states[s] for s in DONE_STATES),
                help="Nəticə yazılıb, dəyişiklik yoxdur və ya təkrar məktubdur",
                icon=":material/task_alt:", border=True)
    col3.metric("Yoxlama gözləyir", states["NEEDS_REVIEW"], icon=":material/flag:", border=True)
    col4.metric("Alınmadı", states["FAILED"], icon=":material/error:", border=True)

    st.subheader("Məktublar qutusu")
    filters = st.columns([3, 2, 2, 3])
    search = filters[0].text_input("Axtarış", placeholder="Göndərən, mövzu və ya məktub ID-si")
    state = filters[1].selectbox("Vəziyyət", [None, *labels.PROCESSING_STATES],
                                 format_func=lambda c: "Hamısı" if c is None else labels.processing_state(c)[0])
    matched = filters[2].selectbox("Təşkilat", [None, True, False], format_func=lambda v: (
        "Hamısı" if v is None else "Bağlanıb" if v else "Bağlanmayıb"))
    reason = filters[3].selectbox("Yoxlama səbəbi", [None, *labels.REVIEW_REASONS],
                                  format_func=lambda c: "Hamısı" if c is None else labels.review_reason(c))
    filtered = (api_client.list_emails(q=search.strip() or None, state=state, matched=matched,
                                       reason=reason)
                if (search.strip() or state or matched is not None or reason) else result)
    if not filtered.ok:
        show_api_error(filtered.error)
        shown = []
    else:
        shown = filtered.data["items"]
        st.caption(f"Göstərilir: {len(shown)} / {len(items)}")
    if shown:
        st.dataframe(
            [{"ID": item["email_id"], "Məktub": item["provider_message_id"],
              "Vəziyyət": labels.processing_state(item["processing_state"])[0],
              "Göndərən": item["sender_email"], "Mövzu": item["subject"] or "—",
              "Təşkilat": item["matched_organization_id"] or "—",
              "Uyğunlaşdırma": labels.match_method(item["match_method"]),
              "Alınıb": labels.timestamp(item["received_at"])} for item in shown],
            hide_index=True, width="stretch", column_config=COLUMN_CONFIG)
    elif filtered.ok:
        empty_state("Filtrlərə uyğun məktub yoxdur.")
    if any(item["processing_state"] in ATTENTION_STATES for item in items):
        st.page_link(PAGE_REVIEW_QUEUE, label="Yoxlama növbəsinə keç",
                     icon=":material/rule:")

    st.subheader("Məktubun təfərrüatları")
    by_id = {item["email_id"]: item for item in (shown or items)}
    selected = st.selectbox("Məktub", list(by_id), format_func=lambda email_id: (
        f"#{email_id} · {by_id[email_id]['provider_message_id']} · "
        f"{labels.processing_state(by_id[email_id]['processing_state'])[0]}"))
    _show_email_detail(selected)
