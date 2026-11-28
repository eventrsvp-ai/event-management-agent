"""Sistem haqqında — real imkanlar və məhdudiyyətlər."""

import streamlit as st

from app.ui import api_client
from app.ui.components.layout import (STATUS_NOT_READY, STATUS_READY, STATUS_WAITING, page_header,
                                      status_badge)

page_header("Sistem haqqında", "Layihənin hazırkı imkanları və məhdudiyyətləri.")

ready_col, planned_col = st.columns(2)

with ready_col:
    st.subheader("Hazır olanlar")
    for title, text, status in [
        ("SQLite verilənlər bazası", "Dəyişdirilə bilməyən tarixçə, təşkilatların idxalı.",
         STATUS_READY),
        ("HTTP API (FastAPI)", "Təşkilatlar, demo məktublar, AI analizi, Swagger sənədləri.",
         STATUS_READY),
        ("Bu interfeys (Streamlit)", "Ana səhifə, təşkilatlar, demo məktublar.", STATUS_READY),
        ("AI Email Analyzer", "Məktubu OpenAI ilə analiz edir və yalnız təklif qaytarır. Real API "
         "ilə hələ yoxlanılmayıb.", STATUS_WAITING),
    ]:
        with st.container(border=True):
            st.markdown(f"**{title}** — {text}")
            status_badge(status)

with planned_col:
    st.subheader("Hələ hazır olmayanlar")
    for title, text in [
        ("Məktubların avtomatik emalı", "Qəbul, uyğunlaşdırma, dublikatlar, düzəlişlər (Phase 5)."),
        ("Google Drive / Sheets", "Nəticələrin cədvələ ötürülməsi (Phase 6)."),
        ("İdarəetmə paneli və əl ilə yoxlama", "Tam panel (Phase 7)."),
        ("Gmail", "Məktubların Gmail-dən oxunması (Phase 9)."),
    ]:
        with st.container(border=True):
            st.markdown(f"**{title}** — {text}")
            status_badge(STATUS_NOT_READY)

st.subheader("API sənədləri")
base = api_client.base_url()
st.markdown(f"- Swagger UI: [{base}/docs]({base}/docs)\n"
            f"- ReDoc: [{base}/redoc]({base}/redoc)\n"
            f"- OpenAPI JSON: [{base}/openapi.json]({base}/openapi.json)")

st.subheader("Təhlükəsizlik və məxfilik")
st.markdown(
    "- Sistem yalnız lokal istifadə üçündür (`127.0.0.1`); istifadəçi girişi (login) yoxdur.\n"
    "- OpenAI açarı yalnız serverdə, `.env` faylında saxlanır və interfeysə ötürülmür.\n"
    "- Məktub məzmunu etibarsız məlumat sayılır; içindəki təlimatlara əməl olunmur.\n"
    "- Demo məlumatlar sintetikdir."
)
