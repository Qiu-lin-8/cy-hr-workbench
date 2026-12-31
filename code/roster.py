"""单月应考名单。仅解析本地虚构 Excel，人员归属在 Frappe 预览与确认时分别核验。"""
from io import BytesIO
import re

from core import LIMIT, Workbook, load_workbook, make_sheet, read_rows, saved
from period_import import _check_archive

SHEET = '应考名单'
HEADER = ('月份', '工号', '姓名', '考核人')
MONTH = re.compile(r'[0-9]{4}-(?:0[1-9]|1[0-2])')


def template(month='2026-12'):
    if not MONTH.fullmatch(month):
        raise ValueError('月份须为 YYYY-MM')
    book = Workbook()
    book.remove(book.active)
    book.properties.title = '月度应考名单（仅供虚构演示）'
    make_sheet(book, SHEET, HEADER, [
        [month, '0012', '林悦', '杨澄' if month >= '2026-12' else '周岑'],
        [month, '0021', '林悦', '杨澄'],
        [month, '0034', '何川', '杨澄'],
    ], [21, 18, 20, 20])
    ws = book[SHEET]
    for col in 'ABCD':
        ws.column_dimensions[col].number_format = '@'
        for cell in ws[col][1:]:
            cell.number_format = '@'
    return saved(book)


def _rows(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError('请使用 2 MB 以内的 xlsx 文件')
    try:
        _check_archive(raw)
        book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            if book.sheetnames != [SHEET]:
                raise ValueError('请仅保留一张名为「应考名单」的工作表')
            rows = read_rows(book, SHEET, HEADER)
            for i, cells in enumerate(book[SHEET].iter_rows(min_row=2, max_col=4), 2):
                for field, cell in zip(HEADER, cells):
                    if cell.value is not None and not isinstance(cell.value, str):
                        raise ValueError(f'应考名单 第 {i} 行「{field}」须使用文本格式')
            return rows
        finally:
            book.close()
    except ValueError as exc:
        if str(exc).startswith((SHEET, '请按', '请仅', '工作簿', '仅支持')):
            raise
        raise ValueError('工作簿内容无效，请使用应考名单模板') from None
    except Exception:
        raise ValueError('无法读取应考名单，请使用未加密的 xlsx 文件') from None


def parse(raw):
    result, seen = [], {}
    month = ''
    for i, fields in _rows(raw):
        m, number, name, owner = fields
        for label, value in zip(HEADER, fields):
            if not value:
                raise ValueError(f'第 {i} 行缺少「{label}」')
        if not MONTH.fullmatch(m):
            raise ValueError(f'第 {i} 行月份须为 YYYY-MM 文本，例如 2026-12')
        if month and month != m:
            raise ValueError(f'第 {i} 行月份不同，一份应考名单只能包含一个月')
        month = m
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9-]{2,14}', number):
            raise ValueError(f'第 {i} 行工号须为 3 至 15 位大写字母、数字或短横线')
        if number in seen:
            raise ValueError(f'第 {i} 行与第 {seen[number]} 行工号重复')
        if len(name) > 30 or len(owner) > 32 or any(ch in name+owner for ch in '<>\r\n'):
            raise ValueError(f'第 {i} 行姓名或考核人格式有误，请与档案中的姓名核对')
        seen[number] = i
        result.append(dict(row=i, number=number, name=name, owner=owner))
    return dict(month=month, rows=result)


def review_scope(state, data):
    """筛出不能批量复核的行。没有该月名单时只核对工作簿自身。"""
    month = data['month']
    version = state.get('rosterVersions', {}).get(month, 0)
    blocked = {}
    if version:
        latest = next((v for v in state['rosterHistory'][month] if v['version'] == version), None)
        if not latest:
            raise ValueError('应考名单发生变动，请重新核对')
        current = {p['number']: p for p in state['people'] if p['eligibleMonths'].get(month)}
        source = {r['number']: r for r in latest['rows']}
        for row in data['rows']:
            number = row['emp']
            person, record = current.get(number), source.get(number)
            if not person or not record:
                blocked[row['key']] = '应考名单外'
                continue
            owner = max((a for a in person['assignments'] if a['month'] <= month),
                        key=lambda a: a['month'], default=person)['owner']
            if owner != record['owner'] or person['name'] != record['name']:
                blocked[row['key']] = '名单与当月档案有变动'
            elif (row['owner'], row['name'], row['code']) != (owner, person['name'], person['code']):
                blocked[row['key']] = '姓名、业务员编号或考核人与当月档案不符'
    return dict(version=version, blocked=blocked)
