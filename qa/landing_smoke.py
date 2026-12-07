"""Test new product landing and navigation on a temporary real local database."""
import os, sys, tempfile, subprocess, time
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
preview=Path(os.environ.get('EVENTRSVP_PREVIEW_DIR',str(root/'qa-output')));preview.mkdir(parents=True,exist_ok=True)
base='http://127.0.0.1:8501'
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,'DATABASE_PATH':str(Path(td)/'test.db'),'OPENAI_API_KEY':'','OPENAI_MODEL':'','GOOGLE_SERVICE_ACCOUNT_FILE':'','GOOGLE_DRIVE_FOLDER_ID':'','GOOGLE_SHEET_ID':''}
 proc=subprocess.Popen([sys.executable,'-m','app.web.launch'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  with httpx.Client(base_url=base,trust_env=False,timeout=3) as c:
   for _ in range(100):
    try:
     if c.get('/api/v1/health').is_success:break
    except httpx.HTTPError:pass
    if proc.poll() is not None:raise RuntimeError('server exited')
    time.sleep(.1)
   assert c.get('/').status_code==200 and 'Dəvətlərdən' in c.get('/').text
   for route in ['/site/landing.css','/site/landing.js','/site/mark.svg','/workspace/','/workspace/app.js','/workspace/style.css']:
    assert c.get(route).status_code==200,route
   assert c.get('/api/v1/organizations').json()['total']==200
   print('HTTP routes, assets and seeded SQLite database: PASS',flush=True)
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,args=['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server']);p=b.new_page(viewport={'width':1440,'height':1000});errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
   restricted=os.environ.get('EVENTRSVP_HTTP_BRIDGE')=='1'
   if restricted:
    import base64
    def load_landing():
     with httpx.Client(base_url=base,trust_env=False) as c:
      html=c.get('/').text.replace('<link rel="stylesheet" href="/site/landing.css">','').replace('<script src="/site/landing.js" defer></script>','')
      svg='data:image/svg+xml;base64,'+base64.b64encode(c.get('/site/mark.svg').content).decode()
      p.set_content(html.replace('/site/mark.svg',svg));p.add_style_tag(content=c.get('/site/landing.css').text);p.add_script_tag(content=c.get('/site/landing.js').text)
    load_landing()
   else: p.goto(base+'/')
   p.locator('h1').wait_for();p.screenshot(path=str(preview/'landing-desktop.png'),full_page=True)
   for w in [320,375,390,768,1024,1366,1440,1920]:
    p.set_viewport_size({'width':w,'height':900});assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),w
   print('Landing reflow: 8/8 widths passed',flush=True)
   p.set_viewport_size({'width':390,'height':844});p.screenshot(path=str(preview/'landing-mobile.png'),full_page=True)
   p.get_by_role('button',name='Menyunu aç').click();assert p.locator('#navlinks').is_visible();p.keyboard.press('Escape');assert not p.locator('#navlinks').is_visible();assert p.locator('#menu').evaluate('(e)=>document.activeElement===e');p.get_by_role('button',name='Menyunu aç').click();p.get_by_role('navigation').get_by_role('link',name='Suallar').click();assert not p.locator('#navlinks').is_visible();p.locator('summary').first.click();assert p.locator('details').first.get_attribute('open') is not None
   if restricted:
    assert p.get_by_role('link',name='İşə başla').get_attribute('href')=='/workspace/'
    assert p.get_by_role('link',name='İştirakçılara bax').get_attribute('href')=='/workspace/#participants'
    with httpx.Client(base_url=base,trust_env=False) as c:
     html=c.get('/workspace/').text.replace('<link rel="stylesheet" href="/workspace/style.css">','').replace('<script src="/workspace/app.js" defer></script>','').replace('/site/mark.svg','data:image/svg+xml;base64,'+base64.b64encode(c.get('/site/mark.svg').content).decode())
     p.set_content(html);p.add_style_tag(content=c.get('/workspace/style.css').text)
     def bridge(path,options):
      with httpx.Client(base_url=base,timeout=120,trust_env=False) as client:
       r=client.request(options.get('method','GET'),path,headers={**options.get('headers',{}),'Origin':base},content=options.get('body'))
       return {'status':r.status_code,'body':r.text}
     p.expose_function('workspaceHttp',bridge);p.evaluate("()=>{window.fetch=async(path,options={})=>{const r=await window.workspaceHttp(path,options);return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json'}})}}");p.evaluate('location.hash="overview"');p.add_script_tag(content=c.get('/workspace/app.js').text)
    p.get_by_role('heading',name='İcmal',exact=True).wait_for();assert '200' in p.locator('#page').inner_text();p.set_viewport_size({'width':1440,'height':1000});p.screenshot(path=str(preview/'workspace-desktop.png'),full_page=True);assert p.locator('.sidebar .home-link').get_attribute('href')=='/'
    p.evaluate('location.hash="participants"');p.get_by_role('heading',name='İştirakçılar',exact=True).wait_for();assert not errors,errors
   else:
    p.get_by_role('link',name='İşə başla').click();p.get_by_role('heading',name='İcmal',exact=True).wait_for();assert '200' in p.locator('#page').inner_text();p.set_viewport_size({'width':1440,'height':1000});p.screenshot(path=str(preview/'workspace-desktop.png'),full_page=True);p.locator('.sidebar .home-link').click();p.locator('h1').wait_for();assert p.url==base+'/'
    p.get_by_role('link',name='İştirakçılara bax').click();p.get_by_role('heading',name='İştirakçılar',exact=True).wait_for();assert not errors,errors
   print('Mobile menu, Escape/focus, FAQ, workspace links and participant route: PASS; JS errors: 0',flush=True);b.close()
 finally:
  proc.terminate();proc.wait(timeout=10)
