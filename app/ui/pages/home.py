"""Ana səhifə (Home page)."""

import streamlit as st

from app.ui import api_client
from app.ui.components.layout import (APP_NAME, PAGE_ABOUT, PAGE_DEMO_EMAILS, PAGE_ORGANIZATIONS,
                                      STATUS_NOT_READY, STATUS_READY, info_card, show_api_error,
                                      synthetic_data_note)

SUPPORTED_LANGUAGES = 3  # azərbaycan, ingilis, rus (REQUIREMENTS NFR-02)

st.title(APP_NAME)
st.markdown(
    "Tədbirə dəvət olunmuş təşkilatların **e-poçt cavablarını AI ilə analiz edən** sistem. "
    "Hər cavabda təşkilatın iştirak qərarı (təsdiq, imtina, qismən iştirak) müəyyən edilir, "
    "nümayəndələrin adı, soyadı, vəzifəsi və imtina səbəbi yalnız məktubda açıq yazıldıqda "
    "çıxarılır. Aydın olmayan hallar əl ilə yoxlamaya göndərilir — məlumat uydurulmur."
)

# --- API status (real response) -------------------------------------------
health = api_client.get_health()
with st.container(border=True):
    st.markdown("**Sistemin vəziyyəti**")
    if health.ok:
        database = health.data.get("database", {})
        st.success("API işləyir.", icon=":material/check_circle:")
        if database.get("available"):
            st.write(f"Verilənlər bazası hazırdır: {database.get('organizations')} təşkilat.")
        else:
            st.warning("Verilənlər bazası hazırlanmayıb. Əmr: `python -m app.bootstrap`")
        if not health.data.get("openai_configured"):
            st.caption("OpenAI konfiqurasiya edilməyib — real AI analizi hələ mümkün deyil.")
    else:
        show_api_error(health.error)

# --- Demo statistics (from the API) ---------------------------------------
organizations = api_client.list_organizations() if health.ok else None
emails = api_client.list_demo_emails() if health.ok else None
col1, col2, col3 = st.columns(3)
col1.metric("Demo təşkilatlar",
            organizations.data["total"] if organizations and organizations.ok else "—")
col2.metric("Demo e-poçtlar", emails.data["total"] if emails and emails.ok else "—")
col3.metric("Dəstəklənən dillər", SUPPORTED_LANGUAGES, help="Azərbaycan, ingilis, rus")

# --- Workflow overview ------------------------------------------------------
st.subheader("Necə işləyir")
steps = st.columns(4)
with steps[0]:
    info_card("1. Məktubun qəbulu", "Cavab məktubu sistemə daxil olur (demo fayllar, sonra Gmail).",
              STATUS_NOT_READY)
with steps[1]:
    info_card("2. AI analizi", "Məktub OpenAI ilə analiz edilir və strukturlaşdırılmış təklif "
              "qaytarılır.", STATUS_READY)
with steps[2]:
    info_card("3. Yoxlama və saxlama", "Təklif qaydalara görə yoxlanılır və tarixçə ilə bazaya "
              "yazılır.", STATUS_NOT_READY)
with steps[3]:
    info_card("4. Google Sheets", "Hər təşkilat üçün bir sətir Google Drive-dakı cədvələ ötürülür.",
              STATUS_NOT_READY)

synthetic_data_note()

# --- Navigation -------------------------------------------------------------
st.subheader("Bölmələr")
links = st.container(horizontal=True, wrap=True)
with links:
    st.page_link(PAGE_ORGANIZATIONS, label="Təşkilatlar", icon=":material/apartment:")
    st.page_link(PAGE_DEMO_EMAILS, label="Demo e-poçtlar", icon=":material/mail:")
    st.page_link(PAGE_ABOUT, label="Sistem haqqında", icon=":material/info:")
