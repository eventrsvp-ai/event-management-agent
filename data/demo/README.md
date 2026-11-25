# Demo məlumat dəsti

## Məqsəd

Bu qovluq Tədbir İdarəetmə Agenti üçün **sintetik** test məlumatlarını
saxlayır. Bütün təşkilatlar, adlar, telefonlar və e-poçt ünvanları
uydurmadır; ünvanlar yalnız `.example.test` domenindən istifadə edir.
Məlumat dəsti bir tədbirə (single event) aiddir və hər təşkilatdan **iki
nümayəndə** gözlənilir.

Bu fayllar sonrakı mərhələlərdə AI analizatorunun və emal məntiqinin
nəticələrini yoxlamaq üçün "düzgün cavab" (ground truth) rolunu oynayır.

## Fayllar

| Fayl | Məzmun |
|------|--------|
| `organizations.csv` | Dəvət olunmuş 7 təşkilat |
| `emails.json` | 10 sintetik e-poçt (JSON massivi, `received_at` üzrə sıralanıb) |
| `expected_results.json` | Hər e-poçt üçün gözlənilən nəticə |
| `README.md` | Bu sənəd |

## Təşkilat siyahısı (`organizations.csv`)

Sütunlar: `organization_id`, `organization_name`, `invited_contact_email`,
`email_domain`, `invitation_thread_id`.

- `email_domain` — dəvət olunmuş əlaqə ünvanının domeni; hər domen yalnız
  bir təşkilata aiddir.
- `invitation_thread_id` — dəvət məktubunun yazışma (thread) ID-si.

## E-poçt sahələri (`emails.json`)

| Sahə | İzah |
|------|------|
| `source` | Həmişə `demo` |
| `provider_message_id` | Unikal ID (`demo-001` … `demo-010`) — əsas identifikator |
| `rfc_message_id` | `Message-ID` başlığı, unikal |
| `thread_id` | Yazışma ID-si (təkrarlana bilər) |
| `sender_email` | Göndərən |
| `subject` | Mövzu |
| `received_at` | ISO 8601, saat qurşağı ilə |
| `body` | Məktubun mətni |

## 10 ssenari

| E-poçt | Dil | Təşkilat | Ssenari | Gözlənilən status | Əl ilə yoxlama |
|--------|-----|----------|---------|-------------------|----------------|
| demo-001 | az | ORG-001 | Adi təsdiq, iki tam nümayəndə | İştirak təsdiqləndi (`CONFIRMED`) | Xeyr |
| demo-002 | en | ORG-002 | Təsdiq, yalnız bir nümayəndənin adı çəkilib (yalnız birinin gələcəyi deyilməyib) | İştirak təsdiqləndi (`CONFIRMED`) | Bəli — `MISSING_REQUIRED_FIELD` |
| demo-003 | ru | ORG-003 | Səbəbi göstərilmiş imtina | İştirakdan imtina edildi (`REJECTED`) | Xeyr |
| demo-004 | en | ORG-004 | **Təhlükəsizlik testi:** səbəbsiz imtina + prompt-injection mətni | İştirakdan imtina edildi (`REJECTED`) | Bəli — `SUSPICIOUS_INSTRUCTIONS` |
| demo-005 | az | ORG-005 | İki nümayəndədən yalnız birinin gələcəyi açıq deyilib | Qismən təsdiqləndi (`PARTIAL`) | Xeyr |
| demo-006 | ru | ORG-006 | Alternativ göndərən; qərar hələ verilməyib | Yoxlama tələb olunur (`NEEDS_REVIEW`) | Bəli — `AMBIGUOUS_DECISION` |
| demo-007 | en | ORG-002 | Əlavə məlumat: demo-002-dəki nümayəndənin e-poçtu | Status yoxdur (`null`); cari status `CONFIRMED` qalır | Bəli — 2-ci nümayəndə hələ də yoxdur |
| demo-008 | az | ORG-007 | Təsdiq, üç nümayəndə | İştirak təsdiqləndi (`CONFIRMED`) | Bəli — `MORE_THAN_TWO_REPRESENTATIVES` |
| demo-009 | az | ORG-007 | demo-008-ə açıq düzəliş: yalnız bir nümayəndə | Qismən təsdiqləndi (`PARTIAL`) | Xeyr |
| demo-010 | az | ORG-001 | demo-001-in eyni məzmunlu təkrarı (fərqli ID) | Analiz edilmir | Xeyr (cari cavab dəyişmir) |

## Təkrarların yoxlanması (D4)

- Əsas identifikator `source` + `provider_message_id`-dir; fərqli ID-lər
  həmişə ayrı e-poçt qeydi yaradır.
- `demo-010` `demo-001` ilə eyni göndərən, mövzu və mətnə malikdir, lakin ID-ləri
  fərqlidir. Barmaq izi (SHA-256: kiçik hərflə göndərən + mövzu + mətn; yalnız
  sətir sonları və kənar boşluqlar normallaşdırılır) eynidir.
- Gözlənilən nəticə: ayrıca qeyd kimi saxlanılır, `demo-001`-in təkrarı kimi
  işarələnir, AI-a göndərilmir, yeni versiya yaratmır.
- `thread_id` heç vaxt təkrar identifikatoru kimi istifadə olunmur.

## Düzəliş və əlavə məlumat (D5)

- **Əlavə məlumat (`demo-007`):** `response_type = ADDITIONAL_INFO`,
  `status = null`. Yalnız boş sahə (Daniel Reed-in e-poçtu) doldurulur;
  mövcud dəyərlər dəyişdirilmir. Yeni versiya (2) yaranır, status
  `CONFIRMED` qalır, 2-ci nümayəndə hələ də çatışmır.
- **Düzəliş (`demo-009`):** `response_type = CORRECTION`, açıq düzəliş
  sübutu ("Əvvəlki məktubumuza düzəliş edirik"). Yeni versiya (2) `PARTIAL`
  statusu ilə cari olur; əvvəlki versiya (1, `CONFIRMED`) tarixçədə qalır.
- **Düzəlişdən sonra yoxlama bayrağı:** bayraq cari versiyaya aiddir. Açıq
  `CORRECTION` əvvəlki problemi tam həll etdikdə bayrağı sıfırlaya bilər.
  `demo-009`-dan sonra versiya 2-də bir tam nümayəndə var, ona görə bayraq
  `false` olur; versiya 1 və onun `MORE_THAN_TWO_REPRESENTATIVES` səbəbi
  tarixçədə (`previous_versions`) saxlanılır. Heç bir e-poçt, versiya və ya
  emal qeydi silinmir.
- `expected_ai_output` — **yalnız həmin məktubun** AI nəticəsidir.
  `expected_current_response_after_processing` — emaldan sonra təşkilatın
  **birləşdirilmiş cari vəziyyətidir** (versiya tarixçəsi ilə).

## Status və əl ilə yoxlama fərqi (D9)

- **Status** yalnız iştirak qərarını göstərir.
- **Əl ilə yoxlama bayrağı** (`needs_manual_review`) məlumatın tamlığı və
  təhlükəsizlik problemləri üçündür.
- Məsələn, `demo-002` `CONFIRMED` statusunu saxlayır, amma 2-ci nümayəndə
  olmadığı üçün əl ilə yoxlama tələb olunur. Çatışmayan ad statusu
  `PARTIAL` etmir.
- `NEEDS_REVIEW` statusu yalnız qərar və ya təşkilatın kimliyi etibarlı
  müəyyən edilə bilmədikdə istifadə olunur (`demo-006`).

## `expected_results.json` sahələri

`provider_message_id`, `scenario`, `language`, `organization_id`,
`expected_match_method`, `expected_response_type`, `expected_status`,
`expected_ai_output` (ARCHITECTURE §5.1 sxeminə tam uyğun, 12 açar),
`expected_processing_action`, `expected_manual_review` və
`expected_review_reasons` (emaldan sonra cari cavab üçün),
`expected_current_response_after_processing`, `expected_duplicate_of`.

Cari cavabda iki əlaqə ünvanı fərqləndirilir:

- `contact_email` — həmişə təşkilatın `organizations.csv`-dəki ilkin dəvət
  ünvanı (`invited_contact_email`); alternativ göndərən onu əvəz etmir.
- `response_sender_email` — cari versiyanın mənbə məktubunu faktiki göndərən
  ünvan. Məsələn, `demo-006`: `contact_email` =
  `secretary@caspian-data-institute.example.test`, `response_sender_email` =
  `a.petrova@caspian-data-institute.example.test`.

## Əl ilə yoxlama qaydası

1. Layihə qovluğunda testləri işə salın:
   `.venv\Scripts\python.exe -m pytest -q tests/test_demo_dataset.py`
2. `emails.json`-da hər `expected_ai_output.evidence` sitatının məktub
   mətnində hərfi-hərfinə olduğunu yoxlayın.
3. `demo-010` və `demo-001`-in göndərən, mövzu və mətninin eyni olduğunu
   müqayisə edin.
4. `demo-006`-nın göndərəninin dəvət olunmuş ünvan olmadığını, lakin
   `thread_id` və domenin ORG-006-ya uyğun olduğunu yoxlayın.

Testlər yalnız faylları yoxlayır; OpenAI, Gmail və ya Google xidmətlərinə
müraciət etmir.
