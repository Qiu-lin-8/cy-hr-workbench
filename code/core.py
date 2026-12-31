"""单月对账，原始工作簿只在本机内存解析。"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'code' / '.deps'))
import os
os.environ['OPENPYXL_LXML'] = 'False'
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from collections import defaultdict
from io import BytesIO
from zipfile import ZipFile
import re
import defusedxml  # required for the openpyxl XML reader
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

PEOPLE = ('工号','姓名','业务员编号','考核人')
METRICS = ('销售目标','销售实绩','回款目标','实际回款')
SALES = ('月份','业务员编号',*METRICS)
SALES_WITH_SCORE = (*SALES,'原表得分')
LIMIT = 2 * 1024 * 1024

def celltext(x):
    return '' if x is None else str(x).strip()

def make_sheet(book, title, header, rows, widths):
    sheet = book.create_sheet(title)
    for r, values in enumerate([header,*rows],1):
        if len(values) != len(header):
            raise ValueError('列数不匹配')
        for c, value in enumerate(values,1):
            cell = sheet.cell(r,c,value)
            if isinstance(value,str):
                cell.data_type = 's'
            cell.font = Font(name='Microsoft YaHei',size=10,bold=(r==1),color='FFFFFF' if r==1 else '193048')
            cell.fill = PatternFill('solid',fgColor='115D54' if r==1 else ('EDF6F4' if r%2==0 else 'FFFFFF'))
            cell.alignment = Alignment(vertical='center',wrap_text=True,indent=1)
            if isinstance(value,(float,Decimal)):
                cell.number_format = '#,##0.00'
        sheet.row_dimensions[r].height = 32 if r==1 else 36
    for c,w in enumerate(widths,1):
        sheet.column_dimensions[get_column_letter(c)].width=w
    sheet.freeze_panes='C2'
    sheet.auto_filter.ref=sheet.dimensions
    sheet.sheet_view.showGridLines=False

def saved(book):
    buf=BytesIO()
    book.save(buf)
    return buf.getvalue()

def example(clean=False):
    book=Workbook()
    book.remove(book.active)
    people=[
        ['0012','林悦','S-103','周岑'],['0015','陈昭','S-104','周岑'],
        ['0021','林悦','S-201','杨澄'],['0034','何川','S-202','杨澄'],
        ['0040','赵晴','S-305','韩一'],['0052','乔淮','S-306','韩一']]
    data=[
        ['2026-11','S-103',300000,285000,250000,210000],
        ['2026-11','S-104',160000,175000,120000,113400],
        ['2026-11','S-201',260000,221000,190000,180500],
        ['2026-11','S-202',200000,196000,150000,138000 if clean else None],
        ['2026-11','S-305',140000,119000,95000,93000],
        ['2026-11','S-306' if clean else 'S-360',200000,180000,150000,151000]]
    make_sheet(book,'人员映射',PEOPLE,people,[16,20,21,20])
    make_sheet(book,'月度经营',SALES,data,[17,19,20,20,20,20])
    make_sheet(book,'填写说明',('项目','填写要求'),[
        ['用途','本表全部为虚构数据。每批限一个月，需使用当月有效的人员映射。'],
        ['人员映射','工号和业务员编号均为唯一文本，保留前导零。考核人为当期负责人，不能从组织层级推断。'],
        ['月度经营','月份填 YYYY-MM 文本。业务员编号按文本填写，一人一行。元为单位，保留至分。请粘贴数值，勿粘贴公式。'],
        ['试算','销售与回款权重仅演示。销售目标和回款目标均须大于零，实绩允许为零。'],
        ['练习','初始样例中 S-202 缺实际回款，S-360 与花名册不符，S-306 缺记录。修正样例可用于复验。']
    ],[18,90])
    return saved(book)

def comparison_example():
    book=Workbook()
    book.remove(book.active)
    make_sheet(book,'人员映射',PEOPLE,[['0126','陆青','S-426','周岑']],[16,20,21,20])
    make_sheet(book,'月度经营',SALES_WITH_SCORE,[['2026-12','S-426',100000,115000,80000,76000,97.0]],
               [17,19,20,20,20,20,18])
    make_sheet(book,'填写说明',('项目','核对方法'),[
        ['数据范围','虚构样本。原表为更正前的分数，实际回款是更正后的数据。'],
        ['核查','按销售 70%、回款 30% 和单项封顶试算。到 G2 核查 97.00 分与试算 98.50 分的差异。'],
        ['处理','按原始凭据确认回款与分数。请在原表修正后重新导入，禁止直接覆盖已发布记录。']
    ],[18,90])
    return saved(book)

def read_rows(book,sheet,header):
    if sheet not in book.sheetnames:
        raise ValueError('找不到工作表「'+sheet+'」')
    ws=book[sheet]
    if ws.max_row and ws.max_row>1001:
        raise ValueError(sheet+' 最多 1000 行数据')
    if ws.max_column and ws.max_column>12:
        raise ValueError(sheet+' 请按样例列数填写')
    ws.reset_dimensions()
    rows=[]
    first=True
    for i,row in enumerate(ws.iter_rows(max_col=12),1):
        if i>1001:
            raise ValueError(sheet+' 最多 1000 行数据')
        if any(c.data_type in ('f','e') for c in row):
            raise ValueError(f'{sheet} 第 {i} 行含公式或错误值，请粘贴为数值')
        values=[celltext(c.value) for c in row]
        if first:
            if sheet=='月度经营' and '业务员编号' not in values and any('主管' in h for h in values):
                raise ValueError('月度经营仅有主管汇总，请在原报表核对。缺少个人明细，不分摊或计分')
            if sheet=='月度经营' and header==SALES and tuple(values[:7])==SALES_WITH_SCORE:
                header=SALES_WITH_SCORE
            if tuple(values[:len(header)])!=header or any(values[len(header):]):
                raise ValueError('请按样例填写「'+sheet+'」表头和列顺序')
            first=False
            continue
        if not any(values):
            continue
        if i>1001 or any(values[len(header):]):
            raise ValueError(sheet+' 每表最多 1000 行数据，请按样例列数填写')
        if any(len(s)>80 for s in values):
            raise ValueError(f'{sheet} 第 {i} 行字段过长')
        for n in ([0,2] if sheet=='人员映射' else [1]):
            if values[n] and not isinstance(row[n].value,str):
                raise ValueError(f'{sheet} 第 {i} 行编号须按文本填写，防止丢失前导零')
        rows.append((i,values[:len(header)]))
    if not rows:
        raise ValueError(sheet+' 没有数据')
    return rows

def parse(raw):
    if len(raw)>LIMIT:
        raise ValueError('请使用 2 MB 以内的 xlsx 文件')
    try:
        with ZipFile(BytesIO(raw)) as z:
            if len(z.infolist())>120 or sum(f.file_size for f in z.infolist())>12*1024**2:
                raise ValueError('工作簿解压后过大，请使用简化样例')
            if any('vbaProject' in f.filename or '/externalLinks/' in f.filename for f in z.infolist()):
                raise ValueError('仅支持不含宏和外链的工作簿')
        book=load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
        try:
            people=read_rows(book,'人员映射',PEOPLE)
            sales=read_rows(book,'月度经营',SALES)
        finally:
            book.close()
    except ValueError as e:
        if str(e).startswith(('工作簿','仅支持','人员映射','月度经营','请按','找不到')):
            raise
        raise ValueError('工作簿内容无效，请按样例重新保存') from None
    except Exception:
        raise ValueError('无法读取工作簿，请使用未加密的 xlsx 样例') from None
    months={v[0] for _,v in sales}
    if len(months)!=1 or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])',next(iter(months))):
        raise ValueError('每批仅限一个月份，请统一填写 YYYY-MM 文本')
    return next(iter(months)),people,sales

def number(s,label,goal,issues):
    if not s:
        issues.append('缺少'+label)
        return None
    try:
        n=Decimal(s)
        if not re.fullmatch(r'-?[0-9]{1,12}(\.[0-9]{1,2})?',s) or not n.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        issues.append(label+'格式有误')
        return None
    if n<0 or (goal and n==0):
        issues.append(label+('须大于零' if goal else '为负，需核实'))
    return n

def calculate(source,weight):
    if type(weight)!=int or not 1<=weight<=99:
        raise ValueError('销售权重须为 1 到 99 的整数')
    month,people,sales=source
    ids=defaultdict(list)
    bycode=defaultdict(list)
    records=defaultdict(list)
    for i,p in people:
        ids[p[0]].append(i)
        bycode[p[2]].append(i)
    for i,s in sales:
        if not s[1]:
            raise ValueError(f'月度经营 第 {i} 行缺业务员编号，无法对账')
        records[s[1]].append((i,s))
    rows=[]
    for i,(emp,name,code,owner) in people+[(None,['','',k,'']) for k in records if k not in bycode]:
        issues=[]
        matches=records.get(code,[])
        if i is None:
            issues.append('编号未匹配人员')
        else:
            if not emp: issues.append('缺少工号')
            elif len(ids[emp])!=1: issues.append('工号重复')
            if not name: issues.append('缺少姓名')
            if not owner: issues.append('缺少考核人')
            if not code: issues.append('缺业务员编号')
            elif len(bycode[code])!=1: issues.append('一号对应多人')
            elif not matches: issues.append('缺经营记录')
        if len(matches)>1: issues.append('经营记录重复')
        source_row=matches[0][1] if len(matches)==1 else []
        raw=source_row[2:6] if source_row else ['']*4
        reference=(source_row[6] or None) if len(source_row)==7 else None
        nums=[number(s,METRICS[n],n%2==0,issues) for n,s in enumerate(raw)] if len(matches)==1 else [None]*4
        rates=[None,None]
        points=[None,None]
        score=None
        def rounded(x):
            return format(x.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP),'f')
        if not issues:
            a,b,c,d=nums
            ratio=[b/a,d/c]
            parts=[min(r,Decimal(1))*w for r,w in zip(ratio,(weight,100-weight))]
            rates=[rounded(r*100) for r in ratio]
            points=list(map(rounded,parts))
            score=rounded(sum(parts))
        delta=None
        if reference is not None:
            if not re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,2})?',reference) or Decimal(reference)>100:
                issues.append('原表得分格式有误')
            elif score is not None:
                delta=rounded(Decimal(score)-Decimal(reference))
                if delta!='0.00':
                    issues.append('试算分与原表得分不一致')
        rows.append(dict(key=len(rows),emp=emp,name=name,code=code,owner=owner,peopleRow=i,
                        salesRows=[j for j,_ in matches],values=raw,rates=rates,points=points,
                        issues=issues,score=score,referenceScore=reference,scoreDelta=delta,reviewed=False))
    return dict(month=month,weight=weight,rows=rows,people=len(people),sales=len(sales))

def reviewable(data,key):
    if type(key)!=int or not 0<=key<len(data['rows']):
        raise ValueError('请选择有效记录')
    row=data['rows'][key]
    if row['issues'] or row['score'] is None:
        raise ValueError('有待查项，不能复核')
    return row

def review(data,key):
    reviewable(data,key)['reviewed']=True

def review_many(data,keys,blocked=()):
    if not isinstance(keys,list) or not 1<=len(keys)<=len(data['rows']):
        raise ValueError('请选择本批待复核记录')
    # Check every row before writing anything. A stale selection must not partly succeed.
    selected=[reviewable(data,k) for k in keys]
    if any(k in blocked for k in keys):
        raise ValueError('包含名单外人员或档案不符的记录，请重新核对')
    if len(set(keys))!=len(keys) or any(row['reviewed'] for row in selected):
        raise ValueError('包含重复或已复核记录，请重新选择')
    for row in selected:
        row['reviewed']=True

def export(data):
    b=Workbook()
    b.remove(b.active)
    w=data['weight']
    result=[]
    compare=any(r.get('referenceScore') is not None for r in data['rows'])
    for r in data['rows']:
        status='待核查' if r['issues'] else ('已复核' if r['reviewed'] else '待复核')
        result.append([data['month'],r['emp'],r['name'],r['code'],r['owner'],status,
            Decimal(r['score']) if r['score'] is not None else None,'、'.join(r['issues']),
            r['peopleRow'],','.join(map(str,r['salesRows'])),*r['values'],f'{w}%',f'{100-w}%'])
        if compare:
            result[-1].extend([r['referenceScore'],Decimal(r['scoreDelta']) if r['scoreDelta'] is not None else None])
    columns=('月份','工号','姓名','业务员编号','考核人','状态','试算分','待查原因','人员源行','经营源行',*METRICS,'销售权重','回款权重')
    widths=[15,14,16,18,17,15,14,43,15,24,18,18,18,18,16,16]
    if compare:
        columns+=('原表得分','差额（试算分减原表得分）')
        widths.extend([16,30])
    make_sheet(b,'试算复核表',columns,result,widths)
    make_sheet(b,'试算说明',('事项','说明'),[['用途','仅供演示与人工复核，非正式考评或发薪依据。复核动作由本地演示者操作。'],
        ['来源',data.get('origin','本地样例')],['版本',f'示例 v1 · 销售 {w}% · 回款 {100-w}%'],
        ['规则','各实绩除以相应目标，单项最高按 100% 计，加权后保留两位小数。'],
        ['源行','分别对应输入工作簿「人员映射」和「月度经营」的行号。未匹配记录与缺记录可能为同一处错误。']],[18,86])
    return saved(b)
