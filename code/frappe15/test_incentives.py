"""Offline incentive journey. Fake records, identity and native verifier, no application or database."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import os
import sys
from services import P

ROOT = Path(__file__).resolve().parents[1]
os.environ["TEMP"] = os.environ["TMP"] = str(P / "tmp")
from playwright.sync_api import expect, sync_playwright

with patch.dict(sys.modules, frappe=SimpleNamespace(session=SimpleNamespace(user="test-hr")),
                workbench_actions=SimpleNamespace(COMPANY="test", STAFF={})):
    from cy_hr import incentives as inc

MONTH, EMP = "2026-12", "HR-EMP-TEST"
VIEW = dict(role="hr", month=MONTH)
KEY = dict(employee=EMP, number="0126", month=MONTH, basis="source3", reviewVersion=3, revision=0)
SAVE = dict(KEY, action="incentive_save", source="虚构表第 2 行", total="860",
            parts=[dict(label="分项", amount="660")])
PROOF = dict(adjustment="200", voucher="J-09", reason="核实专项激励")
CONFIRM = dict(KEY, action="incentive_confirm", reviewer="复核演示员")
BASE = "http://127.0.0.1:18965/"


def fixture():
    person = dict(employee=EMP, name="陆青", number="0126", joined="2026-11-01", legacy=False)
    review = dict(employee=EMP, month=MONTH, basis="source3", stage="reviewed", version=3, kind="external",
                  source="考评表 R-03 第 8 行", score="0.00", rule="部门原方案", reviewer="周岑", owner="周岑")
    return dict(people=[person], reviews=[review])


def verify_external():
    # Local publication overlays the saved reviewed record. Both must verify, a changed source must not.
    published = fixture()
    original = deepcopy(published['reviews'][0])
    published['reviews'][0]['stage'] = 'published'
    with patch.dict(sys.modules, frappe=SimpleNamespace()):
        from cy_hr import records
        with patch.object(records, 'fetch', return_value=original):
            inc.act(dict(SAVE, **PROOF), published, VIEW)
            original['source'] = '更正后的原表 R-04'
            try:
                inc.act(dict(CONFIRM, revision=1), published, VIEW)
            except ValueError:
                assert inc.project(published, VIEW)['confirmed'] == 0
            else:
                raise AssertionError('An updated external source was accepted')
    print("PASS native verifier accepts published external projection and rejects a changed underlying source")


def backend(store):
    current = fixture()
    state = lambda role="hr": inc.project(current, dict(VIEW, role=role))
    def reject(payload, role="hr"):
        baseline = deepcopy(store)
        try:
            inc.act(payload, current, dict(VIEW, role=role))
        except ValueError:
            assert baseline == store
            return
        raise AssertionError("Expected rejection")
    for role in ["employee", "manager", "boss"]:
        reject(SAVE, role)
    for fields in (dict(number="0012"), dict(month="2026-11"), dict(reviewVersion=1), dict(basis="wrong"),
                   dict(total=""), dict(total="0.101"), dict(total="NaN"), dict(parts=[]),
                   dict(parts=[dict(label="空白", amount="")]), dict(revision=False),
                   dict(adjustment="200"), dict(PROOF, adjustment="199.99"), dict(PROOF, reason="")):
        reject(dict(SAVE, **fields))
    current["people"].append(dict(current["people"][0], employee="other"))
    reject(SAVE)
    current["people"].pop()
    r = current['reviews'][0]
    r['stage'] = 'scored'
    reject(SAVE)
    r['stage'] = 'reviewed'
    original = deepcopy(current)
    inc.act(SAVE, current, VIEW)
    assert state()["unexplained"] == 1 and state()["rows"][0]["remaining"] == "200.00"
    reject(dict(CONFIRM, revision=1, remaining="0.00", **PROOF))
    reject(SAVE)
    inc.act(dict(SAVE, revision=1, **PROOF), current, VIEW)
    row = state()["rows"][0]
    assert row["remaining"] == "0.00" and row["history"][0]["remaining"] == "200.00"
    assert row["subtotal"] == "660.00" and row["difference"] == "200.00"
    reject(dict(CONFIRM, revision=1))
    reject(dict(CONFIRM, revision=2, reviewer=''))
    inc.act(dict(CONFIRM, revision=2), current, VIEW)
    assert state("boss") == dict(month=MONTH, confirmed=1, pending=0, unexplained=0, stale=0, awaiting=0)
    assert state("manager") == state("employee") == {}
    assert current == original and len(store) == 1
    assert inc.project(current, dict(VIEW, month="2026-11"))["rows"] == []
    inc.act(dict(SAVE, revision=3, **PROOF), current, VIEW)
    assert state()["confirmed"] == 1 and state()["rows"][0]["revision"] == 3
    r.update(stage="scored", version=4, basis="source4")
    assert state("boss")["stale"] == 1 and not state()["confirmed"]
    reject(dict(CONFIRM, revision=3))
    r.update(stage="published", version=5, basis="source5")
    key = dict(revision=3, basis="source5", reviewVersion=5)
    reject(dict(CONFIRM, **key))
    inc.act(dict(SAVE, **key, **PROOF), current, VIEW)
    assert state()["awaiting"] == 1 and state()["rows"][0]["history"][-1]["reviewer"] == CONFIRM["reviewer"]
    inc.act(dict(CONFIRM, **dict(key, revision=4)), current, VIEW)
    r["basis"] = "same-version-new-source"
    assert state()["stale"] == state()["pending"] == 1
    r.update(month="2026-11", appraisal="APPR-1")
    current["people"][0].update(legacy=True, legacyReview=r)
    current["reviews"].clear()
    assert inc.project(current, dict(VIEW, month="2026-11"))["eligible"][0]["appraisal"] == "APPR-1"
    assert inc.reconcile(dict(SAVE, total="650", **dict(PROOF, adjustment="-10")))["remaining"] == "0.00"
    assert inc.reconcile(dict(SAVE, total="0", parts=[dict(label="原表为零", amount="0")]))["difference"] == "0.00"
    print("PASS arithmetic, source revocation, stale writes, privacy, legacy and external reviews, zero, negative adjustment")


HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="style.css"><link rel="stylesheet" href="incentives.css"></head>
<body><main id="mount"></main><dialog id="dialog"><div class="dialog-head">
<h2 id="dtitle"></h2><button id="close">关闭</button></div><div id="body"></div></dialog>
<script src="fixture.js"></script><script src="incentives.js"></script></body></html>"""
JS = """
const $=id=>document.getElementById(id),roleView={role:'hr',month:'2026-12'},flowState={};
function esc(value){
  const el=document.createElement('div');el.textContent=value??'';
  return el.innerHTML.replaceAll('"','&quot;').replaceAll("'","&#39;");
}
function dialog(title,html){
  $('dtitle').textContent=title;$('body').innerHTML=html;
  if(!$('dialog').open)$('dialog').showModal();
}
$('close').onclick=()=>$('dialog').close();
function paint(model){flowState.incentives=model;$('mount').innerHTML=incentivePanel();bindIncentives()}
async function saveModule(payload){
  const next=await persist(payload);
  if(next.error)throw Error(next.error);
  $('dialog').close();paint(next);
}
"""


def browser_test():
    current = fixture()
    def persist(payload):
        try:
            inc.act(payload, current, VIEW)
            return inc.project(current, VIEW)
        except ValueError as err:
            return dict(error=str(err))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block")
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.expose_function("persist", persist)

            def intercept(route):
                path = route.request.url.removeprefix(BASE)
                if path == "":
                    return route.fulfill(content_type="text/html; charset=utf-8", body=HTML,
                                         headers={"Content-Security-Policy": "default-src 'self';connect-src 'none'"})
                if path == "fixture.js":
                    return route.fulfill(content_type="text/javascript; charset=utf-8", body=JS)
                if path in {"incentives.js", "incentives.css", "style.css"}:
                    return route.fulfill(path=ROOT / path)
                if path == "favicon.ico":
                    return route.fulfill(status=204, body="")
                errors.append("Unexpected request " + path)
                return route.abort()

            page.route("**/*", intercept)
            page.goto(BASE)
            page.evaluate("paint", inc.project(current, VIEW))
            page.evaluate("openIncentive", EMP)
            expect(page.locator("#incentiveEmployee")).to_have_value(EMP)
            page.click("#close")
            page.click("#incentiveNew")
            page.click("#incentiveDemo")
            expect(page.locator("#incentiveBalance")).to_contain_text("200.00")
            assert page.evaluate("$('dialog').scrollWidth<=$('dialog').clientWidth+1")
            page.click("#incentiveSave")
            expect(page.locator(".incStatus")).to_have_text("差额待核实")
            expect(page.locator("[data-inc-check]")).to_have_count(0)
            page.click("[data-inc-edit]")
            page.fill("[name=adjustment]", "190")
            for field in ["reason", "voucher"]:
                page.fill("[name="+field+"]", PROOF[field])
            page.click("#incentiveSave")
            expect(page.locator("[role=alert]")).to_contain_text("凭证金额")
            page.fill("[name=adjustment]", "200")
            page.click("#incentiveSave")
            page.click("[data-inc-check]")
            page.fill("[name=reviewer]", CONFIRM["reviewer"])
            page.click("#incentiveConfirm")
            expect(page.locator(".incStatus")).to_have_text("已确认")
            page.evaluate("openIncentive", EMP)
            expect(page.locator("#incDetail")).to_contain_text("J-09")
            page.click("#close")
            expect(page.locator("#incDetail")).to_have_count(0)
            current["reviews"][0].update(stage="scored", basis="new", version=4)
            page.evaluate("paint", inc.project(current, VIEW))
            expect(page.locator(".incStatus")).to_have_text("绩效依据待重核")
            expect(page.locator("[data-inc-check],[data-inc-edit]")).to_have_count(0)
            page.evaluate("roleView.role='boss';paint(flowState.incentives)")
            assert not any(s in page.locator("#mount").inner_text() for s in ('0126','陆青','860','J-09','周岑'))
            assert not errors, errors
            print("PASS mobile form, employee shortcut, correction, confirmation, stale and boss views")
        finally:
            browser.close()


def main():
    store = {}
    def put(kind, key, row):
        assert kind == 'incentive'
        store[kind, key] = deepcopy(row)

    with patch.multiple(inc, put=put, fetch=lambda k, ref: deepcopy(store.get((k, ref))),
                        entries=lambda k: [deepcopy(row) for (kind, _), row in store.items() if k == kind],
                        stamp=lambda: "2026-12-31 12:34:00"):
        verify_external()
        store.clear()
        with patch.object(inc, "verify_native", lambda r: None):
            backend(store)
            store.clear()
            browser_test()


if __name__ == "__main__":
    main()
