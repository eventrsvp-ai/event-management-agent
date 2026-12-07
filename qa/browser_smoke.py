"""Optional browser smoke test, synthetic API fixtures + real isolated SQLite import.
Install playwright separately; run python -m playwright install chromium, then this script.
No external AI calls. CHROMIUM_PATH can specify an existing Chromium executable.
"""
import json,os,sys,tempfile,base64
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
preview=root/'qa-output';preview.mkdir(exist_ok=True)
from app import db
from app.bootstrap import run
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'test.db'; first=run(p,root/'data/demo/invitations_200.csv'); second=run(p,root/'data/demo/invitations_200.csv'); assert first.inserted==200 and second.unchanged==200 and second.organizations_total==200
 print('DB bootstrap + repeat import: PASS (200 inserted; 200 unchanged)')
 with db.connect(p) as c: org=db.list_organizations(c)
 demo=json.loads((root/'data/demo/emails.json').read_text())
 assert len(demo)==10
 fixtures={'/api/v1/workspace/integrations':{'ai':{'configured':False,'sdk_available':False,'model':None},'sheets':{'configured':False,'file_available':False},'gmail':{'available':False,'reason':'Phase 9 pending'}},'/api/v1/health':{'database':{'available':True,'organizations':200},'openai_configured':False},'/api/v1/organizations':{'items':org,'total':200},'/api/v1/responses':{'items':[],'total':0},'/api/v1/emails':{'items':[],'total':0},'/api/v1/demo/emails':{'items':demo,'total':10,'processed':False},'/api/v1/review-queue':{'total':0,'emails':[],'organizations':[],'failed':[]}}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None, args=['--no-sandbox','--disable-dev-shm-usage']); page=browser.new_page(viewport={'width':1440,'height':1000}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  html=(root/'app/web/static/index.html').read_text().replace('<link rel="stylesheet" href="/workspace/style.css">','').replace('<script src="/workspace/app.js" defer></script>','')
  html=html.replace("/site/mark.svg","data:image/svg+xml;base64,"+base64.b64encode((root/"app/web/landing/mark.svg").read_bytes()).decode());page.set_content(html);page.add_style_tag(path=str(root/'app/web/static/style.css'));page.evaluate('(fixtures)=>{window.fetch=async (path)=>new Response(JSON.stringify(fixtures[path]||{}),{status:fixtures[path]?200:404,headers:{"Content-Type":"application/json"}})}',fixtures);page.add_script_tag(path=str(root/'app/web/static/app.js'));page.get_by_role('heading',name='İcmal',exact=True).wait_for();page.screenshot(path=str(preview/'desktop.png'),full_page=True)
  routes=['overview','participants','inbox','review','reports','settings']; n=0
  for w in [320,375,390,768,1024,1366,1440,1920]:
   page.set_viewport_size({'width':w,'height':900})
   for route in routes:
    page.evaluate('(r)=>location.hash=r',route);page.wait_for_function('document.querySelector("#page h1")?.textContent === '+json.dumps({'overview':'İcmal','participants':'İştirakçılar','inbox':'Gələn məktublar','review':'Yoxlama növbəsi','reports':'Hesabatlar','settings':'Tənzimləmələr'}[route])); assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(w,route,page.evaluate('document.documentElement.scrollWidth'));n+=1
  print(f'Responsive: PASS ({n} page/viewport checks, no document horizontal overflow)')
  page.set_viewport_size({'width':390,'height':844});page.evaluate('location.hash="overview"');page.get_by_role('heading',name='İcmal',exact=True).wait_for();page.screenshot(path=str(preview/'mobile.png'),full_page=True)
  page.get_by_role('button',name='Menyunu aç').click();page.get_by_role('navigation').get_by_role('link',name='İştirakçılar').click();page.locator('#search').fill('ORG-001');assert page.locator('.cards-mobile article').count()==1;page.locator('#status').select_option('CONFIRMED');assert page.get_by_text('Filtrlərə uyğun təşkilat yoxdur.').is_visible();page.locator('#clear').click();assert page.locator('.cards-mobile article').count()==12;page.locator('#next').click();assert '13–24' in page.locator('.pagination').inner_text();page.locator('#upload').click();assert page.get_by_role('dialog').is_visible();page.keyboard.press('Escape');assert not page.get_by_role('dialog').is_visible(); print('Browser: mobile menu, participant search/filter/pagination, upload dialog + Escape PASS')
  page.evaluate('location.hash="inbox"');page.locator('.mail').first.click();page.get_by_role('heading',name='Məktubun mətni').wait_for();assert page.locator('.body-text').inner_text().strip(); print('Browser: demo inbox detail PASS')
  assert not errors,errors; print('JavaScript page errors: 0');browser.close()
