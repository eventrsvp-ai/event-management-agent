"""Local, interactive configuration. Credentials never printed or sent by this tool."""
from getpass import getpass
from pathlib import Path
import os
import tempfile
from dotenv import dotenv_values, set_key
from app.web.local_config import ROOT, import_config

PROVIDERS = {
    '1': ('OpenAI', '', 'responses', 'gpt-4o-mini'),
    '2': ('Groq', 'https://api.groq.com/openai/v1', 'chat_completions', ''),
    '3': ('Gemini', 'https://generativelanguage.googleapis.com/v1beta/', 'gemini_native', 'gemini-3.5-flash-lite'),
}

def write_values(path, changes):
    """Atomic replacement; leave unrelated settings alone."""
    path = Path(path)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.env-setup-')
    os.close(fd)
    tmp = Path(name)
    try:
        if path.exists(): tmp.write_bytes(path.read_bytes())
        for key, value in changes.items():
            if any(c in value for c in '\r\n\0'):
                raise ValueError('Multiline configuration is not supported.')
            set_key(str(tmp), key, value, quote_mode='always')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    path = ROOT / '.env'
    if not path.exists():
        path.write_text((ROOT / '.env.example').read_text(encoding='utf-8'), encoding='utf-8')
    print('EventRSVP AI | Local connection setup. Press Enter to skip optional items.')
    old = input('Import an existing .env (full path, optional): ').strip().strip('"')
    if old:
        try: print('Imported fields:', ', '.join(import_config(Path(old), path)) or 'none')
        except (ValueError, OSError): print('Could not import the selected file. Existing configuration preserved.')
    current = dotenv_values(path, interpolate=False)
    changes = {}
    print('AI provider: 1 OpenAI | 2 Groq | 3 Gemini | Enter keep existing')
    choice = input('Provider: ').strip()
    if choice in PROVIDERS:
        name, base, style, default = PROVIDERS[choice]
        print(f'{name}: use a real key from your approved provider account. No requests are sent during setup.')
        model = input('Model identifier'+(f' [{default}]' if default else '')+': ').strip() or default
        key = getpass('API key (hidden): ').strip()
        if key and model:
            changes.update(OPENAI_API_KEY=key, OPENAI_MODEL=model, OPENAI_BASE_URL=base, OPENAI_API_STYLE=style)
        else: print('AI settings unchanged: both a key and a model are required.')
    elif choice: print('Unknown provider; unchanged.')
    if input('Configure approved Google Sheets account? [y/N]: ').strip().lower() == 'y':
        file = Path(input('Service account JSON path: ').strip().strip('"')).expanduser()
        folder = input('Approved Drive folder ID: ').strip(); sheet = input('Approved spreadsheet ID: ').strip()
        if file.is_file() and folder and sheet:
            import json
            try:
                grant = json.loads(file.read_text(encoding='utf-8'))
                if grant.get('type') != 'service_account' or not grant.get('private_key'): raise ValueError()
                changes.update(GOOGLE_SERVICE_ACCOUNT_FILE=str(file.resolve()), GOOGLE_DRIVE_FOLDER_ID=folder, GOOGLE_SHEET_ID=sheet)
            except (ValueError, OSError): print('Invalid service account file; unchanged.')
        else: print('All three fields are required; unchanged.')
    if input('Configure approved Gmail test mailbox? [y/N]: ').strip().lower() == 'y':
        email = input('Test mailbox address: ').strip(); label = input('Custom event label ID (optional until OAuth setup): ').strip()
        token = input('Authorized-user JSON path [secrets/gmail-authorized-user.json]: ').strip().strip('"') or 'secrets/gmail-authorized-user.json'
        if email and '@' in email:
            changes.update(GMAIL_TEST_EMAIL=email, GMAIL_LABEL_ID=label, GMAIL_AUTHORIZED_USER_FILE=token)
            print('Use Gmail-Authorize.cmd with your approved Desktop OAuth client JSON if a token is not available yet.')
        else: print('Invalid test mailbox; unchanged.')
    for key, value in {'DATABASE_PATH':'data/event_agent.db','API_BASE_URL':'http://127.0.0.1:8000'}.items():
        if not current.get(key): changes[key] = value
    if changes: write_values(path, changes)
    print('Saved local settings. Restart the server and run connection checks in Settings. No keys have been printed.')

if __name__ == '__main__':
    try: main()
    except (KeyboardInterrupt, EOFError): print('\nSetup cancelled.')
