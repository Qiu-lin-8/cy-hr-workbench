"""虚构的已审核结果导入。只提取来源，不根据月度分数推算半年或年度分数。"""
from decimal import Decimal
from io import BytesIO
import re
from zipfile import ZipFile

from core import LIMIT, Workbook, load_workbook, make_sheet, read_rows, saved
from defusedxml.ElementTree import fromstring

SHEET = "已审核考评"
HEADER = ("姓名", "工号", "考核期间", "考评分数", "审核状态", "审核人", "方案版本", "依据编号")
PERIODS = ("2026-H1", "2026-H2", "2026")
PERSON = re.compile(r"[一-鿿a-zA-Z][一-鿿a-zA-Z ·-]{0,29}")


def example() -> bytes:
    book = Workbook()
    book.remove(book.active)
    book.properties.title = "半年与年度已审核结果（仅限虚构演示）"
    rows = []
    for number, reviewer, scores in (("0012", "周岑", (89.25, 93.00, 92.10)),
                                      ("0021", "杨澄", (91.00, 87.50, 90.00))):
        for period, score in zip(PERIODS, scores):
            rule = "演示·销售年度v1" if period == "2026" else "演示·销售半年度v1"
            rows.append(["林悦", number, period, score, "已审核", reviewer, rule, f"DEMO-{period}-{number}"])
    make_sheet(book, SHEET, HEADER, rows, [15, 15, 19, 16, 17, 15, 26, 30])
    sheet = book[SHEET]
    for col in "ABCEFGH":
        for cell in sheet[col][1:]:
            cell.number_format = "@"
    return saved(book)


def _check_archive(raw):
    with ZipFile(BytesIO(raw)) as z:
        files = z.infolist()
        if len(files) > 120 or sum(f.file_size for f in files) > 12 * 1024**2:
            raise ValueError("工作簿解压后过大，请按样例简化")
        for f in files:
            name = f.filename.lower()
            if "vbaproject" in name or "/externallinks/" in name:
                raise ValueError("仅支持不含宏和外链的工作簿")
            if name.endswith(".rels"):
                for rel in fromstring(z.read(f)):
                    if rel.get("TargetMode", "").lower() == "external":
                        raise ValueError("仅支持不含宏和外链的工作簿")


def _rows(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError("请使用 2 MB 以内的 xlsx 文件")
    try:
        _check_archive(raw)
        book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            if book.sheetnames != [SHEET]:
                raise ValueError(f"请仅保留一张名为「{SHEET}」的工作表")
            rows = read_rows(book, SHEET, HEADER)
            # read_rows trims and converts cells to strings. Require true Excel text
            # for identifiers and periods, especially the annual value "2026".
            for i, cells in enumerate(book[SHEET].iter_rows(min_row=2, max_col=len(HEADER)), 2):
                for col, cell in enumerate(cells):
                    if col != 3 and cell.value is not None and not isinstance(cell.value, str):
                        raise ValueError(f"{SHEET} 第 {i} 行「{HEADER[col]}」须使用文本格式")
                    if col == 3 and cell.number_format and "%" in cell.number_format:
                        raise ValueError(f"{SHEET} 第 {i} 行请填写百分制分数，不使用百分比格式")
            return rows
        finally:
            book.close()
    except ValueError as e:
        if str(e).startswith((SHEET, "请按", "请仅", "工作簿", "仅支持")):
            raise
        raise ValueError("工作簿内容无效，请按样例重新保存") from None
    except Exception:
        raise ValueError("无法读取工作簿，请使用未加密的 xlsx 样例") from None


def parse(raw: bytes) -> list[dict]:
    result, seen = [], {}
    for i, values in _rows(raw):
        name, number, period, score, state, reviewer, rule, reference = values
        for label, val in zip(HEADER, values):
            if not val:
                raise ValueError(f"第 {i} 行缺少「{label}」")
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{2,14}", number):
            raise ValueError(f"第 {i} 行工号应为 3 至 15 位大写字母、数字或短横线")
        if not PERSON.fullmatch(name) or not PERSON.fullmatch(reviewer):
            raise ValueError(f"第 {i} 行请填写虚构姓名和审核人，不要填写联系方式或链接")
        if period not in PERIODS:
            raise ValueError(f"第 {i} 行考核期间限 2026-H1、2026-H2 或 2026")
        if state != "已审核":
            raise ValueError(f"第 {i} 行审核状态须为「已审核」")
        if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", score) or Decimal(score) > 100:
            raise ValueError(f"第 {i} 行考评分数应在 0 到 100 之间，最多两位小数")
        if not re.fullmatch(r"演示[一-鿿A-Za-z0-9 .·_（）()-]{1,38}", rule):
            raise ValueError(f"第 {i} 行方案版本请使用「演示」开头的虚构版本名，限 40 字")
        if not re.fullmatch(r"DEMO-[A-Za-z0-9][A-Za-z0-9._-]{0,34}", reference):
            raise ValueError(f"第 {i} 行依据编号须为 DEMO- 开头的虚构编号，限 40 字")
        key = (number, period)
        if key in seen:
            raise ValueError(f"第 {i} 行与第 {seen[key]} 行的工号及考核期间重复")
        seen[key] = i
        result.append(dict(number=number, name=name, period=period, score=format(Decimal(score), ".2f"),
                           reviewer=reviewer, rule=rule, reference=reference, row=i))
    return result
