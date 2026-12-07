"""Real FastAPI server + SQLite; browser uses a Python network bridge if sandboxed."""
import os,sys,time,tempfile,subprocess
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1];out=root/'qa-output';out.mkdir(exist_ok=True)
base='http://127.0.0.1:8501'; virtual='http://eventrsvp.test'; headers={'X-Event-Agent-Request':'1','Origin':base}
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,'DATABASE_PATH':str(Path(td)/'db.sqlite'),'OPENAI_API_KEY':'','OPENAI_MODEL':'','GMAIL_AUTHORIZED_USER_FILE':'','GMAIL_TEST_EMAIL':'','GMAIL_LABEL_ID':''}
 proc=subprocess.Popen([sys.executable,'-m','app.web.launch'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  with httpx.Client(base_url=base,trust_env=False,timeout=20) as c:
   for _ in range(100):
    try:
     if c.get('/api/v1/health').is_success:break
    except httpx.HTTPError:pass
    if proc.poll() is not None:raise RuntimeError('server exited')
    time.sleep(.1)
   assert c.get('/api/v1/organizations').json()['total']==200
   assert all(o['initial_status']=='WAITING' for o in c.get('/api/v1/organizations').json()['items'])
   assert c.post('/api/v1/workspace/check-gmail',json={},headers=headers).status_code==503
   assert c.post('/api/v1/workspace/evaluate-ai',json={},headers=headers).status_code==503
   r=c.post('/api/v1/workspace/demo-walkthrough',json={},headers=headers);assert r.is_success and r.json()['csv_rows']==3,r.text
   assert c.get('/api/v1/organizations').json()['total']==200
   assert c.get('/api/v1/responses').json()['total']==0
   assert c.post('/api/v1/workspace/demo-walkthrough',json={},headers={**headers,'Origin':'https://bad.example'}).status_code==403
   print('Real API checks: persisted 200 initial statuses, isolated demo, no-key and foreign-origin guards PASS',flush=True)
   with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':1440,'height':1000});errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    import base64
    def bridge(path,options):
     rr=c.request(options.get('method','GET'),path,headers={**options.get('headers',{}),'Origin':base},content=options.get('body'))
     return {'status':rr.status_code,'body':rr.text}
    p.expose_function('workspaceHttp',bridge)
    # Browser networking is disabled in this environment; serve real HTML/CSS/JS via HTTP bridge.
    p.evaluate("()=>{const data={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>data[k]??null,setItem:(k,v)=>{data[k]=String(v)},removeItem:k=>delete data[k]}});window.fetch=async(path,options={})=>{const r=await window.workspaceHttp(path,options);return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json'}})}}")
    svg='data:image/svg+xml;base64,'+base64.b64encode(c.get('/site/mark.svg').content).decode()
    def open_page(path,css,js):
     html=c.get(path).text.replace(f'<link rel="stylesheet" href="{css}">','').replace(f'<script src="{js}" defer></script>','').replace('/site/mark.svg',svg)
     p.set_content(html);p.add_style_tag(content=c.get(css).text);p.add_script_tag(content=('(()=>{'+c.get(js).text+'})()' if 'landing.js' in js else c.get(js).text))
    open_page('/','/site/landing.css','/site/landing.js');p.locator('h1').wait_for();p.screenshot(path=str(out/'final-landing.png'),full_page=True)
    checks=0
    for theme in ('light','dark'):
     if p.locator('html').get_attribute('data-theme')!=theme:p.locator('#landing-theme').click()
     for w in (320,375,390,768,1024,1366,1440,1920):
      p.set_viewport_size({'width':w,'height':900});assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),('landing',theme,w);checks+=1
    p.set_viewport_size({'width':1440,'height':1000});p.wait_for_timeout(250);p.screenshot(path=str(out/'harmony-landing-dark.png'),full_page=True);open_page('/workspace/','/workspace/style.css','/workspace/app.js');p.locator('#dialog-title').get_by_text('İş sahəsinə xoş gəlmisiniz').wait_for();assert p.locator('html').get_attribute('data-theme')=='dark'
    p.locator('#guide-demo').click();p.get_by_text('Offline nümunə',exact=False).wait_for();p.locator('#demo-export').wait_for();p.screenshot(path=str(out/'final-demo.png'));p.locator('#demo-close').click();p.locator('#theme').click();p.wait_for_timeout(250);p.screenshot(path=str(out/'final-dashboard.png'),full_page=True);p.locator('.legend-link').filter(has_text='Cavab gözlənilir').click();p.get_by_role('heading',name='İştirakçılar',exact=True).wait_for();assert p.locator('#status').input_value()=='WAITING';p.locator('.nav-link[href=\"#overview\"]').click();p.get_by_role('heading',name='İcmal',exact=True).wait_for();print('Chart to filtered participants: PASS',flush=True)
    routes={'overview':'İcmal','participants':'İştirakçılar','inbox':'Gələn məktublar','review':'Yoxlama növbəsi','reports':'Hesabatlar','settings':'Tənzimləmələr'}
    for theme in ('light','dark'):
     if p.locator('html').get_attribute('data-theme')!=theme:p.locator('#theme').click()
     for w in (320,375,390,768,1024,1366,1440,1920):
      p.set_viewport_size({'width':w,'height':900})
      for route,heading in routes.items():
       p.evaluate('(r)=>location.hash=r',route);p.get_by_role('heading',name=heading,exact=True).wait_for();assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),(route,theme,w);checks+=1
    p.set_viewport_size({'width':1440,'height':1000});p.evaluate('location.hash="overview"');p.get_by_role('heading',name='İcmal',exact=True).wait_for();p.screenshot(path=str(out/'final-dark.png'),full_page=True)
    p.locator('#theme').click();p.set_viewport_size({'width':390,'height':844});p.wait_for_timeout(250);p.screenshot(path=str(out/'final-mobile.png'),full_page=True);p.locator('#menu').click();p.keyboard.press('Escape');assert p.locator('#menu').get_attribute('aria-expanded')=='false';assert p.locator('#menu').evaluate('(e)=>e===document.activeElement');assert p.evaluate("localStorage.getItem('eventrsvp-guide-seen')")=='1';assert not errors,errors
    print(f'Browser: {checks} light/dark reflow checks, persistent theme, onboarding, isolated demo, keyboard menu, saved onboarding: PASS; JS errors 0',flush=True);b.close()
 finally:proc.terminate();proc.wait(timeout=10)
