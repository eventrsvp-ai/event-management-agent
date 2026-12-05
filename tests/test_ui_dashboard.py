"""P7.3 (#37): dashboard on the Organizations page — counts, filters, CSV download.

UI -> API -> SQLite, all in-process with a temporary database (see test_ui_processing).
"""

import pytest
from streamlit.testing.v1 import AppTest

from app.ui import api_client, labels
from tests.test_ui_processing import (MAIN, _assert_no_raw_codes, _process_demo_emails,  # noqa: F401
                                      processed, ui_via_api)


def _org_page():
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/organizations.py").run()
    assert not at.exception
    return at


def _metrics(at):
    return {m.label: m.value for m in at.metric}


def test_status_counts_include_waiting_organizations_before_processing(ui_via_api):
    metrics = _metrics(_org_page())
    assert metrics["Cavab gözlənilir"] == "7"
    for code in labels.RESPONSE_STATUSES:
        assert metrics[labels.response_status(code)[0]] == "0"


def test_status_counts_after_processing_match_the_api(processed):
    api = processed.get("/api/v1/responses").json()["items"]
    at = _org_page()
    metrics = _metrics(at)
    for code in labels.RESPONSE_STATUSES:
        assert metrics[labels.response_status(code)[0]] == str(sum(r["status"] == code for r in api))
    assert metrics["Cavab gözlənilir"] == "0"
    frame = at.dataframe[0].value
    by_id = {row["ID"]: row for row in frame.to_dict("records")}
    assert by_id["ORG-006"]["Səbəblər"] == "Qərar aydın deyil"
    assert by_id["ORG-001"]["Son məktub"] != "—"
    _assert_no_raw_codes(at)


def test_search_and_filters_narrow_the_table(processed):
    at = _org_page()
    at.text_input[0].set_value("  NORTHWIND ").run()
    assert list(at.dataframe[0].value["ID"]) == ["ORG-002"]

    at.text_input[0].set_value("").run()
    at.multiselect[0].set_value(["Qismən təsdiqləndi"]).run()
    api = processed.get("/api/v1/responses", params={"status": "PARTIAL"}).json()["items"]
    assert list(at.dataframe[0].value["ID"]) == [r["organization_id"] for r in api]

    at.multiselect[0].set_value([]).run()
    at.checkbox[0].check().run()
    flagged = processed.get("/api/v1/responses", params={"needs_review": "true"}).json()["items"]
    assert list(at.dataframe[0].value["ID"]) == [r["organization_id"] for r in flagged]

    at.text_input[0].set_value("no such organization").run()
    assert any("Filtrlərə uyğun təşkilat yoxdur" in i.value for i in at.info)


def test_csv_download_button_offers_the_api_export(processed):
    at = _org_page()
    buttons = at.get("download_button")
    assert len(buttons) == 1
    assert "CSV" in buttons[0].proto.label


def test_csv_is_built_only_on_click_not_on_every_rerun(processed, monkeypatch):
    calls = []
    original = api_client.get_bytes
    monkeypatch.setattr(api_client, "get_bytes", lambda path, client=None: calls.append(path) or original(path))
    at = _org_page()
    at.text_input[0].set_value("northwind").run()                    # reruns the page
    assert calls == []                                               # nothing exported yet
    data = api_client.export_responses_csv_bytes()                   # what the click runs
    assert calls == ["/api/v1/responses/export.csv"]
    assert data.startswith(b"\xef\xbb\xbf") and b"ORG-007" in data


def test_csv_click_failure_raises_the_azerbaijani_message(monkeypatch):
    monkeypatch.setattr(api_client, "get_bytes",
                        lambda path, client=None: api_client.ApiResult(ok=False, error="API vaxtında cavab vermədi."))
    with pytest.raises(api_client.ExportError, match="CSV faylı hazırlanmadı: API vaxtında"):
        api_client.export_responses_csv_bytes()


def test_detail_picker_follows_the_table_filters(processed):
    at = _org_page()
    detail = next(b for b in at.selectbox if b.label == "Təşkilat")
    assert len(detail.options) == 7
    at.text_input[0].set_value("northwind").run()
    detail = next(b for b in at.selectbox if b.label == "Təşkilat")
    assert [o.split(" · ")[0] for o in detail.options] == ["ORG-002"]
    at.text_input[0].set_value("no such organization").run()
    assert not [b for b in at.selectbox if b.label == "Təşkilat"]
    assert any("Filtrlərə uyğun cavab yoxdur" in i.value for i in at.info)
