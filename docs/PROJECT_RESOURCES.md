# Project Resources and Shared Configuration

This file is the source of truth for shared, non-sensitive external resource
identifiers and integration conventions. AI coding assistants must inspect it
before asking the Project Lead for configuration. Values marked **PENDING** are
not known; do not guess, search secrets, or substitute mock IDs.

## Google Drive and Sheets

| Resource | Shared value | Configuration name | Status / notes |
|---|---|---|---|
| Designated Drive folder | **PENDING — Project Lead to supply** | `GOOGLE_DRIVE_FOLDER_ID` | Must be the parent folder containing the designated spreadsheet. |
| Designated Google spreadsheet | **PENDING — Project Lead to supply** | `GOOGLE_SHEET_ID` | Must be accessible to the project service account and be in the designated folder. |
| Response worksheet name | **PENDING — confirm actual tab name** | Not separately configurable | The current implementation selects the first worksheet by tab index. The real tab name must be recorded after the Project Lead identifies the spreadsheet; mock fixture name `Responses` is not a project value. |
| Worksheet selection rule | First worksheet by ascending tab index | Implemented in `app/sheets.py` | Connection preflight and sync use the same selection rule. |
| Header / managed range | Columns A:V, exactly as mapped below | `app.sheets.HEADERS` | Existing nonempty sheets must have this exact header row. |

The Drive folder ID and spreadsheet ID are shared project identifiers, not
credentials. Until supplied, the matching entries in each developer's `.env`
remain blank. The IDs belong in this registry once confirmed; never put a real
service-account key or other secret in this file.

### Worksheet column mapping

| Column | Exact header | Project meaning |
|---|---|---|
| A | Təşkilat ID | Stable organization ID; synchronization key. |
| B | Təşkilat | Organization name. |
| C | Dəvət olunan e-poçt | Invited contact email. |
| D | Status | Current response status, rendered in Azerbaijani. |
| E | İmtina səbəbi | Rejection reason, if present. |
| F | Əlaqə şəxsi | Contact person name. |
| G | Əlaqə şəxsi vəzifəsi | Contact person position. |
| H | Telefon | Contact phone. |
| I | Əlaqə e-poçtu | Contact email. |
| J | Nümayəndə 1 ad | Representative 1 first name. |
| K | Nümayəndə 1 soyad | Representative 1 last name. |
| L | Nümayəndə 1 vəzifə | Representative 1 position. |
| M | Nümayəndə 1 e-poçt | Representative 1 email. |
| N | Nümayəndə 2 ad | Representative 2 first name. |
| O | Nümayəndə 2 soyad | Representative 2 last name. |
| P | Nümayəndə 2 vəzifə | Representative 2 position. |
| Q | Nümayəndə 2 e-poçt | Representative 2 email. |
| R | Əl ilə yoxlama | Whether manual review is required. |
| S | Yoxlama səbəbləri | Human-readable review reasons. |
| T | Çatışmayan sahələr | Missing fields. |
| U | Son məktub tarixi | Source response email received date. |
| V | Son sinxronizasiya | Sync timestamp. |

The sheet holds one current row per organization with a stored response, keyed
by column A. SQLite retains the immutable history. Sync owns A:V; under approved
decision D7, SQLite values replace manual edits inside those columns. Unknown
rows and columns outside A:V are preserved. No sheet is created automatically.

## Other shared integration identifiers

| Integration setting | Shared value | Status / notes |
|---|---|---|
| OpenAI model identifier | **PENDING — configure only when selected by the Project Lead** | `OPENAI_MODEL` has no application default. It is non-secret, but is kept in each local `.env` unless the Project Lead establishes a shared value. Real OpenAI behavior or accuracy is not thereby verified. |
| Google Drive API | v3 | Implemented in `app/sheets.py`. |
| Google Sheets API | v4 | Implemented in `app/sheets.py`. |
| Drive metadata scope | `https://www.googleapis.com/auth/drive.metadata.readonly` | Used for folder/spreadsheet metadata validation. |
| Sheets preflight scope | `https://www.googleapis.com/auth/spreadsheets.readonly` | Read-only connection and worksheet check. |
| Sheets sync scope | `https://www.googleapis.com/auth/spreadsheets` | Used only by the explicit synchronization operation. |
| Gmail account / mailbox / label IDs | None registered | Gmail integration is not implemented; do not invent resource identifiers. |

## Local-only settings and secrets

Each developer copies `.env.example` to their own ignored `.env`. These values
are machine-specific and must not be committed:

| Variable | Local use | Default in `app/config.py` |
|---|---|---|
| `GOOGLE_SERVICE_ACCOUNT_FILE` | Absolute or local path to that developer's protected Service Account JSON file. Never share or commit the file or its contents. | Empty; must be explicitly supplied for Google checks. |
| `OPENAI_API_KEY` | Secret API key for live model requests. | Empty. |
| `OPENAI_MODEL` | Model name selected for that local environment. | Empty. |
| `DATABASE_PATH` | Local SQLite database path. | `data/event_agent.db`. |
| `API_BASE_URL` | Local Streamlit-to-FastAPI URL. | `http://127.0.0.1:8000`. |
| `GOOGLE_DRIVE_FOLDER_ID` | Local copy of the shared folder ID once known. | Empty. |
| `GOOGLE_SHEET_ID` | Local copy of the shared spreadsheet ID once known. | Empty. |

`app/config.py` is the configuration implementation; do not introduce a second
configuration system for these values. `.env.example` lists the full set of
application configuration variables and contains no real credentials or
resource IDs.

## Secret-safe configuration checks

Assistants may report whether required values are present without revealing
them. For example, inspect the process environment and local `.env` while
printing only variable names and presence state:

```python
import os
from dotenv import dotenv_values

local_values = dotenv_values(".env")
for name in (
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    "GOOGLE_DRIVE_FOLDER_ID",
    "GOOGLE_SHEET_ID",
):
    present = bool(os.getenv(name) or local_values.get(name))
    print(f"{name}: {'set' if present else 'missing'}")
```

Never print the values, `.env` contents, credential-file contents, or secret
fields in `Settings`. A real Google test still requires the local credential
path and both registered resource IDs; until then, use mocks and report live
Google integration as **NOT VERIFIED — credentials and resource identifiers
not provided**.
