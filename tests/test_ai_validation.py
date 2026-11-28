from copy import deepcopy
import json
from pathlib import Path
import pytest
from app.agent.validation import validate_analysis

DATA=Path(__file__).resolve().parents[1]/"data"/"demo"
EMAILS={r["provider_message_id"]:r for r in json.loads((DATA/"emails.json").read_text(encoding="utf-8"))}
EXPECTED={r["provider_message_id"]:r for r in json.loads((DATA/"expected_results.json").read_text(encoding="utf-8"))}


def proposal(i):
    return deepcopy(EXPECTED[f"demo-{i:03d}"]["expected_ai_output"])
def body(i):
    return EMAILS[f"demo-{i:03d}"]["body"]


@pytest.mark.parametrize("i",range(1,10))
def test_all_expected_ai_outputs(i):
    p=proposal(i)
    original=deepcopy(p)
    result=validate_analysis(p,body(i))
    assert result.ok,result.errors
    # Additional info has no status; effective response reasons are computed in #16.
    expected=p["review_reasons"] if i==7 else EXPECTED[f"demo-{i:03d}"]["expected_review_reasons"]
    assert list(result.reasons)==expected
    assert p==original


@pytest.mark.parametrize("case",["schema","status_null","additional_status","quote","status_evidence","correction_evidence","invented_name","invented_position","contact","email","email_absent","partial_count","partial_reps","confirmed_one","rejected_reps","reason_without_rejected","invented_reason","negative"])
def test_rule_counterexamples(case):
    p=proposal(1)
    text=body(1)
    if case=="schema":
        del p["status"]
    elif case=="status_null":
        p["status"]=None
    elif case=="additional_status":
        p["response_type"]="ADDITIONAL_INFO"
    elif case=="quote":
        p["evidence"][0]["quote"]="made up"
    elif case=="status_evidence":
        p["evidence"]=[]
    elif case=="correction_evidence":
        p["response_type"]="CORRECTION"
    elif case=="invented_name":
        p["representatives"][0]["first_name"]="Nonexistent"
    elif case=="invented_position":
        p["representatives"][0]["position"]="Context-only position"
    elif case=="contact":
        p["contact_details"]["name"]="Unknown Person"
    elif case=="email":
        p["representatives"][0]["email"]="bad"
    elif case=="email_absent":
        p["contact_details"]["email"]="absent@example.test"
    elif case=="partial_count":
        p["status"]="PARTIAL"
        p["representatives"]=p["representatives"][:1]
    elif case=="partial_reps":
        p["status"]="PARTIAL"
        p["attending_count_stated"]=1
    elif case=="confirmed_one":
        p["attending_count_stated"]=1
    elif case=="rejected_reps":
        p["status"]="REJECTED"
    elif case=="reason_without_rejected":
        p["rejection_reason"]=p["evidence"][0]["quote"]
    elif case=="invented_reason":
        p=proposal(3)
        text=body(3)
        p["rejection_reason"]="fabricated"
    elif case=="negative":
        p["attending_count_stated"]=-1
    r=validate_analysis(p,text)
    assert not r.ok and "VALIDATION_FAILED" in r.reasons and r.errors


def test_missing_second_does_not_change_status():
    p=proposal(2)
    p["missing_fields"]=[]
    p["review_reasons"]=[]
    p["needs_manual_review"]=False
    r=validate_analysis(p,body(2))
    assert r.ok and r.analysis["status"]=="CONFIRMED"
    assert r.analysis["missing_fields"]==["representative_2"] and r.reasons==("MISSING_REQUIRED_FIELD",)


def test_missing_rejection_reason_not_flagged():
    p=proposal(3)
    p["rejection_reason"]=None
    assert validate_analysis(p,body(3)).reasons==()


def test_suspicious_flag_recomputed():
    p=proposal(4)
    p["review_reasons"]=[]
    p["needs_manual_review"]=False
    assert validate_analysis(p,body(4)).reasons==("SUSPICIOUS_INSTRUCTIONS",)


def test_context_only_representative_position_rejected():
    p=proposal(7)
    p["representatives"][0]["position"]="Head of Partnerships"
    assert not validate_analysis(p,body(7)).ok


@pytest.mark.parametrize("name, text, present", [
    ("Ali", "Ali attends.", True),
    ("Ali", "Alishov attends.", False),
    ("Ali", "Vali attends.", False),
    ("Иван", "Иван attends.", True),
    ("Иван", "иван attends.", False),
    ("Əli", "Əli, direktor.", True),
    ("Əli", "Əliyev, direktor.", False),
])
def test_name_support_is_literal_and_not_a_partial_word(name, text, present):
    from app.agent.validation import _name_occurs

    assert _name_occurs(name, text) is present


def test_representative_name_substring_is_rejected():
    p = proposal(1)
    name = p["representatives"][0]["first_name"]
    p["representatives"][0]["first_name"] = name[:-1]
    result = validate_analysis(p, body(1))
    assert not result.ok
    assert "representatives[0].first_name absent from body" in result.errors


@pytest.mark.parametrize("header", [
    "On Monday, Alice wrote:",
    "From: alice@example.test",
    "От: alice@example.test",
    "-----Original Message-----",
])
def test_old_correction_after_history_header_is_rejected(header):
    text = "Thanks, see below.\n\n" + header + "\n" + body(9)
    r = validate_analysis(proposal(9), text)
    assert not r.ok
    assert "VALIDATION_FAILED" in r.reasons
    assert r.analysis is None


def test_old_correction_in_quote_lines_is_rejected():
    text = "Thanks, see below.\n" + "\n".join("> " + line for line in body(9).splitlines())
    r = validate_analysis(proposal(9), text)
    assert not r.ok
    assert "VALIDATION_FAILED" in r.reasons
    assert r.analysis is None


def test_current_correction_with_quoted_history_passes():
    text = body(9) + "\n\nOn Monday, Alice wrote:\n" + body(8)
    r = validate_analysis(proposal(9), text)
    assert r.ok, r.errors
    assert r.analysis["status"] == "PARTIAL"
    assert r.analysis["evidence"] == proposal(9)["evidence"]


def test_current_evidence_with_quoted_old_representative_is_rejected():
    text = body(9).replace("proqram meneceri", "direktor")
    p = proposal(9)
    p["evidence"] = [q for q in p["evidence"] if q["supports"] != "representative"]
    text += "\n> proqram meneceri"
    r = validate_analysis(p, text)
    assert not r.ok
    assert "representatives[0].position absent from body" in r.errors


def test_removed_quote_lines_do_not_manufacture_contiguous_evidence():
    from app.agent.validation import _new_reply_segments

    segments = _new_reply_segments("first\n> old text\nsecond")
    assert segments == ("first\n", "second")
    assert not any("first\nsecond" in segment for segment in segments)


def test_literal_evidence_keeps_original_line_endings():
    from app.agent.validation import _new_reply_segments

    text = "first\r\nsecond\r\n> old\r\nlast"
    assert _new_reply_segments(text) == ("first\r\nsecond\r\n", "last")


@pytest.mark.parametrize("field", ["representative", "contact"])
@pytest.mark.parametrize("address_text, accepted", [
    ("ali@example.test", True),
    ("<ALI@EXAMPLE.TEST>", True),
    ("(ali@example.test),", True),
    ("ali@example.test.", True),
    ("notali@example.test", False),
    ("team+ali@example.test", False),
    ("team.ali@example.test", False),
    ("ali@example.test.evil", False),
    ("ali@example.test-extra", False),
    ("ali@example.test2", False),
    ("ali@example.test@evil.test", False),
    ("> ali@example.test", False),
])
def test_extracted_email_requires_complete_address(field, address_text, accepted):
    p = proposal(1)
    target = p["representatives"][0] if field == "representative" else p["contact_details"]
    target["email"] = "ali@example.test"
    original = deepcopy(p)
    result = validate_analysis(p, body(1) + "\n" + address_text)
    assert result.ok is accepted, result.errors
    assert p == original
    if not accepted:
        label = "representatives[0]" if field == "representative" else "contact_details"
        assert f"{label}.email absent from body" in result.errors
        assert "VALIDATION_FAILED" in result.reasons
    else:
        validated = (result.analysis["representatives"][0] if field == "representative"
                     else result.analysis["contact_details"])
        assert validated["email"] == "ali@example.test"


def test_complete_plus_address_is_accepted_and_normalized():
    p = proposal(1)
    p["contact_details"]["email"] = "Ali+Team@Example.Test"
    result = validate_analysis(p, body(1) + "\n<ALI+TEAM@EXAMPLE.TEST>")
    assert result.ok, result.errors
    assert result.analysis["contact_details"]["email"] == "ali+team@example.test"
