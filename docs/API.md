# API sənədi — Tədbir İdarəetmə Agenti

Lokal HTTP API (FastAPI). Qərar: [DECISIONS.md](DECISIONS.md) D12.
Arxitektura: [ARCHITECTURE.md](ARCHITECTURE.md) §1a, §9b.

| | |
|---|---|
| Əsas ünvan | `http://127.0.0.1:8000` (yalnız lokal) |
| Versiya prefiksi | `/api/v1` |
| Swagger UI | <http://127.0.0.1:8000/docs> |
| ReDoc | <http://127.0.0.1:8000/redoc> |
| OpenAPI JSON | <http://127.0.0.1:8000/openapi.json> |
| Autentifikasiya | **Yoxdur** — yalnız lokal inkişaf üçün (NFR-08) |
| Google Sheets | HTTP endpoint yoxdur; read-only preflight: `python -m app.check_sheets`; plan və açıq təsdiqli yazma: `python -m app.sync_sheets` CLI |

İşə salma (layihənin kök qovluğundan):

```powershell
.venv\Scripts\python.exe -m app.bootstrap
```
```powershell
.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

## Vacib qeydlər

> ⚠️ **İstehsala (production) hazır deyil.** Yalnız lokal inkişaf üçün.

- Server yalnız **`127.0.0.1`** (localhost) ünvanına bağlanır; Streamlit də eyni qaydada.
- Host yoxlaması yalnız `127.0.0.1` və `localhost` dəyərlərinə icazə verir; digər `Host` başlıqları rədd edilir.
- **Autentifikasiya yoxdur** (Login / Sign Up həyata keçirilməyib). Lokal kompüterdən kənara açmazdan əvvəl autentifikasiya layihələndirilməli və təsdiqlənməlidir.
- **Təşkilatlar** `python -m app.bootstrap` ilə `data/demo/organizations.csv`-dən SQLite-a idxal olunur; təşkilat endpoint-ləri bazadan oxuyur.
- **10 demo məktub** `data/demo/emails.json`-da mənbə fixture-larıdır. Emal yalnız `python -m app.process_demo` CLI-si ilə başladılır; API emal başlatmır. Demo siyahısındakı `processed` demo məktublarından biri üçün avtomatik `STATE_CHANGE` qeydlərindən başqa emal jurnalı addımının bazada olduğunu göstərir.
- Emal nəticələri, saxlanmış məktublar və baxış növbəsi oxuma endpoint-ləri ilə göstərilir. Phase 7-dən sonra yeganə yazma endpoint-ləri `/api/v1/review/...` əl ilə baxış qərarlarıdır (aşağıda). Onlar yalnız yeni dəyişməz qeyd əlavə edir; köhnə versiyalar dəyişmir və silinmir.
- Google Sheets sinxronizasiyası bu HTTP API-nin endpoint-i deyil. `app.check_sheets` credential faylını, Drive folder-i, spreadsheet metadata-sını və worksheet başlığını oxumaqla yoxlayır, DB-dən istifadə etmir və heç nə yazmır. `app.sync_sheets` default olaraq təşkilat ID/adını, insert/update əməliyyatını, hədəf sətri, dəyişən sütun adlarını və plan fingerprint-ini göstərir; şəxsi əlaqə dəyərləri göstərilmir. Yazma yalnız ayrı çağırışda `--confirm-write --expected-fingerprint <fingerprint>` ilə mümkündür. Məlumat və worksheet yenidən yoxlanılır; fingerprint fərqlənsə yazı dayandırılır. `--confirm-write` təkbaşına kifayət deyil. Yalnız lokal credential yolu və təsdiqlənmiş folder/sheet ID-lər konfiqurasiya edilməlidir. Ətraflı: [ARCHITECTURE.md §8](ARCHITECTURE.md#8-google-sheets).
- **`data/demo/expected_results.json` yalnız testlər üçündür** və heç bir endpoint tərəfindən qaytarılmır.
- **`POST /api/v1/analyze`** göndərilən bir məktubu analiz edir və **nəticəni saxlamır**.
- **Real OpenAI inteqrasiyası yoxlanılmayıb**: mock və fixture testləri real API uyğunluğunu və model dəqiqliyini sübut etmir. Live nəticə yalnız uğurlu real sorğu qeydə alındıqda bildirilə bilər.
- **Swagger UI (`/docs`) və ReDoc (`/redoc`)** fayllarını CDN-dən yükləyir — **internet tələb olunur**; `/openapi.json` internetsiz də işləyir.

## Ümumi qaydalar

- Bütün cavablar JSON-dur (UTF-8).
- Xəta formatı (403, 404, 409, 415, 422, 503): `{"detail": {"code": "...", "message": "..."}}` — `message` azərbaycan dilindədir.
- Səhv filtr dəyəri: `422 INVALID_FILTER`. `/api/v1/review/...` üçün səhv sorğu gövdəsi: `422 INVALID_DECISION`. Digər endpoint-lərdə sorğu formatı səhvdirsə FastAPI-nin standart `422` cavabı (`{"detail": [ ... ]}`, texniki, ingiliscə) qalır.
- API heç vaxt biznes yeniləmələrini gizli tətbiq etmir; HTTP endpoint-i emalı başlatmır.
- Emal jurnallarında API yalnız addım, nəticə və vaxtı qaytarır; saxlanmış AI çıxışı və texniki xəta detalları qaytarılmır.
- `data/demo/expected_results.json` (test üçün gözlənilən nəticələr) API-dən **heç vaxt** qaytarılmır.

## Endpoint-lər

| Metod | Yol | Təyinat |
|-------|-----|---------|
| GET | `/api/v1/health` | API-nin vəziyyəti |
| GET | `/api/v1/organizations` | Təşkilatların siyahısı (SQLite) |
| GET | `/api/v1/organizations/{organization_id}` | Bir təşkilat |
| GET | `/api/v1/demo/emails` | 10 sintetik demo məktub |
| GET | `/api/v1/demo/emails/{provider_message_id}` | Bir demo məktub |
| POST | `/api/v1/analyze` | Bir məktubun AI analizi (yalnız təklif) |
| GET | `/api/v1/responses` | Cari cavabı olan təşkilatların cavabları (filtrlər) |
| GET | `/api/v1/responses/export.csv` | İştirakçı cədvəli CSV kimi (7 dəvətli təşkilat) |
| GET | `/api/v1/responses/{organization_id}` | Cari cavab və versiya tarixçəsi |
| GET | `/api/v1/emails` | Saxlanmış məktublar və emal vəziyyəti (mətnsiz, filtrlər) |
| GET | `/api/v1/emails/{email_id}` | Məktub və təhlükəsiz emal jurnalı |
| GET | `/api/v1/review-queue` | Əl ilə baxış tələb edən məktub və cavablar |
| POST | `/api/v1/review/responses/{organization_id}/approve` | Cari cavabı təsdiqləmək (yeni manual versiya) |
| POST | `/api/v1/review/responses/{organization_id}/correct` | Cavaba düzəliş (yeni manual versiya) |
| POST | `/api/v1/review/emails/{email_id}/match` | Uyğunlaşmamış məktubu təşkilata bağlamaq (bir dəfə) |
| POST | `/api/v1/review/emails/{email_id}/resolve` | Məktub üzrə qərar: `NO_CHANGE` və ya `APPLIED` |

Əlavə: `GET /` — sənəd linkləri olan kiçik JSON (`service`, `docs`, `redoc`, `openapi`, `health`).

---

### GET `/api/v1/health`

API-nin işlədiyini, bazanın hazır olub-olmadığını və OpenAI-nin konfiqurasiya
edildiyini qaytarır. Açar dəyərləri göstərilmir. Baza faylı yoxdursa, yaradılmır.

**200:**
```json
{
  "status": "ok",
  "service": "Tədbir İdarəetmə Agenti API",
  "version": "0.1.0",
  "database": {"available": true, "organizations": 7},
  "openai_configured": false
}
```

Baza hazırlanmayıbsa: `"database": {"available": false, "organizations": null}` (status yenə 200).

### GET `/api/v1/organizations`

SQLite bazasındakı dəvət olunmuş təşkilatlar (`app.db.list_organizations`).

**200:**
```json
{
  "total": 7,
  "items": [
    {
      "organization_id": "ORG-001",
      "organization_name": "Xəzər Rəqəmsal Həllər MMC",
      "invited_contact_email": "info@xezer-reqemsal.example.test",
      "email_domain": "xezer-reqemsal.example.test",
      "invitation_thread_id": "demo-thread-org-001"
    }
  ]
}
```

**503** — baza hazırlanmayıb:
```json
{"detail": {"code": "DATABASE_NOT_INITIALIZED",
            "message": "Verilənlər bazası hazırlanmayıb. Əvvəlcə bu əmri işə salın: python -m app.bootstrap"}}
```

### GET `/api/v1/organizations/{organization_id}`

**200** — `Organization` obyekti (yuxarıdakı kimi).
**404:**
```json
{"detail": {"code": "ORGANIZATION_NOT_FOUND", "message": "Təşkilat tapılmadı."}}
```
**503** — baza hazırlanmayıb.

### GET `/api/v1/demo/emails`

`data/demo/emails.json`-dakı 10 sintetik mənbə məktub. Yalnız mənbə sahələri
qaytarılır. Bu endpoint emal etmir və bazaya yazmır. `processed` `true` olur,
əgər ən azı bir demo məktub üçün avtomatik `STATE_CHANGE` qeydlərindən əlavə
emal jurnalı addımı bazada varsa.

**200:**
```json
{
  "total": 10,
  "synthetic": true,
  "processed": false,
  "items": [
    {
      "source": "demo",
      "provider_message_id": "demo-001",
      "rfc_message_id": "<demo-001.reply@mail.xezer-reqemsal.example.test>",
      "thread_id": "demo-thread-org-001",
      "sender_email": "info@xezer-reqemsal.example.test",
      "subject": "Re: Tədbirə dəvət — iştirak təsdiqi",
      "received_at": "2026-11-02T09:15:00+04:00",
      "body": "Hörmətli təşkilatçılar, ..."
    }
  ]
}
```

### GET `/api/v1/demo/emails/{provider_message_id}`

**200** — `DemoEmail` obyekti. **404:**
```json
{"detail": {"code": "DEMO_EMAIL_NOT_FOUND", "message": "Demo məktub tapılmadı."}}
```

### GET `/api/v1/responses`

Cavabı olan təşkilatların cari cavab versiyalarını qaytarır. Cavabı olmayan
təşkilatlar siyahıya daxil edilmir. Cavabda status, nümayəndələr, baxış
bayraqları, `contact_email` (dəvət ünvanı) və `response_sender_email`
(mənbə məktubunun göndəricisi) var.

**200:**
```json
{
  "total": 1,
  "items": [{
    "organization_id": "ORG-001",
    "version_number": 1,
    "status": "CONFIRMED",
    "contact_email": "info@xezer-reqemsal.example.test",
    "response_sender_email": "director@xezer-reqemsal.example.test",
    "needs_manual_review": false,
    "representatives": []
  }]
}
```

**Filtrlər (P7.2, hamısı istəyə bağlı):**

| Parametr | Dəyər | Məna |
|---|---|---|
| `q` | mətn, ≤ 200 simvol | Təşkilat ID-si və ya adında axtarış (böyük/kiçik hərf fərqi yoxdur) |
| `status` | `CONFIRMED`, `REJECTED`, `PARTIAL`, `NEEDS_REVIEW` | Cari statusa görə |
| `needs_review` | `true` / `false` | Ümumi əl ilə yoxlama bayrağı |
| `version_review` | `true` / `false` | Cari versiyanın öz səbəbləri var (A növü) |

Səhv dəyər `422 INVALID_FILTER` qaytarır, məsələn `?status=MAYBE`. Eyni filtr iki
dəfə verilsə (`?status=CONFIRMED&status=REJECTED`) də `422 INVALID_FILTER` qaytarılır —
sonuncu dəyər səssizcə götürülmür.

### GET `/api/v1/responses/export.csv`

Hər dəvətli təşkilat üçün bir sətir (UTF-8, BOM ilə, Excel üçün). Cavabı
olmayan təşkilat **"Cavab gözlənilir"** kimi göstərilir; bu yalnız ekran/CSV
adıdır, bazada status deyil. Fayl adı: `tedbir-istirakcilar.csv`
(`Content-Disposition: attachment`, `Cache-Control: no-store`).

Sütunlar: Təşkilat ID, Təşkilat, Dəvət olunan e-poçt, Status, Bildirilən
iştirakçı sayı, İmtina səbəbi, Əlaqə şəxsi (ad, vəzifə, telefon, e-poçt),
Nümayəndə 1 və 2 (ad, soyad, vəzifə, e-poçt), Digər nümayəndələr, Əl ilə
yoxlama, Yoxlama səbəbləri, Çatışmayan sahələr, Son məktub tarixi. Status,
səbəb və sahə adları azərbaycancadır.

**Formula injection qorunması:** boşluq, idarəetmə və format simvolları
atlandıqdan sonra ilk simvol `=`, `+`, `-` və ya `@` olarsa, ya da xana tab
(`\t`) və ya `\r` ilə başlayarsa, xananın əvvəlinə `'` əlavə olunur.

### GET `/api/v1/responses/{organization_id}`

Cari cavabı və bütün dəyişməz versiyaları (`history`, köhnədən yeniyə)
qaytarır. Təşkilat olmadıqda `ORGANIZATION_NOT_FOUND`, cavab hələ
yaradılmadıqda `RESPONSE_NOT_FOUND` kodlu `404` qaytarılır.

### GET `/api/v1/emails`

Bazada saxlanmış məktubları və onların `processing_state` vəziyyətini
qaytarır. Siyahıda məktubun `body` sahəsi yoxdur.

**200:**
```json
{
  "total": 1,
  "items": [{
    "email_id": 1,
    "source": "demo",
    "provider_message_id": "demo-001",
    "sender_email": "info@xezer-reqemsal.example.test",
    "received_at": "2026-11-02T09:15:00+04:00",
    "processing_state": "APPLIED"
  }]
}
```

**Filtrlər (P7.2, hamısı istəyə bağlı):** `q` (göndərən, mövzu və ya
məktub ID-si, ≤ 200 simvol), `state` (emal vəziyyəti, məsələn
`NEEDS_REVIEW`), `matched` (`true` / `false` — təşkilata bağlanıb ya yox),
`reason` (gözləyən yoxlama səbəbi, məsələn `ORGANIZATION_NOT_MATCHED`).
Səhv dəyər və ya təkrarlanan filtr `422 INVALID_FILTER` qaytarır.

### GET `/api/v1/emails/{email_id}`

Tək məktubu, onun mətnini və emal jurnalının təhlükəsiz metadatasını
qaytarır. Jurnalda yalnız `step`, `result` və `created_at` sahələri göstərilir;
AI çıxışı və texniki xəta detalları API-yə daxil edilmir. Məktub olmadıqda
`EMAIL_NOT_FOUND` kodlu `404` qaytarılır.

### GET `/api/v1/review-queue`

P5.11 oxuma modelindən baxış tələb edən məktubları (`emails`), təşkilat
cavablarını (`organizations`) və uğursuz emalları (`failed`) qaytarır.
`total` hər üç növbədəki elementlərin cəmidir. `failed` siyahısı yenidən emal
üçün baxıla bilən `FAILED` məktubları ehtiva edir; texniki xəta detalları
göstərilmir. Bu endpoint baxış vəziyyətini dəyişmir.

Növlər ([PHASE_7_MANUAL_REVIEW_DESIGN.md](PHASE_7_MANUAL_REVIEW_DESIGN.md) §3):
**A** — cari versiyasının öz yoxlama səbəbləri olan cavab (`organizations`);
**B** — təşkilata bağlı, `NEEDS_REVIEW` vəziyyətində məktub; **C** — təşkilata
bağlanmamış məktub. Hər səbəb yalnız bir dəfə, öz mənbəyində göstərilir.

## Əl ilə baxış qərarları (Phase 7, yazma)

Hər qərar bir SQLite tranzaksiyasıdır: ya tam yazılır, ya heç nə yazılmır.
Köhnə versiyalar və jurnal dəyişmir (append-only trigger-lər).

**Yazma qorunması** (hamısı tələb olunur, CORS yoxdur):

| Yoxlama | Xəta |
|---|---|
| `Origin` başlığı varsa, yalnız `http://127.0.0.1:8501` və ya `http://localhost:8501` | `403 ORIGIN_NOT_ALLOWED` |
| `X-Event-Agent-Request: 1` başlığı | `403 MISSING_REQUEST_HEADER` |
| `Content-Type: application/json` | `415 UNSUPPORTED_MEDIA_TYPE` |

Bu, başqa saytın brauzerdən göndərdiyi formanı (CSRF) bloklayır. Bu
**autentifikasiya deyil**: API yenə yalnız lokal istifadə üçündür.

Sorğu gövdəsində naməlum sahə və ya səhv tip `422 INVALID_DECISION` qaytarır.

### POST `/api/v1/review/responses/{organization_id}/approve`

Gövdə: `{"expected_version_id": 12}`. Cari versiyanın məlumatı ilə yeni
`manual` versiya yaradır. Mühakimə səbəbləri (məs. `AMBIGUOUS_DECISION`)
silinir; məlumatdan çıxan səbəblər (`MISSING_REQUIRED_FIELD`,
`MORE_THAN_TWO_REPRESENTATIVES`) yenidən hesablanır. `NEEDS_REVIEW` statuslu
cavab təsdiqlənmir — düzəliş lazımdır. Heç nəyi dəyişməyəcək təsdiq
`422 INVALID_DECISION` ilə rədd edilir. Cavab: yeni cari versiya.

### POST `/api/v1/review/responses/{organization_id}/correct`

Gövdə: `expected_version_id` (cavabı olmayan təşkilat üçün `null`),
`status` (`CONFIRMED` / `REJECTED` / `PARTIAL`), `attending_count_stated`,
`rejection_reason`, `contact_details`, `representatives` (ad, soyad, vəzifə,
e-poçt). Mətn kənar boşluqlardan təmizlənir; biznes qaydaları (məs. imtinada
nümayəndə olmaz) yoxlanılır. Əvəz edilən versiyanın sübut məlumatı saxlanır.
Cavab: yeni cari versiya.

### POST `/api/v1/review/emails/{email_id}/match`

Gövdə: `{"organization_id": "ORG-003"}`. Uyğunlaşmamış `NEEDS_REVIEW`
məktubunu `MANUAL` üsulu ilə təşkilata bağlayır. Bağlantı bir dəfə yazılır.

### POST `/api/v1/review/emails/{email_id}/resolve`

Gövdə: `{"outcome": "NO_CHANGE"}` və ya
`{"outcome": "APPLIED", "manual_version_id": 15}`. Məktubu `NEEDS_REVIEW`
vəziyyətindən çıxarır. `APPLIED` üçün göstərilən versiya: `manual` olmalı,
məktubun təşkilatına aid olmalı, cari versiya olmalı və məktub yoxlamaya
düşəndən sonra yaradılmalıdır. Bağlantı `manual_resolutions` cədvəlində bir
dəfə saxlanır. Təkrar məktub (`DUPLICATE_EMAIL`) üzrə qərar verilmir.

### Qərar xətaları

| Kod | HTTP | Nə vaxt |
|---|---|---|
| `ORGANIZATION_NOT_FOUND`, `RESPONSE_NOT_FOUND`, `EMAIL_NOT_FOUND` | 404 | Obyekt yoxdur |
| `STALE_VERSION` | 409 | Səhifə açılandan sonra cavab dəyişib; səhifəni yeniləyin |
| `ALREADY_MATCHED`, `ALREADY_RESOLVED`, `NOT_IN_REVIEW`, `DUPLICATE_EMAIL` | 409 | Məktubun vəziyyəti qərara uyğun deyil |
| `INVALID_DECISION` | 422 | Səhv gövdə, səhv məlumat və ya qəbul edilməyən qərar |

### POST `/api/v1/analyze`

Göndərilən məktubu mövcud AI Email Analyzer (`app.analyzer.analyze_email`)
ilə analiz edir və **yalnız təklif** qaytarır. Bu endpoint Phase 5 emal
pipeline-ını çağırmır: təşkilat uyğunlaşdırılmır, dublikat yoxlanılmır, bazaya
heç nə yazılmır, emal statusu dəyişmir və cavab versiyası yaradılmır. Saxlanılan
məktubların emalı ayrıca CLI axınındadır.

**Sorğu (`AnalyzeRequest`):**

| Sahə | Tip | Məcburi | Qeyd |
|------|-----|---------|------|
| `subject` | string \| null | yox | ≤ 2 000 simvol |
| `body` | string | bəli | ≤ 100 000 simvol (analizator 20 000-dən çoxunu `INPUT_TOO_LONG` ilə rədd edir) |
| `current_response_context` | object \| null | yox | `{"representatives": [{"first_name", "last_name", "position", "email"}]}` — yalnız BİR təşkilat |

Əlavə sahələr qəbul edilmir (`422`).

```json
{
  "subject": "Re: Invitation to the event",
  "body": "Dear organizers,\n\nWe are pleased to confirm that Northwind Learning Labs will participate in the event.\n\nOne of our representatives will be Daniel Reed, Head of Partnerships.",
  "current_response_context": null
}
```

**Cavab (`AnalyzeResponse`)** — uğurda `200`:
```json
{"ok": true, "output": { "...": "ARCHITECTURE §5.1 sxeminə uyğun 12 açar" },
 "error": null, "model": "<OPENAI_MODEL>", "request_id": "req_..."}
```

Xətada eyni struktur, `ok: false`, `output: null`:
```json
{"ok": false, "output": null,
 "error": {"code": "CONFIGURATION_MISSING",
           "message": "OpenAI API açarı və ya model konfiqurasiya edilməyib."},
 "model": null, "request_id": null}
```

| Analizator kodu | HTTP |
|-----------------|------|
| `CONFIGURATION_MISSING` | 503 |
| `EMPTY_INPUT`, `INPUT_TOO_LONG`, `CONTEXT_TOO_LARGE` | 400 |
| `REFUSED` | 422 |
| `RATE_LIMITED` | 429 |
| `AUTHENTICATION_FAILED`, `CONNECTION_ERROR`, `BAD_REQUEST`, `API_ERROR`, `INCOMPLETE`, `INVALID_OUTPUT` | 502 |
| `TIMEOUT` | 504 |

Qeydlər:

- Giriş konfiqurasiyadan **əvvəl** yoxlanılır: boş mətn, çox uzun mətn və ya çox böyük kontekst OpenAI açarı olsa da, olmasa da `400` (`EMPTY_INPUT` / `INPUT_TOO_LONG` / `CONTEXT_TOO_LARGE`) qaytarır və OpenAI-yə sorğu göndərilmir. Düzgün giriş üçün açar yoxdursa — `503 CONFIGURATION_MISSING`.
- Analizatorun texniki `error_detail` sahəsi API cavabında qaytarılmır.
- Konfiqurasiyada açar və model yoxdursa endpoint `CONFIGURATION_MISSING` qaytarır. P5.18 canlı yoxlaması ayrıca qeydə alınmayınca real API uyğunluğu və model dəqiqliyi təsdiqlənmiş sayılmır.

## Nümunə sorğular (PowerShell)

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/organizations
```
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/demo/emails/demo-001
```
```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/responses?status=PARTIAL&needs_review=true"
```
```powershell
Invoke-WebRequest http://127.0.0.1:8000/api/v1/responses/export.csv -OutFile tedbir-istirakcilar.csv
```
```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/review/emails/11/resolve -ContentType application/json -Headers @{"X-Event-Agent-Request"="1"} -Body '{"outcome":"NO_CHANGE"}'
```
