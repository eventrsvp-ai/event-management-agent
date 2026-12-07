"""Import existing local integration settings, without displaying secrets or copying databases."""
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import dotenv_values, set_key
import argparse
import shutil
import tempfile
import os

KEYS = ('OPENAI_API_KEY','OPENAI_MODEL','OPENAI_BASE_URL','OPENAI_API_STYLE',
        'GOOGLE_SERVICE_ACCOUNT_FILE','GOOGLE_SHEETS_OAUTH_FILE','GOOGLE_DRIVE_FOLDER_ID','GOOGLE_SHEET_ID',
        'GMAIL_AUTHORIZED_USER_FILE','GMAIL_TEST_EMAIL','GMAIL_LABEL_ID')
PATH_KEYS = {'GOOGLE_SERVICE_ACCOUNT_FILE','GOOGLE_SHEETS_OAUTH_FILE','GMAIL_AUTHORIZED_USER_FILE'}
ROOT=Path(__file__).resolve().parents[2]

def import_config(source: Path, target: Path) -> list[str]:
    source=source.expanduser().resolve(); target=target.resolve()
    if source==target: raise ValueError('Source and destination must differ.')
    if not source.is_file(): raise ValueError('Existing .env not found.')
    src=dotenv_values(source, interpolate=False)
    # Compatibility with Phase 9 names used in older local repositories.
    for current_key, legacy in (("GMAIL_AUTHORIZED_USER_FILE", "GMAIL_TOKEN_FILE"), ("GMAIL_TEST_EMAIL", "GMAIL_MAILBOX")):
        if not src.get(current_key) and src.get(legacy): src[current_key]=src[legacy]
    current=dotenv_values(target, interpolate=False) if target.exists() else {}
    changes={}
    for key in KEYS:
        value=src.get(key)
        if value is None or not value.strip(): continue
        if '\n' in value or '\r' in value or '\x00' in value: raise ValueError('Invalid multiline setting: '+key)
        if key in PATH_KEYS:
            p=Path(value).expanduser()
            if not p.is_absolute(): p=source.parent/p
            value=str(p.resolve())
        if key=='OPENAI_BASE_URL':
            url=urlsplit(value)
            if url.scheme!='https' and not (url.scheme=='http' and url.hostname in {'127.0.0.1','localhost','::1'}):
                raise ValueError('Provider URL must be HTTPS or loopback HTTP.')
            if url.username or url.password or not url.hostname: raise ValueError('Invalid provider URL.')
        changes[key]=value
    # Switching provider must not keep stale settings, or accidentally send its key to another host.
    if 'OPENAI_API_KEY' in changes:
        for key,default in [('OPENAI_BASE_URL',''),('OPENAI_API_STYLE','responses'),('OPENAI_MODEL','')]:
            changes.setdefault(key,default)
    else:
        # Never change the destination provider or model without its matching key.
        for key in ("OPENAI_BASE_URL", "OPENAI_API_STYLE", "OPENAI_MODEL"):
            changes.pop(key, None)
    if not changes:return []
    fd,name=tempfile.mkstemp(prefix='.env-import-',dir=target.parent);os.close(fd)
    tmp=Path(name)
    try:
        if target.exists(): shutil.copyfile(target,tmp)
        for key,value in changes.items():set_key(str(tmp),key,value,quote_mode='always')
        os.replace(tmp,target)
    finally:
        tmp.unlink(missing_ok=True)
    return list(changes)

def main():
    p=argparse.ArgumentParser();p.add_argument('source',nargs='?');a=p.parse_args()
    source=a.source or input('Path to your OLD .env file: ').strip().strip('"')
    if not source: print('No file selected.');return
    try: changed=import_config(Path(source),ROOT/'.env')
    except (ValueError,OSError) as e: print('Import failed:',type(e).__name__);raise SystemExit(1)
    print('Imported setting names only:', ', '.join(changed) if changed else 'none (source values are empty)')
    print('Restart the server and verify live connections under Settings. Database was not imported.')
if __name__=='__main__':main()
