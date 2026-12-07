"""Interactive desktop OAuth for separate Gmail and Sheets grants.
No credential or token is printed. Existing tokens survive failed authorizations.
"""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import tempfile
from app.config import load_settings
from app.sheets import DRIVE_SCOPE, SHEETS_SCOPE, _sheet_metadata
from app.web.gmail_local import SCOPE
from app.web.setup_connections import write_values
from app.web.local_config import ROOT


class SetupError(ValueError):
    pass


def save_grant(path: Path, credentials) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix='.oauth-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(credentials.to_json())
        os.replace(filename, path)
    finally:
        Path(filename).unlink(missing_ok=True)


def authorize(mode: str, client: Path, settings) -> None:
    if not client.is_file():
        raise SetupError('OAuth desktop client JSON not found. Select your downloaded credentials.json.')
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    scopes = [SCOPE] if mode == 'gmail' else [DRIVE_SCOPE, SHEETS_SCOPE]
    dest = Path(settings.gmail_authorized_user_file if mode == 'gmail' else settings.google_sheets_oauth_file).expanduser()
    if str(dest) == '.': raise SetupError('Token destination is not configured in .env.')
    if dest.resolve() == client.resolve(): raise SetupError('OAuth token and client file must be different.')
    if dest.exists() and input('Replace existing token only after successful new authorization? [y/N]: ').strip().lower() != 'y':
        print('Cancelled; existing token preserved.'); return
    if mode == 'gmail' and not settings.gmail_test_email: raise SetupError('Test mailbox missing in .env.')
    print('Google login will open. Select the approved account; read the requested permissions.')
    kwargs = {'access_type': 'offline', 'prompt': 'consent', 'include_granted_scopes': 'false'}
    if settings.gmail_test_email: kwargs['login_hint'] = settings.gmail_test_email
    credentials = InstalledAppFlow.from_client_secrets_file(str(client), scopes).run_local_server(port=0, **kwargs)
    if set(credentials.granted_scopes or credentials.scopes or []) != set(scopes) or not credentials.refresh_token:
        raise SetupError('Expected permissions or refresh token missing. No token saved.')
    if mode == 'gmail':
        service = build('gmail', 'v1', credentials=credentials, cache_discovery=False)
        profile = service.users().getProfile(userId='me').execute()
        if profile.get('emailAddress','').casefold() != settings.gmail_test_email.casefold():
            raise SetupError('Wrong Gmail account. No token saved.')
        labels = [label for label in service.users().labels().list(userId='me').execute().get('labels',[]) if label.get('type') == 'user']
        selected = next((label for label in labels if label.get('id') == settings.gmail_label_id), None)
        if not selected:
            if not labels: raise SetupError('Create a custom event label in Gmail first. No token saved.')
            print('Select the approved event label:')
            for i, label in enumerate(labels,1): print(f"{i}. {label['name']}")
            number = input('Label number: ').strip()
            if not number.isdigit() or not 1 <= int(number) <= len(labels): raise SetupError('Invalid label selection. No token saved.')
            selected = labels[int(number)-1]
            write_values(ROOT/'.env', {'GMAIL_LABEL_ID': selected['id']})
        save_grant(dest, credentials)
        print('Gmail read-only authorization verified and saved. Event label:',selected['name'])
    else:
        if not settings.google_drive_folder_id or not settings.google_sheet_id:
            raise SetupError('Drive folder and Sheets IDs are missing.')
        drive = build('drive','v3',credentials=credentials,cache_discovery=False)
        sheet = build('sheets','v4',credentials=credentials,cache_discovery=False)
        title, tab = _sheet_metadata(drive,sheet,settings)
        save_grant(dest,credentials)
        print('Sheets / Drive access verified and saved:', title, '/', tab['title'])
        print('No spreadsheet data was written.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['gmail','sheets']);parser.add_argument('--client',default='credentials/credentials.json'); args=parser.parse_args()
    try:
        authorize(args.mode,Path(args.client).expanduser(),load_settings())
    except (KeyboardInterrupt,EOFError):
        print('Cancelled.');return 1
    except Exception as exc:
        # Never print upstream errors that may contain OAuth URLs or tokens.
        if isinstance(exc,SetupError): print('Setup:',str(exc))
        else:
            status=getattr(getattr(exc,'resp',None),'status',None)
            print('Authorization failed:',type(exc).__name__,f'HTTP {status}' if status else '')
            print('Verify Google Cloud API enablement, OAuth test user, requested scopes and network. Existing tokens are preserved.')
        return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
