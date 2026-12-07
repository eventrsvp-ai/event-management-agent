"""Configure only the Gemini integration locally; no network or key logging."""
from getpass import getpass
import os
from pathlib import Path
from dotenv import dotenv_values
from app.web.local_config import ROOT
from app.web.setup_connections import PROVIDERS, write_values


def configure_gemini(path: Path, key: str, model: str = PROVIDERS['3'][3]) -> None:
    key, model = key.strip(), model.strip()
    if not key or any(c.isspace() for c in key):
        raise ValueError('Enter a nonempty API key without spaces.')
    if not model.startswith('gemini-') or any(c.isspace() for c in model):
        raise ValueError('Enter a Gemini model identifier, such as gemini-3.5-flash-lite.')
    _, base, style, _ = PROVIDERS['3']
    if not path.exists():
        path.write_text((ROOT / '.env.example').read_text(encoding='utf-8'), encoding='utf-8')
    current = dotenv_values(path, interpolate=False)
    values = dict(OPENAI_API_KEY=key, OPENAI_MODEL=model, OPENAI_BASE_URL=base, OPENAI_API_STYLE=style)
    for name, default in {'DATABASE_PATH':'data/event_agent.db', 'API_BASE_URL':'http://127.0.0.1:8000'}.items():
        if not current.get(name): values[name] = default
    write_values(path, values)


def main() -> int:
    print('EventRSVP AI | Gemini setup')
    print('Get an API key at https://aistudio.google.com/apikey')
    default = PROVIDERS['3'][3]
    model = input(f'Gemini model [{default}]: ').strip() or default
    key = getpass('Paste your Gemini API key (hidden input): ')
    try:
        configure_gemini(ROOT / '.env', key, model)
    except (ValueError, OSError) as exc:
        print('Configuration not saved:', type(exc).__name__)
        return 1
    print('Gemini settings saved. Your key has not been printed or tested.')
    if any(os.environ.get(k) for k in ('OPENAI_API_KEY','OPENAI_MODEL','OPENAI_BASE_URL','OPENAI_API_STYLE')):
        print('Warning: existing shell environment variables may override .env. Clear those overrides before starting the app.')
    print('Restart Start-EventRSVP.cmd; then check the AI connection and accuracy in Settings.')
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print('\nSetup cancelled.'); raise SystemExit(1)
