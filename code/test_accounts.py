"""Local identity and session checks in a disposable account store."""
from pathlib import Path
from tempfile import TemporaryDirectory
import secrets
from playwright.sync_api import sync_playwright
from test_layout_flow import start,root
from local_store import LocalStore
import accounts

def post(p,path,data,session=None):
    return p.evaluate("""async ([path,data,session])=>{
       const r=await fetch(path,{method:'POST',headers:{'X-HR-Demo':'1','X-View':viewToken,
          'X-HR-Session':session??sessionStorage.getItem('hr.session')},body:JSON.stringify(data)});
       return [r.status,await r.json()];
    }""",[path,data,session])

def verify(b,url,db,users):
    for i,(name,pw,role,subject) in enumerate(users):
        p=b.new_page(viewport={'width':390 if i%2 else 1366,'height':850})
        p.set_default_timeout(8000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto(url+'/?layout='+('fusion' if i%2==0 else 'classic')+'#desk')
        p.wait_for_selector('#accessLogin')
        assert not p.locator('header').is_visible()
        assert post(p,'/flow',dict(action='read'))[0]==401
        p.fill('#accessLogin [name=name]',name)
        p.fill('#accessLogin [name=password]',pw)
        p.click('#accessLogin button')
        p.wait_for_selector('#deskMonth')
        assert p.evaluate('[roleView.role,roleView.subject]')==[role,subject]
        assert not p.is_visible('#viewRole') and p.is_visible('#exitAccount')
        assert post(p,'/view',dict(role='hr' if role!='hr' else 'boss',subject='',month='2026-12'))[0]==403
        assert post(p,'/activity',{})[0]==(200 if role=='hr' else 403)
        if role=='hr' and i==0:
            p.click('[data-module=performance]')
            p.click('#ledgerImport')
            p.click('#lgTry')
            p.fill('#ledgerForm [name=ref]','内部核对')
            p.check('#ledgerForm [name=checked]')
            p.click('#lgSave')
            p.wait_for_selector('[data-lg-review]')
            records=post(p,'/activity',{})[1]
            assert records[0]['name']==name and records[0]['action']=='ledger_commit',records
            p.click('#close')
            if p.is_visible('#businessCard'):
                p.keyboard.press('Escape')
            p.click('#activityLog')
            assert name in p.inner_text('#activityList div')
            p.click('#close')
        if role=='employee':
            assert p.evaluate('flowState.people.map(x=>x.number)')==[subject]
            assert post(p,'/flow',dict(action='staffing_save'))[0]!=200
        if role=='manager':
            assert p.evaluate('flowState.people.every(x=>x.owner===roleView.subject)')
        if role!='hr':
            assert post(p,'/work-list',{})[0]==403
        current=p.evaluate("sessionStorage.getItem('hr.session')")
        p.reload()
        p.wait_for_selector('#deskMonth')
        assert not p.is_visible('#viewRole')
        if role=='boss':
            accounts.configure(db,name,secrets.token_hex(16),role,subject)
            assert post(p,'/whoami',{},current)[0]==401
            p.reload()
        else:
            p.click('#exitAccount')
        p.wait_for_selector('#accessLogin')
        assert post(p,'/whoami',{},current)[0]==401
        assert not errors,errors
        print('PASS',role,'scope, login, reload, revocation')
        p.close()

if __name__=='__main__':
    with TemporaryDirectory(dir=root/'work') as base, sync_playwright() as pw:
        db=LocalStore(Path(base)/'private.sqlite3')
        db.initialize()
        users=[]
        for role,subject in [('hr',''),('employee','0126'),('manager','周岑'),('boss','')]:
            users.append(('user-'+role,secrets.token_urlsafe(16),role,subject))
            accounts.configure(db,*users[-1])
        b=pw.chromium.launch(channel='chrome',headless=True)
        with start(base,'--accounts') as url:
            verify(b,url,db,users)
        b.close()
        assert not (Path(base)/'workbench.sqlite3').exists()
