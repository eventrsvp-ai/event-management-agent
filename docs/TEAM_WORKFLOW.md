# Komanda iş qaydaları — Tədbir İdarəetmə Agenti

Bu sənəd komandanın repozitoriyada təhlükəsiz və ardıcıl işləməsi üçün
qaydaları təsvir edir. Layihə Rəhbəri ümumi arxitektura, fazalararası
inteqrasiya və yekun qəbul üçün cavabdehdir. Hər fazanın bir əsas sahibi olur
və həmin şəxs fazanı kod, test, sənədləşdirmə və hesabat daxil olmaqla
başdan sona çatdırır.
Cari sıra: Phase 5 qəbul edilib; Phase 6 inteqrasiya və real Google yoxlaması
gözləyir; sonra YunisSadig Phase 7-ni (#35–#42) icra edəcək. Phase 8–12 ayrıca
təsdiqədək bu icra əhatəsinə daxil deyil.

> **Vacib:** bu qaydalar tövsiyədir. GitHub-da branch protection, CI və
> əməkdaşların dəvəti hələ qurulmayıb — bunları layihə sahibi edir.

## 1. Əsas prinsiplər

1. `main` həmişə işlək və testləri keçən vəziyyətdə olmalıdır.
2. `main`-ə birbaşa commit və push edilmir. Axın:
   `main` → feature branch → Pull Request → review → merge.
3. Hər iş təsdiqlənmiş mərhələyə aiddir. Mərhələ layihə sahibinin açıq
   icazəsi ilə başlayır (status: [PROJECT_STATUS.md](PROJECT_STATUS.md)).
4. Təsdiqlənmiş arxitektura, sxem (§5.1), baza modeli və biznes qaydaları
   sahibin icazəsi olmadan dəyişdirilmir.
5. Sirlər heç vaxt repozitoriyaya düşmür.

## 2. Repozitoriyanın klonlanması

```powershell
git clone https://github.com/eminsultanov7777/event-management-agent.git
```
```powershell
cd event-management-agent
```

Repozitoriya özəldir — giriş üçün layihə sahibinin dəvəti lazımdır.

## 3. Python mühiti və asılılıqlar

```powershell
py -3.13 -m venv .venv
```
```powershell
.\.venv\Scripts\Activate.ps1
```
```powershell
python -m pip install -r requirements.txt
```
```powershell
Copy-Item .env.example .env
```

- Yalnız **Python 3.13** istifadə edin (`py` default olaraq başqa versiya seçə bilər).
- `.venv` hər developerin öz kompüterindədir və commit edilmir.
- Yeni asılılıq yalnız mərhələ planında təsdiqləndikdən sonra, dəqiq
  versiya ilə (`paket==X.Y.Z`) `requirements.txt`-ə əlavə olunur; sonra
  `python -m pip check` işə salınır.

## 4. Branch-lar

Hər tapşırıq üçün `main`-in son vəziyyətindən yeni branch:

```powershell
git switch main
```
```powershell
git pull origin main
```
```powershell
git switch -c feature/phase-5-matching
```

### Adlandırma

| Prefiks | Nə üçün | Nümunə |
|---------|---------|--------|
| `feature/phase-N-…` | Yeni funksionallıq | `feature/phase-5-duplicate-detection` |
| `fix/…` | Xətanın düzəldilməsi | `fix/analyzer-tag-neutralization` |
| `docs/…` | Yalnız sənədlər | `docs/update-roadmap` |
| `test/…` | Yalnız testlər | `test/phase-5-regression` |
| `chore/…` | Konfiqurasiya, asılılıqlar | `chore/pin-dependencies` |

Kiçik hərflər və defis istifadə edin. Bir branch — bir məntiqi dəyişiklik.

## 5. Commit mesajları

Format: `tip: qısa təsvir` (ingilis dilində, əmr formasında).

| Tip | İstifadə |
|-----|----------|
| `feat` | yeni funksionallıq |
| `fix` | xəta düzəlişi |
| `docs` | sənədlər |
| `test` | testlər |
| `chore` | konfiqurasiya, asılılıqlar |
| `refactor` | davranışı dəyişməyən struktur dəyişikliyi |

Nümunələr: `feat: add organization matching`, `fix: reject duplicate JSON keys`.

- Fayllar adları ilə stage edilir; `git add .` istifadə etməyin.
- Commit-dən əvvəl `git diff --cached` ilə nəyin daxil olduğunu yoxlayın.

## 6. Pull Request axını

1. Branch-ı push edin: `git push -u origin <branch-adı>`.
2. GitHub-da `main`-ə Pull Request açın. Şablon avtomatik doldurulur
   (`.github/pull_request_template.md`).
3. PR-da göstərin: mərhələ, əhatə dairəsi, edilən testlər, sənəd
   yeniləmələri, təhlükəsizlik qeydləri.
4. Layihə Rəhbəri arxitektura, scope və yekun qəbul üzrə səlahiyyətlidir.
   Müəllif öz PR-ına müstəqil approval vermiş sayılmır; Codex də özünü
   müstəqil reviewer kimi qəbul etmir. Digər üzvlərin review-u faydalıdır,
   lakin əlçatanlıqları Phase 5–7 core işi bloklamır.
5. Review şərhləri həll edildikdən və yoxlama nəticələri qeyd edildikdən sonra
   merge edilir.

## 7. Code review gözləntiləri

Reviewer yoxlayır:

- dəyişiklik təsdiqlənmiş mərhələnin əhatəsindədir;
- testlər əlavə olunub və keçir; köhnə testlər silinməyib və zəiflədilməyib;
- sxem, baza və biznes qaydaları icazəsiz dəyişdirilməyib;
- sirr, `.env`, baza faylı və ya şəxsi məlumat yoxdur;
- istifadəçiyə görünən mətnlər azərbaycan dilindədir;
- sənədlər ([PROJECT_STATUS.md](PROJECT_STATUS.md) və s.) yenilənib.

Review konkret olmalıdır: fayl, sətir, səbəb, tövsiyə.

## 8. PR-dan əvvəl mütləq yoxlamalar

```powershell
$env:RUN_LIVE_OPENAI_TESTS = "0"
python -m pytest -q
```
```powershell
python -m pip check
```
```powershell
git diff --check
```
```powershell
python -m streamlit run app/main.py
```

Tətbiqi əl ilə başladarkən `DATABASE_PATH`-i `$env:TEMP` altındakı ayrıca
disposable SQLite faylına yönəldin; mövcud istifadəçi bazasını yoxlama üçün
istifadə etməyin. API və Streamlit-i yalnız `127.0.0.1`-ə bağlayın. Nəticələri
PR-a yazın. Real OpenAI testlərini yalnız açıq şəkildə aktivləşdirin və real
uğurlu sorğu olmadan live yoxlama iddiası irəli sürməyin. Mock testləri live
yoxlama deyil.

## 9. Merge qaydası

- Yalnız review təsdiqi və bütün testlər keçdikdən sonra.
- Tövsiyə: **Squash and merge** (bir PR — bir commit, mesaj §5 formatında).
- `main`-ə force push, tarixçənin yenidən yazılması və `reset --hard` qadağandır.
- Merge-dən sonra branch silinə bilər.

## 10. Konfliktlərin həlli

```powershell
git switch <branch-adı>
```
```powershell
git fetch origin
```
```powershell
git merge origin/main
```

- Konflikti lokal həll edin, testləri yenidən işə salın, sonra push edin.
- Başqasının kodunu anlamadan silməyin — müəlliflə danışın.
- Paylaşılan branch-larda force push etməyin.
- `docs/PROJECT_STATUS.md` kimi ümumi sənədlərdə konflikt olarsa, Member 1 həll edir.

## 11. `.env` və kredensialların qorunması

- `.env`, `credentials/`, `*service-account*.json`, `token.json`, `*.db`
  `.gitignore`-dadır — bu qaydaları zəiflətməyin.
- Açarları chat-larda, issue-larda, PR-larda, ekran görüntülərində paylaşmayın.
- Testlərdə yalnız uydurma açarlar istifadə olunur.
- Açar təsadüfən commit edilərsə: dərhal layihə sahibinə bildirin; açar
  ləğv edilməlidir (yalnız commit-i silmək kifayət deyil).

## 12. Baza və sxem dəyişiklikləri

- `app/db.py` sxemi (cədvəllər, triggerlər, indekslər, `user_version`) və
  AI sxemi (ARCHITECTURE §5.1) yalnız sahibin təsdiqi ilə dəyişir.
- Sxem dəyişikliyi üçün: təklif (issue) → sahibin təsdiqi → `DECISIONS.md`-də
  yeni qərar → miqrasiya planı → testlər.
- `init_db` köhnə bazaları avtomatik yeniləmir; miqrasiya ayrıca təsdiqlənir.
- Tarixçəni silən və ya dəyişən dəyişikliklər qəbul edilmir.

## 13. Sənədlərin yenilənməsi

| Dəyişiklik | Yenilənməli sənəd |
|------------|-------------------|
| Mərhələnin statusu, test nəticələri | `docs/PROJECT_STATUS.md` |
| Yeni texniki qərar | `docs/DECISIONS.md` |
| Arxitektura, axın, interfeys | `docs/ARCHITECTURE.md` |
| Quraşdırma, əmrlər | `README.md` |
| API endpoint-ləri | `docs/API.md` |

`PROJECT_STATUS.md`-ə yalnız yoxlanılmış faktlar yazılır.

## 14. Mərhələ sahibliyi və qəbul

- Hər fazanın bir əsas sahibi təyin olunur. Sahib həmin fazanın tam nəticəsinə
  cavabdehdir: analiz, implementasiya, testlər, sənədlər və yekun hesabat.
- Layihə Rəhbəri arxitektura və fazalararası uyğunluğu yoxlayır, riskli
  dəyişiklikləri təsdiqləyir və fazanı rəsmi qəbul edir.
- Növbəti fazanın implementasiyası əvvəlki faza `main`-ə inteqrasiya olunub
  qəbul edildikdən sonra başlayır. Dizayn və hazırlıq işi yalnız açıq icazə
  ilə əvvəlcədən aparıla bilər.
- Mövcud issue və sənədlərdə köhnə icra ardıcıllığı varsa, `PROJECT_STATUS.md`
  yeganə cari status mənbəyidir.
- Arxitektura ilə ziddiyyət aşkar olunarsa — dayanın və issue açın.
