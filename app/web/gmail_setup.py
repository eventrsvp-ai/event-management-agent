"""Explicit local desktop OAuth setup; run from terminal with a test account only."""
import argparse, os
from pathlib import Path
from app.web.gmail_local import SCOPE
from app.config import load_settings

def main():
    p=argparse.ArgumentParser();p.add_argument('--client',required=True);args=p.parse_args()
    s=load_settings()
    if not s.gmail_test_email or not s.gmail_authorized_user_file: p.error('Set GMAIL_TEST_EMAIL and GMAIL_AUTHORIZED_USER_FILE in .env')
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    dest=Path(s.gmail_authorized_user_file).expanduser()
    if dest.exists(): p.error('Token already exists; review and remove it manually before replacing.')
    credentials=InstalledAppFlow.from_client_secrets_file(args.client,[SCOPE]).run_local_server(port=0,access_type='offline',prompt='consent',login_hint=s.gmail_test_email)
    if set(credentials.granted_scopes or credentials.scopes or [])!={SCOPE}:p.error('Unexpected scopes; token not saved.')
    svc=build('gmail','v1',credentials=credentials,cache_discovery=False)
    profile=svc.users().getProfile(userId='me').execute()
    if profile.get('emailAddress','').casefold()!=s.gmail_test_email.casefold():p.error('Wrong mailbox; token not saved.')
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(credentials.to_json())
    print('Read-only token saved. Custom event labels:')
    for label in svc.users().labels().list(userId='me').execute().get('labels',[]):
        if label.get('type')=='user':print(label['id'],label['name'])
if __name__=='__main__':main()
