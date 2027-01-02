"""Company metrics, restricted to the management projection."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from . import incentives


def sales_summary(raw,month,active):
    # Same identity, source, revision and dispute checks as the incentive workflow.
    eligible=incentives.sources(raw,month)
    reviews=([p.get('legacyReview') for p in raw['people'] if p['legacy']]
             if month==incentives.MONTHS[0] else [])
    reviews.extend(r for r in raw['reviews'] if r['month']==month)
    tracked={r['employee'] for r in reviews if r and r.get('kind')!='external'
             and r['employee'] in active and r['month']==month}
    sales=receipts=Decimal(0)
    count=0
    for emp in tracked & eligible.keys():
        r=eligible[emp][1]
        if r.get('kind')=='external':
            continue
        try:
            amounts=[Decimal(str(r.get(k))) for k in ('salesActual','payActual','salesTarget','payTarget')]
        except InvalidOperation:
            continue
        if not all(v.is_finite() and v>=0 for v in amounts) or min(amounts[2:])<=0:
            continue
        sales+=amounts[0]
        receipts+=amounts[1]
        count+=1
    return dict(tracked=len(tracked),accepted=count,sales=str(sales),receipts=str(receipts))


def project(raw,view):
    if view['role']!='boss':
        return {}
    month=view['month']
    active={p['employee'] for p in raw['people'] if p['joined'][:7]<=month
            and (not p.get('exitMonth') or p['exitMonth']>month)}
    payroll=incentives.project_pay(raw,dict(view,role='hr'))
    rows=[r for r in payroll['rows'] if r['stage']=='confirmed' and r['employee'] in active]
    confirmed={r['employee'] for r in rows}
    data=dict(month=month,staff=len(active),confirmed=len(confirmed),sample=sales_summary(raw,month,active))
    if confirmed==active and len(rows)==len(active)==len(payroll['rows']) and len(active)>=3:
        total=sum(Decimal(r['gross'])+Decimal(r['employer']) for r in rows)
        data['costThousands']=int((total/1000).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
    return data
