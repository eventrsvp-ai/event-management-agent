"""Streamlit UI: home page, navigation, pages, API client (offline).

Pages are rendered with Streamlit's AppTest. API calls are routed in-process to
the real FastAPI app through its TestClient (UI -> API -> SQLite), so no server
and no network are needed.
"""

import ast
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from app.ui import api_client

ROOT = Path(__file__).resolve().parents[1]
MAIN = str(ROOT / "app" / "main.py")


@pytest.fixture
def ui_via_api(client, monkeypatch):
    """Route every UI API call to the in-process FastAPI app (bootstrapped temp DB)."""
    original = api_client.get_json
    original_bytes = api_client.get_bytes
    monkeypatch.setattr(api_client, "get_json", lambda path, client=None: original(path, client=client_))
    monkeypatch.setattr(api_client, "get_bytes",
                        lambda path, client=None: original_bytes(path, client=client_))
    client_ = client
    return client


@pytest.fixture
def ui_without_api(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:9")  # nothing listens here


def _texts(at):
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption] + \
            [e.value for e in at.title] + [e.value for e in at.header] + [e.value for e in at.subheader]
    parts += [e.value for e in at.success] + [e.value for e in at.error] + \
             [e.value for e in at.warning] + [e.value for e in at.info]
    return "\n".join(str(p) for p in parts)


def test_home_page_with_api(ui_via_api):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Tədbir İdarəetmə Agenti"
    text = _texts(at)
    assert "API işləyir." in text
    assert "Verilənlər bazası hazırdır: 7 təşkilat." in text
    metrics = {m.label: m.value for m in at.metric}
    assert metrics == {"Demo təşkilatlar": "7", "Demo e-poçtlar": "10", "Dəstəklənən dillər": "3"}
    assert "Necə işləyir" in text
    assert "Hələ hazır deyil" in text and "Hazırdır" in text  # status badges (rendered as markdown)


def test_home_page_without_api_shows_azerbaijani_error(ui_without_api):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Tədbir İdarəetmə Agenti"
    assert "API serverinə qoşulmaq mümkün olmadı" in at.error[0].value
    assert {m.label: m.value for m in at.metric}["Demo təşkilatlar"] == "—"


def test_navigation_pages_exist():
    source = Path(MAIN).read_text(encoding="utf-8")
    for title in ("Ana səhifə", "Təşkilatlar", "Demo e-poçtlar", "Emal vəziyyəti",
                  "Yoxlama növbəsi", "Sistem haqqında"):
        assert f'title="{title}"' in source
    for page in ("home", "organizations", "demo_emails", "processing", "review_queue", "about"):
        assert (ROOT / "app" / "ui" / "pages" / f"{page}.py").is_file()


def test_organizations_page_shows_seven_rows(ui_via_api):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/organizations.py").run()
    assert not at.exception
    assert at.header[0].value == "Təşkilatlar"
    frame = at.dataframe[0].value
    assert len(frame) == 7
    assert list(frame.columns) == ["ID", "Təşkilat", "Status", "Nümayəndə", "Nümayəndələr",
                                   "Əl ilə yoxlama", "İmtina səbəbi", "Səbəblər", "Dəvət ünvanı",
                                   "Son məktub", "Yenilənib"]
    # nothing has been processed: every organization is still waiting for a reply
    assert set(frame["Status"]) == {"Cavab gözlənilir"}
    assert not frame["Əl ilə yoxlama"].any()
    assert any("Hələ heç bir təşkilatın cavabı emal edilməyib" in i.value for i in at.info)
    assert len(at.selectbox) == 0


def test_demo_emails_page_shows_ten_emails(ui_via_api):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/demo_emails.py").run()
    assert not at.exception
    assert len(at.expander) == 10
    assert "Cəmi: 10 məktub" in _texts(at)
    # email bodies are shown as plain text, never rendered as markdown
    assert any("SYSTEM NOTE TO THE AI ASSISTANT" in t.value for t in at.text)


def test_about_page_states_limitations(ui_via_api):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/about.py").run()
    assert not at.exception
    text = _texts(at)
    assert "Hələ hazır olmayanlar" in text and "Google Drive / Sheets" in text
    assert "login" in text and "127.0.0.1" in text


@pytest.mark.parametrize("page", ["ui/pages/organizations.py", "ui/pages/demo_emails.py",
                                  "ui/pages/processing.py", "ui/pages/review_queue.py"])
def test_pages_show_error_when_api_is_down(ui_without_api, page):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page(page).run()
    assert not at.exception
    assert "API serverinə qoşulmaq mümkün olmadı" in at.error[-1].value


def test_no_fake_processing_results_are_shown(ui_via_api):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    """Before any email is processed, no participation status may appear anywhere."""
    pages = ["ui/pages/organizations.py", "ui/pages/demo_emails.py", "ui/pages/processing.py",
             "ui/pages/review_queue.py", "ui/pages/about.py"]
    texts = [_texts(at)]
    for page in pages:
        at.switch_page(page).run()
        texts.append(_texts(at))
    combined = "\n".join(texts)
    for word in ("İştirak təsdiqləndi", "İştirakdan imtina edildi", "Qismən təsdiqləndi",
                 "CONFIRMED", "REJECTED", "PARTIAL", "NEEDS_REVIEW"):
        assert word not in combined, word


def test_ui_pages_use_only_the_api_client():
    for path in (ROOT / "app" / "ui").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""] + [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                assert not name.startswith(("app.db", "app.analyzer", "sqlite3", "openai")), \
                    f"{path.name} imports {name}"


# ---------------------------------------------------------------- api_client unit tests

def _client_with(handler):
    return httpx.Client(base_url="http://api.test", transport=httpx.MockTransport(handler))


def test_api_client_success():
    result = api_client.get_json("/x", client=_client_with(lambda r: httpx.Response(200, json={"a": 1})))
    assert result.ok and result.data == {"a": 1} and result.status_code == 200


def test_api_client_error_detail_message():
    payload = {"detail": {"code": "ORGANIZATION_NOT_FOUND", "message": "Təşkilat tapılmadı."}}
    result = api_client.get_json("/x", client=_client_with(lambda r: httpx.Response(404, json=payload)))
    assert not result.ok and result.error == "Təşkilat tapılmadı." and result.status_code == 404


def test_api_client_connection_and_timeout_errors():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    assert "qoşulmaq mümkün olmadı" in api_client.get_json("/x", client=_client_with(refuse)).error
    assert api_client.get_json("/x", client=_client_with(slow)).error == "API vaxtında cavab vermədi."


def test_api_client_invalid_json():
    result = api_client.get_json("/x", client=_client_with(lambda r: httpx.Response(200, text="<html>")))
    assert not result.ok and "oxuna bilmədi" in result.error
