"""Offline, no payroll service or database. Run with the project's python.exe -B."""
from copy import deepcopy
import csv
from io import StringIO
from unittest.mock import patch
from test_incentives import BASE, CONFIRM, EMP, HTML, JS, MONTH, PROOF, ROOT, SAVE, VIEW
from test_incentives import expect, fixture, inc, sync_playwright

KEY = dict(employee=EMP, number='0126', month=MONTH, revision=0)
VALUES = dict(basic='5000.01', other='200', benefit='60', insurance='440', fund='200',
              tax='20.01', deduction='10', employer='810', actual='5450')
PAY = dict(KEY, action='pay_save', source='虚构工资表 P-01 第 4 行', exclusive=True,
           incentiveRevision=2, noIncentive=False, **VALUES)
ARCHIVE = dict(KEY, action='pay_confirm', reviewer='核对员')
CASE = dict(KEY, action='pay_case', kind='调薪原单', reference='TS-06', handler='经办员',
            note='已交原系统，等待回执', status='跟进中')


def seed(current):
    inc.act(dict(SAVE, **PROOF), current, VIEW)
    inc.act(dict(CONFIRM, revision=1), current, VIEW)


def backend(store):
    current = fixture()
    def state(role='hr', month=MONTH):
        return inc.project_pay(current, dict(role=role, month=month))
    def row():
        return state()['rows'][0]
    def apply(payload, **updates):
        return inc.act(dict(payload, **updates), current, VIEW)
    def reject(payload, role='hr', **updates):
        snapshot = deepcopy(store)
        try:
            inc.act(dict(payload, **updates), current, dict(VIEW, role=role))
        except ValueError:
            assert store == snapshot
            return
        raise AssertionError(f'Unexpected {payload["action"]} success')
    for role in ('manager','employee','boss'):
        for payload in (PAY, ARCHIVE, CASE):
            reject(payload,role)
    assert state('manager') == state('employee') == {}
    reject(PAY)
    empty = dict(PAY, noIncentive=True, incentiveRevision=0, actual='4590.00')
    reject(empty, number='0012')
    reject(empty, employee='other')
    reject(empty, month='2026-11')
    reject(empty, exclusive=False)
    reject(empty, incentiveAmount='100')
    reject(empty, revision=False)
    reject(empty, action='pay_send')
    for field in inc.PAY_FIELDS:
        for bad in (None, '', 'NaN', '1.111', -1, True, '-1', '1e+7'):
            reject(empty, **{field:bad})
    old = current['people'][0]
    old['exitMonth'] = MONTH
    reject(empty)
    reject(CASE)
    assert not state()['people']
    old.pop('exitMonth')
    current['people'].append(dict(old,employee='duplicate'))
    reject(empty)
    current['people'].pop()
    old['joined'] = '2027-01-01'
    reject(empty)
    old['joined'] = '2026-12-01'
    apply(empty)
    assert row()['net'] == '4590.00' and row()['incentiveAmount'] == '0.00'
    apply(ARCHIVE, revision=1)
    assert row()['stage'] == 'confirmed'
    apply(SAVE, **PROOF)
    assert row()['stage'] == 'stale'
    reject(empty, revision=2)
    reject(PAY, revision=2)
    apply(CONFIRM, revision=1)
    reject(empty, revision=2)
    reject(PAY, revision=2, incentiveRevision=1)
    reject(PAY)
    apply(PAY, revision=2, actual='5450.01')
    assert row()['stage'] == 'mismatch' and row()['difference'] == '-0.01'
    assert row()['incentiveAmount'] == '860.00' and row()['employer'] == '810.00'
    assert row()['gross'] == '6120.01' and row()['deductions'] == '670.01' and row()['net'] == '5450.00'
    reject(ARCHIVE, revision=3, actual='5450.00', difference='0.00')
    apply(PAY, revision=3)
    assert row()['stage'] == 'awaiting' and row()['history'][0]['confirmedAt']
    reject(ARCHIVE, revision=3)
    reject(ARCHIVE, revision=4, reviewer=' ')
    apply(ARCHIVE, revision=4)
    reject(ARCHIVE, revision=5)
    apply(PAY, revision=5)
    assert row()['stage'] == 'confirmed' and row()['revision'] == 5
    r = current['reviews'][0]
    r['disputed'] = True
    assert state('boss')['stale'] == 1 and state('boss')['confirmed'] == 0
    assert '异议' in row()['staleReason'] and '异议' in inc.project(current, VIEW)['rows'][0]['staleReason']
    reject(PAY, revision=5)
    reject(SAVE, revision=2)
    r['disputed'] = False
    assert row()['stage'] == 'confirmed'
    apply(SAVE, **PROOF, revision=2, source='更正激励来源')
    assert row()['stage'] == 'stale'
    apply(CONFIRM, revision=3)
    assert row()['stage'] == 'stale' and '第 4 版' in row()['staleReason']
    reject(PAY, revision=5)
    apply(PAY, revision=5, incentiveRevision=4)
    assert row()['stage'] == 'awaiting' and row()['history'][-1]['reviewer'] == '核对员'
    apply(ARCHIVE, revision=6)
    r.update(version=4, stage='scored', basis='changed')
    assert row()['stage'] == 'stale' and '考评已更正' in row()['staleReason']
    r.update(version=5, stage='reviewed', basis='reviewed5')
    assert row()['stage'] == 'stale' and '第 5 版' in row()['staleReason']
    reject(PAY, revision=7)
    snapshot = deepcopy(row())
    for kind in inc.CASE_TYPES:
        apply(CASE,kind=kind)
        reject(CASE,kind=kind)
        apply(CASE, kind=kind, revision=1, status='已办结', note='已核验回执')
    assert state()['closedCases'] == 3 and state()['cases'][0]['history'][0]['note'] == CASE['note']
    assert row() == snapshot
    assert not state(month='2026-11')['cases'] and not state(month='2026-11')['rows']
    assert state('boss') == dict(month=MONTH,pending=1,confirmed=0,stale=1,mismatch=0,awaiting=0,
                                  openCases=0,closedCases=3)
    assert {k for k,_ in store} == {inc.CATEGORY,inc.PAY,inc.CASE}
    print('PASS salary arithmetic, explicit omissions, bonus revisions, disputed reviews, source correction, month, exit and privacy')


def browser_checks(store):
    js = JS.replace("flowState.incentives=model;", "Object.assign(flowState,model);")
    current = fixture()
    current["people"].append(dict(current["people"][0],employee="E2",number="0216"))
    seed(current)
    def model(role="hr"):
        view = dict(VIEW, role=role)
        return dict(pay=inc.project_pay(current,view),incentives=inc.project(current,view))
    def persist(payload):
        try:
            inc.act(payload,current,VIEW)
        except ValueError as err:
            return dict(error=str(err))
        return model()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 1360, "height": 850}, service_workers="block")
            page.set_default_timeout(4500)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.expose_function("persist",persist)
            def intercept(route):
                path = route.request.url.removeprefix(BASE)
                if path == "":
                    return route.fulfill(content_type="text/html; charset=utf-8",body=HTML,
                                         headers={"Content-Security-Policy":"default-src 'self';connect-src 'none'"})
                if path == "fixture.js":
                    return route.fulfill(content_type="text/javascript; charset=utf-8",body=js)
                if path in {"incentives.js","incentives.css","style.css"}:
                    return route.fulfill(path=ROOT/path)
                if path == "favicon.ico":
                    return route.fulfill(status=204,body="")
                errors.append("Unexpected request "+path)
                return route.abort()
            page.route("**/*",intercept)
            page.goto(BASE)
            page.evaluate("paint",model())
            def fit():
                assert page.evaluate("""document.documentElement.scrollWidth<=innerWidth+1 &&
                    (!$('dialog').open||$('dialog').scrollWidth<=$('dialog').clientWidth+1)""")
            def fill(name,value):
                page.fill(f'#payForm [name="{name}"]',value)
            def export():
                with page.expect_download(timeout=10000) as event:
                    page.click('#payCsv')
                    assert not errors,errors
                download = event.value
                assert download.suggested_filename == f'HR工资福利核对_{MONTH}.csv'
                raw = download.path().read_bytes()
                download.delete()
                assert raw.startswith(b'\xef\xbb\xbf') and raw.endswith(b'\r\n')
                records = list(csv.DictReader(StringIO(raw.decode('utf-8-sig'))))
                assert all(r['工号']=='工号 0126' and '不用于发薪' in r['用途'] and None not in r for r in records)
                return {r['记录类型']:r for r in records}
            page.click('#payNew')
            fill("source","temporary source")
            page.select_option('#payEmployee','E2')
            expect(page.locator('[name=source]')).to_have_value('')
            expect(page.locator('[name=noIncentive]')).not_to_be_checked()
            expect(page.locator('#payBalance')).to_contain_text("是否有激励")
            page.click('#close')
            page.click('[data-pay-open]')
            expect(page.locator('#payEmployee')).to_be_disabled()
            expect(page.locator('#paySource')).to_contain_text("860.00")
            for field,value in dict(VALUES,actual="5451",source=PAY["source"]).items():
                fill(field,value)
            expect(page.locator('#payBalance')).to_contain_text("复算实发 5,450.00 元")
            expect(page.locator('#payBalance')).to_contain_text("复算减原表 -1.00 元")
            page.check('[name=exclusive]')
            fit()
            page.click('#paySave')
            expect(page.locator('[data-pay-stage=mismatch]')).to_be_visible()
            expect(page.locator('[data-pay-check]')).to_have_count(0)
            bad=export()['工资核对']
            assert bad['实发差额（复算减原表）']=='-1.00' and '不符' in bad['待核及重审原因']
            page.set_viewport_size({"width": 320, "height": 750})
            fit()
            page.click('[data-pay-edit]')
            fill("actual","5450")
            page.check('[name=exclusive]')
            fit()
            page.click('#paySave')
            page.click('[data-pay-check]')
            fill('reviewer','核对员')
            fit()
            page.click('#payConfirm')
            expect(page.locator('[data-pay-stage=confirmed]')).to_be_visible()
            page.evaluate('openPay',EMP)
            expect(page.locator('#incDetail')).to_contain_text(PAY['source'])
            fit()
            page.click('#close')
            page.click('#payCaseNew')
            page.select_option('[name=kind]',CASE['kind'])
            for field in ('reference','note','handler'):
                fill(field,CASE[field])
            fit()
            page.click('#payCaseSave')
            page.click('[data-pay-case]')
            page.select_option('[name=status]','已办结')
            fill("note",'\u200b=SUM(1,2) "原单回执已核实"')
            page.click('#payCaseSave')
            expect(page.locator('.paySection').last).to_contain_text("原单回执已核实")
            csv_rows = export()
            assert set(csv_rows) == {'工资核对','激励','调薪原单'}
            assert csv_rows['工资核对']['复算实发']=='5450.00'
            assert csv_rows['工资核对']['本版状态']=='已核对归档'
            assert csv_rows['激励']['补差凭证']=='J-09'
            assert csv_rows['调薪原单']['原单进度说明']=="'"+'\u200b=SUM(1,2) "原单回执已核实"'
            inc.act(dict(SAVE,**PROOF,source='新版激励专项明细',revision=2),current,VIEW)
            inc.act(dict(CONFIRM,revision=3),current,VIEW)
            page.evaluate('paint',model())
            expect(page.locator('[data-pay-stage=stale]')).to_be_visible()
            expect(page.locator('.payRecord').first).to_contain_text('激励已从第 2 版更新到第 4 版')
            page.evaluate('openPay',EMP)
            page.click('#incDetail .payLinked summary')
            expect(page.locator('#incDetail .payLinked[open]')).to_contain_text(SAVE['source'])
            expect(page.locator('#incDetail .payLinked[open]')).not_to_contain_text('新版激励专项明细')
            page.click('#close')
            expect(page.locator('#incDetail')).to_have_count(0)
            current['reviews'][0]['disputed']=True
            page.evaluate("paint",model())
            expect(page.locator('[data-pay-stage=stale]')).to_be_visible()
            expect(page.locator('[data-pay-edit]')).to_have_count(0)
            expect(page.locator('.payRecord').first).to_contain_text('员工对本版考评提出异议')
            stale=export()
            assert '异议' in stale['工资核对']['待核及重审原因'] and '异议' in stale['激励']['待核及重审原因']
            assert stale['工资核对']['本版状态']=='依据待重审' and stale['工资核对']['激励版本']=='2'
            assert stale['激励']['激励版本']=='4'
            current['reviews'][0].update(disputed=False, version=4, stage='scored', basis='corrected4')
            page.evaluate("paint",model())
            expect(page.locator('.payRecord').first).to_contain_text('原考评已更正')
            assert '考评已更正' in export()['工资核对']['待核及重审原因']
            page.evaluate("roleView.role='boss';paint(flowState)")
            expect(page.locator('#payCsv')).to_have_count(0)
            for value in ("原单回执已核实","TS-06","5,450.00","0126","陆青","核对员"):
                expect(page.locator('#mount')).not_to_contain_text(value)
            page.evaluate("paint",model("boss"))
            expect(page.locator('#mount')).to_contain_text("依据待重审 1 条")
            expect(page.locator('.paySection button')).to_have_count(0)
            fit()
            assert not errors,errors
            print("PASS desktop + 320px payroll, CSV BOM/IDs/formulas/negative sums, archive, stale reasons, management privacy")
        finally:
            browser.close()


def main():
    store = {}
    def put(kind,key,value):
        assert kind in {inc.CATEGORY,inc.PAY,inc.CASE}
        store[kind,key]=deepcopy(value)
    with patch.multiple(inc,put=put,fetch=lambda k,ref:deepcopy(store.get((k,ref))),
                        entries=lambda k:[deepcopy(row) for (kind,_),row in store.items() if k==kind],
                        stamp=lambda:"2026-12-31 12:34:00",verify_native=lambda r:None):
        backend(store)
        store.clear()
        browser_checks(store)


if __name__ == "__main__":
    main()
