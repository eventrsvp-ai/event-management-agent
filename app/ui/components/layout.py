"""Shared layout helpers — the small design system of the UI.

Colours, fonts and spacing come from ``.streamlit/config.toml``; components here
only use native Streamlit elements so layouts wrap on narrow (mobile) screens.
The rules for using them are documented in ``docs/DESIGN_SYSTEM.md``.
"""

from __future__ import annotations

import re

import streamlit as st

# Characters with a meaning in Streamlit Markdown (links, images, emphasis, code, headings,
# lists, tables, HTML, HTML entities, LaTeX, :emoji:/:material/icon: shortcodes)
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|~<>$:&])")
# Invisible U+2060 WORD JOINER: breaks GFM autolinks (http://, www., user@host) and
# :shortcodes:, which Streamlit still recognises in backslash-escaped text
WORD_JOINER = "\u2060"
_AUTOLINK_WWW = re.compile(r"(?i)(w)(ww)")

APP_NAME = "Tədbir İdarəetmə Agenti"
APP_STAGE = "Emal nəticələri (Sprint 2)"

# Badge colours supported by st.badge that the design system allows
BADGE_COLORS = ("green", "orange", "gray", "blue", "red")

# Status labels used everywhere in the UI (text, badge colour)
STATUS_READY = ("Hazırdır", "green")
STATUS_WAITING = ("Qəbulu gözləyir", "orange")
STATUS_NOT_READY = ("Hələ hazır deyil", "gray")

PAGE_HOME = "ui/pages/home.py"
PAGE_ORGANIZATIONS = "ui/pages/organizations.py"
PAGE_DEMO_EMAILS = "ui/pages/demo_emails.py"
PAGE_PROCESSING = "ui/pages/processing.py"
PAGE_REVIEW_QUEUE = "ui/pages/review_queue.py"
PAGE_ABOUT = "ui/pages/about.py"


def plain_text(value: object) -> str:
    """Escape untrusted text (e.g. email subject, sender) for Markdown-rendering elements.

    Streamlit renders Markdown in ``st.markdown`` and in widget labels such as
    ``st.expander``. Text coming from outside (emails) must not become a link, image,
    formatting or icon: every Markdown control character is backslash-escaped, line
    breaks are collapsed to spaces, and an invisible word joiner is inserted after ``:``,
    before ``@`` and inside ``www`` so bare URLs, e-mail addresses and ``:icon:``
    shortcodes are not auto-linked or replaced. The visible text stays the same.
    """
    text = " ".join(str(value).split())
    text = _MARKDOWN_SPECIAL.sub(r"\\\1", text)
    text = text.replace(":", ":" + WORD_JOINER).replace("@", WORD_JOINER + "@")
    return _AUTOLINK_WWW.sub(r"\1" + WORD_JOINER + r"\2", text)


def page_header(title: str, subtitle: str | None = None) -> None:
    st.header(title, divider="blue")
    if subtitle:
        st.caption(subtitle)


def status_badge(status: tuple[str, str]) -> None:
    label, color = status
    st.badge(label, color=color)


def info_card(title: str, text: str, status: tuple[str, str] | None = None,
              icon: str | None = None) -> None:
    with st.container(border=True):
        st.markdown(f"{icon} **{title}**" if icon else f"**{title}**")
        st.write(text)
        if status is not None:
            status_badge(status)


def tech_badges(names: list[str]) -> None:
    """A wrapping row of neutral badges (technologies, tags)."""
    row = st.container(horizontal=True, wrap=True)
    with row:
        for name in names:
            st.badge(name, color="blue")


def show_api_error(message: str) -> None:
    st.error(message, icon=":material/cloud_off:")


def synthetic_data_note() -> None:
    st.info("Bütün demo məlumatlar **sintetikdir**. Məktublar «Emal vəziyyəti» səhifəsindəki "
            "düymə və ya `python -m app.process_demo` ilə emal olunur; nəticələr bazadan göstərilir.",
            icon=":material/info:")


def read_only_note(message: str) -> None:
    """States that a page only displays data and offers no actions (e.g. the review queue)."""
    st.info(message, icon=":material/visibility:")


def empty_state(message: str) -> None:
    """Shown when the API answered successfully but returned no items."""
    st.info(message, icon=":material/inbox:")


def app_footer() -> None:
    """Footer rendered once on every page (called from app/main.py)."""
    st.divider()
    st.caption(f"{APP_NAME} · {APP_STAGE} · Yalnız lokal istifadə üçün (127.0.0.1) · "
               "Bütün demo məlumatlar sintetikdir.")
