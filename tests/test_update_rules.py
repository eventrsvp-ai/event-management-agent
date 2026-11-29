from copy import deepcopy
import json
from pathlib import Path
import pytest
from app.agent.updates import completeness, decide_update, identity, merge_fields

DATA=Path(__file__).resolve().parents[1]/"data"/"demo"
EXPECTED={r["provider_message_id"]:r for r in json.loads((DATA/"expected_results.json").read_text(encoding="utf-8"))}
EARLY="2026-11-02T10:00:00+04:00"
LATE="2026-11-02T11:00:00+04:00"


def p(i):
    return deepcopy(EXPECTED[f"demo-{i:03d}"]["expected_ai_output"])
def current(i):
    return deepcopy(EXPECTED[f"demo-{i:03d}"]["expected_current_response_after_processing"])
def run(proposal,old=None,stamp=LATE,previous=EARLY):
    return decide_update(proposal,old,received_at=stamp,current_received_at=previous)


@pytest.mark.parametrize('i',[1,2,3,4,5,6,8,9])
def test_rule1_first_reply(i):
    d=run(p(i))
    assert d.action=='create_version' and d.payload['status']==p(i)['status']


def test_rule2_additional_without_current():
    assert run(p(7)).reasons==('ADDITIONAL_INFO_WITHOUT_RESPONSE',)


def test_rule3_same_status_no_change_and_fill():
    old=current(2)
    proposal=p(2)
    assert run(proposal,old).action=='no_change'
    proposal['representatives'][0]['email']='daniel@example.test'
    d=run(proposal,old)
    assert d.action=='create_version' and d.payload['representatives'][0]['email']=='daniel@example.test'
    proposal['representatives'][0]['position']='Different'
    assert run(proposal,old).reasons==('CONFLICTING_INFORMATION',)


def test_rule4_newer_is_not_correction():
    assert run(p(3),current(2)).reasons==('STATUS_CHANGE_WITHOUT_CORRECTION',)


def test_rule5_correction_demo009():
    old=current(8)
    snapshot=deepcopy(old)
    d=run(p(9),old)
    assert d.action=='create_version' and d.payload['status']=='PARTIAL' and len(d.payload['representatives'])==1
    assert d.payload['representatives']==current(9)['representatives'] and d.reasons==()
    assert old==snapshot and old['version_number']==1 and len(old['representatives'])==3


def test_rule5_same_status_carries_unstated_fields():
    old=current(2)
    proposal=p(2)
    proposal['response_type']='CORRECTION'
    proposal['evidence'].append({'quote':'correction','supports':'correction'})
    proposal['representatives'][0]['position']=None
    d=run(proposal,old)
    assert d.action=='create_version' and d.payload['representatives'][0]['position']=='Head of Partnerships'


def test_rule6_requires_correction_evidence():
    proposal=p(9)
    proposal['evidence']=[]
    assert run(proposal,current(8)).reasons==('CORRECTION_WITHOUT_EVIDENCE',)


def test_rule7_ambiguous():
    assert run(p(6),current(2)).reasons==('AMBIGUOUS_DECISION',)


def test_rule8_additional_demo007():
    old=current(2)
    before=deepcopy(old)
    d=run(p(7),old)
    assert d.action=='create_version' and old==before
    for key in ('status','representatives','missing_fields','review_reasons','contact_details','attending_count_stated'):
        assert d.payload[key]==current(7)[key]
    assert d.payload['representatives'][0]['position']=='Head of Partnerships'


def test_rule8_conflict():
    proposal=p(7)
    proposal['representatives'][0]['position']='Changed'
    assert run(proposal,current(2)).reasons==('CONFLICTING_INFORMATION',)


def test_rule9_unrelated():
    proposal=p(2)
    proposal['response_type']='UNRELATED'
    proposal['status']=None
    assert run(proposal,current(2)).action=='no_change'


def test_rule10_older_nonconflict_and_conflict():
    assert run(p(2),current(2),stamp=EARLY,previous=LATE).action=='superseded'
    assert run(p(7),current(2),stamp=EARLY,previous=LATE).action=='superseded'
    assert run(p(3),current(2),stamp=EARLY,previous=LATE).reasons==('OUT_OF_ORDER_CONFLICT',)


def test_rule11_equal_timestamp_offset_conflict():
    assert run(p(3),current(2),stamp='2026-11-02T06:00:00Z').reasons==('OUT_OF_ORDER_CONFLICT',)


def test_identity_email_then_names():
    a={'email':' A@EXAMPLE.TEST ','first_name':'Daniel','last_name':'Reed'}
    b={'email':'a@example.test','first_name':'Different','last_name':'Name'}
    assert identity(a,b)
    b={'email':None,'first_name':' daniel ','last_name':'REED'}
    assert identity(a,b)
    b['email']='b@example.test'
    assert not identity(a,b)


def test_independent_review_not_copied_to_version():
    old=current(8)
    old['version_review_reasons']=['MORE_THAN_TWO_REPRESENTATIVES']
    old['review_reasons']+=['VALIDATION_FAILED']
    d=run(p(9),old)
    assert d.reasons==() and old['review_reasons'][-1]=='VALIDATION_FAILED'


@pytest.mark.parametrize('blank', [None, '', ' \t '])
def test_completeness_matches_free_text_null_normalization(blank):
    state = current(2)
    state['representatives'][0]['position'] = blank
    _, reasons = completeness(state)
    assert state['representatives'][0]['missing_fields'] == ['position']
    assert 'MISSING_REQUIRED_FIELD' in reasons


@pytest.mark.parametrize('blank', [None, '', ' \t '])
def test_blank_fields_can_be_filled_without_conflict(blank):
    old = {'position': blank}
    merged, conflict = merge_fields(old, {'position': 'Director'}, ('position',))
    assert merged == {'position': 'Director'}
    assert not conflict
    assert old == {'position': blank}
    merged, conflict = merge_fields({'position': 'Director'}, {'position': blank}, ('position',))
    assert merged == {'position': 'Director'}
    assert not conflict


@pytest.mark.parametrize('flag, reasons, expected', [
    (True, [], ('SUSPICIOUS_INSTRUCTIONS',)),
    (True, ['SUSPICIOUS_INSTRUCTIONS'], ('SUSPICIOUS_INSTRUCTIONS',)),
    (False, ['SUSPICIOUS_INSTRUCTIONS'], ('SUSPICIOUS_INSTRUCTIONS',)),
    (True, ['OTHER'], ('OTHER', 'SUSPICIOUS_INSTRUCTIONS')),
])
@pytest.mark.parametrize('has_current', [True, False])
def test_unrelated_suspicious_email_requires_review_without_version(flag, reasons, expected, has_current):
    proposal = p(2)
    proposal.update(response_type='UNRELATED', status=None,
                    contains_instructions=flag, review_reasons=reasons)
    old = current(2) if has_current else None
    before = deepcopy(old)
    original = deepcopy(proposal)
    decision = run(proposal, old)
    assert decision.action == 'needs_review'
    assert decision.payload is None
    assert decision.reasons == expected
    assert old == before and proposal == original


def test_same_instant_additional_info_with_missing_field_is_superseded():
    old = current(2)
    before = deepcopy(old)
    decision = run(p(7), old, stamp='2026-11-02T06:00:00Z', previous=EARLY)
    assert decision.action == 'superseded'
    assert decision.payload is None and old == before
    newer = run(p(7), old, stamp='2026-11-02T06:00:01Z', previous=EARLY)
    assert newer.action == 'create_version'
    assert newer.payload['representatives'] == current(7)['representatives']


def test_same_instant_additional_info_conflict_goes_to_review():
    proposal = p(7)
    proposal['representatives'][0]['position'] = 'Changed'
    old = current(2)
    before = deepcopy(old)
    decision = run(proposal, old, stamp='2026-11-02T06:00:00Z', previous=EARLY)
    assert decision.action == 'needs_review'
    assert decision.reasons == ('OUT_OF_ORDER_CONFLICT',)
    assert decision.payload is None and old == before


def test_same_instant_additional_info_without_change_is_superseded():
    decision = run(p(7), current(7), stamp='2026-11-02T06:00:00Z', previous=EARLY)
    assert decision.action == 'superseded'
    assert decision.payload is None
