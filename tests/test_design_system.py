"""Design system: docs match the theme, shared components, footer and empty states (offline)."""

import ast
import re
import tomllib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.ui import api_client
from app.ui.api_client import ApiResult
from app.ui.components import layout

ROOT = Path(__file__).resolve().parents[1]
MAIN = str(ROOT / "app" / "main.py")
CONFIG = ROOT / ".streamlit" / "config.toml"
DESIGN_DOC = ROOT / "docs" / "DESIGN_SYSTEM.md"
PAGES = ["ui/pages/home.py", "ui/pages/organizations.py", "ui/pages/demo_emails.py",
         "ui/pages/processing.py", "ui/pages/review_queue.py", "ui/pages/about.py"]
FOOTER_TEXT = "Yalnız lokal istifadə üçün (127.0.0.1)"


def _captions(at):
    return [c.value for c in at.caption]


@pytest.fixture
def ui_without_api(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:9")  # nothing listens here


@pytest.fixture
def ui_with_empty_lists(monkeypatch):
    """API answers successfully but every list is empty."""
    def fake_get_json(path, client=None):
        if path.endswith("/health"):
            return ApiResult(ok=True, data={"status": "ok", "openai_configured": False,
                                            "database": {"available": True, "organizations": 0}})
        if path.endswith("/review-queue"):
            return ApiResult(ok=True, data={"total": 0, "emails": [], "organizations": [],
                                            "failed": []})
        return ApiResult(ok=True, data={"total": 0, "items": []})
    monkeypatch.setattr(api_client, "get_json", fake_get_json)


# ---------------------------------------------------------------- documentation

def test_design_doc_exists_and_lists_every_theme_colour():
    theme = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["theme"]
    doc = DESIGN_DOC.read_text(encoding="utf-8")
    for key in ("primaryColor", "backgroundColor", "secondaryBackgroundColor", "textColor"):
        assert key in doc, key
        assert theme[key].upper() in doc.upper(), f"{key}={theme[key]} is missing from the doc"


def test_design_doc_documents_every_public_component():
    doc = DESIGN_DOC.read_text(encoding="utf-8")
    tree = ast.parse((ROOT / "app" / "ui" / "components" / "layout.py").read_text(encoding="utf-8"))
    public = [n.name for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
    assert public, "layout.py has no components"
    for name in public:
        assert f"`{name}(" in doc, f"{name}() is not documented in DESIGN_SYSTEM.md"


def test_text_colour_contrast_meets_wcag_aa():
    theme = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["theme"]

    def luminance(hex_colour):
        channels = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    def ratio(a, b):
        high, low = sorted((luminance(a), luminance(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    for background in (theme["backgroundColor"], theme["secondaryBackgroundColor"]):
        assert ratio(theme["textColor"], background) >= 4.5
        assert ratio(theme["primaryColor"], background) >= 4.5


# ---------------------------------------------------------------- components

def test_status_badges_use_allowed_colours():
    for status in (layout.STATUS_READY, layout.STATUS_WAITING, layout.STATUS_NOT_READY):
        label, colour = status
        assert label and colour in layout.BADGE_COLORS


def test_pages_do_not_hardcode_colours():
    for path in (ROOT / "app" / "ui" / "pages").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert not re.search(r"#[0-9A-Fa-f]{6}\b", source), f"{path.name} contains a hex colour"
        assert "unsafe_allow_html" not in source, f"{path.name} uses unsafe_allow_html"


# ---------------------------------------------------------------- footer and empty states

@pytest.mark.parametrize("page", PAGES)
def test_footer_is_shown_once_on_every_page(ui_without_api, page):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    if page != PAGES[0]:
        at.switch_page(page).run()
    assert not at.exception
    footers = [c for c in _captions(at) if FOOTER_TEXT in c]
    assert len(footers) == 1
    assert layout.APP_NAME in footers[0]


def test_organizations_page_shows_empty_state(ui_with_empty_lists):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/organizations.py").run()
    assert not at.exception
    assert len(at.dataframe) == 0
    assert any("hələ təşkilat yoxdur" in i.value for i in at.info)


def test_demo_emails_page_shows_empty_state(ui_with_empty_lists):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/demo_emails.py").run()
    assert not at.exception
    assert len(at.expander) == 0
    assert any("Demo məktub tapılmadı" in i.value for i in at.info)


def test_processing_page_shows_empty_state(ui_with_empty_lists):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/processing.py").run()
    assert not at.exception
    assert len(at.dataframe) == 0
    assert any("hələ emal edilmiş məktub yoxdur" in i.value for i in at.info)


def test_review_queue_page_shows_empty_state_and_history_note(ui_with_empty_lists):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/review_queue.py").run()
    assert not at.exception
    assert len(at.dataframe) == 0
    infos = [i.value for i in at.info]
    assert any("yeni dəyişməz qeyd" in i for i in infos)
    assert any("Növbə boşdur" in i for i in infos)


def test_no_page_puts_more_than_four_columns_in_a_row():
    """DESIGN_SYSTEM §7: at most 4 columns per row (they stack on narrow screens)."""
    for path in (ROOT / "app" / "ui").rglob("*.py"):
        for count in re.findall(r"st\.columns\((\d+)", path.read_text(encoding="utf-8")):
            assert int(count) <= 4, f"{path.name}: st.columns({count})"
        for spec in re.findall(r"st\.columns\(\[([^\]]*)\]", path.read_text(encoding="utf-8")):
            assert len(spec.split(",")) <= 4, f"{path.name}: st.columns([{spec}])"
