"""Ana səhifə (Home page)."""

import streamlit as st

from app.ui import api_client
from app.ui.components.layout import (APP_NAME, PAGE_ABOUT, PAGE_DEMO_EMAILS, PAGE_ORGANIZATIONS,
                                      PAGE_PROCESSING, PAGE_REVIEW_QUEUE, STATUS_NOT_READY,
                                      STATUS_READY, info_card, show_api_error,
                                      synthetic_data_note, tech_badges)

SUPPORTED_LANGUAGES = 3  # azərbaycan, ingilis, rus (REQUIREMENTS NFR-02)
TECHNOLOGIES = ["Python 3.13", "FastAPI", "Streamlit", "SQLite", "OpenAI API"]

# --- Hero ---------------------------------------------------------------------
st.title(APP_NAME)
st.markdown(
    "Tədbirə dəvət olunmuş təşkilatların **e-poçt cavablarını AI ilə analiz edən** sistem. "
    "Hər cavabda təşkilatın iştirak qərarı (təsdiq, imtina, qismən iştirak) müəyyən edilir, "
    "nümayəndələrin adı, soyadı, vəzifəsi və imtina səbəbi yalnız məktubda açıq yazıldıqda "
    "çıxarılır. Aydın olmayan hallar əl ilə yoxlamaya göndərilir — məlumat uydurulmur."
)
tech_badges(TECHNOLOGIES)

quick_links = st.container(horizontal=True, wrap=True)
with quick_links:
    st.page_link(PAGE_ORGANIZATIONS, label="Təşkilatlara bax", icon=":material/apartment:")
    st.page_link(PAGE_DEMO_EMAILS, label="Demo e-poçtlara bax", icon=":material/mail:")
    st.page_link(PAGE_PROCESSING, label="Emal vəziyyəti", icon=":material/sync:")
    st.page_link(PAGE_REVIEW_QUEUE, label="Yoxlama növbəsi", icon=":material/rule:")
    st.page_link(PAGE_ABOUT, label="Sistem haqqında", icon=":material/info:")

# --- System status (real API response) ----------------------------------------
st.subheader("Sistemin vəziyyəti")
health = api_client.get_health()
if not health.ok:
    show_api_error(health.error)
else:
    database = health.data.get("database", {})
    api_col, db_col, ai_col = st.columns(3)
    with api_col, st.container(border=True, height="stretch"):
        st.markdown(":material/dns: **API**")
        st.success("API işləyir.", icon=":material/check_circle:")
    with db_col, st.container(border=True, height="stretch"):
        st.markdown(":material/database: **Verilənlər bazası**")
        if database.get("available"):
            st.success(f"Verilənlər bazası hazırdır: {database.get('organizations')} təşkilat.",
                       icon=":material/check_circle:")
        else:
            st.warning("Verilənlər bazası hazırlanmayıb. Əmr: `python -m app.bootstrap`")
    with ai_col, st.container(border=True, height="stretch"):
        st.markdown(":material/smart_toy: **OpenAI**")
        if health.data.get("openai_configured"):
            st.success("Konfiqurasiya edilib.", icon=":material/check_circle:")
        else:
            st.caption("OpenAI konfiqurasiya edilməyib — real AI analizi hələ mümkün deyil.")

# --- Demo statistics (from the API) -------------------------------------------
organizations = api_client.list_organizations() if health.ok else None
emails = api_client.list_demo_emails() if health.ok else None
col1, col2, col3 = st.columns(3)
col1.metric("Demo təşkilatlar",
            organizations.data["total"] if organizations and organizations.ok else "—",
            icon=":material/apartment:", border=True)
col2.metric("Demo e-poçtlar", emails.data["total"] if emails and emails.ok else "—",
            icon=":material/mail:", border=True)
col3.metric("Dəstəklənən dillər", SUPPORTED_LANGUAGES, help="Azərbaycan, ingilis, rus",
            icon=":material/translate:", border=True)

# --- Workflow overview ----------------------------------------------------------
st.subheader("Necə işləyir")
steps = st.columns(4)
with steps[0]:
    info_card("1. Məktubun qəbulu", "Cavab məktubu sistemə daxil olur (demo fayllar, sonra Gmail).",
              STATUS_NOT_READY, icon=":material/inbox:")
with steps[1]:
    info_card("2. AI analizi", "Məktub OpenAI ilə analiz edilir və strukturlaşdırılmış təklif "
              "qaytarılır.", STATUS_READY, icon=":material/psychology:")
with steps[2]:
    info_card("3. Yoxlama və saxlama", "Təklif qaydalara görə yoxlanılır və tarixçə ilə bazaya "
              "yazılır. Nəticələr «Təşkilatlar» və «Emal vəziyyəti» səhifələrində görünür.",
              STATUS_READY, icon=":material/fact_check:")
with steps[3]:
    info_card("4. Google Sheets", "Hər təşkilat üçün bir sətir Google Drive-dakı cədvələ ötürülür.",
              STATUS_NOT_READY, icon=":material/table_chart:")

synthetic_data_note()
