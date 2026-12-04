# Sprint 1 — MVP təməli (Backend API + Frontend Home Page)

Orijinal yenilənmə: 2026-11-27. 2026-12-03 tarixində P5.18 çərçivəsində
yoxlanılıb. Qərar: [DECISIONS.md](DECISIONS.md) D12.
Bu sənəd Sprint 1 təməlinin həmin tarixdəki əhatəsini və yoxlama nəticələrini
tarixi qeyd kimi saxlayır. Sonrakı Phase 5 işi API-yə emal oxu modelləri və
Streamlit-ə “Emal vəziyyəti” və “Yoxlama növbəsi” səhifələrini əlavə etdi.
Bu sənəd özü ayrıca cari qəbul statusunu müəyyən etmir.

## 1. Stakeholder tələbləri

**Backend:**
- ilkin backend strukturu;
- işlək API endpoint-ləri;
- Swagger/OpenAPI sənədləri;
- frontend inteqrasiyasına hazır endpoint-lər;
- Login/Sign Up yalnız həqiqətən lazım olduqda.

**Frontend:**
- tam ilkin Landing/Home səhifəsi;
- vahid UI və dizayn sistemi;
- responsiv Desktop və Mobile görünüş;
- işlək naviqasiya (təyinat səhifələri bu mərhələdə statik ola bilər).

## 2. Arxitektura: FastAPI + Streamlit

```
Brauzer ─► Streamlit (127.0.0.1:8501)
              │ HTTP (httpx, API_BASE_URL)
              ▼
          FastAPI (127.0.0.1:8000, /api/v1, /docs)
            │            │                │
            ▼            ▼                ▼
         SQLite    demo emails.json   AI Analyzer ─► OpenAI
```

- Bir monorepo; React/Vue/Flask/Django yoxdur.
- Streamlit səhifələri yalnız API-yə müraciət edir (`app/ui/api_client.py`).
- API Phase 3 (`app/db.py`) və Phase 4 (`app/analyzer.py`) funksiyalarından istifadə edir; təkrar SQL və ya saxta məlumat yoxdur.

## 3. API tələbləri və həyata keçirilmə

| Tələb | Necə ödənilib |
|-------|---------------|
| Backend strukturu | `app/api/` — `main.py`, `dependencies.py`, `routes/`, `schemas/` |
| İşlək endpoint-lər | 6 endpoint `/api/v1` altında ([API.md](API.md)) |
| Swagger/OpenAPI | `/docs`, `/redoc`, `/openapi.json`; azərbaycan dilində təsvirlər, Pydantic modelləri, nümunə sorğu |
| Frontend üçün hazırlıq | Sabit JSON strukturları, `{"detail": {"code", "message"}}` xətaları |
| Login/Sign Up | **Edilməyib** — təsdiqlənmiş tələb yoxdur (NFR-08). Lokal xaricinə çıxmazdan əvvəl autentifikasiya layihələndirilməlidir |

## 4. Frontend tələbləri və həyata keçirilmə

| Tələb | Necə ödənilib |
|-------|---------------|
| Home səhifəsi | Layihə təsviri, API vəziyyəti (real cavab), demo statistika (7 / 10 / 3), "Necə işləyir" kartları, bölmə linkləri |
| Dizayn sistemi | `.streamlit/config.toml` (rəng, şrift), `app/ui/components/layout.py` (başlıq, kart, status nişanları, xəta, boş vəziyyət və qeyd blokları, footer); qaydalar: [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) |
| Responsiv görünüş | Native Streamlit elementləri; kartlar və metrikalar dar ekranda alt-alta düzülür; naviqasiya mobil menyuya çevrilir |
| Naviqasiya | `st.navigation`: Ana səhifə, Təşkilatlar, Demo e-poçtlar, Sistem haqqında |
| Real məlumat | Təşkilatlar və demo məktublar API-dən; saxta emal nəticəsi göstərilmir |

## 5. Qəbul meyarları və nəticə

| Meyar | Nəticə |
|-------|--------|
| Bütün endpoint-lər işləyir və sənədləşib | ✅ testlər + real HTTP yoxlaması |
| Swagger açılır və sorğu göndərmək olur | ✅ brauzerdə yoxlanılıb ("Try it out") |
| `expected_results.json` açıqlanmır | ✅ test |
| `/analyze` bazaya yazmır, emal etmir | ✅ test (SQLite bağlantısı qadağan edilmiş halda) |
| Bootstrap idempotentdir, məktub yaratmır | ✅ test + əl ilə 7/0 → 0/7 |
| Home səhifəsi və 4 bölmə işləyir | ✅ AppTest + brauzer |
| Desktop (1366 px) və mobil (375 px) | ✅ brauzer emulyasiyası: üfüqi daşma yoxdur, mobil menyu işləyir |
| API işləmədikdə aydın azərbaycanca xəta | ✅ test |
| Bütün testlər oflayn keçir | ✅ |

## 6. Bu mərhələyə daxil olmayanlar

- Məktubların avtomatik emalı, uyğunlaşdırma, dublikatlar, düzəlişlər (Phase 5).
- Google Drive / Sheets (Phase 6), Gmail (Phase 9).
- Tam panel və əl ilə yoxlama (Phase 7).
- Autentifikasiya, istifadəçi rolları, Docker, hostinq.
- Real OpenAI yoxlaması (açar yoxdur).

## 7. Məhdudiyyətlər

- Swagger UI və ReDoc öz JavaScript/CSS fayllarını internetdəki CDN-dən yükləyir; internet olmadan bu səhifələr boş görünə bilər (`/openapi.json` işləyir).
- Mobil yoxlama brauzer emulyasiyası ilə aparılıb, real cihazlarda yox.
- Təşkilatlar cədvəli dar ekranda öz daxilində üfüqi sürüşdürülür.
