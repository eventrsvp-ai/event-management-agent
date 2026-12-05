"""Yoxlama növbəsi — əl ilə baxış: növbə (#39) və qərar formaları (#41), Phase 7.

Növbə `/api/v1/review-queue` cavabından götürülür və üç növə bölünür (dizayn §3):
* A — təşkilatın cavabı: cari versiyanın öz səbəbləri var (Təsdiqlə / Düzəliş et);
* B — təşkilata bağlı, yoxlama gözləyən məktub (qərar: dəyişiklik yoxdur / tətbiq edildi);
* C — uyğunlaşmamış məktub (təşkilata bağla, sonra qərar; və ya dəyişiklik yoxdur).
Hər qərar yeni dəyişməz qeyd yaradır; heç nə redaktə və ya silinmir. Qərar yalnız təsdiq
qutusu işarələndikdən sonra göndərilir. Məktubdan gələn mətn yalnız `st.text` ilə göstərilir.
"""

from __future__ import annotations

import streamlit as st

from app.ui import api_client, labels
from app.ui.components.layout import empty_state, page_header, plain_text, show_api_error, status_badge

FLASH_KEY = "review_flash"
RESET_KEY = "review_reset"     # form state to clear at the start of the next run
EDITABLE_STATUSES = ("CONFIRMED", "REJECTED", "PARTIAL")
REPRESENTATIVE_SLOTS = 4
CONFIRM_LABEL = "Qərarı təsdiq edirəm"
STALE_HINT = "Məlumat bu arada dəyişib — səhifəni yeniləyin və yenidən baxın."
SELECT_KEY = "review-element"
DECIDED_KEY = "review_decided"
GONE_HINT = ("Əvvəl seçdiyiniz element artıq növbədə deyil — o başqa yerdə həll edilib. "
             "Bu səhifədən onun üçün heç nə göndərilmədi.")
OUTCOME_LABELS = {"NO_CHANGE": "Baxıldı — dəyişiklik yoxdur", "APPLIED": "Tətbiq edildi"}


def _clean(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def _seen_version(organization_id: str, current: dict | None) -> int | None:
    """The version the reviewer saw when the form was first shown (stale protection).

    It is sent as ``expected_version_id``; if someone changed the response in the
    meantime, the API answers 409 instead of silently applying the decision to
    newer data. It is forgotten after every decision or conflict.
    """
    key = f"seen-{organization_id}"
    if key not in st.session_state:
        st.session_state[key] = current["version_id"] if current else None
    return st.session_state[key]


def _forget(*prefixes: str) -> None:
    """Clear form state on the next run (widgets of this run are already rendered)."""
    st.session_state[RESET_KEY] = [*st.session_state.get(RESET_KEY, []), *prefixes]


def _apply_pending_reset() -> None:
    prefixes = tuple(st.session_state.pop(RESET_KEY, []))
    if prefixes:
        for key in [k for k in st.session_state if isinstance(k, str) and k.startswith(prefixes)]:
            del st.session_state[key]


def _submit(result: api_client.ApiResult, success: str, *, form_key: str,
            organization_id: str | None = None) -> None:
    """Show the outcome. On success, reset the form and refresh the page (queue, counts, history)."""
    seen = (f"seen-{organization_id}",) if organization_id else ()
    if result.ok:
        _forget(form_key, "seen-")
        st.session_state[DECIDED_KEY] = True
        st.session_state[FLASH_KEY] = success
        st.rerun()
    st.error(result.error, icon=":material/error:")
    if result.status_code == 409:
        _forget(form_key, *seen)       # next run shows the current data
        st.info(STALE_HINT, icon=":material/refresh:")


def _confirmed(confirm: bool) -> bool:
    if not confirm:
        st.warning("Qərar göndərilmədi: əvvəlcə təsdiq qutusunu işarələyin.", icon=":material/check_box:")
    return confirm


# ---------------------------------------------------------------- response (Type A)

def _show_current(current: dict) -> None:
    badges = st.container(horizontal=True, wrap=True)
    with badges:
        status_badge(labels.response_status(current["status"]))
        st.badge(f"Versiya {current['version_number']} · {labels.version_source(current['source'])}",
                 color="gray")
    if current["version_review_reasons"]:
        st.warning("Cari versiyanın səbəbləri: "
                   + labels.review_reasons(current["version_review_reasons"]), icon=":material/flag:")
    for rep in current["representatives"]:
        st.text(" · ".join(part for part in (rep["first_name"], rep["last_name"], rep["position"],
                                             rep["email"]) if part) or "—")
    if current["rejection_reason"]:
        st.text("İmtina səbəbi: " + current["rejection_reason"])


def _approve_form(organization_id: str, current: dict) -> None:
    if current["status"] not in EDITABLE_STATUSES:
        st.info("Status «Yoxlama tələb olunur» olduqda cavab təsdiqlənmir — «Düzəliş et» "
                "bölməsində düzgün statusu seçin.", icon=":material/info:")
        return
    with st.form(f"approve-{organization_id}-{current['version_id']}"):
        st.caption("Cari məlumat olduğu kimi yeni əl ilə versiya kimi saxlanılır. Mühakimə "
                   "səbəbləri silinir; məlumatdan gələn səbəblər (məsələn, çatışmayan sahə) qalır.")
        key = f"approve-{organization_id}"
        confirm = st.checkbox(CONFIRM_LABEL, key=f"{key}-confirm")
        submitted = st.form_submit_button("Təsdiqlə", type="primary", icon=":material/check:",
                                          key=f"{key}-submit")
    if submitted and _confirmed(confirm):
        _submit(api_client.approve_response(organization_id, _seen_version(organization_id, current)),
                "Cavab təsdiqləndi: yeni əl ilə versiya yaradıldı.", form_key=f"approve-{organization_id}",
                organization_id=organization_id)


def _correction_form(organization_id: str, current: dict | None) -> None:
    base = current or {"status": "CONFIRMED", "attending_count_stated": None,
                       "rejection_reason": None, "contact_details": {}, "representatives": []}
    reps = list(base["representatives"])
    slots = max(REPRESENTATIVE_SLOTS, len(reps) + 1)
    status_default = base["status"] if base["status"] in EDITABLE_STATUSES else "CONFIRMED"
    key = f"correct-{organization_id}"
    with st.form(key):
        st.caption("Yeni əl ilə versiya yaradılır; əvvəlki versiyalar dəyişmir. Boş sahələr "
                   "məlumat yoxdur kimi saxlanılır — məlumat uydurulmur.")
        status = st.selectbox("Status", EDITABLE_STATUSES, index=EDITABLE_STATUSES.index(status_default),
                              format_func=lambda c: labels.response_status(c)[0], key=f"{key}-status")
        count = st.number_input("Bildirilən iştirakçı sayı", min_value=0, step=1,
                                value=base["attending_count_stated"], key=f"{key}-count")
        reason = st.text_area("İmtina səbəbi (yalnız imtina üçün)", value=base["rejection_reason"] or "",
                              key=f"{key}-reason")
        st.markdown("**Əlaqə məlumatları**")
        contact_cols = st.columns(4)
        contacts = {field: contact_cols[i].text_input(labels.FIELDS.get(field, field),
                                                       value=(base["contact_details"] or {}).get(field) or "",
                                                       key=f"{key}-contact-{field}")
                    for i, field in enumerate(("name", "position", "phone", "email"))}
        st.markdown("**Nümayəndələr**")
        representatives = []
        for slot in range(slots):
            rep = reps[slot] if slot < len(reps) else {}
            cols = st.columns(4)
            representatives.append({
                field: cols[i].text_input(f"{title} {slot + 1}", value=rep.get(field) or "",
                                          key=f"{key}-rep-{slot}-{field}")
                for i, (field, title) in enumerate((("first_name", "Ad"), ("last_name", "Soyad"),
                                                    ("position", "Vəzifə"), ("email", "E-poçt")))
            })
        confirm = st.checkbox(CONFIRM_LABEL, key=f"{key}-confirm")
        submitted = st.form_submit_button("Düzəlişi yadda saxla", type="primary", icon=":material/edit:",
                                          key=f"{key}-submit")
    if submitted and _confirmed(confirm):
        data = {
            "status": status,
            "attending_count_stated": int(count) if count is not None else None,
            "rejection_reason": _clean(reason),
            "contact_details": {key: _clean(value) for key, value in contacts.items()},
            "representatives": [{key: _clean(value) for key, value in rep.items()}
                                 for rep in representatives if any(_clean(v) for v in rep.values())],
        }
        _submit(api_client.correct_response(organization_id, _seen_version(organization_id, current), data),
                "Düzəliş yadda saxlanıldı: yeni əl ilə versiya yaradıldı.", form_key=key,
                organization_id=organization_id)


def _response_actions(organization_id: str) -> None:
    detail = api_client.get_response(organization_id)
    if not detail.ok:
        show_api_error(detail.error)
        return
    current = detail.data["current"]
    _seen_version(organization_id, current)
    _show_current(current)
    approve_tab, correct_tab = st.tabs(["Təsdiqlə", "Düzəliş et"])
    with approve_tab:
        _approve_form(organization_id, current)
    with correct_tab:
        _correction_form(organization_id, current)


# ---------------------------------------------------------------- emails (Types B and C)

def _show_email(email_id: int) -> dict | None:
    detail = api_client.get_email(email_id)
    if not detail.ok:
        show_api_error(detail.error)
        return None
    email = detail.data
    st.markdown(f"**Göndərən:** {plain_text(email['sender_email'])}  \n"
                f"**Mövzu:** {plain_text(email['subject'] or '(mövzu yoxdur)')}  \n"
                f"**Təşkilat:** {plain_text(email['matched_organization_id'] or 'tapılmadı')}  \n"
                f"**Alınıb:** {labels.timestamp(email['received_at'])}")
    with st.expander("Məktubun mətni", icon=":material/mail:"):
        st.text(email["body"])  # plain text: email content is never rendered as Markdown
    return email


def _resolve_form(item: dict, current: dict | None) -> None:
    email_id = item["email_id"]
    applied_version = current["version_id"] if current and current["source"] == "manual" else None
    outcomes = ["NO_CHANGE", "APPLIED"] if item["match_status"] == "matched" else ["NO_CHANGE"]
    key = f"resolve-{email_id}"
    with st.form(key):
        outcome = st.radio("Qərar", outcomes, format_func=OUTCOME_LABELS.get, key=f"{key}-outcome")
        if "APPLIED" in outcomes:
            if applied_version is not None:
                st.caption(f"«Tətbiq edildi»: məktubun məzmunu təşkilatın cari əl ilə versiyası "
                           f"({current['version_number']}) ilə tətbiq edilib.")
            else:
                st.caption("«Tətbiq edildi» üçün əvvəlcə təşkilatın cavabına düzəliş edin — "
                           "yeni əl ilə versiya yaradılmalıdır.")
        confirm = st.checkbox(CONFIRM_LABEL, key=f"{key}-confirm")
        submitted = st.form_submit_button("Qərarı göndər", type="primary", icon=":material/task_alt:",
                                          key=f"{key}-submit")
    if submitted and _confirmed(confirm):
        if outcome == "APPLIED" and applied_version is None:
            st.warning("Əvvəlcə təşkilatın cavabına düzəliş edin.", icon=":material/edit:")
            return
        _submit(api_client.resolve_email(email_id, outcome,
                                         applied_version if outcome == "APPLIED" else None),
                "Qərar yadda saxlanıldı: məktub yoxlama növbəsindən çıxdı.", form_key=key)


def _match_form(item: dict, organizations: list[dict]) -> None:
    names = {org["organization_id"]: org["organization_name"] for org in organizations}
    key = f"match-{item['email_id']}"
    with st.form(key):
        st.caption("Məktub yalnız mövcud dəvət olunmuş təşkilata bağlanır; bu bağlama bir dəfəlikdir "
                   "və dəyişdirilə bilməz. AI yenidən işə salınmır.")
        organization_id = st.selectbox("Təşkilat", list(names),
                                       format_func=lambda org_id: f"{org_id} · {names[org_id]}",
                                       key=f"{key}-organization")
        confirm = st.checkbox(CONFIRM_LABEL, key=f"{key}-confirm")
        submitted = st.form_submit_button("Təşkilata bağla", type="primary", icon=":material/link:",
                                          key=f"{key}-submit")
    if submitted and _confirmed(confirm):
        _submit(api_client.match_email(item["email_id"], organization_id),
                "Məktub təşkilata bağlandı. İndi onun üzrə qərar verin.", form_key=key)


def _email_actions(item: dict, organizations: list[dict]) -> None:
    if _show_email(item["email_id"]) is None:
        return
    st.warning("Məktubun səbəbləri: " + labels.review_reasons(item["review_reasons"]),
               icon=":material/flag:")
    if item["match_status"] == "unmatched":
        match_tab, resolve_tab = st.tabs(["Təşkilata bağla", "Qərar"])
        with match_tab:
            _match_form(item, organizations)
        with resolve_tab:
            _resolve_form(item, None)
        return
    org_id = item["matched_organization_id"]
    detail = api_client.get_response(org_id)
    current = detail.data["current"] if detail.ok else None
    _seen_version(org_id, current)
    resolve_tab, correct_tab = st.tabs(["Qərar", "Təşkilatın cavabına düzəliş et"])
    with resolve_tab:
        _resolve_form(item, current)
    with correct_tab:
        if current is not None:
            _show_current(current)
        else:
            st.caption("Təşkilatın hələ cavabı yoxdur: düzəliş ilk cavab versiyasını yaradacaq.")
        _correction_form(org_id, current)


# ---------------------------------------------------------------- page

page_header("Yoxlama növbəsi", "Sistemin avtomatik qərar vermədiyi və insanın baxmalı olduğu "
            "cavablar və məktublar.")
st.info("Hər qərar yeni dəyişməz qeyd yaradır: əvvəlki versiyalar, məktublar və jurnal dəyişmir. "
        "Qərar yalnız təsdiq qutusu işarələndikdən sonra göndərilir.", icon=":material/verified_user:")

_apply_pending_reset()
decided = st.session_state.pop(DECIDED_KEY, False)   # our own decision removed the item
flash = st.session_state.pop(FLASH_KEY, None)
if flash:
    st.success(flash, icon=":material/check_circle:")

with st.spinner("Növbə yüklənir…"):
    result = api_client.get_review_queue()

if not result.ok:
    show_api_error(result.error)
else:
    queue = result.data
    matched = [item for item in queue["emails"] if item["match_status"] == "matched"]
    unmatched = [item for item in queue["emails"] if item["match_status"] == "unmatched"]
    col1, col2, col3, col4 = st.columns(4)                          # ≤ 4 columns per row (§7)
    col1.metric("Cəmi", queue["total"], icon=":material/rule:", border=True)
    col2.metric("Cavablar", len(queue["organizations"]), icon=":material/apartment:", border=True)
    col3.metric("Bağlı məktublar", len(matched), icon=":material/mail:", border=True)
    col4.metric("Uyğunlaşmamış məktublar", len(unmatched), icon=":material/link_off:", border=True)
    st.columns(4)[0].metric("Alınmayan emallar", len(queue["failed"]), icon=":material/error:",
                            border=True)

    if queue["total"] == 0:
        st.session_state.pop(SELECT_KEY, None)              # no picker on screen to go stale
        empty_state("Növbə boşdur — hazırda əl ilə yoxlama tələb edən element yoxdur.")
    else:
        st.subheader("Cavablar")
        st.caption("Təşkilatın cari cavab versiyasının öz yoxlama səbəbləri var. "
                   "Məktublardan gələn səbəblər aşağıda, öz məktubunun yanında göstərilir.")
        if queue["organizations"]:
            st.dataframe(
                [{"ID": item["organization_id"], "Təşkilat": item["organization_name"],
                  "Versiya": item["current_version_number"],
                  "Səbəblər": labels.review_reasons(item["version_review_reasons"]),
                  "Səbəbin mənbəyi": "Cari versiya"}
                 for item in queue["organizations"]],
                hide_index=True, width="stretch")
        else:
            empty_state("Yoxlama tələb edən cavab yoxdur.")

        for title, caption, items, empty in (
            ("Təşkilata bağlı məktublar", "Məktub təşkilata bağlanıb, amma nəticə avtomatik yazılmayıb.",
             matched, "Yoxlama tələb edən bağlı məktub yoxdur."),
            ("Uyğunlaşmamış məktublar", "Məktubun hansı təşkilata aid olduğu müəyyən edilməyib.",
             unmatched, "Uyğunlaşmamış məktub yoxdur."),
        ):
            st.subheader(title)
            st.caption(caption)
            if items:
                st.dataframe(
                    [{"ID": item["email_id"], "Məktub": item["provider_message_id"],
                      "Təşkilat": item["matched_organization_id"] or "Tapılmadı",
                      "Uyğunlaşdırma": labels.match_method(item["match_method"]),
                      "Səbəblər": labels.review_reasons(item["review_reasons"]),
                      "Səbəbin mənbəyi": f"Məktub #{item['email_id']}",
                      "Alınıb": labels.timestamp(item["received_at"])}
                     for item in items],
                    hide_index=True, width="stretch")
            else:
                empty_state(empty)

        st.subheader("Alınmayan emallar")
        st.caption("Emal texniki səbəbdən başa çatmayıb; məktub yenidən emal edilə bilər "
                   "(komanda sətrindən). Burada qərar verilmir.")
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

        actionable = ([("response", item) for item in queue["organizations"]]
                      + [("email", item) for item in matched + unmatched])
        if not actionable:                                  # only failed emails left
            st.session_state.pop(SELECT_KEY, None)
        else:
            st.subheader("Qərar ver")

            # Stable ids, not list positions: when another item leaves the queue the
            # selection stays on the same item instead of jumping to its neighbour.
            by_id = {(f"response:{item['organization_id']}" if kind == "response"
                      else f"email:{item['email_id']}"): (kind, item) for kind, item in actionable}

            def _describe(item_id: str) -> str:
                # The browser sends back the label, not the id, so a label must never change
                # while its item stays in the queue (no match status here: it changes on match).
                kind, item = by_id[item_id]
                if kind == "response":
                    return f"Cavab · {item['organization_id']} · {item['organization_name']}"
                return f"Məktub #{item['email_id']} · {item['provider_message_id']}"

            previous = st.session_state.get(SELECT_KEY)
            if (isinstance(previous, str) and previous.startswith(("response:", "email:"))
                    and previous not in by_id and not decided):
                # Resolved elsewhere (another tab or reviewer). Its form is gone, so a
                # submit from the old page could not run: say so instead of dropping it.
                st.session_state.pop(f"seen-{previous.split(':', 1)[1]}", None)
                st.info(GONE_HINT, icon=":material/info:")
            if st.session_state.get(SELECT_KEY) not in by_id:
                # Set the value on the server, never just delete the key: a deleted key
                # lets the browser keep showing the old label above another item's form.
                st.session_state[SELECT_KEY] = next(iter(by_id))
            choice = st.selectbox("Element", list(by_id), format_func=_describe, key=SELECT_KEY)
            kind, item = by_id[choice]
            with st.container(border=True):
                if kind == "response":
                    _response_actions(item["organization_id"])
                else:
                    organizations = api_client.list_organizations()
                    _email_actions(item, organizations.data["items"] if organizations.ok else [])
