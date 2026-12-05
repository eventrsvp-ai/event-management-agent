"""P7.5 / P7.7 (#39, #41): review queue types and decision forms (UI -> API -> SQLite).

After the demo run the queue has Type A items ORG-002, ORG-004, ORG-006 (in that order).
Every form needs the confirm box; success refreshes the queue; errors come from the API.
"""

import hashlib

from streamlit.proto.WidgetStates_pb2 import WidgetState
from streamlit.testing.v1 import AppTest

from app import db
from tests.test_ui_processing import (MAIN, _assert_no_raw_codes, _process_demo_emails,  # noqa: F401
                                      processed, ui_via_api)

PAGE = "ui/pages/review_queue.py"


def _queue_page():
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page(PAGE).run()
    assert not at.exception
    return at


def _select(at, text):
    box = next(b for b in at.selectbox if b.label == "Element")
    index = next(i for i, option in enumerate(box.options) if text in option)
    box.select_index(index).run()
    assert not at.exception
    return at


def _version(client, org):
    return client.get(f"/api/v1/responses/{org}").json()["current"]["version_id"]


def _history_len(client, org):
    return len(client.get(f"/api/v1/responses/{org}").json()["history"])


def _seed_unmatched(db_path, pid="queue-unmatched"):
    conn = db.connect(db_path)
    try:
        email_id = db.insert_email(
            conn, source="demo", provider_message_id=pid, rfc_message_id=None, thread_id=None,
            sender_email="unknown@example.test", subject="**Cavab** [x](http://evil.example)",
            body="Gələcəyik. <script>alert(1)</script>", received_at="2026-12-01T10:00:00+04:00",
            content_fingerprint=hashlib.sha256(pid.encode()).hexdigest())
        db.add_processing_log(conn, email_id, "MATCH", "ORGANIZATION_NOT_MATCHED")
        db.set_processing_state(conn, email_id, "NEEDS_REVIEW")
        return email_id
    finally:
        conn.close()


# ---------------------------------------------------------------- queue (#39)

def test_queue_shows_three_types_with_reason_origin(processed, api_db):
    email_id = _seed_unmatched(api_db)
    at = _queue_page()
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Cavablar"] == "3" and metrics["Uyğunlaşmamış məktublar"] == "1"
    assert metrics["Bağlı məktublar"] == "0"
    responses = at.dataframe[0].value
    assert list(responses["ID"]) == ["ORG-002", "ORG-004", "ORG-006"]
    assert set(responses["Səbəbin mənbəyi"]) == {"Cari versiya"}
    unmatched = next(f.value for f in at.dataframe if "Səbəbin mənbəyi" in f.value.columns
                     and "Məktub" in f.value.columns)
    assert list(unmatched["ID"]) == [email_id]
    assert list(unmatched["Səbəbin mənbəyi"]) == [f"Məktub #{email_id}"]
    assert list(unmatched["Səbəblər"]) == ["Təşkilat tapılmadı"]
    _assert_no_raw_codes(at)


# ---------------------------------------------------------------- approve / correct (#41)

def test_approve_needs_confirmation_then_creates_a_manual_version(processed):
    v = _version(processed, "ORG-004")
    at = _select(_queue_page(), "ORG-004")
    at.button(key="approve-ORG-004-submit").click().run()
    assert any("təsdiq qutusunu" in w.value for w in at.warning)
    assert _version(processed, "ORG-004") == v                      # nothing written

    at.checkbox(key="approve-ORG-004-confirm").check()
    at.button(key="approve-ORG-004-submit").click().run()
    assert not at.exception
    assert any("Cavab təsdiqləndi" in s.value for s in at.success)
    current = processed.get("/api/v1/responses/ORG-004").json()["current"]
    assert current["source"] == "manual" and current["version_id"] != v
    assert "ORG-004" not in list(at.dataframe[0].value["ID"])     # queue refreshed
    _assert_no_raw_codes(at)


def test_needs_review_status_cannot_be_approved_but_can_be_corrected(processed):
    v = _version(processed, "ORG-006")
    at = _select(_queue_page(), "ORG-006")
    assert any("təsdiqlənmir" in i.value for i in at.info)
    assert not [b for b in at.button if b.key == "approve-ORG-006-submit"]

    key = "correct-ORG-006"
    at.selectbox(key=f"{key}-status").set_value("CONFIRMED")
    at.number_input(key=f"{key}-count").set_value(2)
    for slot, (first, last, position) in enumerate((("Leyla", "Quliyeva", "Direktor"),
                                                    ("Tural", "Əliyev", "Mühəndis"))):
        at.text_input(key=f"{key}-rep-{slot}-first_name").input(first)
        at.text_input(key=f"{key}-rep-{slot}-last_name").input(last)
        at.text_input(key=f"{key}-rep-{slot}-position").input(position)
    at.checkbox(key=f"{key}-confirm").check()
    at.button(key=f"{key}-submit").click().run()
    assert not at.exception
    assert any("Düzəliş yadda saxlanıldı" in s.value for s in at.success)
    current = processed.get("/api/v1/responses/ORG-006").json()["current"]
    assert current["status"] == "CONFIRMED" and current["version_review_reasons"] == []
    assert current["version_id"] != v and current["source"] == "manual"
    assert [r["last_name"] for r in current["representatives"]] == ["Quliyeva", "Əliyev"]


def test_invalid_correction_shows_the_api_message_and_writes_nothing(processed):
    v = _version(processed, "ORG-004")
    before = _history_len(processed, "ORG-004")
    at = _select(_queue_page(), "ORG-004")
    key = "correct-ORG-004"
    at.selectbox(key=f"{key}-status").set_value("REJECTED")
    at.text_input(key=f"{key}-rep-0-first_name").input("Leyla")
    at.checkbox(key=f"{key}-confirm").check()
    at.button(key=f"{key}-submit").click().run()
    assert any("İmtina statusunda nümayəndə ola bilməz" in e.value for e in at.error)
    assert _history_len(processed, "ORG-004") == before
    assert _version(processed, "ORG-004") == v


def test_stale_page_gets_a_conflict_and_a_reload_hint(processed):
    """ORG-002 stays in the queue after the other change (a required field is still missing)."""
    v = _version(processed, "ORG-002")
    at = _select(_queue_page(), "ORG-002")
    # Someone else corrects ORG-002 first (same API, another tab); it keeps MISSING_REQUIRED_FIELD.
    response = processed.post("/api/v1/review/responses/ORG-002/correct", json={
        "expected_version_id": v, "status": "CONFIRMED", "attending_count_stated": None,
        "representatives": [{"first_name": "Leyla", "last_name": "Quliyeva", "position": None}]},
        headers={"X-Event-Agent-Request": "1"})
    assert response.status_code == 200, response.text
    before = _history_len(processed, "ORG-002")

    at.checkbox(key="correct-ORG-002-confirm").check()
    at.button(key="correct-ORG-002-submit").click().run()
    assert any("dəyişib" in e.value for e in at.error)
    assert any("səhifəni yeniləyin" in i.value for i in at.info)
    assert _history_len(processed, "ORG-002") == before        # the stale decision wrote nothing

    # The next attempt is based on the current data and succeeds.
    at = _select(at, "ORG-002")
    at.checkbox(key="correct-ORG-002-confirm").check()
    at.button(key="correct-ORG-002-submit").click().run()
    assert any("Düzəliş yadda saxlanıldı" in s.value for s in at.success)
    assert _history_len(processed, "ORG-002") == before + 1


# ---------------------------------------------------------------- match / resolve (#41)

def test_unmatched_email_is_matched_then_resolved(processed, api_db):
    email_id = _seed_unmatched(api_db)
    at = _select(_queue_page(), f"Məktub #{email_id}")
    assert any(t.value == "Gələcəyik. <script>alert(1)</script>" for t in at.text)
    assert "[x](http" not in "\n".join(m.value for m in at.markdown)

    at.selectbox(key=f"match-{email_id}-organization").set_value("ORG-003")
    at.checkbox(key=f"match-{email_id}-confirm").check()
    at.button(key=f"match-{email_id}-submit").click().run()
    assert any("təşkilata bağlandı" in s.value for s in at.success)
    email = processed.get(f"/api/v1/emails/{email_id}").json()
    assert (email["matched_organization_id"], email["match_method"]) == ("ORG-003", "MANUAL")

    at = _select(at, f"Məktub #{email_id}")
    key = f"resolve-{email_id}"                                   # ORG-003's current version is AI
    at.radio(key=f"{key}-outcome").set_value("APPLIED")
    at.checkbox(key=f"{key}-confirm").check()
    at.button(key=f"{key}-submit").click().run()
    assert any("düzəliş edin" in w.value for w in at.warning)      # APPLIED needs a manual version
    assert processed.get(f"/api/v1/emails/{email_id}").json()["processing_state"] == "NEEDS_REVIEW"

    at.radio(key=f"{key}-outcome").set_value("NO_CHANGE")
    at.button(key=f"{key}-submit").click().run()
    assert any("Qərar yadda saxlanıldı" in s.value for s in at.success)
    assert processed.get(f"/api/v1/emails/{email_id}").json()["processing_state"] == "NO_CHANGE"
    queue = processed.get("/api/v1/review-queue").json()
    assert email_id not in [item["email_id"] for item in queue["emails"]]


def test_matched_email_applied_after_correcting_its_organization(processed, api_db):
    email_id = _seed_unmatched(api_db, "queue-applied")
    processed.post(f"/api/v1/review/emails/{email_id}/match", json={"organization_id": "ORG-005"},
                   headers={"X-Event-Agent-Request": "1"})
    v = _version(processed, "ORG-005")
    at = _select(_queue_page(), f"Məktub #{email_id}")
    key = "correct-ORG-005"
    at.checkbox(key=f"{key}-confirm").check()
    at.button(key=f"{key}-submit").click().run()                   # keep the data, new manual version
    assert any("Düzəliş yadda saxlanıldı" in s.value for s in at.success)
    manual = _version(processed, "ORG-005")
    assert manual != v

    at = _select(at, f"Məktub #{email_id}")
    key = f"resolve-{email_id}"
    at.radio(key=f"{key}-outcome").set_value("APPLIED")
    at.checkbox(key=f"{key}-confirm").check()
    at.button(key=f"{key}-submit").click().run()
    assert any("Qərar yadda saxlanıldı" in s.value for s in at.success)
    assert processed.get(f"/api/v1/emails/{email_id}").json()["processing_state"] == "APPLIED"
    current = processed.get("/api/v1/responses/ORG-005").json()["current"]
    assert current["version_id"] == manual and not current["needs_manual_review"]


# ---------------------------------------------------------------- selection stability (manual QA of PR #63)

def test_item_resolved_elsewhere_is_reported_not_silently_dropped(processed):
    v = _version(processed, "ORG-004")
    at = _select(_queue_page(), "ORG-004")
    response = processed.post("/api/v1/review/responses/ORG-004/approve", json={"expected_version_id": v},
                              headers={"X-Event-Agent-Request": "1"})                 # another tab
    assert response.status_code == 200
    before = _history_len(processed, "ORG-004")

    at.checkbox(key="approve-ORG-004-confirm").check()
    at.button(key="approve-ORG-004-submit").click().run()
    assert not at.exception
    assert any("artıq növbədə deyil" in i.value for i in at.info)
    assert _history_len(processed, "ORG-004") == before                              # nothing written


def test_selection_stays_on_the_same_item_when_another_leaves_the_queue(processed):
    at = _select(_queue_page(), "ORG-006")
    v = _version(processed, "ORG-004")
    processed.post("/api/v1/review/responses/ORG-004/approve", json={"expected_version_id": v},
                   headers={"X-Event-Agent-Request": "1"})                          # item above ORG-006
    at.run()
    box = next(b for b in at.selectbox if b.label == "Element")
    assert "ORG-006" in box.format_func(box.value)
    assert not any("artıq növbədə deyil" in i.value for i in at.info)


def test_own_decision_moves_the_picker_to_a_real_item_without_the_gone_hint(processed):
    v = _version(processed, "ORG-004")
    at = _select(_queue_page(), "ORG-004")
    at.checkbox(key="approve-ORG-004-confirm").check()
    at.button(key="approve-ORG-004-submit").click().run()
    assert any("Cavab təsdiqləndi" in s.value for s in at.success)
    assert not any("artıq növbədə deyil" in i.value for i in at.info)
    box = next(b for b in at.selectbox if b.label == "Element")
    assert "ORG-004" not in box.format_func(box.value)
    assert _version(processed, "ORG-004") != v


def test_resolve_right_after_match_in_the_same_page(processed, api_db):
    """Manual QA: matching changed the picker label, so the next submit crashed (IndexError)."""
    email_id = _seed_unmatched(api_db, "queue-match-then-resolve")
    at = _select(_queue_page(), f"Məktub #{email_id}")
    box = next(b for b in at.selectbox if b.label == "Element")
    shown = box.format_func(box.value)                # the label the browser keeps showing
    at.selectbox(key=f"match-{email_id}-organization").set_value("ORG-003")
    at.checkbox(key=f"match-{email_id}-confirm").check()
    at.button(key=f"match-{email_id}-submit").click().run()
    assert any("təşkilata bağlandı" in s.value for s in at.success)
    assert any("**Təşkilat:**" in m.value and "003" in m.value for m in at.markdown)  # place in the form

    # The browser sends back the label it shows, not the option value. AppTest would send
    # the newly formatted label, so send the old one, as the browser does.
    box = next(b for b in at.selectbox if b.label == "Element")
    box.__class__ = type("BrowserSelectbox", (type(box),), {
        "_widget_state": property(lambda self: WidgetState(id=self.id, string_value=shown))})
    key = f"resolve-{email_id}"                       # no new pick: same page, as in the browser
    at.radio(key=f"{key}-outcome").set_value("NO_CHANGE")
    at.checkbox(key=f"{key}-confirm").check()
    at.button(key=f"{key}-submit").click().run()
    assert not at.exception
    assert any("Qərar yadda saxlanıldı" in s.value for s in at.success)
    assert processed.get(f"/api/v1/emails/{email_id}").json()["processing_state"] == "NO_CHANGE"
