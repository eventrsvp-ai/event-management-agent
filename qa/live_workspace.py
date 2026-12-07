"""Local end-to-end smoke test against actual FastAPI + SQLite. No external AI."""
import csv, io, os, sys, subprocess, tempfile, time
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
preview=Path(os.environ.get('EVENTRSVP_PREVIEW_DIR',str(root/'qa-output')));preview.mkdir(parents=True,exist_ok=True)
base='http://127.0.0.1:8501'; headers={'X-Event-Agent-Request':'1','Origin':base}
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,'DATABASE_PATH':str(Path(td)/'workspace.db'),'OPENAI_API_KEY':'','OPENAI_MODEL':'','GOOGLE_SERVICE_ACCOUNT_FILE':'','GOOGLE_DRIVE_FOLDER_ID':'','GOOGLE_SHEET_ID':''}
 proc=subprocess.Popen([sys.executable,'-m','app.web.launch'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  with httpx.Client(base_url=base,timeout=5,trust_env=False) as c:
   for _ in range(100):
    try:
     if c.get('/api/v1/health').status_code==200:break
    except httpx.HTTPError:pass
    if proc.poll() is not None:raise RuntimeError('server exited')
    time.sleep(.1)
   assert c.get('/api/v1/organizations').json()['total']==200
   csv_text=(root/'data/demo/invitations_200.csv').read_text(encoding='utf-8')
   r=c.post('/api/v1/workspace/csv-preview',json={'csv_text':csv_text},headers=headers);assert r.status_code==200,r.text;assert r.json()=={'inserted':0,'unchanged':200,'total':200,'written':False},r.json()
   new=csv_text.splitlines()[0]+'\nORG-QA-201,QA organization,qa@example.test,example.test,thread-qa-201\n'
   r=c.post('/api/v1/workspace/csv-preview',json={'csv_text':new},headers=headers);assert r.status_code==200,r.text;assert r.json()['inserted']==1
   assert c.get('/api/v1/organizations').json()['total']==200
   assert c.post('/api/v1/workspace/csv-preview',json={'csv_text':'invalid'},headers=headers).status_code==422
   assert c.post('/api/v1/workspace/csv-preview',json={'csv_text':new},headers={**headers,'Origin':'https://example.com'}).status_code==403
   assert c.post('/api/v1/actions/import-organizations',json={'csv_text':new},headers=headers).json()['inserted']==1
   assert c.post('/api/v1/actions/import-organizations',json={'csv_text':new},headers=headers).json()['unchanged']==1
   assert c.get('/api/v1/organizations').json()['total']==201
   assert len(list(csv.reader(io.StringIO(c.get('/api/v1/responses/export.csv').text.lstrip('\ufeff')))))==202
   assert c.post('/api/v1/workspace/process-demo',json={'retry_failed':True},headers=headers).status_code==503
   assert c.post('/api/v1/workspace/retry-email/1',json={},headers=headers).status_code==503
   assert c.post('/api/v1/workspace/check-ai',json={},headers=headers).status_code==503
   assert c.post('/api/v1/workspace/check-sheets',json={},headers=headers).status_code==503
   assert c.post('/api/v1/workspace/sheets-preview',json={},headers=headers).status_code==503
   print('Real API: bootstrap and all endpoint assertions passed (bootstrap, dry-run, actual import, duplicate, export, security, missing integration config).',flush=True)
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':1440,'height':1000});errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
   # In restricted browser environments use a Python HTTP bridge, not fixtures.
   if os.environ.get('EVENTRSVP_HTTP_BRIDGE')=='1':
    def bridge(path,options):
     with httpx.Client(base_url=base,timeout=120,trust_env=False) as c:
      response=c.request(options.get('method','GET'),path,headers={**options.get('headers',{}),'Origin':base},content=options.get('body'))
      return {'status':response.status_code,'body':response.text}
    p.expose_function('workspaceHttp',bridge)
    html=(root/'app/web/static/index.html').read_text().replace('<link rel="stylesheet" href="/workspace/style.css">','').replace('<script src="/workspace/app.js" defer></script>','')
    p.set_content(html);p.add_style_tag(path=str(root/'app/web/static/style.css'));p.evaluate("()=>{window.fetch=async (path,options={})=>{const r=await window.workspaceHttp(path,options);return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json'}})}}");p.add_script_tag(path=str(root/'app/web/static/app.js'))
   else: p.goto(base+'/workspace/')
   p.get_by_role('heading',name='İcmal',exact=True).wait_for();p.screenshot(path=str(preview/'desktop.png'),full_page=True)
   routes={'overview':'İcmal','participants':'İştirakçılar','inbox':'Gələn məktublar','review':'Yoxlama növbəsi','reports':'Hesabatlar','settings':'Tənzimləmələr'};checks=0
   for width in [320,375,390,768,1024,1366,1440,1920]:
    p.set_viewport_size({'width':width,'height':900})
    for route,heading in routes.items():
     p.evaluate('(r)=>location.hash=r',route);p.get_by_role('heading',name=heading,exact=True).wait_for();assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,route);checks+=1
   print(f'Real browser: {checks} responsive checks passed.',flush=True)
   p.set_viewport_size({'width':390,'height':844});p.evaluate('location.hash="overview"');p.get_by_role('heading',name='İcmal',exact=True).wait_for();p.screenshot(path=str(preview/'mobile.png'),full_page=True)
   p.locator('#menu').click();p.get_by_role('navigation').get_by_role('link',name='İştirakçılar').click();p.locator('#search').fill('ORG-QA-201');assert p.locator('.cards-mobile article').count()==1;p.locator('#clear').click();p.locator('#next').click();assert '13–24' in p.locator('.pagination').inner_text();p.locator('#upload').click();p.locator('#csv-file').set_input_files(str(root/'data/demo/invitations_200.csv'));p.locator('#check-csv').click();p.get_by_text('Hələ bazaya heç nə yazılmayıb.').wait_for();p.locator('#import-confirm').check();p.locator('#import-submit').click();p.get_by_text('İdxal tamamlandı:',exact=False).wait_for();p.evaluate('location.hash="inbox"');p.get_by_role('heading',name='Gələn məktublar',exact=True).wait_for();p.locator('.mail').first.click();p.get_by_role('heading',name='Məktubun mətni').wait_for();p.evaluate('location.hash="settings"');p.get_by_role('heading',name='Tənzimləmələr',exact=True).wait_for();p.locator('#ai-check').click();p.locator('#ai-result.failed').wait_for();assert not errors,errors
   p.set_viewport_size({'width':1440,'height':1000});p.evaluate('location.hash="participants"');p.get_by_role('heading',name='İştirakçılar',exact=True).wait_for();p.screenshot(path=str(preview/'participants.png'),full_page=True)
   p.evaluate('location.hash="settings"');p.get_by_role('heading',name='Tənzimləmələr',exact=True).wait_for();p.screenshot(path=str(preview/'settings.png'),full_page=True)
   print('Browser interactions: mobile menu, participant search/pagination, actual CSV preview + import, inbox detail, missing AI warning; no JS errors.',flush=True);b.close()
 finally:
  proc.terminate();proc.wait(timeout=10)
