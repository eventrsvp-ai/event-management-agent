import pytest
from app import db
from app.web.invitation_csv import prepare_csv,MISSING_THREAD_PREFIX

def test_optional_columns_and_idempotence(tmp_path):
    with db.connect(tmp_path/'test.db') as conn:
        db.init_db(conn)
        text='organization_id,organization_name,invited_contact_email\nA,Alpha,a@alpha.example\nB,Beta,b@beta.example\n'
        prepared=prepare_csv(text)
        assert db.import_organizations_text(conn,prepared)=={'inserted':2,'unchanged':0}
        assert db.import_organizations_text(conn,prepared)=={'inserted':0,'unchanged':2}
        a,b=db.list_organizations(conn)
        assert a['email_domain']=='alpha.example'
        assert a['invitation_thread_id'].startswith(MISSING_THREAD_PREFIX)
        assert a['invitation_thread_id']!=b['invitation_thread_id']

def test_reserved_thread_and_bad_csv_rejected():
    with pytest.raises(db.OrganizationImportError):
        prepare_csv('organization_id,organization_name,invited_contact_email,invitation_thread_id\nA,Alpha,a@alpha.example,local-missing-thread:fake\n')
    with pytest.raises(db.OrganizationImportError):
        prepare_csv('organization_id,organization_name,invited_contact_email\nA,Alpha\n')

def test_missing_thread_cannot_be_used_as_matching_evidence(tmp_path):
    from app.agent.matching import select_candidate
    from app.agent.contracts import IncomingEmail
    with db.connect(tmp_path/'test.db') as conn:
        db.init_db(conn)
        db.import_organizations_text(conn,prepare_csv('organization_id,organization_name,invited_contact_email\nA,Alpha,a@alpha.example\n'))
        thread=db.get_organization(conn,'A')['invitation_thread_id']
        fields=dict(source='demo',provider_message_id='p1',received_at='2026-12-01T10:00:00Z',body='We will attend.',thread_id=thread)
        assert select_candidate(conn,IncomingEmail(sender_email='other@alpha.example',**fields)) is None
        assert select_candidate(conn,IncomingEmail(sender_email='a@alpha.example',**fields)).organization_id=='A'

def test_optional_csv_http_preview_import(tmp_path):
    from fastapi.testclient import TestClient
    from app.web.server import app
    from app.api.dependencies import get_db
    path=tmp_path/'test.db'
    with db.connect(path) as conn:
        db.init_db(conn)
    def connection():
        c=db.connect(path,any_thread=True)
        try: yield c
        finally: c.close()
    app.dependency_overrides[get_db]=connection
    try:
        with TestClient(app,base_url='http://127.0.0.1:8501') as client:
            headers={'X-Event-Agent-Request':'1','Origin':'http://127.0.0.1:8501'}
            payload={'csv_text':'organization_id,organization_name,invited_contact_email\nA,Alpha,a@alpha.example\n'}
            r=client.post('/api/v1/workspace/csv-preview',json=payload,headers=headers)
            assert r.status_code==200,r.text
            assert r.json()=={'inserted':1,'unchanged':0,'total':1,'written':False}
            assert client.get('/api/v1/organizations').json()['total']==0
            r=client.post('/api/v1/workspace/csv-import',json=payload,headers=headers)
            assert r.status_code==200,r.text
            assert r.json()=={'inserted':1,'unchanged':0,'total':1}
            assert client.post('/api/v1/workspace/csv-import',json=payload,headers=headers).json()['unchanged']==1
            assert client.post('/api/v1/workspace/csv-import',json=payload,headers={**headers,'Origin':'https://example.com'}).status_code==403
    finally:
        app.dependency_overrides.pop(get_db,None)
