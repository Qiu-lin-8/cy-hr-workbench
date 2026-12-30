"""半年、年度已审核结果导入。全程内存样本，不连接人事后台。"""
from io import BytesIO
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from core import LIMIT, load_workbook, saved
from period_import import PERIODS, example, parse


class PeriodImport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = example()

    def book(self):
        return load_workbook(BytesIO(self.sample))

    def changed(self, updates):
        book = self.book()
        for key, value in updates.items():
            book.active[key] = value
        return parse(saved(book))

    def bad(self, updates, message=None):
        with self.subTest(updates=updates):
            with self.assertRaisesRegex(ValueError, message or ".+"):
                self.changed(updates)

    def test_example_contract_and_namesakes(self):
        rows = parse(self.sample)
        self.assertEqual(len(rows), 6)
        self.assertEqual({(r["number"], r["period"]) for r in rows},
                         {(n, p) for n in ("0012", "0021") for p in PERIODS})
        self.assertEqual({r["name"] for r in rows}, {"林悦"})
        self.assertEqual([r["reviewer"] for r in rows], ["周岑"] * 3 + ["杨澄"] * 3)
        self.assertEqual(rows[0], dict(number="0012", name="林悦", period="2026-H1", score="89.25",
                                       reviewer="周岑", rule="演示·销售半年度v1",
                                       reference="DEMO-2026-H1-0012", row=2))

    def test_source_rows_and_independent_results(self):
        b = self.book()
        b.active.insert_rows(3)
        rows = parse(saved(b))
        self.assertEqual([r["row"] for r in rows], [2, 4, 5, 6, 7, 8])
        self.assertEqual(rows[2]["score"], "92.10")

    def test_bounds_and_decimals(self):
        rows = self.changed({"D2": 0, "D3": "100.00", "D4": 6.1})
        self.assertEqual([r["score"] for r in rows[:3]], ["0.00", "100.00", "6.10"])
        for value in (-1, 100.01, 1.234, "NaN", "Infinity", "1e2", "90%", True, None):
            self.bad({"D2": value}, "分数")
        b = self.book()
        b.active["D2"].number_format = "0.00%"
        with self.assertRaisesRegex(ValueError, "百分比"):
            parse(saved(b))

    def test_requires_explicit_review_and_provenance(self):
        for v in ("已复核", "已审批", "审核中", "未审核", None):
            self.bad({"E2": v}, "审核")
        for key in "ABCDEFGH":
            self.bad({key + "2": "  "}, "缺少")
        for updates in ({"F2": "a@example.org"}, {"G2": "正式v1"}, {"H2": "123"},
                        {"A2": "<img/>"}, {"G2": "演示<a>"}, {"F2": "甲" * 81}):
            self.bad(updates)

    def test_period_and_duplicate(self):
        for bad in (2026, "2026-11", "2025", "2026-H3", "2026-h1", "2026-Q4"):
            self.bad({"C2": bad}, "期间")
        self.bad({"C3": "2026-H1"}, "重复")

    def test_preserve_text_ids(self):
        self.bad({"B2": 12}, "文本")
        self.bad({"B2": "+0012"}, "工号")
        self.assertEqual(self.changed({"B2": "A-0108"})[0]["number"], "A-0108")

    def test_reject_bad_workbook_or_layout(self):
        for raw in (b"", b"bad data", b"x" * (LIMIT + 1)):
            with self.assertRaises(ValueError):
                parse(raw)
        self.bad({"A1": "人员"}, "表头")
        self.bad({"I2": "多出的列"}, "列数")
        self.bad({"A1002": "溢出"}, "1000")
        for change in ("empty", "extra", "rename"):
            b = self.book()
            if change == "empty":
                b.active.delete_rows(2, 6)
            if change == "extra":
                b.create_sheet("多余数据")
            if change == "rename":
                b.active.title = "改名"
            with self.assertRaises(ValueError):
                parse(saved(b))

    def test_reject_formula_and_external_links(self):
        self.bad({"D2": "=30+40"}, "公式")
        self.bad({"D2": "#DIV/0!"}, "错误")
        b = self.book()
        b.active["A2"].hyperlink = "https://example.org/"
        with self.assertRaisesRegex(ValueError, "外链"):
            parse(saved(b))

    def test_archive_limits_and_macros(self):
        for path, size in (("xl/externalLinks/file.xml", 1), ("xl/vbaProject.bin", 1),
                           ("xl/large", 12 * 1024**2)):
            buf = BytesIO(self.sample)
            with ZipFile(buf, "a", compression=ZIP_DEFLATED) as z:
                z.writestr(path, b"x" * size)
            with self.assertRaisesRegex(ValueError, "过大|宏和外链"):
                parse(buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
