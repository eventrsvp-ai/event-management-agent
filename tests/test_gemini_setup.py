from dotenv import dotenv_values
import pytest
from app.web.setup_gemini import configure_gemini
from app.config import load_settings


def test_gemini_setup_preserves_unrelated_settings(tmp_path, monkeypatch):
    path=tmp_path/'.env'
    path.write_text('DATABASE_PATH=existing.db\nGOOGLE_SHEET_ID=test-sheet\nOPENAI_BASE_URL=https://example.test\nOPENAI_API_STYLE=responses\n')
    configure_gemini(path, 'synthetic-key-not-real')
    vals=dotenv_values(path)
    assert vals['DATABASE_PATH']=='existing.db'
    assert vals['GOOGLE_SHEET_ID']=='test-sheet'
    for key in vals: monkeypatch.delenv(key, raising=False)
    settings=load_settings(str(path))
    assert settings.openai_model=='gemini-3.5-flash-lite'
    assert settings.openai_api_key=='synthetic-key-not-real'
    assert settings.openai_base_url=='https://generativelanguage.googleapis.com/v1beta/'
    assert settings.openai_api_style=='gemini_native'
    assert 'synthetic-key-not-real' not in repr(settings)


@pytest.mark.parametrize('key,model',[('', 'gemini-3.5-flash-lite'),('foo\nbar','gemini-3.5-flash-lite'),('foo','gpt-4o-mini')])
def test_invalid_config_does_not_overwrite(tmp_path,key,model):
    path=tmp_path/'.env'; path.write_text('DATABASE_PATH=existing.db\n')
    with pytest.raises(ValueError): configure_gemini(path,key,model)
    assert path.read_text()=='DATABASE_PATH=existing.db\n'
