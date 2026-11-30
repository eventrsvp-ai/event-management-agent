"""P5.16 (#23): end-to-end fixture replay for all 10 demo emails.

The whole demo dataset goes through the public ``process_email`` with the REAL
Phase 5 components, in provider ``received_at`` order. The only fake is the
analyzer, which returns each email's approved ``expected_ai_output``. The
results are compared field by field with ``data/demo/expected_results.json``.

The fixture file is the test oracle and is read only here, never by ``app/``.
Outbound network is blocked for the whole module.
"""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pytest

from app import db
from app.agent import load_demo_emails, process_email
from app.agent.review import get_organization_review_queue
from app.analyzer import AnalysisResult
from app.config import Settings

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {r["provider_message_id"]: r for r in json.loads(
    (ROOT / "data" / "demo" / "expected_results.json").read_text(encoding="utf-8"))}
EMAILS = sorted(load_demo_emails(), key=lambda e: e.received_at)
SETTINGS = Settings(openai_api_key="sk-" + "e2e" + "fake0123456789", openai_model="fake-model")

# Fixture field -> processing state the email must end in.
STATE_BY_ACTION = {
    "CREATE_RESPONSE_VERSION": "APPLIED",
    "FILL_EMPTY_FIELDS": "APPLIED",
    "APPLY_CORRECTION": "APPLIED",
    "SKIP_DUPLICATE_CONTENT": "DUPLICATE_CONTENT",
}
CURRENT_FIELDS = (
    "status", "version_number", "source", "source_provider_message_id",
    "contact_email", "response_sender_email", "attending_count_stated",
    "rejection_reason", "contact_details", "representatives", "missing_fields",
    "needs_manual_review", "review_reasons",
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network access is not allowed in tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


class FixtureAnalyzer:
    """Returns the approved AI output for the email it is given; records calls."""

    def __init__(self):
        self.by_body = {e.body: e.provider_message_id for e in EMAILS
                        if FIXTURES[e.provider_message_id]["expected_ai_output"] is not None}
        self.calls = []

    def __call__(self, email_input, *, settings):
        pid = self.by_body[email_input.body]
        self.calls.append(pid)
        return AnalysisResult(True, deepcopy(FIXTURES[pid]["expected_ai_output"]),
                              None, None, None, "fixture", None)


def process_all(conn, analyzer):
    return {e.provider_message_id: process_email(e, conn=conn, settings=SETTINGS, analyzer=analyzer)
            for e in EMAILS}


def table_counts(conn):
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("emails", "response_versions", "representatives")}


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    """One full replay, plus a snapshot of each org's response right after each email."""
    path = tmp_path_factory.mktemp("e2e") / "e2e.db"
    conn = db.connect(path)
    db.init_db(conn)
    db.import_organizations(conn)
    analyzer = FixtureAnalyzer()
    results, snapshots = {}, {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(socket.socket, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network")))
        for email in EMAILS:
            pid = email.provider_message_id
            results[pid] = process_email(email, conn=conn, settings=SETTINGS, analyzer=analyzer)
            snapshots[pid] = db.get_current_response(conn, FIXTURES[pid]["organization_id"])
    yield {"conn": conn, "analyzer": analyzer, "results": results, "snapshots": snapshots}
    conn.close()


PIDS = [e.provider_message_id for e in EMAILS]


# ----------------------------------------------------------------- per-email checks

@pytest.mark.parametrize("pid", PIDS)
def test_processing_state_and_action(replay, pid):
    expected = FIXTURES[pid]
    result = replay["results"][pid]
    assert result.action == expected["expected_processing_action"]
    assert result.final_state == STATE_BY_ACTION[expected["expected_processing_action"]]


@pytest.mark.parametrize("pid", PIDS)
def test_match_method(replay, pid):
    expected = FIXTURES[pid]
    result = replay["results"][pid]
    assert result.match_method == expected["expected_match_method"]
    if expected["expected_match_method"] is not None:
        assert result.organization_id == expected["organization_id"]


@pytest.mark.parametrize("pid", PIDS)
def test_current_response_after_processing(replay, pid):
    expected = FIXTURES[pid]["expected_current_response_after_processing"]
    actual = replay["snapshots"][pid]
    assert actual is not None
    for field in CURRENT_FIELDS:
        assert actual[field] == expected[field], field


@pytest.mark.parametrize("pid", PIDS)
def test_previous_versions_with_their_own_review_state(replay, pid):
    expected = FIXTURES[pid]["expected_current_response_after_processing"]["previous_versions"]
    actual = replay["snapshots"][pid]["previous_versions"]
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected):
        for field in ("version_number", "status", "source_provider_message_id",
                      "needs_manual_review", "review_reasons"):
            assert got[field] == want[field], field


@pytest.mark.parametrize("pid", PIDS)
def test_manual_review_flag_and_reasons(replay, pid):
    expected = FIXTURES[pid]
    actual = replay["snapshots"][pid]
    assert actual["needs_manual_review"] == expected["expected_manual_review"]
    assert actual["review_reasons"] == expected["expected_review_reasons"]


def test_duplicate_points_to_its_original(replay):
    conn = replay["conn"]
    for pid, expected in FIXTURES.items():
        row = db.get_email_by_provider_id(conn, "demo", pid)
        original = expected["expected_duplicate_of"]
        if original is None:
            assert row["duplicate_of_email_id"] is None
        else:
            assert row["duplicate_of_email_id"] == db.get_email_by_provider_id(conn, "demo", original)["id"]


# ----------------------------------------------------------------- whole-run checks

def test_analyzer_called_once_per_non_duplicate_and_never_for_demo_010(replay):
    calls = replay["analyzer"].calls
    assert "demo-010" not in calls
    assert sorted(calls) == sorted(p for p in PIDS if FIXTURES[p]["expected_ai_output"] is not None)


def test_review_queue_after_the_full_run(replay):
    last_email_per_org = {FIXTURES[p]["organization_id"]: p for p in PIDS}   # PIDS is in time order
    expected = sorted(org for org, pid in last_email_per_org.items()
                      if FIXTURES[pid]["expected_current_response_after_processing"]["needs_manual_review"])
    flagged = [o["organization_id"] for o in get_organization_review_queue(replay["conn"])]
    assert flagged == expected


def test_second_full_run_changes_nothing(replay):
    conn = replay["conn"]
    before = table_counts(conn)
    second = FixtureAnalyzer()
    results = process_all(conn, second)
    assert second.calls == []
    assert {r.action for r in results.values()} == {"DUPLICATE_MESSAGE_ID"}
    assert table_counts(conn) == before


def test_shuffled_input_order_gives_the_same_final_state(tmp_path):
    """The workflow must not depend on file order (it sorts by received_at)."""
    def final_state(order):
        conn = db.connect(tmp_path / f"order-{order[0].provider_message_id}.db")
        db.init_db(conn)
        db.import_organizations(conn)
        for email in order:
            process_email(email, conn=conn, settings=SETTINGS, analyzer=FixtureAnalyzer())
        state = {org["organization_id"]: (lambda r: (r["status"], r["version_number"]) if r else None)(
            db.get_current_response(conn, org["organization_id"])) for org in db.list_organizations(conn)}
        conn.close()
        return state

    in_order = final_state(EMAILS)
    # Each organization's emails stay in time order; only unrelated organizations are interleaved.
    by_org = {}
    for email in EMAILS:
        by_org.setdefault(FIXTURES[email.provider_message_id]["organization_id"], []).append(email)
    interleaved = [e for group in reversed(list(by_org.values())) for e in group]
    assert final_state(interleaved) == in_order


def test_production_code_never_reads_the_oracle(tmp_path, monkeypatch):
    """Record every file opened while the workflow runs; the oracle must not be one of them."""
    import builtins
    import io

    opened = []
    real_open, real_io_open = builtins.open, io.open

    def spy(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    conn = db.connect(tmp_path / "oracle.db")
    db.init_db(conn)
    db.import_organizations(conn)
    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    try:
        for email in load_demo_emails():          # also covers the demo loader itself
            process_email(email, conn=conn, settings=SETTINGS, analyzer=FixtureAnalyzer())
    finally:
        monkeypatch.setattr(builtins, "open", real_open)
        monkeypatch.setattr(io, "open", real_io_open)
        conn.close()
    assert any("emails.json" in path for path in opened), "spy should see the demo loader"
    assert not any("expected_results" in path for path in opened)
