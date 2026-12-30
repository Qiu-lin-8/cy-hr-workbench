"""Verify real login, application API permissions, assignments and Desk in local Chrome."""
from services import P,private
import os,sys,json
from pathlib import Path
import requests
BASE='http://127.0.0.1:18966'
ROOT=P.parents[1]
LOGIN='hr.demo@example.org'
def api():
    import ding_bridge
    s=requests.Session()
    s.trust_env=False
    def get(kind,fields):
        resp=s.get(BASE+'/api/resource/'+kind,params={'fields':json.dumps(fields),'limit_page_length':50},timeout=60)
        if not resp.ok:raise RuntimeError((kind,resp.status_code,resp.json().get('exc_type')))
        return resp.json()['data']
    guest=s.get(BASE+'/api/resource/Employee',timeout=60)
    if guest.status_code==200:raise RuntimeError("Guest employee access unexpected")
    resp=s.post(BASE+'/api/method/login',data={'usr':LOGIN,'pwd':private()['user']},timeout=60)
    print('Test login',resp.status_code,flush=True)
    if not resp.ok:raise RuntimeError(resp.json().get('exc_type'))
    people=get('Employee',['name','employee_name','employee_number'])
    bridge=ding_bridge.verify(people)
    print('DingTalk fixture vs real Frappe Employee',len(people),bridge['passed'],flush=True)
    (P/'tmp'/'bridge.json').write_text(json.dumps(bridge,ensure_ascii=False,indent=2),encoding='utf8')
    report={'guest_employee_http':guest.status_code,'login_http':resp.status_code,'employees':people,'ding_fixture':bridge['passed']}
    for doctype,fields in [('Appraisal',['name','employee_name','employee','final_score','docstatus']),('Goal',['name','progress']),('Appraisal Cycle',['name','start_date','end_date']),('Job Applicant',['name','status']),('Job Offer',['name','status'])]:
        try:
            report[doctype]=get(doctype,fields)
            print(doctype,len(report[doctype]),flush=True)
        except Exception as e: print('Error',str(e)[:130])
    (P/'tmp'/'api.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return s
def browser(session):
    os.environ['TEMP']=os.environ['TMP']=str(P/'tmp')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        c=b.new_context(viewport={'width':1430,'height':920},locale='zh-CN')
        page=c.new_page()
        page.set_default_timeout(80000)
        errors=[]
        page.on('pageerror',lambda e: errors.append(str(e)[:220]))
        page.on('response',lambda r:errors.append([r.status,r.url.split('?')[0][:140]]) if r.status>=400 else None)
        page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(BASE+'/') else route.abort())
        try:
            page.goto(BASE+'/app/appraisal',wait_until='domcontentloaded')
            page.locator('#login_email').fill(LOGIN)
            page.locator('#login_password').fill(private()['user'])
            page.locator('#login_password').press('Enter')
            page.wait_for_url('**/app/**',timeout=65000)
            page.locator('.list-row-container:visible').first.wait_for(timeout=60000)
            print('Browser form login passed',flush=True)
            for path,stem in [('appraisal','appraisal'),('employee','employees'),('job-applicant','recruitment')]:
                if stem=='recruitment' and not (P/'tmp'/'recruitment.json').exists():continue
                if not page.url.endswith('/app/'+path):
                    page.goto(BASE+'/app/'+path,wait_until='domcontentloaded')
                try:page.locator('.list-row-container:visible').first.wait_for(timeout=30000)
                except Exception: print('List timeout',stem)
                page.wait_for_timeout(1300)
                page.screenshot(path=P/'tmp'/(stem+'.png'))
                t=page.locator('body').inner_text()
                (P/'tmp'/(stem+'.txt')).write_text(t,encoding='utf-8')
                print(stem,page.url.split('?')[0],t[:290],flush=True)
                if '林悦' not in t and stem=='employees':break
                if stem=='appraisal':
                    row=page.locator('.list-row-container:visible a[data-doctype="Appraisal"]').last
                    if row.count():
                        row.click()
                        page.wait_for_timeout(4000)
                        page.screenshot(path=P/'tmp'/'detail.png')
        finally:
            (P/'tmp'/'browser-errors.json').write_text(json.dumps(errors,ensure_ascii=False),encoding='utf8')
            print('Browser issues',errors[:6])
            b.close()
if __name__=='__main__':
    session=api()
    if '--api-only' not in sys.argv:browser(session)
