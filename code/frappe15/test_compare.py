"""Offline Excel replacement regression. Browser traffic is intercepted, with the real parser in memory."""
from pathlib import Path
import os
import sys

from services import P

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["TEMP"] = os.environ["TMP"] = str(P / "tmp")
import core
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:18965/"
HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="style.css"><link rel="stylesheet" href="flow.css">
<link rel="stylesheet" href="compare.css"></head><body>
<input id="file" type="file"><output id="message"></output><dialog id="dialog"><div class="dialog-head">
<h2 id="dtitle"></h2><button id="close">关闭</button></div><div id="body"></div></dialog>
<script src="fixture.js"></script><script src="compare.js"></script></body></html>"""
JS = """
const $=id=>document.getElementById(id);
function esc(value){
  const element=document.createElement('span');element.textContent=value??'';
  return element.innerHTML.replaceAll('"','&quot;').replaceAll("'","&#39;");
}
let data,busy=false,switching=false,activeBatch='old',viewToken='test',roleView={role:'hr'};
function toast(msg){$('message').textContent=msg}
function dialog(title,content){
  $('dtitle').textContent=title;$('body').innerHTML=content;
  if(!$('dialog').open)$('dialog').showModal();
}
function demoFetch(url,options){
  return fetch(url,{...options,headers:{...options.headers,'X-View':viewToken}});
}
async function request(path,body,msg){
  const resp=await demoFetch('/'+path,{method:'POST',headers:{'X-HR-Demo':'1'},body});
  data=await resp.json();activeBatch=data.batch;toast(msg);
}
$('close').onclick=()=>$('dialog').close();
$('file').onchange=e=>{
  const file=e.target.files[0];e.target.value='';toast('');previewReplacement(file);
};
"""


def workbook(*changes):
    book = core.load_workbook(core.BytesIO(core.example(True)))
    for sheet, cell, value in changes:
        book.worksheets[sheet][cell] = value
    return core.saved(book)


def check(page, uploads):
    old = core.calculate(core.parse(core.example()), 70)
    core.review(old, 0)
    old['batch'] = 'old'
    page.evaluate("x=>data=x", old)

    def select(raw):
        page.set_input_files("#file", dict(name="月报.xlsx", mimeType="application/octet-stream", buffer=raw))

    def preview(raw):
        select(raw)
        expect(page.locator("#replacePreview")).to_be_visible()
        assert page.evaluate("data") == old
        assert page.evaluate("activeBatch") == 'old'
        assert page.evaluate("""['dialog','replaceRows'].every(id=>$(id).scrollWidth<=$(id).clientWidth+1)""")

    def tab(kind):
        return page.locator(f'[data-replace-filter="{kind}"]')

    changed = workbook((0, "A4", "0038"), (0, "D2", "<b>新主管</b>"),
                       (1, "F2", 0), (1, "G1", "原表得分"), (1, "G2", "41.0"))
    preview(changed)
    panel = page.locator("#replacePreview")
    expect(panel).to_contain_text("原表 1 条复核标记将失效")
    expect(panel).to_contain_text("异常 3 → 1 项")
    expect(panel).to_contain_text("新表 1 条待查")
    first = page.locator('[data-replace-emp="0012"]')
    for term in ["实际回款", "210000", "原表得分", "41.0", "66.50", "新增异常", "试算分与原表得分不一致",
                 "月度经营 第 2 行", "<b>新主管</b>"]:
        expect(first).to_contain_text(term)
    expect(first.locator(".rpDiff b").filter(has_text="新主管")).to_have_text("<b>新主管</b>")
    expect(page.locator('[data-replace-emp="0034"]')).to_contain_text("原异常已不再出现")
    tab("added").press("Enter")
    expect(page.locator("#replaceRows")).to_contain_text("0038")
    expect(page.locator("#replaceRows")).not_to_contain_text("0021")
    tab("missing").click()
    expect(page.locator("#replaceRows")).to_contain_text("0021")
    tab("uncertain").click()
    expect(page.locator("#replaceRows")).to_contain_text("S-360")
    page.locator("#replaceCancel").press("Enter")
    expect(panel).not_to_be_visible()
    assert not uploads and page.evaluate("data") == old and page.evaluate("activeBatch") == 'old'

    page.set_viewport_size({"width": 390, "height": 844})
    dup = workbook((0, "A4", "0012"))
    preview(dup)
    tab("uncertain").click()
    expect(page.locator('[data-replace-emp="0012"]')).to_have_count(3)
    expect(page.locator("#replaceRows")).to_contain_text("工号重复")
    page.keyboard.press("Escape")
    preview(workbook((1, "B3", "S-103")))
    tab("uncertain").click()
    expect(page.locator("#replaceRows")).to_contain_text("经营记录重复")
    expect(page.locator("#replaceRows")).to_contain_text("第 2、3 行")
    page.click("#replaceCancel")
    preview(core.comparison_example())
    expect(panel).to_contain_text("跨月不可比")
    expect(tab("missing")).to_have_count(0)
    expect(tab("changed")).to_have_count(0)
    expect(page.locator("#replaceRows")).to_contain_text("0126")
    expect(page.locator("#replaceRows")).not_to_contain_text("0012")
    page.click("#close")
    preview(core.example())
    expect(tab("changed")).to_be_disabled()
    tab("same").click()
    expect(page.locator('[data-replace-emp="0034"]')).to_contain_text("仍有异常")
    page.evaluate("activeBatch='elsewhere'")
    page.click("#replaceConfirm")
    assert not uploads and page.evaluate("data") == old and page.evaluate("activeBatch") == 'elsewhere'
    page.evaluate("activeBatch='old'")
    select(b"invalid")
    expect(page.locator("#message")).to_contain_text("工作簿")
    expect(page.locator("#dialog")).not_to_be_visible()
    assert not uploads and page.evaluate("data") == old and page.evaluate("activeBatch") == 'old'
    preview(changed)
    page.click("#replaceConfirm")
    expect(page.locator("#message")).to_contain_text("已导入新月报")
    assert page.evaluate("activeBatch") == 'new'
    assert uploads == [changed]
    assert page.evaluate("data.rows.every(r=>!r.reviewed)")
    print("PASS source changes, issue counts, namesakes, ambiguous IDs, month boundary, cancel, stale state, confirm")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 860}, reduced_motion="reduce",
                                    service_workers="block")
            page.set_default_timeout(4500)
            errors, uploads = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def fixture(route):
                req = route.request
                path = req.url.removeprefix(BASE)
                if req.method == "POST" and path in ("import-preview", "import"):
                    assert req.headers.get("x-view") == "test" and req.headers.get("x-hr-demo") == "1"
                    raw = req.post_data_buffer
                    try:
                        result = core.calculate(core.parse(raw), 70)
                    except ValueError as exc:
                        return route.fulfill(status=400, json=dict(message=str(exc)))
                    if path == "import":
                        uploads.append(raw)
                        result["batch"] = "new"
                    return route.fulfill(json=result)
                if req.method == "GET" and path == "":
                    return route.fulfill(content_type="text/html; charset=utf-8", body=HTML,
                                         headers={"Content-Security-Policy": "default-src 'self'"})
                if path == "fixture.js":
                    return route.fulfill(content_type="text/javascript; charset=utf-8", body=JS)
                if path in {"style.css", "flow.css", "compare.css", "compare.js"}:
                    return route.fulfill(path=ROOT / path)
                if path == "favicon.ico":
                    return route.fulfill(status=204, body="")
                errors.append("Unexpected request " + path)
                return route.abort()

            page.route("**/*", fixture)
            page.goto(BASE)
            check(page, uploads)
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
