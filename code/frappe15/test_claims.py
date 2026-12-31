"""Offline regressions for per-citation matching. All browser requests are intercepted."""
from test_assist import BASE, CALLBACKS, CANDIDATE, FIXTURE, ROOT, expect, sync_playwright


def check(page):
    candidate = dict(CANDIDATE, resume="独立跟进门店对账。参与销售台账整理，按月汇总回款。")
    def analyze(note):
        page.evaluate("show", dict(candidate, aiNote=note))
        assert page.locator(".asFocus .asSource p").inner_text() == candidate["resume"]
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def states():
        return page.locator(".asRefs li").evaluate_all("rows=>rows.map(row=>row.dataset.refState)")

    def ask():
        page.locator('[data-assist="fromClaim"]').press("Enter")
        expect(page.locator("#flowForm")).to_be_visible()

    note = '列出“独立跟进门店对账。”、「销售台账整理和审批」、"管理分公司"。'
    analyze(note)
    expect(page.locator(".asClaims button")).to_have_count(1)
    assert states() == ['exact', 'partial', 'missing']
    expect(page.locator(".asFocus")).to_contain_text('1 / 3 条完整匹配')
    expect(page.locator('.asFocus mark[data-match="exact"]')).to_have_text('独立跟进门店对账。')
    expect(page.locator('.asFocus mark[data-match="partial"]')).to_have_text('销售台账整理')
    expect(page.locator(".asRefs li").last).to_contain_text("未找到原文")
    ask()
    expect(page.locator(".asQuote")).to_have_value("")
    expect(page.locator(".asPrompt")).to_have_value("")
    expect(page.locator(".asWarn")).to_contain_text("自行填写")
    page.fill(".asPrompt", "能否说明你的具体职责和审批权限？")
    page.fill(".asQuote", "销售台账整理和审批")
    msg = page.evaluate("()=>{try{payload('questions')}catch(e){return e.message}}")
    assert '原文' in msg
    page.fill(".asQuote", "参与销售台账整理")
    assert page.evaluate("payload('questions')") == {
        'questionVersion': 0,
        'questions': [dict(question='能否说明你的具体职责和审批权限？', judgment=note[:-1], evidence='参与销售台账整理')],
    }
    page.click("#close")
    print('PASS mixed references and manual excerpt, original payload preserved')

    page.set_viewport_size({"width": 390, "height": 844})
    analyze('记录『独立跟进门店对账』和‘按月汇总回款’；核对“参与销售台账整理”。')
    assert states() == ['exact', 'exact']
    expect(page.locator(".asFocus mark")).to_have_text(["独立跟进门店对账", "按月汇总回款"])
    ask()
    expect(page.locator(".asQuote")).to_have_value("")
    expect(page.locator(".asWarn")).to_contain_text("连续原文")
    page.click("#close")
    page.locator(".asClaims button").last.press("Enter")
    assert states() == ['exact']
    ask()
    expect(page.locator(".asQuote")).to_have_value("参与销售台账整理")
    page.click("#close")

    analyze('引用“参与销售台账整理”和“销售台账”以及“销售台账”。')
    assert states() == ['exact', 'exact', 'exact']
    expect(page.locator('.asFocus mark[title="对应第 1、2、3 项"]')).to_have_text('销售台账')
    analyze('“独立跟进门店对账”并声称“管理整个团队')
    assert states() == ['exact', 'invalid']
    ask()
    expect(page.locator(".asQuote")).to_have_value("")
    page.click("#close")
    analyze('描述“<em>管理整个团队</em>”和“”。')
    assert states() == ['missing', 'invalid']
    expect(page.locator('.asRefs em')).to_have_count(0)
    analyze('负责参与销售台账整理和审批')
    expect(page.locator('.asFocus mark[data-match="partial"]')).to_have_text('参与销售台账整理')
    ask()
    expect(page.locator(".asQuote")).to_have_value("")
    page.click("#close")
    print("PASS quote boundaries, overlaps, missing quotes, unsafe text, single-citation compatibility and mobile")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 1100, "height": 820}, reduced_motion="reduce",
                                    service_workers="block")
            page.set_default_timeout(4500)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))

            def fixture(route):
                path = route.request.url.removeprefix(BASE)
                if route.request.method != "GET" or not route.request.url.startswith(BASE):
                    errors.append("Unexpected request")
                    return route.abort()
                if path == "":
                    return route.fulfill(content_type="text/html; charset=utf-8", body=FIXTURE,
                                         headers={"Content-Security-Policy": "default-src 'self';connect-src 'none'"})
                if path == "fixture.js":
                    return route.fulfill(content_type="text/javascript; charset=utf-8", body=CALLBACKS)
                if path in {"assist.js", "assist.css", "efficiency.js", "efficiency.css", "style.css", "flow.css"}:
                    return route.fulfill(path=ROOT / path)
                if path == "favicon.ico":
                    return route.fulfill(status=204, body="")
                errors.append("Unexpected resource " + path)
                return route.abort()

            page.route("**/*", fixture)
            page.goto(BASE)
            check(page)
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
