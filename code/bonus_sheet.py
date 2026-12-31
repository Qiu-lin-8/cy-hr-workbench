"""营销激励原表只读核对。仅按行返回依据，不按序号或岗位推断员工。"""
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
import re
from zipfile import ZipFile

from core import LIMIT, Workbook, celltext, get_column_letter, load_workbook, make_sheet, saved
from period_import import _check_archive
from defusedxml.ElementTree import fromstring
from openpyxl.comments import Comment
from openpyxl.utils import range_boundaries

SHEET = '营销人员考核工资表'
GROUPS = ('IJK', 'LMN', 'OPQ')
BONUS = 'STUVWXY'
BASE = 'EFGH'
COLUMNS = BASE + ''.join(GROUPS) + 'R' + BONUS
CENT = Decimal('.01')


def example():
    book = Workbook()
    book.remove(book.active)
    book.properties.title = '虚构激励核对样例'
    first = ['序号', '岗位', '预留', '预留', '基础项一', '基础项二', '基础项三', '基础项四']
    first += [v for label in ('一组考核', '二组考核', '三组考核') for v in (label, None, None)]
    first += ['工资合计', '激励分项', *([None]*6), *(['预留']*5), '本月激励合计']
    second = [None]*8 + ['考核工资', '得分', '应发']*3 + [None]
    second += ['销售激励', '新增激励', '回款激励', '协作激励', '专项激励', '服务激励', '其他激励']+[None]*6
    rows = [
        [1,'渠道专员',None,None,1600,240,120,40,500,130,650,200,90,180,100,80,80,2910,
         200,100,70,0,0,60,20,*([None]*5),500],
        [2,'客户代表',None,None,2000,0,0,0,300,100,300,*([None]*6),2300,50,0,0,0,0,0,0,*([None]*5),50],
        [3,'渠道专员',None,None,1600,0,0,0,400,None,300,*([None]*6),1900,*([None]*12),125],
        [4,'服务专员',None,None,1800,0,0,0,*([None]*9),1800,100,0,0,0,0,0,0,*([None]*5),100],
    ]
    make_sheet(book, SHEET, first, [second, *rows], [10,18]+[13]*28+[22])
    ws = book[SHEET]
    ws.auto_filter.ref = None
    ws.freeze_panes = 'C3'
    for letter in ('A','B','C','D','E','F','G','H','R','Z','AA','AB','AC','AD','AE'):
        ws.merge_cells(f'{letter}1:{letter}2')
    for a,b in [('I','K'), ('L','N'), ('O','Q'), ('S','Y')]:
        ws.merge_cells(f'{a}1:{b}1')
    ws['T3'].comment = Comment('此处标为返单补贴，请核对分项口径。', '虚构样例')
    return saved(book)


def _short(value, size=80):
    text = ' '.join(celltext(value).split())
    text = re.sub(r'[\w.+-]+@[\w.-]+|\d{7,}', '〔已省略〕', text)
    return text if len(text) <= size else text[:size-1]+'…'


def _money(amount):
    if amount is None:
        return None
    rounded = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    return format(rounded if rounded else Decimal('0.00'), 'f')


def _check(ref, source, actual, expected, issues, partial=False):
    original, calculated = _money(actual), _money(expected)
    difference = None
    if expected is not None and actual is not None:
        difference = _money(Decimal(original)-Decimal(calculated))
        if difference != '0.00':
            issues.append(f'{ref} 与{source}的'+('可见小计' if partial else '核算值')+'有差额，请核实')
    return dict(cell=ref, source=source, original=original, calculated=calculated, delta=difference, partial=partial)


def _row(row, index, labels, cached):
    issues, comments, numbers, present = [], [], {}, set()

    def ref(col):
        return col+str(index)

    def value(col):
        cell = row[col]
        if cell.data_type != 'f':
            return cell.value
        cache = cached.get(ref(col))
        issues.append(ref(col)+(' 为公式，仅显示缓存值，请核实' if cache is not None else ' 为公式，缺少缓存值'))
        return cache

    role = _short(value('B'), 40)
    if not role:
        issues.append(ref('B')+' 缺少岗位')
    if not celltext(row['A'].value):
        issues.append(ref('A')+' 缺少序号')
    for col in ('B', *COLUMNS, 'AE'):
        cell = row[col]
        if cell.comment:
            comments.append(dict(cell=ref(col), label=labels[col], note=_short(cell.comment.text)))
    if comments:
        issues.append('存在批注，请对照列名核实口径')
    for col in (*COLUMNS, 'AE'):
        cell, raw = row[col], value(col)
        if celltext(cell.value):
            present.add(col)
        number = None
        if celltext(raw):
            if cell.data_type == 'e' or '%' in (cell.number_format or '') or not re.fullmatch(
                    r'[+-]?[0-9]{1,12}(?:\.[0-9]{1,8})?', celltext(raw)):
                issues.append(ref(col)+' 非普通数值，请核实格式')
            else:
                number = Decimal(celltext(raw))
        numbers[col] = number

    def missing(cols):
        blank = [ref(c) for c in cols if c not in present]
        if blank:
            issues.append('、'.join(blank)+' 空白，未按零处理')

    wages = []
    salary_columns = list(BASE)
    for group in GROUPS:
        if not present.intersection(group):
            continue
        a,b,c = group
        salary_columns.append(c)
        missing(group)
        base, score = numbers[a], numbers[b]
        expected = base*score/100 if base is not None and score is not None else None
        part = _check(ref(c), ref(a)+' × '+ref(b)+' ÷ 100', numbers[c], expected, issues)
        wages.append(dict(part, base=_money(base), score=format(score,'f') if score is not None else None,
                          above100=score is not None and score>100))

    missing(BASE+'R')
    known = [numbers[c] for c in salary_columns if numbers[c] is not None]
    salary = _check(ref('R'), ' + '.join(ref(c) for c in salary_columns), numbers['R'],
                    sum(known) if known else None, issues, len(known)<len(salary_columns))
    salary['parts'] = [dict(cell=ref(c), label=labels[c], amount=_money(numbers[c])) for c in salary_columns]

    missing(['AE'])
    visible = [numbers[c] for c in BONUS if numbers[c] is not None]
    if not visible:
        issues.append(f'{ref("S")} 至 {ref("Y")} 没有可核数值，无法核对激励合计')
    elif len(visible)<len(BONUS):
        missing(BONUS)
    incentive = _check(ref('AE'), ref('S')+' 至 '+ref('Y'), numbers['AE'],
                       sum(visible) if visible else None, issues, len(visible)<len(BONUS))
    incentive['parts'] = [dict(cell=ref(c), label=labels[c], amount=_money(numbers[c])) for c in BONUS]
    checks = [*wages, salary, incentive]
    return dict(row=index, role=role, wages=wages, salary=salary, incentive=incentive, issues=issues,
                comments=comments, differences=sum(c['delta'] not in (None,'0.00') for c in checks))


def checklist(data):
    """Only source coordinates and issue counts cross into the persistent exception log."""
    rows=[]
    if data['headerComments']:
        rows.append(dict(row=1,diff=0,note=len(data['headerComments']),above=0,missing=0,formula=0,other=0))
    for r in data['rows']:
        flags=dict(diff=r['differences'],note=len(r['comments']),above=sum(w['above100'] for w in r['wages']),
                   missing=int(any('空白' in v or '缺少' in v or '没有可核' in v for v in r['issues'])),
                   formula=int(any('公式' in v for v in r['issues'])),
                   other=int(any('格式' in v for v in r['issues'])))
        if r['issues'] or any(flags.values()):
            if not any(flags.values()):flags['other']=1
            rows.append(dict(row=r['row'],**flags))
    import hashlib,json
    fingerprint=hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return dict(rows=rows,total=data['total'],fingerprint=fingerprint)


def _source(raw):
    _check_archive(raw)
    # 普通模式才能读到原始批注。加载前限制合并区域，避免小文件展开为巨量空单元格。
    with ZipFile(BytesIO(raw)) as book:
        for filename in book.namelist():
            if filename.startswith('xl/worksheets/') and filename.endswith('.xml'):
                area = 0
                for cell in fromstring(book.read(filename)).iterfind('.//{*}mergeCell'):
                    a,b,c,d = range_boundaries(cell.get('ref',''))
                    area += (c-a+1)*(d-b+1)
                    if min(a,b)<1 or c>100 or d>1002 or c<a or d<b or area>50000:
                        raise ValueError('工作簿合并区域过大，请按样例简化')
    return load_workbook(BytesIO(raw), read_only=False, data_only=False, keep_links=False)


def _inspect(book, raw):
    if SHEET not in book.sheetnames:
        raise ValueError('找不到工作表「'+SHEET+'」')
    ws = book[SHEET]
    if ws.max_row>1002 or ws.max_column>100:
        raise ValueError('营销表最多 1000 行明细、100 列，请去除无关格式和数据')
    cols = ('A','B', *COLUMNS, 'AE')
    labels, notes = {}, []
    for col in cols:
        cells = [ws[col+'2'], ws[col+'1']]
        labels[col] = next((_short(c.value, 24) for c in cells if c.data_type!='f' and celltext(c.value)), '')
        for cell in cells:
            if cell.comment:
                notes.append(dict(cell=cell.coordinate, label=labels[col], note=_short(cell.comment.text)))
    if ('序号' not in labels['A'] or '岗位' not in labels['B'] or '激励' not in labels['AE']
        or not labels['R'] or not all(labels[c] for c in BONUS)):
        raise ValueError('请核实前两行表头，A 为序号、B 为岗位、R 为工资合计、S 至 Y 为分项、AE 为激励合计')
    if any(not re.search('得分|分数|分值|评分', labels[c]) for c in 'JMP'):
        raise ValueError('请核实三组考核列，J、M、P 应为得分')
    cached = {}
    if any(cell.data_type == 'f' for row in ws.iter_rows(min_row=3, max_col=31) for cell in row):
        cache = load_workbook(BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            for i, cells in enumerate(cache[SHEET].iter_rows(min_row=3, max_row=ws.max_row, max_col=31), 3):
                for j, cell in enumerate(cells, 1):
                    if ws.cell(i,j).data_type == 'f':
                        cached[get_column_letter(j)+str(i)] = cell.value
        finally:
            cache.close()
    result, skipped = [], []
    for i in range(3, ws.max_row+1):
        row = {c:ws[c+str(i)] for c in cols}
        if not any(celltext(c.value) or c.comment for c in row.values()):
            continue
        if any(celltext(row[c].value).replace(' ','') in ('合计','小计','总计') for c in ('A','B')):
            skipped.append(i)
            continue
        result.append(_row(row,i,labels,cached))
    if not result:
        raise ValueError('营销表没有可核实的明细行')
    return dict(sheet=SHEET, rows=result, total=len(result), skipped=skipped, headerComments=notes,
                pending=sum(bool(r['issues']) for r in result),
                differences=sum(r['differences'] for r in result),
                above100=sum(item['above100'] for r in result for item in r['wages']),
                comments=len(notes)+sum(len(r['comments']) for r in result))


def inspect(raw_bytes):
    if not isinstance(raw_bytes, bytes) or not raw_bytes or len(raw_bytes)>LIMIT:
        raise ValueError('请选择 2 MB 以内的非空 xlsx 文件')
    try:
        book = _source(raw_bytes)
        try:
            return _inspect(book, raw_bytes)
        finally:
            book.close()
    except ValueError as exc:
        if str(exc).startswith(('工作簿','仅支持','营销表','请核实','找不到工作表')):
            raise
        raise ValueError('无法解析营销表，请按虚构样表核对格式') from None
    except Exception:
        raise ValueError('无法读取营销表，请使用未加密的 xlsx 文件') from None
