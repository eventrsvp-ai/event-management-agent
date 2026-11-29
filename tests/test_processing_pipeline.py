"""Orchestration tests: real matching plus isolated test adapters; no network."""
from copy import deepcopy
from dataclasses import dataclass, replace
import json
from pathlib import Path

import pytest
from app import db
from app.agent import IncomingEmail, load_demo_emails, process_email
from app.agent.pipeline import FinalMatch, ProcessingDependencies
from app.analyzer import AnalysisResult
from app.config import Settings

FIXTURES = json.loads((Path(__file__).resolve().parents[1] / 'data/demo/expected_results.json').read_text(encoding='utf-8'))
EMAILS = load_demo_emails()


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / 'test.db')
    db.init_db(c)
    db.import_organizations(c)
    yield c
    c.close()


@dataclass(frozen=True)
class TestCandidate:
    __test__ = False
    organization_id: str


def deps():
    def final(c, eid, e, candidate, p):
        db.assign_email_match(c, eid, candidate.organization_id, 'EXACT_INVITED_CONTACT')
        return FinalMatch(candidate.organization_id, 'EXACT_INVITED_CONTACT')
    return ProcessingDependencies(lambda c, e: TestCandidate('ORG-001'), lambda c, org: None, final)


def fake(c, payload=None):
    def analyze(e, *, settings):
        assert not c.in_transaction
        p = deepcopy(FIXTURES[0]['expected_ai_output'] if payload is None else payload)
        return AnalysisResult(True, p, None, None, None, 'fixture', None)
    return analyze


def failure(e, *, settings):
    return AnalysisResult(False, None, 'RATE_LIMITED', None, 'api_key=secret-test-value', None, None)


def run(c, analyzer=None, *, email=None, dependencies=None, settings=None):
    return process_email(email or EMAILS[0], conn=c, dependencies=dependencies or deps(),
                         settings=settings or Settings(), analyzer=analyzer or fake(c))


def test_success_and_idempotency(conn):
    r = run(conn)
    assert r.final_state == 'APPLIED' and r.action == 'CREATE_RESPONSE_VERSION'
    assert r.match_method == 'EXACT_INVITED_CONTACT'
    assert run(conn).action == 'DUPLICATE_MESSAGE_ID'
    assert conn.execute('SELECT COUNT(*) FROM response_versions').fetchone()[0] == 1
    logs = db.get_processing_logs(conn, r.email_id)
    steps = [l['step'] for l in logs]
    order = ['INGEST', 'DUPLICATE_CHECK', 'PRE_CHECK', 'ANALYZE', 'VALIDATE', 'MATCH', 'APPLY_UPDATE']
    assert [steps.index(s) for s in order] == sorted(steps.index(s) for s in order)
    validation_logs = [l for l in logs if l['step'] == 'VALIDATE']
    assert [l['result'] for l in validation_logs] == ['OK']
    assert validation_logs[0]['ai_output'] is not None
    assert [l['result'] for l in logs if l['step'] == 'STATE_CHANGE'] == ['RECEIVED', 'ANALYZED', 'APPLIED']


@pytest.mark.parametrize('code', ['CONFIGURATION_MISSING', 'AUTHENTICATION_FAILED', 'RATE_LIMITED', 'TIMEOUT', 'CONNECTION_ERROR', 'BAD_REQUEST', 'API_ERROR'])
def test_provider_failure_redacted(conn, code):
    secret = 'local-arbitrary-secret'
    def fail(e, *, settings):
        return AnalysisResult(False, None, code, None, 'api_key=secret-test-value ' + secret, None, None)
    r = run(conn, fail, settings=Settings(openai_api_key=secret))
    assert r.final_state == 'FAILED' and r.error_code == code
    assert not db.get_current_response(conn, 'ORG-001')
    errors = [l['error'] for l in db.get_processing_logs(conn, r.email_id) if l['error']]
    assert '[REDACTED]' in errors[0] and 'secret-test-value' not in errors[0] and secret not in errors[0]


@pytest.mark.parametrize('code', ['EMPTY_INPUT', 'INPUT_TOO_LONG', 'CONTEXT_TOO_LARGE', 'REFUSED', 'INCOMPLETE', 'INVALID_OUTPUT'])
def test_analyzer_unusable_output_needs_review(conn, code):
    def fail(e, *, settings):
        return AnalysisResult(False, None, code, None, None, None, None)
    r = run(conn, fail)
    assert r.final_state == 'NEEDS_REVIEW' and r.error_code == code
    assert r.review_reasons == ('VALIDATION_FAILED',)
    assert [l['result'] for l in db.get_processing_logs(conn, r.email_id) if l['step'] == 'STATE_CHANGE'] == ['RECEIVED', 'NEEDS_REVIEW']
    assert not db.get_current_response(conn, 'ORG-001')


def test_invalid_proposal(conn):
    p = deepcopy(FIXTURES[0]['expected_ai_output'])
    secret = 'synthetic-configured-secret'
    p['evidence'][0]['quote'] = 'fabrication ' + secret
    r = run(conn, fake(conn, p), settings=Settings(openai_api_key=secret))
    assert r.final_state == 'NEEDS_REVIEW' and 'VALIDATION_FAILED' in r.review_reasons
    assert not db.get_current_response(conn, 'ORG-001')
    assert db.get_email(conn, r.email_id)['matched_organization_id'] is None
    validation_logs = [l for l in db.get_processing_logs(conn, r.email_id)
                       if l['step'] == 'VALIDATE']
    assert [l['result'] for l in validation_logs] == ['VALIDATION_FAILED']
    assert validation_logs[0]['ai_output'] is not None
    assert secret not in str(validation_logs)
    assert '[REDACTED]' in str(validation_logs[0]['ai_output'])


def test_rollback_after_version_write(conn, monkeypatch):
    original = db.create_response_version
    def broken(*args, **kw):
        original(*args, **kw)
        raise RuntimeError('injected secret detail')
    monkeypatch.setattr(db, 'create_response_version', broken)
    with pytest.raises(RuntimeError):
        run(conn)
    assert conn.execute('SELECT COUNT(*) FROM response_versions').fetchone()[0] == 0
    row = db.get_email_by_provider_id(conn, 'demo', 'demo-001')
    assert row['matched_organization_id'] is None and row['processing_state'] == 'FAILED'
    logs = db.get_processing_logs(conn, row['id'])
    assert not any(l['result'] in ('VERSION_CREATED', 'ANALYZED', 'APPLIED') for l in logs)
    assert 'injected secret detail' not in str(logs)


def test_content_duplicate_never_calls_analyzer(conn):
    run(conn)
    def no_call(*args, **kwargs):
        pytest.fail('duplicate reached analyzer')
    r = run(conn, no_call, email=EMAILS[-1])
    assert r.final_state == 'DUPLICATE_CONTENT'
    assert r.action == 'SKIP_DUPLICATE_CONTENT'
    assert run(conn, no_call).action == 'DUPLICATE_MESSAGE_ID'


def test_empty_body_stops_before_adapters(conn):
    def no_call(*args, **kwargs):
        pytest.fail('empty email reached adapter or analyzer')
    r = run(conn, no_call, email=replace(EMAILS[0], body='   '),
            dependencies=ProcessingDependencies(no_call, no_call, no_call))
    assert r.final_state == 'NEEDS_REVIEW'


@pytest.mark.parametrize('reason', db.MATCH_FAILURE_RESULTS)
def test_rejected_candidate_has_no_match(conn, reason):
    d = deps()
    d = replace(d, final_match=lambda *args: FinalMatch(None, reason=reason))
    r = run(conn, dependencies=d)
    assert r.final_state == 'NEEDS_REVIEW' and r.review_reasons == (reason,)
    assert r.organization_id is None and not db.get_current_response(conn, 'ORG-001')


def test_no_candidate_no_context(conn):
    def no_context(*args):
        pytest.fail('context without candidate')
    d = ProcessingDependencies(lambda c, e: None, no_context, lambda *args: FinalMatch(None))
    r = run(conn, dependencies=d)
    assert r.final_state == 'NEEDS_REVIEW' and r.review_reasons == ('ORGANIZATION_NOT_MATCHED',)


def test_no_configuration_is_real_analyzer_failure(conn):
    r = process_email(EMAILS[0], conn=conn, dependencies=deps(), settings=Settings())
    assert r.final_state == 'FAILED' and r.error_code == 'CONFIGURATION_MISSING'


def test_adapter_contract_violation_rolls_back(conn):
    d = replace(deps(), final_match=lambda *args: FinalMatch('ORG-001', 'EXACT_INVITED_CONTACT'))
    with pytest.raises(RuntimeError):
        run(conn, dependencies=d)
    row = db.get_email_by_provider_id(conn, 'demo', 'demo-001')
    assert row['processing_state'] == 'FAILED' and row['matched_organization_id'] is None


def test_injected_client_runs_real_analyzer_without_network(conn):
    from types import SimpleNamespace

    calls = []

    def create(**kwargs):
        assert not conn.in_transaction
        calls.append(kwargs)
        return SimpleNamespace(
            status='completed', output=[],
            output_text=json.dumps(FIXTURES[0]['expected_ai_output'], ensure_ascii=False),
            model='test-model', _request_id='test-request',
        )

    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    result = process_email(
        EMAILS[0], conn=conn, dependencies=deps(), client=client,
        settings=Settings(openai_api_key='synthetic-test-key', openai_model='test-model'),
    )
    assert result.final_state == 'APPLIED'
    assert len(calls) == 1
    assert calls[0]['store'] is False


def test_no_match_or_version_when_context_becomes_stale(conn):
    def concurrent_update(email_input, *, settings):
        assert not conn.in_transaction
        db.create_response_version(conn, organization_id='ORG-001', status='REJECTED', source='manual')
        return fake(conn)(email_input, settings=settings)

    result = run(conn, concurrent_update)
    assert result.final_state == 'NEEDS_REVIEW'
    assert result.review_reasons == ('OUT_OF_ORDER_CONFLICT',)
    assert result.organization_id is None
    history = db.get_response_history(conn, 'ORG-001')
    assert len(history) == 1 and history[0]['source'] == 'manual'


def test_missing_owner_adapters_fail_closed(conn, monkeypatch):
    from app.agent import pipeline

    def unavailable():
        raise pipeline.IntegrationNotReadyError('test adapters unavailable')

    monkeypatch.setattr(pipeline, 'create_dependencies', unavailable)
    with pytest.raises(pipeline.IntegrationNotReadyError):
        process_email(EMAILS[0], conn=conn, settings=Settings())
    assert conn.execute('SELECT COUNT(*) FROM emails').fetchone()[0] == 0


def test_real_context_builder_oversize_is_review_without_response_change(conn):
    from types import SimpleNamespace
    from app.agent.context import build_current_response_context
    from app.analyzer import MAX_CONTEXT_CHARS, context_block_text

    # Seed a real stored response; the context builder must not truncate it.
    position = "x" * (MAX_CONTEXT_CHARS + 1)
    db.create_response_version(
        conn, organization_id="ORG-001", status="PARTIAL", source="manual",
        representatives=[{"first_name": "Ali", "last_name": "Test",
                          "position": position, "email": None}],
    )
    before = db.get_current_response(conn, "ORG-001")
    history = db.get_response_history(conn, "ORG-001")
    context = build_current_response_context(conn, "ORG-001")
    assert context.representatives[0].position == position
    assert len(context_block_text(context)) > MAX_CONTEXT_CHARS

    def forbidden(*args, **kwargs):
        pytest.fail("oversize context reached external client or final match")

    dependencies = replace(deps(), build_context=build_current_response_context,
                           final_match=forbidden)
    client = SimpleNamespace(responses=SimpleNamespace(create=forbidden))
    r = process_email(
        EMAILS[0], conn=conn, dependencies=dependencies, client=client,
        settings=Settings(openai_api_key="synthetic-key", openai_model="test-model"),
    )
    assert r.final_state == "NEEDS_REVIEW"
    assert r.error_code == "CONTEXT_TOO_LARGE"
    assert r.review_reasons == ("VALIDATION_FAILED",)
    assert r.organization_id is None
    logs = db.get_processing_logs(conn, r.email_id)
    assert any(l["step"] == "VALIDATE" and l["result"] == "VALIDATION_FAILED" for l in logs)
    assert any(l["step"] == "ANALYZE" and l["error"] == "CONTEXT_TOO_LARGE" for l in logs)
    assert db.get_current_response(conn, "ORG-001") == before
    assert db.get_response_history(conn, "ORG-001") == history


def test_unmatched_suspicious_email_keeps_security_reason(conn):
    proposal = deepcopy(FIXTURES[0]["expected_ai_output"])
    proposal["contains_instructions"] = True
    dependencies = replace(deps(), final_match=lambda *args: FinalMatch(None))
    r = run(conn, fake(conn, proposal), dependencies=dependencies)
    assert r.final_state == "NEEDS_REVIEW"
    assert r.review_reasons == ("ORGANIZATION_NOT_MATCHED", "SUSPICIOUS_INSTRUCTIONS")
    assert db.get_current_response(conn, "ORG-001") is None
    assert any(l["result"] == "SUSPICIOUS_INSTRUCTIONS"
               for l in db.get_processing_logs(conn, r.email_id))


@pytest.mark.parametrize("case, reason", [
    ("foreign_thread", "INVITATION_NOT_ESTABLISHED"),
    ("unknown_sender", "ORGANIZATION_NOT_MATCHED"),
])
def test_real_matching_rejection_logs_and_transitions_once(conn, case, reason):
    email = (replace(EMAILS[0], thread_id=EMAILS[1].thread_id)
             if case == "foreign_thread" else
             replace(EMAILS[0], sender_email="unknown@unknown.example.test", thread_id=None))
    proposal = deepcopy(FIXTURES[0]["expected_ai_output"])
    proposal["contains_instructions"] = True
    r = process_email(email, conn=conn, settings=Settings(), analyzer=fake(conn, proposal))
    assert r.final_state == "NEEDS_REVIEW"
    assert r.organization_id is None
    assert r.review_reasons == (reason, "SUSPICIOUS_INSTRUCTIONS")
    logs = db.get_processing_logs(conn, r.email_id)
    assert sum(l["step"] == "MATCH" and l["result"] == reason for l in logs) == 1
    assert sum(l["step"] == "REVIEW" and l["result"] == reason for l in logs) == 1
    assert sum(l["step"] == "REVIEW" and l["result"] == "SUSPICIOUS_INSTRUCTIONS" for l in logs) == 1
    assert [l["result"] for l in logs if l["step"] == "STATE_CHANGE"] == [
        "RECEIVED", "ANALYZED", "NEEDS_REVIEW"]
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 0


def test_real_components_process_demo_sequence_without_network(conn):
    """Smoke test of real P5.5/P5.6/P5.7/P5.8/P5.9, not a substitute for #23."""
    def forbidden(*args, **kwargs):
        pytest.fail("duplicate reached analyzer")

    for email, fixture in zip(EMAILS, FIXTURES, strict=True):
        assert email.provider_message_id == fixture["provider_message_id"]
        if fixture["expected_duplicate_of"] is not None:
            r = process_email(email, conn=conn, settings=Settings(), analyzer=forbidden)
            assert r.final_state == "DUPLICATE_CONTENT"
            assert r.action == fixture["expected_processing_action"]
            continue
        r = process_email(email, conn=conn, settings=Settings(),
                          analyzer=fake(conn, fixture["expected_ai_output"]))
        assert r.final_state == "APPLIED", email.provider_message_id
        assert r.action == fixture["expected_processing_action"], email.provider_message_id
        assert r.organization_id == fixture["organization_id"]
        assert r.match_method == fixture["expected_match_method"]
        current = db.get_current_response(conn, r.organization_id)
        expected = fixture["expected_current_response_after_processing"]
        for key in ("version_number", "status", "representatives", "review_reasons"):
            assert current[key] == expected[key], (email.provider_message_id, key)
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 9
    for email in EMAILS:
        r = process_email(email, conn=conn, settings=Settings(), analyzer=forbidden)
        assert r.action == "DUPLICATE_MESSAGE_ID"
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 9


def test_real_matching_rolls_back_with_version_write(conn, monkeypatch):
    original = db.create_response_version

    def broken(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected rollback failure")

    monkeypatch.setattr(db, "create_response_version", broken)
    with pytest.raises(RuntimeError, match="injected rollback failure"):
        process_email(EMAILS[0], conn=conn, settings=Settings(), analyzer=fake(conn))
    row = db.get_email_by_provider_id(conn, EMAILS[0].source, EMAILS[0].provider_message_id)
    assert row["processing_state"] == "FAILED"
    assert row["matched_organization_id"] is None
    assert db.get_current_response(conn, "ORG-001") is None
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 0
    assert not any(l["step"] == "MATCH" for l in db.get_processing_logs(conn, row["id"]))


def test_manual_version_without_provider_time_requires_review(conn):
    """Conservative policy until Phase 7 defines manual-version ordering (#40)."""
    db.create_response_version(conn, organization_id="ORG-001",
                               status="REJECTED", source="manual")
    history = db.get_response_history(conn, "ORG-001")
    result = process_email(EMAILS[0], conn=conn, settings=Settings(), analyzer=fake(conn))
    assert result.final_state == "NEEDS_REVIEW"
    assert result.review_reasons == ("OUT_OF_ORDER_CONFLICT",)
    assert db.get_response_history(conn, "ORG-001") == history
    assert db.get_current_response(conn, "ORG-001")["status"] == "REJECTED"
