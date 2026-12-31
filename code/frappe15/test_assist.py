"""Offline P0-4 component checks. Run with work/frappe15/env/Scripts/python.exe -B.
Uses actual assist.js, efficiency.js and hire helpers, but no login or database requests.
"""
import os
from pathlib import Path
from services import P

ROOT = Path(__file__).resolve().parents[1]
os.environ["TEMP"] = os.environ["TMP"] = str(P / "tmp")
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:18965/"
CANDIDATE = dict(id="test-fixture-only", name="演示应聘人", stage="screened", questionVersion=0,
                 resume="负责回访客户，参与整理对账单，曾协助核对经销商回款。",
                 aiNote="已有“参与整理对账单”经历。声称“独立负责回款”需核实。", questions=[])
FIXTURE = """
<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="style.css"><link rel="stylesheet" href="flow.css">
<link rel="stylesheet" href="assist.css"><link rel="stylesheet" href="efficiency.css">
</head><body><div id="archive"></div><dialog id="dialog"><div class="dialog-head">
<h2 id="dtitle"></h2><button id="close">关闭</button></div><div id="body"></div></dialog>
<script src="fixture.js"></script><script src="assist.js"></script><script src="efficiency.js"></script>
</body></html>
"""
CALLBACKS = """
const $=id=>document.getElementById(id);
const roleView={role:'hr'},flowState={candidates:[],people:[{employee:'demo',joined:'2026-11-01',visibleMonths:['2026-11','2026-12','2027-01','2027-02']}]};
function esc(t){
  const el=document.createElement('div');el.textContent=String(t??'');
  return el.innerHTML.replaceAll('"','&quot;').replaceAll("'","&#39;");
}
function dialog(title,html){
  $('dtitle').textContent=title;$('body').innerHTML=html;
  if(!$('dialog').open)$('dialog').showModal()
}
$('close').onclick=()=>$('dialog').close();
function edit(action,c){
  dialog(action,'<form id="flowForm"><div class="formFields">'+assistForm(action,c)+'</div></form>');
}
function show(c){flowState.candidates=[c];$('archive').innerHTML=candidateAssist(c)}
function payload(action){
  const result={};assistPayload(action,flowState.candidates[0],$('flowForm'),result);return result;
}
const months={'2026-11':{stage:'draft',rule:'销售 v1',score:'80.00',rates:[85,70],version:1},
  '2026-12':{stage:'reviewed',rule:'销售 v1',score:'70.00',salesTarget:'100',salesActual:'115',payTarget:'90',
             payActual:'0',version:2,source:'月报第 3 行',summary:{version:1,confirmedAt:'2026-12-01',stale:true}}};
const reviewAt=(p,m)=>months[m];
let opened,confirmed;
function metricDetail(p,m,key){opened=[p.employee,m,key]}
function confirmSummary(p,m,r){confirmed=[p.employee,m,r.version]}
function showSummary(role,m){roleView.role=role;$('archive').innerHTML=summaryPanel(flowState.people[0],m)}
"""


def blocked(fn, candidate, values):
    try:
        fn(candidate, values)
    except ValueError:
        return
    raise AssertionError("Invalid HR input was accepted")


def hiring(page):
    import manage  # Import Frappe dependencies without invoking connect or application setup.
    from cy_hr.hire import save_questions, record_answers

    item = dict(CANDIDATE)
    page.evaluate("show", item)
    expect(page.locator(".asFocus mark")).to_have_text("参与整理对账单")
    page.locator('[data-assist="claim"]').nth(1).press("Enter")
    expect(page.locator(".asFocus mark")).to_have_count(0)
    expect(page.locator(".asFocus")).to_contain_text("引文与简历不一致")
    page.click('[data-assist="fromClaim"]')
    expect(page.locator(".asQuote")).to_have_value("")
    page.fill(".asPrompt", "请说明回款核对工作的职责。")
    page.fill(".asQuote", "独立负责回款")
    message = page.evaluate("()=>{try{payload('questions')}catch(e){return e.message}}")
    assert "原文" in message
    page.fill(".asQuote", "曾协助核对经销商回款")
    questions = page.evaluate("payload('questions')")
    prompt = questions["questions"][0]
    assert "独立负责回款" in prompt["judgment"]
    blocked(save_questions, item, dict(questions, questions=[dict(prompt, evidence="独立负责回款")]))
    blocked(save_questions, item, dict(questions, questions=[dict(prompt, judgment="无来源")]))
    blocked(save_questions, item, dict(questions, questions=[prompt, prompt]))
    assert save_questions(item, questions)
    assert item["questionVersion"] == 1
    blocked(save_questions, item, questions)
    assert not save_questions(item, dict(questions, questionVersion=1))
    page.click("#close")
    page.evaluate("show", item)
    page.evaluate("edit('interview', flowState.candidates[0])")
    expect(page.locator("#flowForm")).to_contain_text(prompt["question"])
    page.fill(".asAnswer", "参与核对账单，未独立催收。")
    answers = page.evaluate("payload('interview')")
    blocked(record_answers, item, dict(answers, questionVersion=0))
    blocked(record_answers, item, dict(answers, answers=[]))
    blocked(record_answers, item, dict(answers, answers=[dict(question="别的问题", answer="答复")]))
    record_answers(item, answers)
    page.click("#close")
    item["stage"] = "interviewed"
    page.evaluate("show", item)
    expect(page.locator(".asQuestions")).to_contain_text("未独立催收")
    expect(page.locator('[data-assist="questions"]')).to_have_count(0)
    page.evaluate("roleView.role='employee'")
    page.evaluate("show", item)
    expect(page.locator("#archive")).to_be_empty()
    print("PASS literal evidence, invalid references, version conflicts, prompt-to-answer matching, restricted view")


def summaries(page):
    page.evaluate("showSummary('manager','2026-12')")
    panel = page.locator(".asMonthly")
    for label in ["115%", "按 100% 计分", "0 / 90 元", "两月复核未齐", "旧版摘要已失效"]:
        expect(panel).to_contain_text(label)
    expect(panel).not_to_contain_text("低 10 分")
    page.evaluate("months['2026-11'].stage='reviewed';showSummary('manager','2026-12')")
    expect(panel).to_contain_text("低 10 分")
    page.click('[data-as-month="2026-11"]')
    assert page.evaluate("opened") == ["demo", "2026-11", "score"]
    page.click('[data-as-metric="sales"]')
    assert page.evaluate("opened") == ["demo", "2026-12", "sales"]
    page.click("[data-as-confirm]")
    assert page.evaluate("confirmed") == ["demo", "2026-12", 2]
    page.evaluate("months['2027-01']={...months['2026-12'],score:'75'};showSummary('manager','2027-01')")
    expect(panel).to_contain_text("高 5 分")
    page.click('[data-as-month="2026-12"]')
    assert page.evaluate("opened") == ["demo", "2026-12", "score"]
    page.evaluate("months['2026-12'].disputed=true;showSummary('manager','2027-01')")
    expect(panel).to_contain_text("反馈待核实")
    expect(panel).not_to_contain_text("高 5 分")
    page.evaluate("months['2026-12'].disputed=false;months['2027-01'].rule='销售 v2';showSummary('manager','2027-01')")
    expect(panel).to_contain_text("方案或指标版本不同")
    page.evaluate("showSummary('boss','2026-11')")
    expect(panel).to_contain_text("无法还原原始金额")
    expect(panel).to_contain_text("来源凭据")
    expect(page.locator("[data-as-confirm]")).to_have_count(0)
    page.evaluate("showSummary('employee','2026-12')")
    expect(page.locator("#archive")).to_be_empty()
    print("PASS local summary, capped and zero progress, source month, missing evidence, summary invalidation")


def efficiency(page):
    page.evaluate("efficiencyDialog()")
    page.click("#eff-clear")
    for field, value in [("manual", "45"), ("desk", "15"), ("batches", "5")]:
        page.fill("#eff-" + field, value)
    expect(page.locator("#eff-hours")).to_have_text("2.5")
    page.click("#efficiency summary")
    for field, value in [("copymanual", "7"), ("copydesk", "2"), ("citationmanual", "0"), ("citationdesk", "1")]:
        page.fill("#eff-" + field, value)
    expect(page.locator("#eff-diff-copy")).to_have_text("少 5")
    expect(page.locator("#eff-quality")).to_contain_text("错误引用")
    page.click("#eff-pin")
    saved = page.evaluate("JSON.parse(localStorage.getItem('hr065.numeric-comparison.1'))")
    assert saved["citationdesk"] == 1 and all(type(v) in (int, float) for v in saved.values())
    page.click("#eff-clear")
    page.reload()
    page.evaluate("efficiencyDialog()")
    page.click("#eff-restore")
    expect(page.locator("#eff-hours")).to_have_text("2.5")
    expect(page.locator("#eff-quality")).to_contain_text("错误引用")
    page.click("#eff-unpin")
    assert page.evaluate("localStorage.length") == 0
    page.click("#eff-start-manual")
    expect(page.locator("#eff-start-desk")).to_be_disabled()
    page.click("#eff-start-manual")
    expect(page.locator("#eff-start-desk")).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    print("PASS timer, time and quality comparison, numeric-only persistence and removal")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])
        page = browser.new_page(locale="zh-CN", viewport={"width": 390, "height": 844},
                                reduced_motion="reduce", service_workers="block")
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.set_default_timeout(5000)

        def fixture(route):
            req = route.request
            path = req.url.removeprefix(BASE)
            if req.method != "GET" or not req.url.startswith(BASE):
                errors.append("Blocked unexpected request")
                return route.abort()
            if path == "":
                return route.fulfill(content_type="text/html; charset=utf-8", body=FIXTURE.replace('<script src="fixture.js">','<script src="analytics.js"></script><script src="fixture.js">'),
                                     headers={"Content-Security-Policy": "default-src 'self';connect-src 'none'"})
            if path == "fixture.js":
                return route.fulfill(content_type="text/javascript; charset=utf-8", body=CALLBACKS)
            if path in {"analytics.js", "assist.js", "assist.css", "efficiency.js", "efficiency.css", "style.css", "flow.css"}:
                return route.fulfill(path=ROOT / path)
            if path == "favicon.ico":
                return route.fulfill(status=204, body="")
            errors.append("Unexpected resource " + path)
            return route.abort()

        page.route("**/*", fixture)
        try:
            page.goto(BASE)
            hiring(page)
            summaries(page)
            efficiency(page)
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
