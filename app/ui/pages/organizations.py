"""Təşkilatlar — dəvət olunmuş təşkilatlar və onların cari cavab statusu (API vasitəsilə).

Statuslar və nümayəndələr yalnız `/api/v1/responses` cavabından götürülür; cavabı olmayan
təşkilat "Cavab gözlənilir" kimi göstərilir. Məktubdan gələn mətn (adlar, vəzifələr, imtina
səbəbi, sitatlar) yalnız cədvəldə və ya `st.text` ilə göstərilir — Markdown kimi render olunmur.
"""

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
    "Dəvət ünvanı": st.column_config.TextColumn("Dəvət ünvanı", width="medium"),
    "Yenilənib": st.column_config.TextColumn("Yenilənib", width="medium"),
}
PARTICIPATING = {"CONFIRMED", "PARTIAL"}


def _table_rows(organizations: list[dict], responses: dict[str, dict]) -> list[dict]:
    rows = []
    for org in organizations:
        response = responses.get(org["organization_id"])
        rows.append({
            "ID": org["organization_id"],
            "Təşkilat": org["organization_name"],
            "Status": labels.response_status(response["status"] if response else None)[0],
            "Nümayəndə": len(response["representatives"]) if response else None,
            "Əl ilə yoxlama": bool(response and response["needs_manual_review"]),
            "Dəvət ünvanı": org["invited_contact_email"],
            "Yenilənib": labels.timestamp(response["updated_at"]) if response else "—",
        })
    return rows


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

with st.spinner("Təşkilatlar yüklənir…"):
    organizations = api_client.list_organizations()
    responses = api_client.list_responses() if organizations.ok else None

if not organizations.ok:
    show_api_error(organizations.error)
elif not organizations.data["items"]:
    empty_state("Bazada hələ təşkilat yoxdur. Demo təşkilatları yükləmək üçün: "
                "`python -m app.bootstrap`")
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

    st.dataframe(_table_rows(items, current), hide_index=True, width="stretch",
                 column_config=COLUMN_CONFIG)

    st.subheader("Cavabın təfərrüatları")
    names = {item["organization_id"]: item["organization_name"] for item in items}
    answered = [org_id for org_id in names if org_id in current]
    if responses is not None and responses.ok and not answered:
        empty_state("Hələ heç bir təşkilatın cavabı emal edilməyib. Məktublar emal edildikdən "
                    "sonra statuslar və nümayəndələr burada görünəcək.")
    elif answered:
        selected = st.selectbox("Təşkilat", answered,
                                format_func=lambda org_id: f"{org_id} · {names[org_id]}")
        _show_response_detail(selected)
