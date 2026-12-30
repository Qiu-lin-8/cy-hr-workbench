r"""Read-only HR regression. Locally import and review a workbook, inspect the correction form, then cancel.

From work/frappe15 run .\env\Scripts\python.exe -B ..\..\code\frappe15\test_prefill.py
"""
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

from services import P

TMP = P / "tmp"
os.environ["TEMP"] = os.environ["TMP"] = str(TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:18965/"


def workbook(case, number="0108", sales=100000, pay=80000, month="2026-12",
             name="唐宁", code="S-408", owner="周岑"):
    book = core.Workbook()
    book.remove(book.active)
    # The employee is row 2 in the roster and row 3 in the monthly sheet.
    core.make_sheet(book, "人员映射", core.PEOPLE, [
        [number, name, code, owner], ["0999", "测试同事", "S-999", "周岑"]
    ], [16, 16, 18, 16])
    core.make_sheet(book, "月度经营", core.SALES, [
        [month, "S-999", 120000, 20000, 80000, 31000],
        [month, code, sales, 91000, pay, 66000]
    ], [17, 19, 20, 20, 20, 20])
    dest = TMP / f"prefill-{case}.xlsx"
    dest.write_bytes(core.saved(book))
    return dest


def open_review(page, direct=False):
    page.click("#openMonthly" if direct else "#reviews")
    person = page.locator("#peopleList .personLine").filter(has=page.get_by_text("0108", exact=True))
    expect(person).to_have_count(1, timeout=45000)
    if direct:
        expect(person).to_have_class(re.compile(r"\bselected\b"))
    else:
        person.click()
    expect(page.locator("#archive")).to_contain_text("唐宁")
    expect(page.locator("#archive")).to_contain_text("S-408")
    expect(page.locator("#archive")).to_contain_text("周岑")
    expect(page.locator("#whichMonth")).to_have_value("2026-12")
    expect(page.locator("#archive .badge")).to_have_text("已复核")
    page.click("#correct")
    page.wait_for_selector("#dialog[open] #flowForm")


def fields(page):
    return tuple(page.locator(f'#flowForm [name="{field}"]').input_value()
                 for field in ("salesActual", "payActual", "source"))


def check(page, case, review=True, **kwargs):
    page.click("#home")
    old_row = page.locator("#detail .staff").element_handle()
    page.click("#load")
    with page.expect_response(BASE + "import") as captured:
        page.set_input_files("#file", workbook(case, **kwargs))
    assert captured.value.ok, case
    old_row.wait_for_element_state("hidden")
    expect(page.locator("#detail")).to_contain_text(kwargs.get("code", "S-408"))
    expect(page.locator("#detail")).to_contain_text("第 3 行")
    expect(page.locator("#detail .badge")).to_have_text("待复核")
    if review:
        page.click("#confirm")
        expect(page.locator("#detail .info.done")).to_be_visible()
    open_review(page, direct=case=="valid")
    before = fields(page)
    bring = page.locator("#fromSheet")
    if case == "valid":
        expect(bring).to_be_visible()
        bring.click()
        sales, pay, source = fields(page)
        assert Decimal(sales) == 91000 and Decimal(pay) == 66000, (sales, pay)
        assert re.search(r"月度经营\s*第?\s*3\s*行", source), source
        assert re.search(r"人员映射\s*第?\s*2\s*行", source) and "S-408" in source, source
        page.screenshot(path=TMP / "prefill-form.png", full_page=True)
        page.fill('#flowForm [name="salesActual"]', "91001")
        assert fields(page)[2] == "", "Edited amounts must not retain sheet provenance"
    else:
        expect(bring).to_have_count(0)
    page.click("#cancelEdit")
    expect(page.locator("#dialog")).not_to_be_visible()
    expect(page.locator("#archive .badge")).to_have_text("已复核")
    if case == "valid":
        page.click("#correct")
        assert fields(page) == before, "Cancel did not restore saved values"
        page.click("#cancelEdit")
    print("PASS", case, flush=True)


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-background-networking"])
        page = browser.new_page(viewport={"width": 1400, "height": 970}, locale="zh-CN", service_workers="block")
        page.set_default_timeout(20000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        def guard(route):
            req = route.request
            if req.method == "GET" and req.url in {BASE, BASE + "#home", BASE + "app.js", BASE + "flow.js",
                                                  BASE + "style.css", BASE + "flow.css", BASE + "favicon.ico"}:
                return route.continue_()
            if req.method == "POST" and (req.url in {BASE + p for p in ("demo", "import", "review")}
                    or (req.url == BASE + "flow" and req.post_data_json == {"action": "read"})):
                return route.continue_()
            errors.append("Blocked request: " + req.url)
            return route.abort()

        page.route("**/*", guard)
        try:
            page.goto(BASE + "#home")
            page.wait_for_selector("#monthly #confirm")
            check(page, "unreviewed", review=False)
            check(page, "namesake", number="0109")
            check(page, "name", name="唐凝")
            check(page, "code", code="S-409")
            check(page, "owner", owner="韩一")
            check(page, "sales-target", sales=101000)
            check(page, "pay-target", pay=79000)
            check(page, "wrong-month", month="2026-11")
            check(page, "valid")
            assert not errors, errors
            print("PASS 0108 prefill + cancel. No HR writes or draft sync.")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
