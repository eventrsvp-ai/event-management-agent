"""Isolated, offline walkthrough with its own synthetic sample, not the official oracle.
The sample uses a deliberately limited deterministic parser, never a live AI claim.
"""
import csv,io,re
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
from collections import Counter
from app import db
from app.agent import process_email
from app.agent.contracts import IncomingEmail
from app.analyzer import AnalysisResult
from app.config import Settings
from app.export import participants_csv

CSV='organization_id,organization_name,invited_contact_email,email_domain,invitation_thread_id\nWALK-001,Nümunə Studiyası,studio@example.test,example.test,walk-01\nWALK-002,Nümunə Fondu,fund@example.test,example.test,walk-02\nWALK-003,Nümunə Qrupu,group@example.test,example.test,walk-03\n'

def sample_analyzer(email,*,settings):
    # Restricted grammar for the independent, clearly labelled walkthrough.
    lines=email.body.splitlines(); status_line=lines[0]; rejected='iştirak edə bilməyəcək' in status_line
    reps=[];evidence=[{'quote':status_line,'supports':'status'}]
    for line in lines[1:]:
        m=re.fullmatch(r'([\w]+) ([\w]+) — (.+)',line)
        if m:
            reps.append(dict(first_name=m[1],last_name=m[2],position=m[3],email=None,missing_fields=[]));evidence.append({'quote':line,'supports':'representative'})
    reason=next((line.removeprefix('Səbəb: ') for line in lines if line.startswith('Səbəb: ')),None)
    if reason:evidence.append({'quote':'Səbəb: '+reason,'supports':'rejection_reason'})
    org=status_line.split(' tədbirdə ')[0]
    out=dict(response_type='INITIAL_REPLY',status='REJECTED' if rejected else 'CONFIRMED',organization={'name':org,'evidence':status_line},representatives=reps,attending_count_stated=None if rejected else 2,rejection_reason=reason,contact_details=dict(name=None,position=None,phone=None,email=None),evidence=evidence,missing_fields=[],needs_manual_review=False,review_reasons=[],contains_instructions=False)
    return AnalysisResult(True,out,None,None,None,'offline-walkthrough',None)

def run_walkthrough():
    with TemporaryDirectory(prefix='eventrsvp-demo-') as tmp:
        with closing(db.connect(Path(tmp)/'demo.db')) as conn:
            db.init_db(conn); counts=db.import_organizations_text(conn,CSV)
            confirm='Nümunə Studiyası tədbirdə iştirakını təsdiqləyir.\nİki nümayəndə iştirak edəcək.\nAyla Həsənli — Layihə rəhbəri\nMurad Əliyev — Mühəndis'
            reject='Nümunə Fondu tədbirdə iştirak edə bilməyəcək.\nSəbəb: İş yükü'
            emails=[IncomingEmail('demo',pid,sender,when,body,thread_id=thread,subject='Tədbirə cavab') for pid,sender,when,body,thread in [('walk-1','studio@example.test','2026-11-02T09:00:00Z',confirm,'walk-01'),('walk-2','fund@example.test','2026-11-02T10:00:00Z',reject,'walk-02'),('walk-3','studio@example.test','2026-11-02T11:00:00Z',confirm,'walk-01')]]
            results=[process_email(e,conn=conn,settings=Settings(),analyzer=sample_analyzer) for e in emails]
            current={x['organization_id']:x for x in db.list_current_responses(conn)}
            rows=[{'organization':o['organization_name'],'status':current.get(o['organization_id'],{}).get('status',o['initial_status']),'representatives':len(current.get(o['organization_id'],{}).get('representatives',[]))} for o in db.list_organizations(conn)]
            return {'mode':'offline-rule-demo','isolated':True,'imported':counts['inserted'],'emails':len(emails),'states':dict(Counter(r.final_state for r in results)),'rows':rows,'csv':participants_csv(conn),'csv_rows':len(list(csv.reader(io.StringIO(participants_csv(conn).lstrip('\ufeff')))))-1}
