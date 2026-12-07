"""Adapt the MVP's optional CSV fields to the legacy, non-null schema.
Reserved identifiers are storage-only, never evidence of a provider thread.
"""
import csv
import hashlib
import io
from app import db

MISSING_THREAD_PREFIX = 'local-missing-thread:'

def prepare_csv(text: str) -> str:
    reader = csv.DictReader(io.StringIO(text.removeprefix('\ufeff'), newline=''))
    headers = reader.fieldnames or []
    required = {'organization_id','organization_name','invited_contact_email'}
    allowed = set(db.ORGANIZATION_CSV_HEADERS)
    if not required.issubset(headers) or not set(headers).issubset(allowed) or len(headers)!=len(set(headers)):
        raise db.OrganizationImportError('Qurum ID-si, adı və əlaqə e-poçtu tələb olunur; başlıqları yoxlayın.')
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=db.ORGANIZATION_CSV_HEADERS)
    writer.writeheader()
    for line,row in enumerate(reader,2):
        if None in row or any(v is None for v in row.values()):
            raise db.OrganizationImportError(f'line {line}: wrong number of fields')
        rec = {k:row.get(k,'').strip() for k in db.ORGANIZATION_CSV_HEADERS}
        if not rec['email_domain']:
            rec['email_domain'] = rec['invited_contact_email'].rsplit('@',1)[-1].lower()
        if rec['invitation_thread_id'].startswith(MISSING_THREAD_PREFIX):
            raise db.OrganizationImportError(f'line {line}: reserved internal thread identifier')
        if not rec['invitation_thread_id']:
            rec['invitation_thread_id']=MISSING_THREAD_PREFIX+hashlib.sha256(rec['organization_id'].encode()).hexdigest()
        writer.writerow(rec)
    return output.getvalue()
