# Tədbir İdarəetmə Agenti (Event Management Agent)

Bir tədbirə dəvət olunmuş təşkilatların e-poçt cavablarını AI ilə analiz edən
sistem. Təşkilat iştirakı təsdiqlədikdə nümayəndələrin adı, soyadı,
təşkilatı, vəzifəsi və məktubda açıq yazılmış digər məlumatlar çıxarılır;
imtina etdikdə imtina (səbəbi yazılıbsa, səbəbi ilə) qeydə alınır. Nəticələrin
yekun təyinatı Google Drive-dakı müəyyən qovluqda saxlanan Google Sheets
cədvəlidir (hələ hazır deyil).

> **Cari vəziyyət (2026-11-27):** Phase 0–3 tamamlanıb. Phase 4 (AI Email
> Analyzer) həyata keçirilib və layihə sahibinin yekun qəbulunu gözləyir.
> Sprint 1 təməli (FastAPI API + Streamlit Home səhifəsi) həyata keçirilib və
> lokal yoxlanılıb, sahibin baxışını gözləyir. Phase 5 və sonrakılar başlanmayıb.
> Ətraflı: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## 1. Hazırkı imkanlar

| İmkan | Vəziyyət |
|-------|----------|
| SQLite bazası: 6 cədvəl, dəyişdirilə bilməyən tarixçə, təşkilatların idxalı | ✅ hazırdır, test olunub |
| AI Email Analyzer: bir məktubu OpenAI ilə analiz edir, **yalnız təklif** qaytarır | 🟡 hazırdır, saxta müştəri ilə test olunub; **real API ilə yoxlanılmayıb** |
| HTTP API (FastAPI) + Swagger | ✅ hazırdır, test olunub |
| Streamlit: Ana səhifə, Təşkilatlar, Demo e-poçtlar, Sistem haqqında | ✅ hazırdır, test olunub (desktop və mobil) |
| Məktubların avtomatik emalı (uyğunlaşdırma, dublikatlar, düzəlişlər, bazaya yazma) | ❌ Phase 5 |
| Google Drive / Sheets | ❌ Phase 6 |
| Tam panel və əl ilə yoxlama | ❌ Phase 7 |
| Gmail | ❌ Phase 9 |
| İstifadəçi girişi (Login / Sign Up) | ❌ tələb olunmur; sistem yalnız lokaldır |

10 demo məktub **sintetikdir**: API və interfeys onları göstərir, lakin heç
biri emal edilmir və bazaya yazılmır.

## 2. Texnologiyalar

| Komponent | Versiya |
|-----------|---------|
| Python | 3.13 |
| Frontend | Streamlit 1.67.0 |
| Backend API | FastAPI 0.165.0, Uvicorn 0.54.0 |
| HTTP müştəri | HTTPX 0.29.0 |
| Verilənlər bazası | SQLite (Python `sqlite3`, ORM yoxdur) |
| AI | OpenAI Python SDK 3.60.0 (Responses API, strict Structured Outputs) |
| Konfiqurasiya | python-dotenv 1.2.4 |
| Testlər | pytest 9.2.0 |

## 3. Arxitektura

```
Brauzer ─► Streamlit (127.0.0.1:8501)  — Ana səhifə, Təşkilatlar, Demo e-poçtlar, Sistem haqqında
              │ HTTP (API_BASE_URL)
              ▼
          FastAPI (127.0.0.1:8000, /api/v1, /docs, /redoc)
            │                  │                     │
            ▼                  ▼                     ▼
      SQLite (app/db.py)   demo emails.json    AI Analyzer (app/analyzer.py) ─► OpenAI
      təşkilatlar          yalnız oxuma         yalnız təklif, bazaya yazmır
```

Planlaşdırılan (hələ yoxdur): Phase 5 emal axını (`app/agent.py`), Phase 6
Google Sheets (`app/sheets.py`), Phase 9 Gmail. Ətraflı:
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
│   ├── api/                # FastAPI: main.py, dependencies.py, routes/, schemas/
│   └── ui/                 # Streamlit: api_client.py, components/, pages/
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
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Yalnız real AI analizi üçün. Layihənin açarı hələ verilməyib |
| `DATABASE_PATH` | SQLite faylı (default `data/event_agent.db`) |
| `API_BASE_URL` | Streamlit-in müraciət etdiyi API (default `http://127.0.0.1:8000`) |
| `GOOGLE_SERVICE_ACCOUNT_FILE`, `GOOGLE_SHEET_ID` | Phase 6 üçün |

OpenAI açarı **lazım deyil**: Ana səhifə, health, təşkilatlar, demo
məktublar, Swagger və bütün testlər üçün. `.env` commit edilmir.

## 7. Bazanın hazırlanması

```powershell
.venv\Scripts\python.exe -m app.bootstrap
```

Sxemi yaradır və 7 demo təşkilatı idxal edir. Təkrar işə salmaq təhlükəsizdir
(ikinci dəfə: `0 əlavə edildi, 7 dəyişməz qaldı`). Məktubları bazaya yazmır.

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

## 10. Testlər

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Son nəticə (2026-11-27): **334 passed, 9 skipped**. Bütün testlər oflayndır.

| Fayl | Nə yoxlanılır | Say |
|------|---------------|-----|
| `test_config.py`, `test_app_startup.py` | Konfiqurasiya, interfeysin başlanğıcı | 5 + 1 |
| `test_demo_dataset.py` | Demo dəstin bütövlüyü | 38 |
| `test_db.py` | SQLite qatı | 84 |
| `test_analyzer.py` | Analyzer (saxta OpenAI müştərisi) | 138 + 9 live |
| `test_api.py`, `test_api_organizations.py`, `test_api_demo.py`, `test_api_analyzer.py` | API endpoint-ləri, Swagger, xətalar | 7 + 7 + 5 + 30 |
| `test_bootstrap.py` | Bazanın hazırlanması | 5 |
| `test_ui.py` | Səhifələr, naviqasiya, API müştərisi | 14 |

9 "skipped" — real OpenAI testləri; yalnız `RUN_LIVE_OPENAI_TESTS=1` və
açar/model təyin edildikdə işləyir. Onlar atlanıbsa, real API yoxlanılmayıb.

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
- **10 demo məktub** `data/demo/emails.json`-da JSON fixture olaraq qalır: API və interfeys onları göstərir, lakin **avtomatik emal edilmir** və bazaya yazılmır.
- **`data/demo/expected_results.json` yalnız testlər üçündür** (etalon); API və interfeysdə göstərilmir.
- **`POST /api/v1/analyze`** göndərilən **bir** məktubu analiz edir və təklifi qaytarır; **nəticəni saxlamır**, təşkilatı uyğunlaşdırmır, dublikat yoxlamır.
- **Real OpenAI inteqrasiyası yoxlanılmayıb**: layihənin API açarı yoxdur; sxemin real API tərəfindən qəbulu və modelin dəqiqliyi naməlumdur.
- **Swagger UI və ReDoc** öz JavaScript/CSS fayllarını internetdəki CDN-dən yükləyir — **internet bağlantısı tələb olunur** (`/openapi.json` internetsiz də işləyir).
- **API və Streamlit yalnız `127.0.0.1`-ə (localhost) bağlanır** — yalnız lokal inkişaf üçün.
- **Autentifikasiya (Login / Sign Up) həyata keçirilməyib.** Sistemi lokal kompüterdən kənara açmazdan əvvəl autentifikasiya layihələndirilməli və təsdiqlənməlidir.
- Google Drive / Sheets, Gmail və tam panel hələ yoxdur.

## 13. Məxfilik və təhlükəsizlik

- Açarlar yalnız `.env`-də; `.env`, `credentials/` və baza faylları Git-ə düşmür.
- OpenAI açarı interfeysə ötürülmür; API xətalarında texniki detallar göstərilmir.
- Məktub məzmunu etibarsız məlumatdır; interfeysdə adi mətn kimi göstərilir.
- OpenAI sorğuları `store=False` ilə göndərilir; bu, OpenAI-nin heç nə saxlamamasına zəmanət vermir (sui-istifadə monitorinqi jurnalları 30 günə qədər). Ətraflı: ARCHITECTURE §9a.

## 14. Sənədlər

| Sənəd | Məzmun |
|-------|--------|
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | İcra statusu (yeganə mənbə) |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Tələblər |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arxitektura, AI sxemi (§5.1), API və frontend (§9b) |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Qərarlar A1–A9, D1–D12 |
| [docs/API.md](docs/API.md) | Endpoint-lərin təsviri |
| [docs/SPRINT_1_FOUNDATION.md](docs/SPRINT_1_FOUNDATION.md) | Sprint 1 tələbləri və nəticələri |
| [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | UI dizayn sistemi: rənglər, komponentlər, səhifə şablonu |
| [docs/TEAM_WORKFLOW.md](docs/TEAM_WORKFLOW.md) | Branch, commit, PR qaydaları |

Phase 4-dən sonrakı yol xəritəsi və komanda rollarının bölgüsü komanda ilə
birlikdə sonra hazırlanacaq.

### Demo məktubların emalı (Phase 5 / P5.13)

Layihənin əsas qovluğunda əvvəlcə demo təşkilatlarını bazaya yükləyin, sonra məktubları emal edin:

```powershell
.\.venv\Scripts\python.exe -m app.bootstrap
.\.venv\Scripts\python.exe -m app.process_demo
```

Komanda `data/demo/emails.json` faylını provider-in `received_at` vaxtına görə sıralayır. Azərbaycan dilində emal statuslarını, dublikatları və əl ilə yoxlanılacaq nəticələrin sayını göstərir. Təkrar icra yeni məktub və ya cavab versiyası yaratmır; uğursuz məktubların yenidən emalı ayrıca P5.12 mexanizminə aiddir. OpenAI açarı və modeli konfiqurasiya edilməyibsə analiz tələb edən yeni məktublar `FAILED` statusu alır; saxta AI nəticəsi yaradılmır. Komanda real emal zamanı `expected_results.json` faylını oxumur. Çıxış kodları: `0` — icra tamamlandı, `1` — `FAILED` məktub var, `2` — ilkin hazırlıq və ya giriş xətası.
