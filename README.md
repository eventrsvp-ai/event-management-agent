> **Gemini Edition:** Windows: run `Setup-Gemini.cmd`, enter your own Gemini API key, then run `Start-EventRSVP.cmd`. See [Gemini setup](docs/GEMINI_EDITION.md).

> **Local Verified Edition:** For the updated web workspace, run `Setup-Connections.cmd` (optional integrations), then `Start-EventRSVP.cmd`. See [Verified Edition](docs/VERIFIED_EDITION.md) for setup, real verification results and remaining limitations. Earlier phase reports describe previous versions.

> **Final Edition — local candidate (2026-12-07):** Run `Start-EventRSVP.cmd` and open http://127.0.0.1:8501/. New web interface, light/dark, onboarding, isolated offline walkthrough, proposed SQLite v3 migration, optional Gmail read-only adapter and live synthetic AI evaluation. See [Final Edition guide](docs/FINAL_EDITION.md) for exact configuration, tested scope, migration and blockers. The historical README below describes the original team branch; it is not a claim of new live verification. No GitHub changes were pushed.

> **Studio Edition:** Lokal landing page və yenilənmiş iş sahəsi üçün `Start-EventRSVP.cmd` faylını başladın. Dəyişikliklər, yoxlanılmış MVP tələbləri və məhdudiyyətlər: [docs/STUDIO_EDITION.md](docs/STUDIO_EDITION.md).

# EventRSVP AI — Soft Edition

Soft Edition: ölçülü pastel rənglər, vahid yumşaq SVG ikonlar, açıq sidebar və responsiv görünüş. Mövcud backend funksiyaları qorunub. Yeni məhsul təqdimat səhifəsi: `http://127.0.0.1:8501/`. İş sahəsi: `/workspace/`. Windows-da `Start-EventRSVP.cmd` ilə başladın. Bu buraxılış lokal MVP-dir; giriş sistemi və canlı Gmail inteqrasiyası əlavə edilməyib.

# Tədbir İdarəetmə Agenti (Event Management Agent)

Bir tədbirə dəvət olunmuş təşkilatların e-poçt cavablarını AI ilə analiz edən
sistem. Təşkilat iştirakı təsdiqlədikdə nümayəndələrin adı, soyadı,
təşkilatı, vəzifəsi və məktubda açıq yazılmış digər məlumatlar çıxarılır;
imtina etdikdə imtina (səbəbi yazılıbsa, səbəbi ilə) qeydə alınır. Nəticələrin
yekun təyinatı Google Drive-dakı müəyyən qovluqda saxlanan Google Sheets
cədvəlidir; Phase 6 real Google bağlantısı və yeddi təşkilatın ilkin sinxronizasiyası 2026-12-04 tarixində uğurla yoxlanılıb.

> **Cari vəziyyət (2026-12-04):** Phase 5 qəbul edilib (PR #59), Phase 6 real
> Google preflight və təsdiqlənmiş yeddi təşkilatın sinxronizasiyası ilə qəbul
> edilib (PR #60 merged). Project Lead Phase 7 implementasiyasına start verib;
> Yunis Issues #36–#42 üzrə təsdiqlənmiş dizayn əsasında başlaya bilər. Ətraflı:
> [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## 1. Hazırkı imkanlar

| İmkan | Vəziyyət |
|-------|----------|
| SQLite bazası: 7 cədvəl (sxem v2), dəyişdirilə bilməyən tarixçə, təşkilatların idxalı | ✅ hazırdır, test olunub |
| AI Email Analyzer: bir məktubu OpenAI ilə analiz edir, **yalnız təklif** qaytarır | 🟡 hazırdır, saxta müştəri ilə test olunub; **real API ilə yoxlanılmayıb** |
| HTTP API (FastAPI) + Swagger | ✅ hazırdır, test olunub |
| Streamlit: Ana səhifə, Təşkilatlar, Demo e-poçtlar, Emal vəziyyəti, Yoxlama növbəsi, Sistem haqqında | ✅ API vasitəsilə |
| Demo e-poçtların emalı (uyğunlaşdırma, dublikatlar, düzəlişlər, tarixçə) | ✅ Phase 5 CLI və SQLite axını tətbiq edilib; P5.18 texniki yoxlamaları tamamlanıb |
| Google Drive / Sheets | ✅ Real Google bağlantısı və 7 təşkilatın sinxronizasiyası yoxlanılıb; Phase 6 PR #60 `main`-ə merge edilib |
| Panel (filtrlər, CSV), məktub qutusu, əl ilə təsdiq, düzəliş, uyğunlaşdırma | ✅ Phase 7 (PR #63) `main`-də; imtina səbəbi sütunu və axtarışı əlavə edilib |
| 200 dəvətlik CSV siyahısı və interfeysdən yükləmə (MVP tələbi 1) | ✅ `data/demo/invitations_200.csv`, «Təşkilatlar» səhifəsi, `python -m app.bootstrap --csv …` |
| Demo qutusunun interfeysdən oxunması və emalı (MVP tələbi 2) | ✅ «Emal vəziyyəti» → «Demo qutusunu oxu və emal et» |
| Bir prosesdə yerləşdirmə (Streamlit Community Cloud) | ✅ `EMBEDDED_API=1`; ətraflı: [docs/MVP_COMPLETION.md](docs/MVP_COMPLETION.md) |
| Gmail | 🟡 Phase 9 PR #66 (Project Lead təsdiqini gözləyir) |
| İstifadəçi girişi (Login / Sign Up) | ❌ tələb olunmur; sistem yalnız lokaldır |

10 demo məktub sintetikdir. API və interfeys mənbə məktublarını göstərir;
`python -m app.process_demo` isə onları real Phase 5 axınından keçirib SQLite-a
yazır. `expected_results.json` yalnız test oracle-ıdır və emal zamanı oxunmur.

## 2. Texnologiyalar

| Komponent | Versiya |
|-----------|---------|
| Python | 3.13 |
| Frontend | Streamlit 1.67.0 |
| Backend API | FastAPI 0.165.0, Uvicorn 0.54.0 |
| HTTP müştəri | HTTPX 0.29.0 |
| Verilənlər bazası | SQLite (Python `sqlite3`, ORM yoxdur) |
| AI | OpenAI Python SDK 3.60.0 (Responses API, strict Structured Outputs) |
| Google | google-auth 2.63.2, google-api-python-client 2.202.0 (Phase 6) |
| Konfiqurasiya | python-dotenv 1.2.4 |
| Testlər | pytest 9.2.0 |

## 3. Arxitektura

```
Brauzer ─► Streamlit (127.0.0.1:8501)  — 6 read-only pages
              │ HTTP (API_BASE_URL)
              ▼
          FastAPI (127.0.0.1:8000, /api/v1, /docs, /redoc)
            │                  │                     │
            ▼                  ▼                     ▼
      SQLite (app/db.py)   demo emails.json    AI Analyzer (app/analyzer.py) ─► OpenAI
      read models          source fixture      proposal only; no DB writes

python -m app.process_demo ─► Phase 5 pipeline ─► SQLite
python -m app.sync_sheets  ─► current response rows ─► Google Drive/Sheets
```

Tətbiq edilmiş: Phase 5 emal axını (`app/agent/`), demo CLI, Phase 6 Google
Sheets service-account sync CLI (`app/sheets.py`, `app.sync_sheets`). Real
Google connection and the first seven-row write were verified on 2026-12-04;
credentials remain local and are not committed. Phase 9 Gmail remains planned. Ətraflı:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 4. Qovluq strukturu

```
event-management-agent/
├── app/
│   ├── config.py           # .env parametrləri
│   ├── main.py             # Streamlit giriş nöqtəsi + naviqasiya
│   ├── db.py               # SQLite qatı (Phase 3)
│   ├── analyzer.py         # AI Email Analyzer (Phase 4)
│   ├── bootstrap.py        # bazanın hazırlanması (idempotent)
│   ├── process_demo.py     # demo məktubların Phase 5 emalı
│   ├── sheets.py           # Phase 6 Drive yoxlaması və Sheets upsert xidməti
│   ├── sync_sheets.py      # Phase 6 sinxronizasiya CLI-si
│   ├── agent/              # qəbul, dublikat, uyğunlaşdırma, yoxlama, yeniləmə, tarixçə
│   ├── api/                # FastAPI: main.py, dependencies.py, routes/, schemas/
│   └── ui/                 # Streamlit: API client, components, six pages
├── data/demo/              # 7 təşkilat, 10 sintetik məktub, test üçün gözlənilən nəticələr
├── docs/                   # tələblər, arxitektura, qərarlar, status, API
├── tests/                  # oflayn pytest testləri
├── .streamlit/config.toml  # tema və lokal server parametrləri
├── .github/                # PR və issue şablonları
├── .env.example            # nümunə konfiqurasiya (sirr yoxdur)
└── requirements.txt
```

## 5. Quraşdırma (Windows, PowerShell)

Tələblər: **Python 3.13**, Git, repozitoriyaya giriş (özəldir). Kompüterdə bir
neçə Python varsa, `py` başqa versiyanı seçə bilər — həmişə `py -3.13` yazın.

```powershell
git clone https://github.com/eminsultanov7777/event-management-agent.git
```
```powershell
cd event-management-agent
```
```powershell
py -3.13 -m venv .venv
```
```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```
```powershell
.venv\Scripts\python.exe -m pip check
```

Bütün əmrləri **layihənin kök qovluğundan** işə salın. Virtual mühiti
aktivləşdirmək istəsəniz: `.\.venv\Scripts\Activate.ps1` (skriptlər
bloklanırsa: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`).

## 6. `.env` konfiqurasiyası

```powershell
Copy-Item .env.example .env
```

| Dəyişən | Təyinat |
|---------|---------|
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Real AI analizi üçün; mövcudluğu mühitdən yoxlanılmalıdır |
| `DATABASE_PATH` | SQLite faylı (default `data/event_agent.db`) |
| `API_BASE_URL` | Streamlit-in müraciət etdiyi API (default `http://127.0.0.1:8000`) |
| `GOOGLE_SERVICE_ACCOUNT_FILE`, `GOOGLE_SHEET_ID` | Phase 6 üçün |
| `GOOGLE_DRIVE_FOLDER_ID` | Phase 6-da spreadsheet-in təyin edilmiş qovluqda olduğunu yoxlamaq üçün |

OpenAI açarı Ana səhifə, health, təşkilatlar, demo məktublar, Swagger və
offline testlər üçün lazım deyil. Live analyzer testləri yalnız
`RUN_LIVE_OPENAI_TESTS=1` və açar/model təyin edildikdə işləyir. `.env` commit
edilmir.

Google yoxlaması üçün service-account JSON faylını repozitoriyadan kənarda,
qorunan lokal qovluqda saxlayın. Zərurət olduqda repozitoriyanın kökündəki
`secrets/` qovluğundan istifadə edə bilərsiniz; bu qovluq `.gitignore`-a daxildir.
Faylın məzmununu chat-a göndərməyin və Git-ə əlavə etməyin. `GOOGLE_SERVICE_ACCOUNT_FILE`
yalnız lokal fayl yolunu, `GOOGLE_DRIVE_FOLDER_ID` təyin edilmiş Drive qovluğunu,
`GOOGLE_SHEET_ID` isə spreadsheet-i göstərir. Real yoxlama üçün Project Lead bu
üç dəyər Project Lead-in lokal `.env`-ində konfiqurasiya olunmalıdır. Əvvəlcə
DB-dən asılı olmayan, yalnız oxuyan preflight-i başladın:

```powershell
.venv\Scripts\python.exe -m app.check_sheets
```

Bu əmr hesabı, qovluq/spreadsheet əlçatanlığını, spreadsheet metadata-sını və
ilk worksheet-in başlıq quruluşunu yoxlayır; məlumat yazmır. Sinxronizasiya CLI-si
default olaraq yalnız planı göstərir:

```powershell
.venv\Scripts\python.exe -m app.sync_sheets
```

Önizləmə hər təşkilat üçün ID, ad, INSERT/UPDATE, hədəf sətir və dəyişən
sahələri göstərir; şəxsi əlaqə dəyərlərini göstərmir. Planın fingerprint-ini
ayrıca saxlayın. Təsdiq ayrıca çağırışdır və həmin fingerprint-i tələb edir:

```powershell
.venv\Scripts\python.exe -m app.sync_sheets --confirm-write --expected-fingerprint <preview-fingerprint>
```

Təsdiq zamanı SQLite məlumatı, worksheet məzmunu və hədəf yoxlaması yenidən
hesablanır. Hər hansı fərq varsa yazma dayandırılır və yeni preview tələb olunur.
`--confirm-write` təkbaşına yazmağa icazə vermir.

Əmr cari cavabı olan təşkilatları SQLite-dan oxuyub birinci worksheet-də
upsert edir. D7 üzrə A:V sahəsi tətbiq tərəfindən idarə olunur və növbəti
sinxronizasiyada SQLite dəyərləri həmin sahələrdə manual düzəlişləri əvəz edir.
Yeni sətir əlavə sorğusu avtomatik təkrar edilmir; cavab itərsə növbəti preview
mövcud Organization ID-ni tapır və sətiri yeniləmə kimi planlaşdırır. Qalan
sətirlər/sütunlar silinmir; SQLite tarixçəsi dəyişmir. Yalnız bir
sinxronizasiyanı eyni anda başladın. Real Google preflight və yeddi sətirlik ilk sinxronizasiya 2026-12-04 tarixində
uğurla tamamlanıb. Service Account JSON və `.env` yalnız lokal mühitdə saxlanılır.

## 7. Bazanın hazırlanması

```powershell
.venv\Scripts\python.exe -m app.bootstrap
```

Sxemi yaradır və 7 demo təşkilatı idxal edir. Təkrar işə salmaq təhlükəsizdir
(ikinci dəfə: `0 əlavə edildi, 7 dəyişməz qaldı`). Məktubları bazaya yazmır.
Köhnə (sxem v1) baza varsa, bootstrap onu v2-yə keçirir: yalnız
`manual_resolutions` cədvəli əlavə olunur, mövcud məlumat dəyişmir.

## 8. API-nin işə salınması (1-ci terminal)

```powershell
.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

- API: <http://127.0.0.1:8000>
- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>

Endpoint-lər: [docs/API.md](docs/API.md). Swagger-də istənilən endpoint-i
açıb "Try it out" → "Execute" ilə sınaya bilərsiniz (Swagger və ReDoc
internet bağlantısı tələb edir). OpenAI açarı olmadan `/api/v1/analyze`
düzgün məktub üçün `503 CONFIGURATION_MISSING`, boş və ya çox uzun mətn üçün
isə `400` qaytarır.

## 9. İnterfeysin işə salınması (2-ci terminal)

```powershell
.venv\Scripts\python.exe -m streamlit run app/main.py
```

Brauzerdə <http://127.0.0.1:8501> açılır. API işləmirsə, səhifələr bunu
azərbaycan dilində bildirir. Dayandırmaq üçün: `Ctrl+C`.

**Əl ilə baxış (Phase 7):**

1. **Təşkilatlar** — status sayğacları ("Cavab gözlənilir" daxil), axtarış və
   filtrlər, **"CSV kimi yüklə"** (`tedbir-istirakcilar.csv`).
2. **Emal vəziyyəti** — məktubları vəziyyət, təşkilat və yoxlama səbəbinə görə
   süzün; seçilmiş məktubun mətni və jurnalı.
3. **Yoxlama növbəsi** — elementi seçin, qərar verin (Təsdiqlə / Düzəliş et /
   Təşkilata bağla / Qərar ver), **"Qərarı təsdiq edirəm"** qutusunu işarələyin
   və göndərin. Hər qərar yeni dəyişməz qeyd yaradır; köhnə versiyalar qalır.
   Səhifə açıq ikən məlumat dəyişibsə, qərar yazılmır və səhifəni yeniləmək
   tələb olunur.

Streamlit 8501 portunda işləməlidir: API yazma sorğularını yalnız bu
interfeysdən qəbul edir (ətraflı: [docs/API.md](docs/API.md)).

## 10. Testlər

```powershell
.venv\Scripts\python.exe -m pytest -q
```

P5.18 snapshot (2026-12-03): **821 passed, 9 skipped**. Current combined
Phase 5/6 suite after Phase 6 P2 hardening: **850 passed, 9 skipped** (live
OpenAI tests skipped because live credentials were not configured). See the
[P5.18 report](docs/P5_18_ACCEPTANCE_REPORT.md) and [Phase 6 report](docs/PHASE_6_ACCEPTANCE_REPORT.md)
for exact commands and limits.

| Fayl | Nə yoxlanılır | Say |
|------|---------------|-----|
| Phase 5 | Pipeline, matching, update rules, state transitions, retry, API/UI read models, CLI, E2E fixtures, security | 821 passed; 9 live OpenAI tests skipped |
| Phase 7 | Filtrlər, CSV export, manual review servisi və API, yazma qorunması, UI formaları, E2E (`tests/test_phase7_e2e.py`) | 148 yeni test; tam suite 999 passed, 9 skipped — [Phase 7 hesabatı](docs/PHASE_7_REPORT.md) |
| Live OpenAI | `tests/test_analyzer.py`-də canlı smoke testlər | Yalnız ayrıca aktivləşdirilərsə; uğurlu real sorğu olmadan live yoxlama sayılmır |

Standart yoxlamada `RUN_LIVE_OPENAI_TESTS=0` saxlayın. Test nəticəsini
dəyişdirmədən qeyd edin; fake analyzer ilə E2E testləri real OpenAI nəticəsi
və ya model dəqiqliyi barədə sübut deyil.

## 11. Demo məlumat dəsti

`data/demo/`: 7 uydurma təşkilat, 10 sintetik məktub (azərbaycan, ingilis,
rus). Ssenarilər: təsdiq, bir nümayəndə ilə təsdiq, imtina, prompt-injection
testi, qismən iştirak, qeyri-müəyyən cavab, əlavə məlumat, üç nümayəndə,
düzəliş, dublikat. `expected_results.json` testlər üçün etalondur və API və
interfeysdə göstərilmir. Ətraflı: [data/demo/README.md](data/demo/README.md).

## 12. Vacib qeydlər və məhdudiyyətlər

> ⚠️ **Layihə istehsala (production) hazır deyil.** Bu, yalnız lokal inkişaf
> üçün MVP təməlidir.

- **Demo təşkilatlar** `python -m app.bootstrap` ilə `data/demo/organizations.csv`-dən SQLite bazasına idxal olunur.
- **10 demo məktub** `data/demo/emails.json`-dan `app.process_demo` vasitəsilə emal edilir; API emalı başlatmır. CLI-nin işlədilməsi SQLite-a yazır.
- **`data/demo/expected_results.json` yalnız testlər üçündür** (etalon); API və interfeysdə göstərilmir.
- **`POST /api/v1/analyze`** göndərilən **bir** məktubu analiz edir və təklifi qaytarır; **nəticəni saxlamır**, təşkilatı uyğunlaşdırmır, dublikat yoxlamır.
- **Real OpenAI inteqrasiyası və model dəqiqliyi təsdiqlənməyib.** Fixture və mock testləri bu yoxlamanı əvəz etmir; real uğurlu sorğu qeydə alınmayınca live yoxlama iddiası irəli sürülmür.
- **Swagger UI və ReDoc** öz JavaScript/CSS fayllarını internetdəki CDN-dən yükləyir — **internet bağlantısı tələb olunur** (`/openapi.json` internetsiz də işləyir).
- **API və Streamlit yalnız `127.0.0.1`-ə (localhost) bağlanır** — yalnız lokal inkişaf üçün.
- **Autentifikasiya (Login / Sign Up) həyata keçirilməyib.** Sistemi lokal kompüterdən kənara açmazdan əvvəl autentifikasiya layihələndirilməli və təsdiqlənməlidir.
- Google Drive / Sheets inteqrasiyası 2026-12-04 tarixində real hesabla yoxlanılıb və 7 sətir sinxronizasiya edilib. Gmail Phase 9, tam manual-review paneli isə Phase 7 əhatəsindədir.

## 13. Məxfilik və təhlükəsizlik

- Konfiqurasiya dəyərləri mühit dəyişənləri ilə oxunur; `.env` lokal inkişaf
  üçündür. `.env`, `credentials/`, `secrets/` və baza faylları Git-ə düşməməlidir.
- OpenAI açarı interfeysə ötürülmür; API xətalarında texniki detallar göstərilmir.
- Məktub məzmunu etibarsız məlumatdır; interfeysdə adi mətn kimi göstərilir.
- OpenAI sorğuları `store=False` ilə göndərilir; bu, OpenAI-nin heç nə saxlamamasına zəmanət vermir (sui-istifadə monitorinqi jurnalları 30 günə qədər). Ətraflı: ARCHITECTURE §9a.

## 14. Sənədlər

| Sənəd | Məzmun |
|-------|--------|
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | İcra statusu (yeganə mənbə) |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Tələblər |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arxitektura, AI sxemi (§5.1), API və frontend (§9b) |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Qərarlar A1–A9, D1–D13 və implementasiya qeydləri |
| [docs/API.md](docs/API.md) | Endpoint-lərin təsviri |
| [docs/PHASE_5_WORKFLOW_DESIGN.md](docs/PHASE_5_WORKFLOW_DESIGN.md) | Phase 5-in təsdiqlənmiş axını və tətbiq qeydləri |
| [docs/PHASE_7_MANUAL_REVIEW_DESIGN.md](docs/PHASE_7_MANUAL_REVIEW_DESIGN.md) | Phase 7 əl ilə baxış dizaynı (təsdiqlənib) |
| [docs/PHASE_7_REPORT.md](docs/PHASE_7_REPORT.md) | Phase 7 implementasiya hesabatı |
| [docs/SPRINT_1_FOUNDATION.md](docs/SPRINT_1_FOUNDATION.md) | Sprint 1 tələbləri və nəticələri |
| [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | UI dizayn sistemi: rənglər, komponentlər, səhifə şablonu |
| [docs/TEAM_WORKFLOW.md](docs/TEAM_WORKFLOW.md) | Branch, commit, PR qaydaları |

Phase 5 rəsmi qəbul edilib (PR #59, Issue #25 bağlanıb). Phase 6 real Google
preflight və 7 təşkilatın sinxronizasiyası ilə 2026-12-04 tarixində yoxlanılıb;
PR #60 `main`-ə merge edilib. Phase 7 manual-review dizaynı PR #61-də
təsdiqlənib; Issues #36–#42 `feature/phase-7-dashboard-manual-review`
branch-ında implementasiya olunub və Project Lead yoxlamasını gözləyir.
Phase 8–12 hazırkı əhatəyə daxil deyil.

### Demo məktubların emalı (Phase 5 / P5.13)

Layihənin əsas qovluğunda əvvəlcə demo təşkilatlarını bazaya yükləyin, sonra məktubları emal edin:

```powershell
.\.venv\Scripts\python.exe -m app.bootstrap
.\.venv\Scripts\python.exe -m app.process_demo
```

Komanda `data/demo/emails.json` faylını provider-in `received_at` vaxtına görə sıralayır. Azərbaycan dilində emal statuslarını, dublikatları və əl ilə yoxlanılacaq nəticələrin sayını göstərir. Təkrar icra yeni məktub və ya cavab versiyası yaratmır; uğursuz məktubların yenidən emalı ayrıca P5.12 mexanizminə aiddir. OpenAI açarı və modeli konfiqurasiya edilməyibsə analiz tələb edən yeni məktublar `FAILED` statusu alır; saxta AI nəticəsi yaradılmır. Komanda real emal zamanı `expected_results.json` faylını oxumur. Çıxış kodları: `0` — icra tamamlandı, `1` — `FAILED` məktub var, `2` — ilkin hazırlıq və ya giriş xətası.

## Optional native web workspace

The Professional local workspace is available with `Start-EventRSVP.cmd` (Windows) or `python -m app.web.launch` after installing `requirements-web.txt`. Open `http://127.0.0.1:8501/workspace/`. See [workspace setup, scope and verification](docs/WEB_WORKSPACE_REPORT.md). Existing Streamlit and API launch instructions remain valid; do not run both UIs on port 8501 simultaneously.
