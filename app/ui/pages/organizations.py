"""Təşkilatlar — idarəetmə paneli: dəvət olunmuş təşkilatlar və cari cavab statusu (API vasitəsilə).

Statuslar və nümayəndələr yalnız `/api/v1/responses` cavabından götürülür; cavabı olmayan
təşkilat "Cavab gözlənilir" kimi göstərilir (status deyil, göstərmə etiketi). Phase 7 (#37):
status sayları, axtarış və filtrlər, iştirakçılar cədvəlinin CSV ixracı. MVP tələbi 1: dəvət
siyahısının CSV-dən yüklənməsi (API `/actions/import-organizations`). Məktubdan gələn mətn (adlar, vəzifələr, imtina
səbəbi, sitatlar) yalnız cədvəldə və ya `st.text` ilə göstərilir — Markdown kimi render olunmur.
"""

from datetime import datetime

import streamlit as st

from app.ui import api_client, labels
from app.ui.components.layout import (empty_state, page_header, plain_text, show_api_error,
                                      status_badge)

COLUMN_CONFIG = {
    "ID": st.column_config.TextColumn("ID", width="small"),
    "Təşkilat": st.column_config.TextColumn("Təşkilat", width="medium"),
    "Status": st.column_config.TextColumn("Status", width="medium"),
    "Nümayəndə": st.column_config.NumberColumn("Nümayəndə", width="small",
                                               help="Cari cavabda adı çəkilən nümayəndələrin sayı"),
    "Əl ilə yoxlama": st.column_config.CheckboxColumn("Əl ilə yoxlama", width="small"),
    "Nümayəndələr": st.column_config.TextColumn("Nümayəndələr", width="large"),
    "İmtina səbəbi": st.column_config.TextColumn("İmtina səbəbi", width="medium"),
    "Səbəblər": st.column_config.TextColumn("Səbəblər", width="medium"),
    "Dəvət ünvanı": st.column_config.TextColumn("Dəvət ünvanı", width="medium"),
    "Son məktub": st.column_config.TextColumn("Son məktub", width="medium"),
    "Yenilənib": st.column_config.TextColumn("Yenilənib", width="medium"),
}
PARTICIPATING = {"CONFIRMED", "PARTIAL"}
STATUS_FILTER_OPTIONS = [label for label, _ in labels.RESPONSE_STATUSES.values()] + \
    [labels.NO_RESPONSE[0]]
EXPORT_FILE_NAME = "tedbir-istirakcilar.csv"
IMPORT_MESSAGE_KEY = "invitation_import_message"
UPLOAD_HEADERS = ("organization_id", "organization_name", "invited_contact_email",
                  "email_domain", "invitation_thread_id")


def _representatives_text(response: dict | None) -> str:
    if not response:
        return "—"
    names = []
    for rep in response["representatives"]:
        name = " ".join(part for part in (rep["first_name"], rep["last_name"]) if part) or "—"
        names.append(f"{name} ({rep['position']})" if rep["position"] else name)
    return "; ".join(names) or "—"


def _last_email_dates(emails: list[dict]) -> dict[str, str]:
    """Latest received email per matched organization, compared as instants."""
    latest: dict[str, str] = {}
    for item in emails:
        org = item["matched_organization_id"]
        if org is None:
            continue
        if org not in latest or (datetime.fromisoformat(item["received_at"])
                                 > datetime.fromisoformat(latest[org])):
            latest[org] = item["received_at"]
    return latest


def _table_rows(organizations: list[dict], responses: dict[str, dict],
                last_emails: dict[str, str] | None = None) -> list[dict]:
    last_emails = last_emails or {}
    rows = []
    for org in organizations:
        response = responses.get(org["organization_id"])
        rows.append({
            "ID": org["organization_id"],
            "Təşkilat": org["organization_name"],
            "Status": labels.response_status(response["status"] if response else None)[0],
            "Nümayəndə": len(response["representatives"]) if response else None,
            "Nümayəndələr": _representatives_text(response),
            "Əl ilə yoxlama": bool(response and response["needs_manual_review"]),
            "İmtina səbəbi": (response["rejection_reason"] or "—") if response else "—",
            "Səbəblər": labels.review_reasons(response["review_reasons"]) if response else "—",
            "Dəvət ünvanı": org["invited_contact_email"],
            "Son məktub": labels.timestamp(last_emails.get(org["organization_id"])),
            "Yenilənib": labels.timestamp(response["updated_at"]) if response else "—",
        })
    return rows


def _filter_rows(rows: list[dict], text: str, statuses: list[str], review_only: bool) -> list[dict]:
    needle = " ".join(text.casefold().split())
    result = []
    for row in rows:
        haystack = " ".join(str(row[key]) for key in
                            ("ID", "Təşkilat", "Nümayəndələr", "Dəvət ünvanı", "İmtina səbəbi",
                             "Səbəblər")).casefold()
        if needle and needle not in " ".join(haystack.split()):
            continue
        if statuses and row["Status"] not in statuses:
            continue
        if review_only and not row["Əl ilə yoxlama"]:
            continue
        result.append(row)
    return result


def _show_response_detail(organization_id: str) -> None:
    with st.spinner("Cavabın tarixçəsi yüklənir…"):
        detail = api_client.get_response(organization_id)
    if not detail.ok:
        show_api_error(detail.error)
        return
    current, history = detail.data["current"], detail.data["history"]

    badges = st.container(horizontal=True, wrap=True)
    with badges:
        status_badge(labels.response_status(current["status"]))
        if current["needs_manual_review"]:
            st.badge("Əl ilə yoxlama lazımdır", icon=":material/flag:", color="orange")

    info_col, contact_col = st.columns(2)
    with info_col:
        st.markdown(f"**Cavab növü:** {labels.response_type(current['response_type'])}  \n"
                    f"**Mənbə:** {labels.version_source(current['source'])} · "
                    f"versiya {current['version_number']}  \n"
                    f"**Yenilənib:** {labels.timestamp(current['updated_at'])}")
    with contact_col:
        count = current["attending_count_stated"]
        st.markdown(f"**Dəvət ünvanı:** {plain_text(current['contact_email'])}  \n"
                    f"**Cavabı göndərən:** {plain_text(current['response_sender_email'] or '—')}  \n"
                    f"**Bildirilən iştirakçı sayı:** {count if count is not None else '—'}")

    if current["review_reasons"]:
        st.warning("Əl ilə yoxlama səbəbləri: " + labels.review_reasons(current["review_reasons"]),
                   icon=":material/flag:")

    st.markdown("**Nümayəndələr**")
    if current["representatives"]:
        st.dataframe(
            [{"Ad": rep["first_name"] or "—", "Soyad": rep["last_name"] or "—",
              "Vəzifə": rep["position"] or "—", "E-poçt": rep["email"] or "—",
              "Çatışmayan sahələr": labels.fields(rep["missing_fields"])}
             for rep in current["representatives"]],
            hide_index=True, width="stretch")
    else:
        st.caption("Cari cavabda nümayəndə qeyd edilməyib.")

    if current["rejection_reason"]:
        st.markdown("**İmtina səbəbi**")
        with st.container(border=True):
            st.text(current["rejection_reason"])  # email text: plain, never Markdown

    contacts = {labels.FIELDS.get(key, key): value
                for key, value in current["contact_details"].items() if value}
    if contacts:
        st.markdown("**Əlaqə məlumatları**")
        st.dataframe([{"Sahə": key, "Dəyər": value} for key, value in contacts.items()],
                     hide_index=True, width="stretch")

    quotes = [item.get("quote") for item in current["evidence"]
              if isinstance(item, dict) and item.get("quote")]
    if quotes:
        with st.expander(f"Məktubdan sitatlar ({len(quotes)})", icon=":material/format_quote:"):
            for quote in quotes:
                st.text(quote)

    st.markdown("**Versiya tarixçəsi**")
    st.dataframe(
        [{"Versiya": version["version_number"],
          "Status": labels.response_status(version["status"])[0],
          "Cavab növü": labels.response_type(version["response_type"]),
          "Mənbə": labels.version_source(version["source"]),
          "Əl ilə yoxlama": version["needs_manual_review"],
          "Səbəblər": labels.review_reasons(version["review_reasons"]),
          "Yaradılıb": labels.timestamp(version["created_at"])}
         for version in reversed(history)],
        hide_index=True, width="stretch",
        column_config={"Əl ilə yoxlama": st.column_config.CheckboxColumn("Əl ilə yoxlama")})
    st.caption("Versiyalar dəyişdirilmir: hər düzəliş və ya əlavə məlumat yeni versiya yaradır.")


page_header("Təşkilatlar", "Dəvət olunmuş təşkilatlar və onların cari cavab statusu. "
            "Mənbə: SQLite bazası (API vasitəsilə).")


def _upload_invitations(expanded: bool) -> None:
    """Requirement 1: the organizer loads the invitation list from a CSV file."""
    expanded = expanded or IMPORT_MESSAGE_KEY in st.session_state
    with st.expander("Dəvət siyahısını CSV-dən yüklə", icon=":material/upload_file:",
                     expanded=expanded):
        st.caption("Sütunlar: " + ", ".join(f"`{h}`" for h in UPLOAD_HEADERS) + ". "
                   "Bütün sətirlər yoxlanılır: bir səhv sətir olsa heç nə yazılmır. Artıq olan "
                   "təşkilatlar dəyişmir; yeni təşkilatlar «Cavab gözlənilir» kimi görünür. "
                   "Nümunə: `data/demo/invitations_200.csv` (200 sintetik dəvət).")
        message = st.session_state.pop(IMPORT_MESSAGE_KEY, None)
        if message:
            st.success(message, icon=":material/check_circle:")
        uploaded = st.file_uploader("CSV faylı", type=["csv"], key="invitation_csv")
        if st.button("Siyahını yüklə", icon=":material/upload:", disabled=uploaded is None):
            try:
                text = uploaded.getvalue().decode("utf-8-sig")
            except UnicodeDecodeError:
                st.error("Fayl UTF-8 formatında olmalıdır.")
                return
            with st.spinner("Siyahı yüklənir…"):
                result = api_client.import_organizations_csv(text)
            if result.ok:
                # Reload the page so counts and the table include the new organizations.
                st.session_state[IMPORT_MESSAGE_KEY] = (
                    f"{result.data['inserted']} təşkilat əlavə edildi, "
                    f"{result.data['unchanged']} dəyişməz qaldı (cəmi {result.data['total']}).")
                st.rerun()
            else:
                show_api_error(result.error)


with st.spinner("Təşkilatlar yüklənir…"):
    organizations = api_client.list_organizations()
    responses = api_client.list_responses() if organizations.ok else None

_upload_invitations(expanded=organizations.ok and not organizations.data["items"])

if not organizations.ok:
    show_api_error(organizations.error)
elif not organizations.data["items"]:
    empty_state("Bazada hələ təşkilat yoxdur. Yuxarıdan CSV faylı yükləyin və ya əmri işə "
                "salın: `python -m app.bootstrap`")
else:
    items = organizations.data["items"]
    if responses is not None and not responses.ok:
        show_api_error("Cavab statusları yüklənmədi: " + responses.error)
    current = ({item["organization_id"]: item for item in responses.data["items"]}
               if responses is not None and responses.ok else {})

    st.caption(f"Cəmi: {organizations.data['total']} təşkilat (uydurma demo məlumatlar). "
               "Vaxtlar Bakı vaxtı ilə göstərilir.")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Dəvət olunmuş", len(items), icon=":material/apartment:", border=True)
    col2.metric("Cavab verən", len(current), icon=":material/mark_email_read:", border=True)
    col3.metric("İştirak edir", sum(r["status"] in PARTICIPATING for r in current.values()),
                help="Təsdiq və qismən təsdiq", icon=":material/event_available:", border=True)
    col4.metric("Əl ilə yoxlama", sum(r["needs_manual_review"] for r in current.values()),
                icon=":material/flag:", border=True)

    by_status = {code: sum(r["status"] == code for r in current.values())
                 for code in labels.RESPONSE_STATUSES}
    for col, code in zip(st.columns(4), labels.RESPONSE_STATUSES, strict=True):   # ≤ 4 columns per row (§7)
        col.metric(labels.response_status(code)[0], by_status[code], border=True)
    st.columns(4)[0].metric(labels.NO_RESPONSE[0], len(items) - len(current), border=True,
                            help="Cavabı hələ emal edilməmiş təşkilatlar (status deyil).")

    emails = api_client.list_emails()
    rows = _table_rows(items, current, _last_email_dates(emails.data["items"]) if emails.ok else {})

    st.subheader("İştirakçılar cədvəli")
    filters = st.columns([3, 3, 2])
    search = filters[0].text_input("Axtarış",
                                   placeholder="Təşkilat, nümayəndə, vəzifə, imtina səbəbi…")
    statuses = filters[1].multiselect("Status", STATUS_FILTER_OPTIONS, placeholder="Hamısı")
    review_only = filters[2].checkbox("Yalnız əl ilə yoxlama")
    shown = _filter_rows(rows, search, statuses, review_only)
    st.caption(f"Göstərilir: {len(shown)} / {len(rows)}")
    if shown:
        st.dataframe(shown, hide_index=True, width="stretch", column_config=COLUMN_CONFIG)
    else:
        empty_state("Filtrlərə uyğun təşkilat yoxdur.")

    # The file is built only when the button is clicked, not on every rerun (each
    # keystroke in the search box reruns the page); the click itself causes no rerun.
    st.download_button("CSV kimi yüklə", data=api_client.export_responses_csv_bytes,
                       file_name=EXPORT_FILE_NAME, mime="text/csv", icon=":material/download:",
                       on_click="ignore",
                       help="Hər dəvət olunmuş təşkilat üçün bir sətir (Excel üçün UTF-8).")

    st.subheader("Cavabın təfərrüatları")
    names = {item["organization_id"]: item["organization_name"] for item in items}
    answered_all = [org_id for org_id in names if org_id in current]
    visible = {row["ID"] for row in shown}
    answered = [org_id for org_id in answered_all if org_id in visible]   # follows the table filters
    if responses is not None and responses.ok and not answered_all:
        empty_state("Hələ heç bir təşkilatın cavabı emal edilməyib. Məktublar emal edildikdən "
                    "sonra statuslar və nümayəndələr burada görünəcək.")
    elif answered_all and not answered:
        empty_state("Filtrlərə uyğun cavab yoxdur.")
    elif answered:
        selected = st.selectbox("Təşkilat", answered,
                                format_func=lambda org_id: f"{org_id} · {names[org_id]}")
        _show_response_detail(selected)
