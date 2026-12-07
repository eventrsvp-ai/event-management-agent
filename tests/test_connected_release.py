import json
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock
import sys
import pytest
from app.config import Settings
from app import sheets
from app.web import gmail_local
from app.web.local_config import import_config
from app.web.google_authorize import save_grant


def test_gmail_missing_token_has_actionable_message(tmp_path):
    s=Settings(gmail_authorized_user_file=str(tmp_path/'missing.json'),gmail_test_email='test@example.test',gmail_label_id='Label_123')
    with pytest.raises(gmail_local.GmailLocalError,match='Gmail-Authorize.cmd'):
        gmail_local.service(s)


def test_sheets_oauth_missing_token(tmp_path):
    s=Settings(google_sheets_oauth_file=str(tmp_path/'missing.json'),google_drive_folder_id='folder',google_sheet_id='sheet')
    with pytest.raises(sheets.SheetsConfigurationError,match='Google-Sheets-Authorize.cmd'):
        sheets.validate_configuration(s)


def test_legacy_import(tmp_path):
    old=tmp_path/'old.env';new=tmp_path/'new.env'
    old.write_text('GMAIL_TOKEN_FILE=credentials/gmail_token.json\nGMAIL_MAILBOX=test@example.test\nGMAIL_LABEL_ID=Label_123\n')
    keys=import_config(old,new)
    assert 'GMAIL_AUTHORIZED_USER_FILE' in keys and 'GMAIL_TEST_EMAIL' in keys
    assert 'test@example.test' in new.read_text()
    assert str(tmp_path/'credentials/gmail_token.json') in new.read_text()


def google_mocks(monkeypatch):
    creds=Mock();creds.granted_scopes=None
    factory=Mock(return_value=creds);builder=Mock(side_effect=lambda name,*args,**kwargs:name)
    for name in ['google','google.oauth2','google.auth','google.auth.transport','googleapiclient']:
        mod=ModuleType(name);mod.__path__=[];monkeypatch.setitem(sys.modules,name,mod)
    for name,attrs in [('google.oauth2.credentials',{'Credentials':SimpleNamespace(from_authorized_user_info=factory)}),('google.auth.transport.requests',{'Request':lambda:object()}),('googleapiclient.discovery',{'build':builder})]:
        mod=ModuleType(name);mod.__dict__.update(attrs);monkeypatch.setitem(sys.modules,name,mod)
    return creds,factory,builder


def test_sheets_separate_oauth_refresh(tmp_path,monkeypatch):
    creds,factory,builder=google_mocks(monkeypatch)
    path=tmp_path/'sheets.json';path.write_text(json.dumps({'scopes':[sheets.DRIVE_SCOPE,sheets.SHEETS_SCOPE],'refresh_token':'synthetic'}))
    s=Settings(google_sheets_oauth_file=str(path),google_drive_folder_id='folder',google_sheet_id='sheet')
    assert sheets.build_google_clients(s,read_only=True)==('drive','sheets')
    creds.refresh.assert_called_once();assert builder.call_count==2
    assert set(factory.call_args.args[1])=={sheets.DRIVE_SCOPE,sheets.SHEETS_SCOPE}


def test_sheets_refuses_gmail_grant(tmp_path,monkeypatch):
    _,factory,builder=google_mocks(monkeypatch)
    path=tmp_path/'gmail.json';path.write_text(json.dumps({'scopes':[gmail_local.SCOPE],'refresh_token':'synthetic'}))
    s=Settings(google_sheets_oauth_file=str(path),google_drive_folder_id='folder',google_sheet_id='sheet')
    with pytest.raises(sheets.SheetsConfigurationError,match='different scopes'):
        sheets.build_google_clients(s)
    factory.assert_not_called();builder.assert_not_called()


def test_gmail_refuses_desktop_client_as_token(tmp_path,monkeypatch):
    _,factory,_=google_mocks(monkeypatch)
    path=tmp_path/'client.json';path.write_text('{"installed":{}}')
    s=Settings(gmail_authorized_user_file=str(path),gmail_test_email='test@example.test',gmail_label_id='Label_123')
    with pytest.raises(gmail_local.GmailLocalError,match='Client'):
        gmail_local.service(s)
    factory.assert_not_called()


def test_token_replace_atomic(tmp_path):
    path=tmp_path/'secrets/token.json';save_grant(path,SimpleNamespace(to_json=lambda:'{"synthetic":1}'))
    def broken():raise RuntimeError('synthetic error')
    with pytest.raises(RuntimeError):save_grant(path,SimpleNamespace(to_json=broken))
    assert path.read_text()=='{"synthetic":1}'
    assert list(path.parent.iterdir())==[path]
