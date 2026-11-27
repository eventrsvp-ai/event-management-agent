## Təsvir

<!-- Nə dəyişdi və niyə? -->

## Mərhələ

- [ ] Phase __ (mərhələ nömrəsi): <!-- məs. Phase 5 — Agent məntiqi -->
- [ ] Bu mərhələ layihə sahibi tərəfindən başladılmasına icazə verilib

## Əhatə dairəsinin təsdiqi

- [ ] Dəyişiklik yalnız göstərilən mərhələnin tapşırıqlarına aiddir
- [ ] Növbəti mərhələlərin funksionallığı əlavə edilməyib
- [ ] Baza sxemi dəyişdirilməyib (və ya sahibin təsdiqi var: ___)
- [ ] AI sxemi (ARCHITECTURE §5.1) dəyişdirilməyib (və ya sahibin təsdiqi var: ___)
- [ ] Yeni asılılıq yoxdur (və ya təsdiqlənib və dəqiq versiya ilə əlavə olunub)

## Edilən testlər

- [ ] `python -m pytest -q` — nəticə: ___ passed, ___ skipped
- [ ] `python -m pip check` — nəticə: ___
- [ ] `git diff --check` — təmiz
- [ ] Streamlit işə düşür (`python -m streamlit run app/main.py`)
- [ ] Yeni funksionallıq üçün testlər əlavə olunub
- [ ] Real OpenAI testləri: işə salınıb / atlanıb (mock nəticələr live kimi təqdim edilmir)

## Sənəd yeniləmələri

- [ ] `docs/PROJECT_STATUS.md` (yalnız yoxlanılmış faktlar)
- [ ] `docs/DECISIONS.md` (yeni qərar varsa)
- [ ] `docs/ARCHITECTURE.md` / `README.md` (lazım olduqda)
- [ ] Sənəd dəyişikliyi lazım deyil — səbəb: ___

## Təhlükəsizlik

- [ ] `.env`, açarlar, kredensiallar, baza faylları commit edilməyib
- [ ] Testlərdə yalnız uydurma məlumatlar və açarlar istifadə olunub
- [ ] E-poçt məzmunu etibarsız məlumat kimi qəbul edilir
- [ ] Jurnallarda sirr və ya şəxsi məlumat yoxdur

## Qəbul yoxlama siyahısı (reviewer üçün)

- [ ] Kod mərhələnin razılaşdırılmış qəbul meyarlarına uyğundur
- [ ] Köhnə testlər silinməyib və zəiflədilməyib
- [ ] İstifadəçiyə görünən mətnlər azərbaycan dilindədir
- [ ] Tarixçə (versiyalar, jurnallar) silinmir və dəyişdirilmir
