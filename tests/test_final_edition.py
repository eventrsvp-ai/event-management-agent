from pathlib import Path
from contextlib import closing
from email.message import EmailMessage
import base64
import csv,io
from app import db
from app.web.walkthrough import run_walkthrough
from app.web.gmail_local import parse_message, configured, GmailLocalError
from app.config import Settings
from app.web.invitation_csv import prepare_csv
import pytest

def test_v2_migration_preserves_org(tmp_path):
    with closing(db.connect(tmp_path/'db.sqlite')) as conn:
        with db.transaction(conn):
            for statement in db.SCHEMA_STATEMENTS+db.SCHEMA_V2_STATEMENTS:conn.execute(statement)
            conn.execute('PRAGMA user_version=2')
        db.import_organizations(conn)
        n=len(db.list_organizations(conn));db.init_db(conn);db.init_db(conn)
        assert len(db.list_organizations(conn))==n
        assert conn.execute('PRAGMA user_version').fetchone()[0]==3
        assert set(r[0] for r in conn.execute('SELECT initial_status FROM organizations'))=={'WAITING'}
        conn.execute('PRAGMA integrity_check');assert conn.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_demo_workflow_no_oracle_and_real_csv():
    r=run_walkthrough();assert r['isolated'] and r['mode']=='offline-rule-demo'
    assert r['states']=={'APPLIED':2,'DUPLICATE_CONTENT':1}
    assert r['csv_rows']==3
    assert {row['status'] for row in r['rows']}=={'WAITING','REJECTED','CONFIRMED'}
    assert len(list(csv.reader(io.StringIO(r['csv'].lstrip('\ufeff')))))==4

def test_gmail_raw_plain_and_timestamp():
    m=EmailMessage();m['From']='Example Person <example@example.test>';m['Subject']='Re: Invitation';m['Message-ID']='<message@example.test>';m.set_content('We will participate.');m.add_alternative('<p>Untrusted</p>',subtype='html')
    item={'id':'test-123','threadId':'test-thread','internalDate':'1760000000000','raw':base64.urlsafe_b64encode(m.as_bytes()).decode().rstrip('=')}
    result=parse_message(item)
    assert result.sender_email=='example@example.test' and result.source=='gmail' and result.thread_id=='test-thread'
    assert 'We will participate.' in result.body and 'Untrusted' not in result.body
    assert result.received_at.endswith('+00:00')

def test_gmail_config_required_and_malformed():
    assert not configured(Settings())
    with pytest.raises(GmailLocalError):parse_message({})

def test_200_csv_to_pipeline_and_export_with_test_double(tmp_path):
    from tests.test_workflow_e2e import FixtureAnalyzer, EMAILS, SETTINGS
    from app.agent import process_email
    from app.export import participants_csv
    with closing(db.connect(tmp_path/'e2e.db')) as conn:
        db.init_db(conn)
        counts=db.import_organizations(conn,db.PROJECT_ROOT/'data/demo/invitations_200.csv')
        assert counts['inserted']==200
        assert db.import_organizations(conn,db.PROJECT_ROOT/'data/demo/invitations_200.csv')['unchanged']==200
        a=FixtureAnalyzer();results=[process_email(e,conn=conn,settings=SETTINGS,analyzer=a) for e in EMAILS]
        assert len(results)==10 and len(a.calls)==9
        assert results[-1].final_state=='DUPLICATE_CONTENT'
        assert len(db.list_current_responses(conn))==7
        rows=list(csv.reader(io.StringIO(participants_csv(conn).lstrip('\ufeff'))))
        assert len(rows)==201
        assert sum(r[3]=='Cavab gözlənilir' for r in rows[1:])==193
        assert conn.execute('PRAGMA foreign_key_check').fetchall()==[]
