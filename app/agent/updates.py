"""P5.9 pure decision engine. Input is a validated analysis dictionary (#14).
No storage or analyzer calls. The caller supplies both provider timestamps.
"""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from app import db

REP_FIELDS = (*db.REPRESENTATIVE_REQUIRED_FIELDS, 'email')
DATA_FIELDS = ('status', 'attending_count_stated', 'rejection_reason', 'contact_details', 'representatives')


def unique(items):
    return list(dict.fromkeys(items))


def _missing_text(value):
    """Match Phase 4/5.7 null normalization for free-text fields.

    Stored values may predate the analyzer normalization; treat blank text
    as missing without altering the supplied current response.
    """
    return value is None or (isinstance(value, str) and not value.strip())


def identity(a: dict, b: dict) -> bool:
    if not _missing_text(a['email']) and not _missing_text(b['email']):
        return db.normalize_email(a['email']) == db.normalize_email(b['email'])
    return all(
        not _missing_text(a[k])
        and not _missing_text(b[k])
        and db.normalize_name(a[k]) == db.normalize_name(b[k])
        for k in ('first_name', 'last_name')
    )


def equal_field(key, a, b):
    if isinstance(a, str) and isinstance(b, str):
        return (db.normalize_email(a) == db.normalize_email(b) if key == 'email'
                else db.normalize_name(a) == db.normalize_name(b))
    return a == b


def merge_fields(old, new, keys, overwrite=False):
    result = deepcopy(old)
    conflict = False
    for key in keys:
        v = new[key]
        if _missing_text(v):
            continue
        if _missing_text(result[key]) or overwrite:
            result[key] = v
        elif not equal_field(key, result[key], v):
            conflict = True
    return result, conflict


def merge_reps(old, new, *, overwrite=False, replace=False, allow_new=True):
    result = [] if replace else deepcopy(old)
    conflict = False
    used = set()
    for rep in new:
        matches = [i for i, r in enumerate(old if replace else result) if identity(r, rep)]
        if len(matches) > 1 or (matches and matches[0] in used):
            conflict = True
            continue
        if matches:
            i = matches[0]
            used.add(i)
            merged, bad = merge_fields((old if replace else result)[i], rep, REP_FIELDS, overwrite)
            conflict |= bad
            if replace:
                result.append(merged)
            else:
                result[i] = merged
        elif allow_new:
            # Same name with two different emails is ambiguous, not a silent overwrite.
            if any(
                all(
                    not _missing_text(r[k])
                    and not _missing_text(rep[k])
                    and equal_field(k, r[k], rep[k])
                    for k in ('first_name', 'last_name')
                )
                for r in old
            ):
                conflict = True
            else:
                result.append(deepcopy(rep))
        else:
            conflict = True
    # Repeated or ambiguous identities must not silently produce two records.
    if any(identity(a, b) for i, a in enumerate(result) for b in result[i+1:]):
        conflict = True
    return result, conflict


def completeness(state: dict) -> tuple[list[str], list[str]]:
    reps = state['representatives']
    missing, reasons = [], []
    for rep in reps:
        rep['missing_fields'] = [
            k for k in db.REPRESENTATIVE_REQUIRED_FIELDS if _missing_text(rep[k])
        ]
    expected = {'CONFIRMED': 2, 'PARTIAL': 1, 'REJECTED': 0}.get(state['status'], 0)
    missing = [f'representative_{i}' for i in range(len(reps)+1, expected+1)]
    if missing or (expected and any(r['missing_fields'] for r in reps)):
        reasons.append('MISSING_REQUIRED_FIELD')
    if len(reps) > 2 or (state['attending_count_stated'] or 0) > 2:
        reasons.append('MORE_THAN_TWO_REPRESENTATIVES')
    if state['status'] == 'NEEDS_REVIEW':
        reasons.append('AMBIGUOUS_DECISION')
    return missing, reasons


@dataclass(frozen=True)
class UpdateDecision:
    action: str
    payload: dict | None = None
    reasons: tuple[str, ...] = ()


def _review(reason):
    return UpdateDecision('needs_review', reasons=(reason,))


def _instant(value):
    db._require_tz_timestamp(value, 'received_at')
    return datetime.fromisoformat(value)


def decide_update(
    p: dict,
    current: dict | None,
    *,
    received_at: str,
    current_received_at: str | None = None,
) -> UpdateDecision:
    """Rule ordering is explicit; null fields never erase current values accidentally."""
    incoming_time = _instant(received_at)
    kind, status = p['response_type'], p['status']
    if kind == 'UNRELATED':
        # Rule 9 prohibits a response change. An independent suspicious-content
        # review flag (§5.4 rule 7) must still reach the email review queue.
        reasons = list(p['review_reasons'])
        if p['contains_instructions'] or 'SUSPICIOUS_INSTRUCTIONS' in reasons:
            reasons.append('SUSPICIOUS_INSTRUCTIONS')
            return UpdateDecision('needs_review', reasons=tuple(unique(reasons)))
        return UpdateDecision('no_change', reasons=tuple(reasons))
    if kind == 'CORRECTION' and not any(
        q['supports'] == 'correction' and q['quote'] for q in p['evidence']
    ):
        return _review('CORRECTION_WITHOUT_EVIDENCE')
    if current is None and kind == 'ADDITIONAL_INFO':
        return _review('ADDITIONAL_INFO_WITHOUT_RESPONSE')
    old_or_equal = False
    if current is not None:
        if current_received_at is None:
            return _review('OUT_OF_ORDER_CONFLICT')
        old_or_equal = incoming_time <= _instant(current_received_at)
        if status == 'NEEDS_REVIEW':
            return _review('OUT_OF_ORDER_CONFLICT' if old_or_equal else 'AMBIGUOUS_DECISION')
        if kind == 'INITIAL_REPLY' and status != current['status']:
            return _review('OUT_OF_ORDER_CONFLICT' if old_or_equal else 'STATUS_CHANGE_WITHOUT_CORRECTION')
        if old_or_equal and kind == 'CORRECTION' and status != current['status']:
            return _review('OUT_OF_ORDER_CONFLICT')
    correction = kind == 'CORRECTION'
    # Older corrections may never overwrite even a single existing field.
    overwrite = correction and not old_or_equal
    changed_status = bool(current and correction and status != current['status'])
    state = {k: deepcopy(p[k]) for k in DATA_FIELDS}
    conflict = False
    if current:
        if not changed_status:
            state['status'] = current['status']
            for k in ('attending_count_stated', 'rejection_reason'):
                old, new = current[k], p[k]
                if _missing_text(new):
                    state[k] = old
                elif not _missing_text(old) and not overwrite and not equal_field(k, old, new):
                    conflict = True
            state['contact_details'], bad = merge_fields(
                current['contact_details'], p['contact_details'],
                db.CONTACT_DETAIL_KEYS, overwrite,
            )
            conflict |= bad
        state['representatives'], bad = merge_reps(
            current['representatives'], p['representatives'],
            overwrite=overwrite, replace=changed_status,
            allow_new=kind != 'ADDITIONAL_INFO',
        )
        conflict |= bad
    else:
        state['representatives'], conflict = merge_reps([], p['representatives'])
    if state['status'] == 'REJECTED' and state['representatives']:
        conflict = True
    if state['status'] == 'PARTIAL' and (
        len(state['representatives']) > 1
        or state['attending_count_stated'] not in (None, 1)
    ):
        conflict = True
    if state['status'] == 'CONFIRMED' and state['attending_count_stated'] == 1:
        conflict = True
    if conflict:
        return _review('OUT_OF_ORDER_CONFLICT' if old_or_equal else 'CONFLICTING_INFORMATION')
    if old_or_equal:
        # Rule 8 permits fill-only-empty for strictly newer ADDITIONAL_INFO.
        # Equal instants (even with different offsets) remain conservative:
        # conflicts were routed to review above; no automatic version here.
        return UpdateDecision('superseded')
    missing, computed = completeness(state)
    review = [
        r for r in p['review_reasons']
        if r not in ('MISSING_REQUIRED_FIELD', 'MORE_THAN_TWO_REPRESENTATIVES')
    ]
    if p['contains_instructions']:
        review.append('SUSPICIOUS_INSTRUCTIONS')
    if current and not correction:
        # Never carry organization-level aggregate issues as version issues.
        review = [
            r for r in current.get('version_review_reasons', current['review_reasons'])
            if r not in ('MISSING_REQUIRED_FIELD', 'MORE_THAN_TWO_REPRESENTATIVES')
        ] + review
    review = unique(review + computed)
    state.update(missing_fields=missing, review_reasons=review, evidence=deepcopy(p['evidence']))
    # Ignore derived per-representative flags when deciding if data changed.
    def raw_data(x):
        result = {k: deepcopy(x[k]) for k in DATA_FIELDS}
        for r in result['representatives']:
            r.pop('missing_fields', None)
        return result
    changed = current is None or raw_data(state) != raw_data(current)
    if not changed and not correction:
        added = [
            r for r in review
            if r not in current.get('version_review_reasons', current['review_reasons'])
        ]
        return UpdateDecision('needs_review' if added else 'no_change',reasons=tuple(added))
    return UpdateDecision('create_version', state, tuple(review))
