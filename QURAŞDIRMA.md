# EventRSVP AI — Google Integration Edition

## 1. İşə salma

1. Əvvəlki serveri Ctrl+C ilə dayandırın. ZIP-i ayrıca qovluğa çıxarın.
2. Start-EventRSVP.cmd faylını açın. http://127.0.0.1:8501/ ünvanına keçin.
3. Tənzimləmələrdə AI bağlantısını yoxlayın. Əvvəlki Gemini açarı saxlanılıb. Gemini 503 Google xidmətinin müvəqqəti əlçatmazlığıdır; təkrar sorğu və əvvəlki Flash-Lite fallback qorunub. Live AI sınağı yalnız Google cavab verdikdə uğurlu sayılır.

## 2. Google bağlantıları

Drive qovluğu: EventRSVP AI. Cədvəl: EventRSVP Responses. ID-lər .env-də hazırdır. Gmail test hesabı və label ID də əvvəlki konfiqurasiyadan götürülüb. credentials/credentials.json göndərilmiş Desktop OAuth client faylıdır, token deyil.

Google Cloud Console-da **məhz bu OAuth Client-in aid olduğu layihədə** Gmail API, Google Sheets API və Google Drive API aktiv olmalıdır. OAuth consent ekranında öz təsdiqlənmiş hesabınızı test user kimi əlavə edin (External/Testing-dirsə). Sheets üçün `https://www.googleapis.com/auth/spreadsheets` və `https://www.googleapis.com/auth/drive.metadata.readonly`; Gmail üçün `https://www.googleapis.com/auth/gmail.readonly` icazələri tələb olunur. OAuth ekranı icazə istədikdə yalnız təsdiqlənmiş hesabınızla giriş edin. Sheets tokeni Gmail tokenindən ayrıdır; geniş Sheets yazma icazəsi istəmirsinizsə mövcud service-account üsulundan istifadə edə bilərsiniz.

- Serveri dayandırın və **Connect-Google.cmd** faylını açın. Bu fayl iki ayrı OAuth girişini başladır. Alternativ: Gmail-Authorize.cmd, Google-Sheets-Authorize.cmd.
- Gmail üçün əvvəlcədən təyin edilmiş hesabı seçin. Köhnə label artıq mövcud deyilsə, təsdiqlənmiş xüsusi tədbir label-ini siyahıdan seçin. Yalnız həmin label oxunur. Hazır köhnə gmail_token.json varsa, onu credentials qovluğuna köçürmək də mümkündür.
- Sheets üçün verilən cədvələ və qovluğa giriş hüququ olan hesabı seçin. Cədvəl göstərilən qovluqda yerləşməlidir; ilk worksheet boş olmalı və ya layihənin A:V başlıqlarına uyğun olmalıdır. OAuth setup heç bir cədvələ yazmır.
- Giriş təsdiqlənəndə `credentials/gmail_token.json` və `credentials/sheets_token.json` lokal yaradılır. Heç bir token əvvəlcədən uydurulmayıb. Existing token yalnız yeni OAuth uğurla təsdiqləndikdən sonra əvəz edilir.
- Start-EventRSVP.cmd faylını yenidən açın. Settings-də Gmail və Google Sheets üçün canlı bağlantını yoxlayın.
- Alternativ service account: .env-də GOOGLE_SERVICE_ACCOUNT_FILE parametrinə həqiqi service account JSON yolunu yazın və qovluq/cədvəli həmin hesabla paylaşın. Bu parametr dolu olduqda service account prioritetdir.

## 3. Sheets sinxronizasiyası

Əvvəlcə iştirakçı cavablarını emal edin. Hesabatlar bölməsindən sinxronizasiya planına baxın. Google-Sheets-Sync.cmd faylı əvvəlcə planı göstərir; Project Lead təsdiqindən sonra fingerprint daxil edin. Enter ilə ləğv edə bilərsiniz. Mövcud qoruma mexanizmləri və RAW yazma saxlanılıb. Cədvələ təsdiqsiz yazılmır.

## 4. Test və məhdudiyyətlər

112 seçilmiş avtomatlaşdırılmış test keçib. Google OAuth SDK bu sınaq mühitində mövcud olmadığından yeni adapterin testləri sintetik klientlə aparılıb; tam Sheets SDK test paketi icra edilməyib. Canlı Gemini, Gmail və Sheets sorğuları bu buraxılışda təsdiqlənməyib. Drive və Sheet ID-lərinin mövcudluğu bağlı Drive vasitəsilə yoxlanılıb, lakin lokal tətbiqin giriş icazəsini bu yoxlama əvəz etmir. UI JavaScript syntax yoxlaması keçib; bütün brauzer və accessibility testləri təkrarlanmayıb.

## 5. Təhlükəsizlik

Bu şəxsi ZIP-də əvvəlki Gemini açarı və istifadəçinin göndərdiyi OAuth client konfiqurasiyası var. ZIP-i paylaşmayın və .env/credentials fayllarını GitHub-a göndərməyin. Paylaşılmış açarı yeniləmək tövsiyə olunur. OAuth tokenləri yalnız öz kompüterinizdə saxlayın. İctimai serverə yerləşdirməyin; localhost MVP-dir. Həqiqi e-poçtları AI modelinə göndərməzdən əvvəl təşkilatın razılığını təmin edin.
