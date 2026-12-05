# Dizayn sistemi — Tədbir İdarəetmə Agenti (Streamlit UI)

Son yenilənmə: 2026-11-30. Əhatə: Sprint 1 frontend təməli və Sprint 2 emal nəticələri (#22).
Mənbə fayllar: [`.streamlit/config.toml`](../.streamlit/config.toml) (tema) və
[`app/ui/components/layout.py`](../app/ui/components/layout.py) (komponentlər),
[`app/ui/labels.py`](../app/ui/labels.py) (kodların azərbaycanca adları).

Bu sənəd interfeysin vahid görünməsi üçün qaydaları təsvir edir. Yeni səhifə və ya komponent
əlavə edərkən əvvəlcə burada uyğun element axtarın; yoxdursa, onu `layout.py`-a əlavə edin və
bu sənədi yeniləyin.

## 1. Prinsiplər

1. **Yalnız native Streamlit elementləri.** Xüsusi HTML/CSS yazılmır (`unsafe_allow_html`
   istifadə edilmir). Bu, responsiv davranışı və təhlükəsizliyi qoruyur.
2. **Bir mənbə.** Rənglər və şrift yalnız `config.toml`-da, komponentlər yalnız `layout.py`-da
   təyin olunur. Səhifələr rəng kodu yazmır.
3. **Doğru məlumat.** İnterfeys yalnız API-nin real cavabını göstərir; saxta emal nəticəsi
   göstərilmir (bax: `tests/test_ui.py::test_no_fake_processing_results_are_shown`).
4. **Azərbaycan dili.** İstifadəçiyə görünən bütün mətnlər azərbaycan dilindədir.
5. **E-poçt məzmunu etibarsızdır.** Məktub mətni həmişə `st.text` ilə adi mətn kimi göstərilir,
   heç vaxt markdown kimi render edilmir. Markdown render edən yerlərdə (`st.markdown`,
   `st.expander` başlığı və digər widget label-ları) e-poçtdan gələn hər sahə (mövzu, göndərən,
   yazışma ID-si) `plain_text()` ilə qorunur — link, şəkil, format və ikon yaranmır.

## 2. Rənglər

| Token | Dəyər | İstifadə |
|-------|-------|----------|
| `primaryColor` | `#1F6FB2` | Əsas vurğu: linklər, aktiv naviqasiya, düymələr, başlıq xətti |
| `backgroundColor` | `#FFFFFF` | Səhifə fonu |
| `secondaryBackgroundColor` | `#F1F5F9` | Kartlar, cədvəl başlıqları, sidebar |
| `textColor` | `#1B2430` | Əsas mətn |

Kontrast (WCAG 2.1, hesablanmış):

| Cüt | Nisbət | Nəticə |
|-----|--------|--------|
| `#1B2430` mətn / `#FFFFFF` fon | 15.65 : 1 | AAA |
| `#1B2430` mətn / `#F1F5F9` fon | 14.29 : 1 | AAA |
| `#1F6FB2` link / `#FFFFFF` fon | 5.28 : 1 | AA |
| `#1F6FB2` link / `#F1F5F9` fon | 4.82 : 1 | AA |

Tema yalnız açıq rejimdədir (`base = "light"`).

## 3. Tipoqrafiya

- Şrift: sistem `sans-serif` (əlavə şrift yüklənmir, oflayn işləyir).
- Ölçülər Streamlit-in standart iyerarxiyasından gəlir:

| Element | Komponent | Harada |
|---------|-----------|--------|
| Səhifə adı (yalnız Ana səhifə) | `st.title` | `home.py` |
| Bölmə səhifəsinin başlığı | `page_header()` → `st.header(divider="blue")` | digər səhifələr |
| Alt bölmə | `st.subheader` | səhifə daxilində |
| İzah və qeydlər | `st.caption` | cədvəl altı, kiçik izahlar |
| Rəqəm göstəriciləri | `st.metric(..., icon=..., border=True)` | statistika sırası (həmişə ikon və çərçivə ilə) |

## 4. Status nişanları

Mərhələ/imkan vəziyyətini göstərmək üçün yalnız bu üç sabit istifadə olunur (`st.badge`):

| Sabit | Mətn | Rəng | Mənası |
|-------|------|------|--------|
| `STATUS_READY` | Hazırdır | `green` | Funksiya hazırdır və test olunub |
| `STATUS_WAITING` | Qəbulu gözləyir | `orange` | Hazırdır, layihə sahibinin qəbulunu gözləyir |
| `STATUS_NOT_READY` | Hələ hazır deyil | `gray` | Növbəti mərhələlərdə hazırlanacaq |

İcazə verilən nişan rəngləri `BADGE_COLORS` sabitindədir: `green`, `orange`, `gray`, `blue`,
`red`. Yeni rəng əlavə etmək üçün əvvəlcə bu sənəd yenilənir.

### 4.1. Emal nəticələrinin adları və rəngləri (`app/ui/labels.py`)

API və baza kodları ingiliscə qalır (NFR-01); interfeys yalnız `labels.py`-dakı azərbaycanca
adları göstərir. Naməlum kod (API-yə sonradan əlavə edilmiş dəyər) olduğu kimi göstərilir —
mənası təxmin edilmir. Rənglər yalnız `BADGE_COLORS`-dan seçilir.

**İştirak statusu** (REQUIREMENTS §4 — adlar təsdiqlənmiş mətndir):

| Kod | Mətn | Rəng |
|-----|------|------|
| `CONFIRMED` | İştirak təsdiqləndi | `green` |
| `REJECTED` | İştirakdan imtina edildi | `red` |
| `PARTIAL` | Qismən təsdiqləndi | `blue` |
| `NEEDS_REVIEW` | Yoxlama tələb olunur | `orange` |
| cavab yoxdur | Cavab gözlənilir | `gray` |

**Məktubun emal vəziyyəti:**

| Kod | Mətn | Rəng |
|-----|------|------|
| `RECEIVED` | Qəbul edildi | `gray` |
| `ANALYZED` | Analiz edildi | `blue` |
| `APPLIED` | Nəticə yazıldı | `green` |
| `NO_CHANGE` | Dəyişiklik yoxdur | `gray` |
| `DUPLICATE_CONTENT` | Təkrar məktub | `gray` |
| `NEEDS_REVIEW` | Əl ilə yoxlama | `orange` |
| `FAILED` | Emal alınmadı | `red` |

Əl ilə yoxlama bayrağı (`needs_manual_review`) statusdan ayrıdır: cədvəldə ayrıca
"Əl ilə yoxlama" sütunu (checkbox), təfərrüatda isə narıncı "Əl ilə yoxlama lazımdır" nişanı
kimi göstərilir. Yoxlama səbəbləri, uyğunlaşdırma üsulu və jurnal addımları da `labels.py`-da
azərbaycanca adlandırılıb.

## 5. Komponentlər (`app/ui/components/layout.py`)

| Funksiya | Nə göstərir | Nə vaxt istifadə olunur |
|----------|-------------|--------------------------|
| `page_header(title, subtitle)` | Mavi xəttli başlıq + qısa izah | Ana səhifədən başqa hər səhifənin əvvəlində |
| `info_card(title, text, status, icon)` | Çərçivəli kart, istəyə görə ikon və status nişanı ilə | Addımlar, imkanlar, qısa bloklar |
| `tech_badges(names)` | Sətirə sığmayanda alt sətrə keçən mavi nişanlar | Texnologiyalar, teqlər (Ana səhifə) |
| `status_badge(status)` | Rəngli nişan | Yalnız §4-dəki sabitlərlə |
| `show_api_error(message)` | Qırmızı xəta bloku (`cloud_off` ikonu) | API cavab vermədikdə və ya xəta qaytardıqda |
| `synthetic_data_note()` | Mavi məlumat bloku | Demo məlumat göstərilən səhifələrdə |
| `plain_text(value)` | Markdown simvollarını escape edir, sətir keçidlərini boşluğa çevirir | E-poçtdan gələn mətn Markdown render edən elementə (`st.markdown`, label) yazılanda — **həmişə** |
| `empty_state(message)` | Mavi məlumat bloku (`inbox` ikonu) | API uğurlu cavab verib, amma siyahı boşdursa |
| `read_only_note(message)` | Mavi məlumat bloku (`visibility` ikonu) | Səhifə yalnız baxış üçündürsə və heç bir əməliyyat təklif etmirsə |
| `app_footer()` | Ayırıcı xətt + layihə və mühit haqqında qeyd | Avtomatik — `app/main.py` hər səhifədə bir dəfə çağırır |

### Vəziyyətlər (states)

Məlumat göstərən hər səhifə üç vəziyyəti ayrıca idarə etməlidir:

```
API cavabı
   │
   ├── xəta (ok = False) ──► show_api_error(result.error)
   │
   └── uğurlu
         ├── siyahı boşdur ──► empty_state("...")
         └── məlumat var   ──► cədvəl / kartlar / expander
```

### 5.1. Qərar formaları (Yoxlama növbəsi, Phase 7)

Məlumatı dəyişən yeganə səhifə "Yoxlama növbəsi"dir. Qaydalar:

- Hər qərar ayrıca `st.form` daxilindədir: Təsdiqlə, Düzəliş et, Təşkilata bağla, Qərar ver.
- Göndərmədən əvvəl **"Qərarı təsdiq edirəm"** qutusu işarələnməlidir; işarələnməyibsə
  heç nə göndərilmir və sarı xəbərdarlıq göstərilir.
- Uğurlu qərardan sonra yaşıl mesaj göstərilir, forma sıfırlanır və növbə yenilənir.
- API xətası (`message`) qırmızı blokda olduğu kimi göstərilir; kod göstərilmir.
- Səhifə açılandan sonra cavab dəyişibsə (409): qırmızı xəta + mavi "səhifəni yeniləyin"
  qeydi (`refresh` ikonu); köhnə məlumatla heç nə yazılmır.
- Hər element üçün səbəbin mənbəyi göstərilir: "Cari versiya" (A) və ya "Məktub #id" (B, C).
- Məktub mətni yenə yalnız `st.text` ilə göstərilir.

Dashboard (Təşkilatlar): status sayğacları + **"Cavab gözlənilir"** (boz; cavabı olmayan dəvətli
təşkilat, bazada status deyil), axtarış/status/yoxlama filtrləri və **"CSV kimi yüklə"** düyməsi.
Emal vəziyyəti səhifəsində: Axtarış, Vəziyyət, Təşkilat (bağlı/bağlanmamış) və Yoxlama səbəbi
filtrləri; "Məktub" seçimi filtrə uyğun siyahını izləyir.

## 6. Səhifə şablonu

```python
import streamlit as st

from app.ui import api_client
from app.ui.components.layout import empty_state, page_header, show_api_error

page_header("Başlıq", "Bir cümləlik izah.")

result = api_client.some_endpoint()
if not result.ok:
    show_api_error(result.error)
elif not result.data["items"]:
    empty_state("Hələ məlumat yoxdur.")
else:
    ...  # məlumatı göstər
```

Yeni səhifə `app/main.py`-dakı `st.navigation` siyahısına əlavə edilir və `PAGE_*` sabiti
`layout.py`-da təyin olunur. Səhifələr verilənlər bazasına və analizatora birbaşa müraciət
etmir — yalnız `app/ui/api_client.py` vasitəsilə (test: `test_ui_pages_use_only_the_api_client`).

## 7. Responsiv qaydalar

- `st.set_page_config(layout="wide")` — geniş ekranda bütün en istifadə olunur.
- `st.columns` dar ekranda (təxminən 640 px-dən az) avtomatik alt-alta düzülür; bir sırada
  4-dən çox sütun istifadə etməyin (test: `test_no_page_puts_more_than_four_columns_in_a_row`).
- Linklər `st.container(horizontal=True, wrap=True)` daxilində yerləşdirilir ki, sığmayanda
  növbəti sətrə keçsin.
- Cədvəllər `st.dataframe(..., width="stretch")` ilə; dar ekranda cədvəl öz daxilində üfüqi
  sürüşdürülür.
- Yoxlama ölçüləri: desktop 1366 px, mobil 375 px.

## 8. İkonlar

Yalnız Material Symbols (`:material/<ad>:`) istifadə olunur:

| İkon | Harada |
|------|--------|
| `home` | Ana səhifə |
| `apartment` | Təşkilatlar |
| `mail` | Demo e-poçtlar, tətbiq ikonu |
| `sync` | Emal vəziyyəti |
| `rule` | Yoxlama növbəsi |
| `flag` | Əl ilə yoxlama bayrağı və səbəbləri |
| `visibility` | Yalnız baxış qeydi |
| `check`, `edit`, `link`, `verified_user` | Qərar formaları: təsdiq, düzəliş, bağlama, qərar |
| `check_box`, `refresh` | Təsdiq qutusu xəbərdarlığı, köhnəlmiş səhifə qeydi |
| `link_off` | Uyğunlaşmamış məktublar |
| `download` | CSV yükləmə |
| `error`, `task_alt` | Alınmayan və başa çatmış emallar |
| `mark_email_read`, `event_available` | Cavab verən və iştirak edən təşkilatlar |
| `format_quote` | Məktubdan sitatlar |
| `info` | Sistem haqqında, məlumat qeydləri |
| `check_circle` | Uğurlu vəziyyət |
| `cloud_off` | API xətası |
| `inbox` | Boş siyahı, "Məktubun qəbulu" addımı |
| `dns`, `database`, `smart_toy` | Sistem vəziyyəti: API, verilənlər bazası, OpenAI |
| `psychology`, `fact_check`, `table_chart` | "Necə işləyir" addımları |
| `translate`, `alternate_email` | Dil və domen göstəriciləri |

## 9. Yoxlama siyahısı (yeni UI dəyişikliyi üçün)

- [ ] Rəng kodu səhifədə yazılmayıb; yalnız `config.toml` və §4 sabitləri
- [ ] Xəta, boş və məlumat vəziyyətləri ayrıca idarə olunur
- [ ] Mətnlər azərbaycan dilindədir
- [ ] E-poçt mətni `st.text` ilə göstərilir; mövzu, göndərən və digər xarici sahələr `plain_text()` ilə
- [ ] Məktubdan çıxarılan mətn (adlar, vəzifələr, imtina səbəbi, sitatlar) yalnız `st.dataframe` və ya `st.text` ilə
- [ ] Status və emal kodları `labels.py` vasitəsilə azərbaycanca göstərilir; ingiliscə kod ekranda görünmür
- [ ] 375 px enində üfüqi daşma yoxdur
- [ ] Məlumatı dəyişən hər əməliyyatın təsdiq qutusu var və xəta API mesajı ilə göstərilir
- [ ] `tests/test_ui.py` və `tests/test_design_system.py` keçir
