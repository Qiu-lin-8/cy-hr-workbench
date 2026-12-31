"""Chrome + workbench HTTP + Frappe in a rollback-only test transaction.

Use the isolated local sample site. Real flow.run is dispatched on a single DB
connection instead of committing one transaction per HTTP request.
"""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import sys
import threading
from unittest.mock import patch

from services import P
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
import core
import manage
from manage import frappe
from cy_hr import flow, roster

MONTH='2026-11'


def connect():
    manage.connect()
    frappe.set_user('hr.demo@example.org')
    return roster.history()


def in_transaction(action, payload):
    assert action=='flow' and payload['action'] in ('read','roster_preview','roster_confirm')
    return json.loads(json.dumps(flow.run(json.dumps(payload)),default=str))


def rollback():
    frappe.db.rollback()
    try:
        return roster.history()
    finally:
        frappe.destroy()


def verify(url):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        page=browser.new_page(viewport=dict(width=1440,height=1050),locale='zh-CN')
        page.set_default_timeout(25000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url+'/#home')
        page.wait_for_selector('#monthly #confirm')
        page.click('#desk')
        expect(page.locator('#deskMonth')).to_have_value(MONTH,timeout=30000)
        page.click('#manageRoster')
        with page.expect_download() as dl:
            page.click('#rosterTemplate')
        initial=dl.value.path().read_bytes()
        current=page.evaluate('flowState.rosterVersions[roleView.month]||0')
        def upload(raw, count):
            page.set_input_files('#rosterFile',dict(name='roster.xlsx',mimeType='application/octet-stream',buffer=raw))
            expect(page.locator('#rosterConfirm')).to_contain_text(f'确认应考 {count} 人')
            page.click('#rosterConfirm')
            expect(page.locator('#dialog')).not_to_be_visible()
            expect(page.locator('.sampleTotal b')).to_have_text(str(count))
        # Always start from a list different from the current version.
        sheet=core.load_workbook(BytesIO(initial))
        sheet.active.delete_rows(4)
        two=core.saved(sheet)
        template={'0012','0021','0034'}
        included=page.evaluate('flowState.people.filter(p=>p.eligibleMonths[roleView.month]).map(p=>p.number)')
        if set(included)==template:
            upload(two,2)
            current+=1
            page.click('#manageRoster')
        upload(initial,3)
        page.reload()
        expect(page.locator('.sampleTotal b')).to_have_text('3')
        page.click('#manageRoster')
        expect(page.locator('#rosterCurrent')).to_contain_text(f'第 {current+1} 版')
        upload(two,2)
        page.click('#manageRoster')
        page.click('#rosterHistory > summary')
        page.locator('#rosterHistory .rsGroup summary').first.click()
        expect(page.locator('#rosterHistory')).to_contain_text('0034')
        page.screenshot(path=P/'tmp'/'roster-history.png',animations='disabled')
        page.click('#close')
        page.click('#home')
        page.click('#batchReview')
        expect(page.locator('#bulkRows input')).to_have_count(2)
        expect(page.locator('#bulkExcluded')).to_contain_text('名单外')
        page.check('#bulkAll')
        page.click('#bulkOK')
        expect(page.locator('.tile[data-filter=done] b')).to_have_text('2')
        page.click('#desk')
        page.click('#goBoard')
        expect(page.locator('.rankLine')).to_have_count(2)
        expect(page.locator('#boardMean')).to_have_text('89.85')
        page.click('[data-roster="outside"]')
        assert not page.locator('.rankLine[data-number="0012"]').count()
        page.click('[data-roster="all"]')
        assert page.locator('.rankLine').count()>=6
        page.select_option('#viewRole','boss')
        expect(page.locator('.deskHead h1')).to_have_text('考评进度')
        expect(page.locator('.sampleTotal b')).to_have_text('2')
        assert page.evaluate("!('rosterHistory' in flowState)&&!('rosterVersions' in flowState)")
        page.click('#goBoard')
        expect(page.locator('.rankLine')).to_have_count(2)
        page.screenshot(path=P/'tmp'/'roster-board.png',full_page=True,animations='disabled')
        page.select_option('#viewRole','manager')
        expect(page.locator('.deskHead h1')).to_have_text('团队待办')
        expect(page.locator('.sampleTotal b')).to_have_text('1')
        expect(page.locator('.taskRows')).to_contain_text('0012')
        expect(page.locator('.taskRows')).not_to_contain_text('0021')
        page.select_option('#viewRole','hr')
        expect(page.locator('.deskHead h1')).to_have_text('人事工作台')
        page.set_viewport_size(dict(width=390,height=920))
        page.click('#home')
        book=core.load_workbook(BytesIO(core.example(True)))
        book.worksheets[0]['D2']='其他考核人'
        book.worksheets[0].delete_rows(4)
        page.click('#load')
        page.set_input_files('#file',dict(name='reconcile.xlsx',mimeType='application/octet-stream',buffer=core.saved(book)))
        page.click('#replaceConfirm')
        expect(page.locator('#batch')).to_contain_text('本地导入')
        page.click('#batchReview')
        expect(page.locator('#bulkExcluded')).to_contain_text('0012')
        expect(page.locator('#bulkRows input')).to_have_count(0)
        expect(page.locator('#bulkOK')).to_be_disabled()
        page.click('#bulkBack')
        status=page.evaluate("""async()=> (await demoFetch('/review-many',
         {method:'POST',headers:{'X-HR-Demo':'1','X-Batch':data.batch},
          body:JSON.stringify({keys:[0],version:flowState.rosterVersions[roleView.month]})})).status""")
        assert status==400
        page.click('#desk')
        page.click('[data-desk="crosscheck"]')
        expect(page.locator('[data-task]')).to_have_count(2)
        page.screenshot(path=P/'tmp'/'roster-cross.png',full_page=True,animations='disabled')
        page.locator('[data-task]').filter(has_text='0012').click()
        expect(page.locator('#detail')).to_contain_text('考核人与当月档案不符')
        page.click('#desk')
        page.locator('[data-task]').filter(has_text='0021').click()
        expect(page.locator('#archive')).to_contain_text('0021')
        expect(page.locator('#whichMonth')).to_have_value(MONTH)
        assert not errors,errors
        browser.close()


if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=1) as pool:
        start=pool.submit(connect).result()
        try:
            with server.WorkbenchServer(('127.0.0.1',0),server.App) as http:
                server.HOST='127.0.0.1:'+str(http.server_port)
                with patch.object(server.frappe_client,'call',lambda *args:pool.submit(in_transaction,*args).result()):
                    thread=threading.Thread(target=http.serve_forever,daemon=True)
                    thread.start()
                    try:
                        verify('http://'+server.HOST)
                    finally:
                        http.shutdown()
                        thread.join()
        finally:
            restored=pool.submit(rollback).result()
            assert restored==start
            print('PASS rollback returned the original roster history',flush=True)
    print('PASS Frappe roster versions, 2 namesakes, cohort mean, management, supervisor, missing ID & wrong owner')
