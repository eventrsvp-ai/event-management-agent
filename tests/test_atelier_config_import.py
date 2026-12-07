from app.web.local_config import import_config
from dotenv import dotenv_values
import pytest

def test_safe_import(tmp_path):
    old=tmp_path/'old';old.mkdir();src=old/'.env';dst=tmp_path/'.env'
    src.write_text('OPENAI_API_KEY=synthetic-test-key\nOPENAI_MODEL=test-model\nGOOGLE_SERVICE_ACCOUNT_FILE=secrets/test.json\nDATABASE_PATH=old.db\nAPI_BASE_URL=http://localhost:9999\n')
    dst.write_text('OPENAI_BASE_URL=https://example.invalid/v1\nDATABASE_PATH=data/new.db\nAPI_BASE_URL=http://127.0.0.1:8000\n')
    names=import_config(src,dst);d=dotenv_values(dst)
    assert 'OPENAI_API_KEY' in names and 'DATABASE_PATH' not in names
    assert d['OPENAI_API_KEY']=='synthetic-test-key' and d['OPENAI_BASE_URL']==''
    assert d['DATABASE_PATH']=='data/new.db' and d['API_BASE_URL']=='http://127.0.0.1:8000'
    assert d['GOOGLE_SERVICE_ACCOUNT_FILE']==str(old/'secrets/test.json')

def test_empty_and_unsafe(tmp_path):
    src=tmp_path/'old.env';dst=tmp_path/'.env';dst.write_text('OPENAI_MODEL=keep\n')
    src.write_text('OPENAI_MODEL=\n');assert import_config(src,dst)==[]
    src.write_text('OPENAI_BASE_URL=http://example.invalid/v1\n')
    with pytest.raises(ValueError):import_config(src,dst)
    assert dotenv_values(dst)['OPENAI_MODEL']=='keep'
