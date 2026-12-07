"""Live synthetic test. Prints only safe diagnostic codes; no email or key."""
from app.config import load_settings
from app.analyzer import analyze_email, EmailInput
from app.gemini_native import user_message, is_gemini

def main():
    settings=load_settings()
    if not is_gemini(settings):
        print('Gemini konfiqurasiyasini yoxlayin. Setup-Gemini.cmd'); return 1
    print('Model:',settings.openai_model)
    print('Google Gemini native API | Synthetic request (provider quota may apply).')
    result=analyze_email(EmailInput(subject='Synthetic test',body='Our organization cannot attend the event due to workload.'),settings=settings)
    if not result.ok:
        print(result.error_code, user_message(result)); return 1
    print('LIVE RESPONSE OK | Model:',result.model,'| Status:',result.output.get('status'))
    if result.output.get('status')!='REJECTED':
        print('Connection works, but synthetic classification is incorrect.');return 2
    return 0
if __name__=='__main__':raise SystemExit(main())
