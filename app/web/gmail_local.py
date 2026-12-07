"""Optional read-only Gmail adapter. Only an explicitly bound test mailbox and custom label.
Never returns tokens or sends/deletes/modifies mail. Local authorized-user grant required.
"""
import base64
import json
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from pathlib import Path
from app.agent.contracts import IncomingEmail

SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'
class GmailLocalError(RuntimeError): pass

def configured(s):
    return bool(s.gmail_authorized_user_file and s.gmail_test_email and s.gmail_label_id)

def service(s):
    if not configured(s): raise GmailLocalError('Test Gmail hesabı, OAuth faylı və xüsusi label ID tələb olunur.')
    path = Path(s.gmail_authorized_user_file).expanduser()
    if not path.is_file(): raise GmailLocalError('Gmail OAuth token faylı yoxdur. Gmail-Authorize.cmd faylını açın və hesabı təsdiqləyin.')
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        grant=json.loads(path.read_text(encoding='utf-8-sig'))
        if 'installed' in grant or 'web' in grant: raise GmailLocalError('Bu OAuth Client faylıdır, giriş tokeni deyil. Gmail-Authorize.cmd ilə token yaradın.')
        scopes=grant.get('scopes', [])
        if isinstance(scopes,str): scopes=scopes.split()
        if set(scopes)!={SCOPE} or grant.get('type','authorized_user')!='authorized_user':
            raise GmailLocalError('OAuth faylında yalnız gmail.readonly icazəsi olmalıdır.')
        if not grant.get('refresh_token'): raise GmailLocalError('OAuth refresh token yoxdur.')
        creds=Credentials.from_authorized_user_info(grant, [SCOPE]);creds.refresh(Request())
        granted=creds.granted_scopes
        if granted and set(granted)!={SCOPE}: raise GmailLocalError('Gmail icazələri uyğun deyil.')
        svc=build('gmail','v1',credentials=creds,cache_discovery=False)
        profile=svc.users().getProfile(userId='me').execute()
        if profile.get('emailAddress','').casefold()!=s.gmail_test_email.strip().casefold():
            raise GmailLocalError('OAuth hesabı təsdiqlənmiş test hesabına uyğun deyil.')
        label=svc.users().labels().get(userId='me',id=s.gmail_label_id).execute()
        if label.get('type')!='user' or label.get('id')!=s.gmail_label_id:
            raise GmailLocalError('Yalnız xüsusi tədbir label-i qəbul edilir.')
        return svc,label
    except GmailLocalError: raise
    except Exception as exc:
        status=getattr(getattr(exc,'resp',None),'status',None)
        if isinstance(exc,ImportError): message='Gmail kitabxanaları yoxdur. Start-EventRSVP.cmd ilə quraşdırın.'
        elif isinstance(exc,(ValueError,TypeError)): message='Gmail token faylı düzgün JSON formatında deyil. Yenidən icazə verin.'
        elif type(exc).__name__=='RefreshError': message='Gmail tokeni vaxtı bitib və ya ləğv olunub. Gmail-Authorize.cmd ilə yenidən giriş edin.'
        elif status==404: message='Gmail label tapılmadı. Gmail-Authorize.cmd ilə düzgün xüsusi label seçin.'
        elif status==403: message='Gmail API giriş icazəsi yoxdur. Gmail API, test istifadəçisi və readonly icazəsini yoxlayın.'
        elif status==429: message='Gmail sorğu limiti aşılıb.'
        else: message='Gmail bağlantısı alınmadı. OAuth faylı, icazələr və şəbəkəni yoxlayın.'
        raise GmailLocalError(message) from None

def parse_message(item):
    try:
        raw=item['raw'];msg=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw+'='*(-len(raw)%4)))
        part=msg.get_body(preferencelist=('plain',))
        # HTML-only mail is never rendered or sent to the model as raw HTML.
        body=part.get_content() if part is not None else ''
        if not isinstance(body,str): body=''
        return IncomingEmail(source='gmail',provider_message_id=item['id'],sender_email=parseaddr(str(msg.get('From','')))[1],thread_id=item.get('threadId'),subject=str(msg.get('Subject','')),rfc_message_id=str(msg.get('Message-ID','')) or None,received_at=datetime.fromtimestamp(int(item['internalDate'])/1000,timezone.utc).isoformat(),body=body)
    except Exception: raise GmailLocalError('Məktubun RFC formatı oxunmadı.') from None

def read_event(s, *, limit=100):
    svc,_=service(s); messages=[]; token=None; ids=set(); skipped=0
    # Fail closed before processing if a batch is too large; never process a partial page silently.
    try:
        while True:
            page=svc.users().messages().list(userId='me',labelIds=[s.gmail_label_id],maxResults=min(limit+1,100),pageToken=token).execute()
            ids.update(row['id'] for row in page.get('messages',[]))
            if len(ids)>limit: raise GmailLocalError('Label-də 100-dən çox məktub var. Test label-ini daraldın.')
            token=page.get('nextPageToken')
            if not token: break
        for mid in sorted(ids):
            item=svc.users().messages().get(userId='me',id=mid,format='raw').execute()
            if s.gmail_label_id not in item.get('labelIds',[]): skipped+=1;continue
            messages.append(parse_message(item))
    except GmailLocalError: raise
    except Exception: raise GmailLocalError('Test label-indəki məktubları oxumaq mümkün olmadı.') from None
    return sorted(messages,key=lambda e:datetime.fromisoformat(e.received_at)),skipped
