from dotenv import dotenv_values
import pytest
from app.web.setup_connections import write_values, PROVIDERS


def test_local_setup_updates_only_selected_values(tmp_path):
    target = tmp_path / '.env'
    target.write_text('DATABASE_PATH=existing.db\nOPENAI_MODEL=old\nOPENAI_API_KEY=old-test\n')
    write_values(target, {'OPENAI_API_KEY':'synthetic-test', 'OPENAI_MODEL':'new', 'OPENAI_BASE_URL':PROVIDERS['2'][1], 'OPENAI_API_STYLE':PROVIDERS['2'][2]})
    out = dotenv_values(target)
    assert out['DATABASE_PATH'] == 'existing.db'
    assert out['OPENAI_API_KEY'] == 'synthetic-test'
    assert out['OPENAI_BASE_URL'] == 'https://api.groq.com/openai/v1'
    assert out['OPENAI_API_STYLE'] == 'chat_completions'


def test_invalid_value_preserves_file(tmp_path):
    target = tmp_path / '.env'
    target.write_text('DATABASE_PATH=original.db\n')
    with pytest.raises(ValueError):
        write_values(target, {'OPENAI_MODEL':'bad\nvalue'})
    assert target.read_text() == 'DATABASE_PATH=original.db\n'
    assert list(tmp_path.iterdir()) == [target]


def test_demo_retry_does_not_include_gmail(monkeypatch):
    import sqlite3
    from app.agent import reprocessing
    conn = sqlite3.connect(':memory:')
    try:
        conn.execute('CREATE TABLE emails (id integer, processing_state text, source text, received_at text)')
        conn.executemany('INSERT INTO emails VALUES (?, ?, ?, ?)', [(1,'FAILED','gmail','2026-11-01T00:00:00Z'),(2,'FAILED','demo','2026-11-02T00:00:00Z'),(3,'APPLIED','demo','2026-11-03T00:00:00Z')])
        conn.commit()
        monkeypatch.setattr(reprocessing, 'retry_failed', lambda c, eid, **kwargs: eid)
        assert reprocessing.retry_all_failed(conn, source='demo') == [2]
        assert reprocessing.retry_all_failed(conn) == [1,2]
    finally: conn.close()


def test_legacy_api_optional_thread(tmp_path):
    from app import db
    from app.web.server import app
    from app.api.dependencies import get_db
    from fastapi.testclient import TestClient
    from contextlib import closing
    path = tmp_path / 'db.sqlite'
    with closing(db.connect(path)) as conn: db.init_db(conn)
    def connection():
        with closing(db.connect(path, any_thread=True)) as conn: yield conn
    app.dependency_overrides[get_db] = connection
    try:
        with TestClient(app,base_url='http://127.0.0.1:8501') as client:
            headers={'X-Event-Agent-Request':'1','Origin':'http://127.0.0.1:8501'}
            payload={'csv_text':'organization_id,organization_name,invited_contact_email\nTEST-1,Test Org,test@example.test\n'}
            response=client.post('/api/v1/actions/import-organizations',json=payload,headers=headers)
            assert response.status_code==200,response.text
            assert response.json()['inserted']==1
            assert client.post('/api/v1/actions/import-organizations',json=payload,headers=headers).json()['unchanged']==1
    finally: app.dependency_overrides.pop(get_db,None)
