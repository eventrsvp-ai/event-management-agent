"""P7.4 (#38): email inbox filters and detail on the processing page (UI -> API -> SQLite)."""

import hashlib

from streamlit.testing.v1 import AppTest

from app import db
from tests.test_ui_processing import (MAIN, _assert_no_raw_codes, _process_demo_emails,  # noqa: F401
                                      processed, ui_via_api)


def _seed_review(db_path):
    conn = db.connect(db_path)
    try:
        ids = []
        for pid, org, reason in (("inbox-unmatched", None, "ORGANIZATION_NOT_MATCHED"),
                                 ("inbox-matched", "ORG-001", "AMBIGUOUS_DECISION")):
            email_id = db.insert_email(
                conn, source="demo", provider_message_id=pid, rfc_message_id=None, thread_id=None,
                sender_email="inbox@example.test", subject=f"[link](http://x.example) {pid}",
                body=f"<b>body</b> {pid}", received_at="2026-12-01T10:00:00+04:00",
                content_fingerprint=hashlib.sha256(pid.encode()).hexdigest())
            if org:
                db.assign_email_match(conn, email_id, org, "MANUAL")
            step = "MATCH" if reason in db.MATCH_FAILURE_RESULTS else "REVIEW"
            db.add_processing_log(conn, email_id, step, reason)
            db.set_processing_state(conn, email_id, "NEEDS_REVIEW")
            ids.append(email_id)
        return ids
    finally:
        conn.close()


def _inbox():
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page("ui/pages/processing.py").run()
    assert not at.exception
    return at


def _box(at, label):
    return next(box for box in at.selectbox if box.label == label)


def _shown_ids(at):
    return list(at.dataframe[0].value["ID"])


def test_filters_use_the_api_and_narrow_the_list(processed, api_db):
    unmatched, matched = _seed_review(api_db)
    at = _inbox()
    assert len(_shown_ids(at)) == 12

    _box(at, "Vəziyyət").set_value("NEEDS_REVIEW").run()
    assert _shown_ids(at) == [unmatched, matched]
    _box(at, "Təşkilat").set_value(False).run()
    assert _shown_ids(at) == [unmatched]

    _box(at, "Vəziyyət").set_value(None).run()
    _box(at, "Təşkilat").set_value(None).run()
    _box(at, "Yoxlama səbəbi").set_value("AMBIGUOUS_DECISION").run()
    assert _shown_ids(at) == [matched]
    _box(at, "Yoxlama səbəbi").set_value(None).run()

    at.text_input[0].set_value("DEMO-0").run()
    assert len(_shown_ids(at)) == 10
    at.text_input[0].set_value("nothing-like-this").run()
    assert any("Filtrlərə uyğun məktub yoxdur" in i.value for i in at.info)
    _assert_no_raw_codes(at)


def test_detail_follows_the_filter_and_keeps_text_plain(processed, api_db):
    unmatched, _ = _seed_review(api_db)
    at = _inbox()
    _box(at, "Vəziyyət").set_value("NEEDS_REVIEW").run()
    _box(at, "Təşkilat").set_value(False).run()
    selector = _box(at, "Məktub")
    assert selector.value == unmatched
    assert any("<b>body</b> inbox-unmatched" == t.value for t in at.text)
    rendered = "\n".join(m.value for m in at.markdown)
    assert "[link](http" not in rendered            # Markdown link is escaped, not rendered
    logs = at.dataframe[-1].value
    assert "Təşkilat tapılmadı" in set(logs["Nəticə"])
