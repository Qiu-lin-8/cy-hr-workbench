"""Read-only, isolated single-month sample import for the sales analysis page."""
import csv
import re
from decimal import Decimal
from io import BytesIO, StringIO
from zipfile import ZipFile

from core import LIMIT, Workbook, load_workbook, make_sheet, saved

COLUMNS = ('经营月', '区域', '主管', '销售工号', '品类', '月销售目标(元)', '销售额(元)', '上年同期销售额(元)', '已回款(元)')
EXPORT_TAIL = ('未回款(元)', '回款率', '核对事项(回款提醒线80%)')
MAX_ROWS = 1500


def example():
    wb = Workbook()
    wb.remove(wb.active)
    make_sheet(wb, '销售月报', COLUMNS, [
        ('2026-12', '郑州', '主管甲', 'XS-01', '炊具', 100000, 99000, 91000, 79000),
        ('2026-12', '郑州', '主管甲', 'XS-01', '厨电', 80000, 84000, 80000, 77000),
        ('2026-12', '豫北', '主管乙', 'XS-02', '炊具', None, 71000, None, 48000),
        ('2026-12', '豫北', '主管乙', 'XS-03', '厨电', 70000, 76000, 65000, 76000),
    ], [14, 15, 16, 17, 16, 21, 17, 23, 18])
    return saved(wb)


def link_example():
    wb=Workbook()
    wb.remove(wb.active)
    make_sheet(wb,'销售月报',COLUMNS,[
        ('2026-12','郑州','杨澄','0012','厨房电器',120000,115000,98000,94500),
        ('2026-12','郑州','杨澄','0012','炊具',80000,75000,70000,61500),
        ('2026-12','豫北','韩一','0107','厨房电器',100000,92000,90000,78000),
    ],[14,15,16,17,16,21,17,23,18])
    return saved(wb)


def read(raw):
    if not raw or len(raw) > LIMIT:
        raise ValueError('请使用 2 MB 以内的销售样表')
    if not raw.startswith(b'PK'):
        try:
            rows = []
            for row in csv.reader(StringIO(raw.decode('utf-8-sig')), strict=True):
                if len(rows) > MAX_ROWS or len(row) > 13:
                    raise ValueError('最多 1500 条，请按销售样表列名和顺序导入')
                rows.append(row)
            return rows
        except (UnicodeError, csv.Error):
            raise ValueError('请选择 UTF-8 CSV 或 xlsx 文件') from None
    try:
        with ZipFile(BytesIO(raw)) as z:
            parts = z.infolist()
            if len(parts) > 120 or sum(f.file_size for f in parts) > 12 * 1024**2:
                raise ValueError('工作簿解压后过大')
            if any('vbaproject' in p.filename.lower() or '/externallinks/' in p.filename.lower() for p in parts):
                raise ValueError('请移除宏和外部链接')
        wb = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            if len(wb.worksheets) != 1:
                raise ValueError('请仅保留一张销售月报')
            ws = wb.worksheets[0]
            if (ws.max_column or 0) > 13 or (ws.max_row or 0) > MAX_ROWS + 1:
                raise ValueError('最多 1500 条，请按销售样表列名和顺序导入')
            ws.reset_dimensions()
            rows = []
            for i, row in enumerate(ws.iter_rows(max_col=14, max_row=MAX_ROWS + 2), 1):
                if any(c.data_type in ('f', 'e') for c in row):
                    raise ValueError(f'第 {i} 行有公式或错误值，请粘贴为数值')
                if i > MAX_ROWS+1 or row[-1].value is not None:
                    raise ValueError('最多 1500 条，请按销售样表列名和顺序导入')
                rows.append([c.value for c in row[:-1]])
            return rows
        finally:
            wb.close()
    except ValueError as exc:
        if str(exc).startswith(('工作簿', '请', '最多', '第 ')):
            raise
        raise ValueError('无法读取工作簿，请按模板重新保存') from None
    except Exception:
        raise ValueError('无法读取工作簿，请按模板重新保存') from None


def amount(text, i, label, optional=False):
    if not text and optional:
        return None
    if not re.fullmatch(r'\d{1,10}(?:\.\d{1,2})?', text):
        raise ValueError(f'第 {i} 行{label}须为非负金额，最多十位整数、两位小数')
    return float(Decimal(text))


def preview(raw):
    matrix = read(raw)
    if not matrix:
        raise ValueError('销售样表为空')
    def clean(row):
        return ['' if v is None else str(v).strip() for v in row]
    header = clean(matrix[0])
    while header and not header[-1]:
        header.pop()
    exported = bool(header and header[0] in ('模拟T+汇总行', '样表汇总行') and tuple(header[1:]) == COLUMNS + EXPORT_TAIL)
    if not exported and tuple(header) != COLUMNS:
        raise ValueError('列名或顺序与模板不符，请先下载销售样表')
    seen, staff, leaders, items = set(), {}, {}, []
    month = None
    for i, row in enumerate(matrix[1:], 2):
        values = clean(row)
        if not any(values):
            continue
        if any(values[len(header):]) or len(values) < len(header):
            raise ValueError(f'第 {i} 行列数有误，请与表头对齐')
        m, region, lead, emp, category, target, sales, prior, paid = values[1:10] if exported else values[:9]
        if not re.fullmatch(r'20\d\d-(0[1-9]|1[0-2])', m):
            raise ValueError(f'第 {i} 行经营月应为 YYYY-MM')
        if month and month != m:
            raise ValueError(f'第 {i} 行月份不同，请分月导入')
        month = m
        for v, label in zip((region, lead, emp, category), COLUMNS[1:5]):
            if not v or len(v) > 32 or re.search(r'^[=+@\-＝＋＠－]|[\x00-\x1f\x7f\u200b\ufeff<>]', v):
                raise ValueError(f'第 {i} 行{label}为空、超长或含不支持字符')
        if (emp, category) in seen:
            raise ValueError(f'第 {i} 行工号与品类重复，请先按月汇总')
        if staff.setdefault(emp, (region, lead)) != (region, lead) or leaders.setdefault(lead, region) != region:
            raise ValueError(f'第 {i} 行同一工号或主管的归属不一致，请核对区域和主管')
        seen.add((emp, category))
        target = amount(target, i, '销售目标', True)
        sales = amount(sales, i, '销售额')
        paid = amount(paid, i, '已回款')
        if paid > sales:
            raise ValueError(f'第 {i} 行已回款超过当月销售额，请排除历史欠款回收')
        items.append(dict(id=f'第 {i} 行', region=region, lead=lead, employee=emp, category=category,
                          target=target or None, sales=sales, paid=paid, prior=amount(prior, i, '上年同期', True)))
    if not items:
        raise ValueError('销售样表没有明细行')
    return dict(month=month, rows=items)
