"""Near-limit local Excel acceptance. Uses an isolated worksheet, no business writes."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from time import perf_counter
import sys
import requests
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import Workbook, PEOPLE, SALES, saved, load_workbook
BASE='http://127.0.0.1:18965'


def workbook(n):
    b=Workbook()
    a=b.active
    a.title='人员映射'
    a.append(PEOPLE)
    s=b.create_sheet('月度经营')
    s.append(SALES)
    for i in range(1,n+1):
        code=f'M-{i:04d}'
        a.append([f'Q{i:04d}',f'样本{i:04d}',code,'试用主管'])
        s.append(['2026-10',code,100000,97000,50000,None if i%100==0 else 43000])
    return saved(b)


def verify(raw,oversize):
    with requests.Session() as s:
        s.trust_env=False
        s.headers['X-HR-Demo']='1'
        s.headers['X-View']=s.post(BASE+'/view',json=dict(role='hr',month='2026-11'),timeout=10).json()['token']
        x=s.post(BASE+'/import',data=raw,timeout=60).json()
        assert x['people']==1000 and len(x['rows'])==1000
        s.headers['X-Batch']=x['batch']
        assert s.post(BASE+'/import-preview',data=oversize,timeout=40).status_code==400
        keys=[r['key'] for r in x['rows'] if not r['issues']]
        assert len(keys)==990
        assert s.post(BASE+'/review-many',json=dict(keys=keys+[999],version=0),timeout=40).status_code==400
        assert not any(r['reviewed'] for r in s.post(BASE+'/resume',timeout=20).json()['rows'])
        def approve(_):
            with requests.Session() as other:
                other.trust_env=False
                other.headers.update(s.headers)
                return other.post(BASE+'/review-many',json=dict(keys=keys,version=0),timeout=60).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(approve,range(2)))==[200,400]
        export=s.post(BASE+'/export',timeout=60)
        b=load_workbook(BytesIO(export.content),read_only=True)
        try:
            states=[r[5] for r in b.active.iter_rows(min_row=2,values_only=True)]
            assert states.count('已复核')==990 and states.count('待核查')==10
        finally:
            b.close()
    print('PASS 1001 rejected, invalid selection wrote 0, simultaneous submissions committed once. XLSX 990 checked / 10 exceptions',flush=True)


def chrome(raw):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        page=b.new_page(viewport=dict(width=390,height=900))
        page.set_default_timeout(45000)
        page.goto(BASE+'/#home')
        page.wait_for_selector('#monthly #confirm')
        page.click('#load')
        start=perf_counter()
        page.set_input_files('#file',dict(name='1000.xlsx',mimeType='application/octet-stream',buffer=raw))
        page.wait_for_selector('#replaceConfirm')
        preview=perf_counter()-start
        assert page.locator('#replaceRows article').count()==25
        page.click('#replaceNext')
        expect(page.locator('#replaceRows')).to_contain_text('Q0026')
        start=perf_counter()
        page.click('#replaceConfirm')
        expect(page.locator('[data-filter="all"].tile b')).to_have_text('1000',timeout=30000)
        imported=perf_counter()-start
        page.fill('#search','Q1000')
        expect(page.locator('#detail')).to_contain_text('缺少实际回款')
        expect(page.locator('#batchReview')).not_to_be_visible()
        page.fill('#search','')
        start=perf_counter()
        page.click('#batchReview')
        expect(page.locator('#bulkRows input')).to_have_count(990,timeout=30000)
        page.check('#bulkAll')
        expect(page.locator('#bulkCount')).to_contain_text('990 / 990')
        assert page.eval_on_selector('#dialog','d=>d.scrollWidth<=d.clientWidth')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        print(f'PASS 390px 1000 records, 25 per preview page, last row exception, 990 selectable. Local elapsed {preview:.2f}s preview / {imported:.2f}s import / {perf_counter()-start:.2f}s selection')
        b.close()


if __name__=='__main__':
    raw=workbook(1000)
    verify(raw,workbook(1001))
    chrome(raw)
