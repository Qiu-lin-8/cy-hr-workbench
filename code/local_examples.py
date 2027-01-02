"""Build the first-run example from fictional records and the shared workflow."""
from core import calculate,example,parse
from cy_hr.hire import ROLE,OPENING
from workbench_actions import COMPANY,CYCLE,STAFF,WEIGHTS
from seed_modules import call,install,DEC


def populate(db):
    db.get_doc(dict(doctype='Job Opening',name=OPENING,designation=ROLE,
                    company=COMPANY,status='Open',publish=0)).insert()
    for number,(name,_,_) in STAFF.items():
        emp='HR-EMP-'+number
        db.get_doc(dict(doctype='Employee',name=emp,first_name=name,employee_number=number,
                        designation=ROLE,date_of_joining='2025-09-01',status='Active',company=COMPANY)).insert()
        for kra in WEIGHTS:
            db.get_doc(dict(doctype='Goal',employee=emp,kra=kra,appraisal_cycle=CYCLE,progress=0)).insert()
        draft=db.get_doc(dict(doctype='Appraisal',name='NOV-'+number,employee=emp,appraisal_cycle=CYCLE))
        draft.set_kras_and_rating_criteria()
        draft.insert()
    for row in calculate(parse(example(True)),70)['rows']:
        row['reviewed']=True
        db.import_row(dict(month='2026-11',weight=70,row=row))

    call('assign',employee='HR-EMP-0012',previous='周岑',owner='杨澄',reason='演示岗位交接单')
    for i,(num,name,owner,sales) in enumerate([('0126','沈遥','周岑',98),('0107','许凌','韩一',90),('0108','方晨','杨澄',94)]):
        key=call('apply',name=name,email='sales'+num+'@example.org',resume='负责渠道销售和门店回款。')['result']['id']
        call('screen',id=key,note='渠道经验已核对')
        call('interview',id=key,interviewer=owner,note='通过业务面试')
        call('offer',id=key)
        emp=call('onboard',id=key,number=num,code='S-'+num,owner=owner,gender='Prefer not to say',
                 birthday='1997-02-03',joined=DEC+'-01')['result']['employee']
        call('plan',employee=emp,salesTarget='100000',payTarget='80000')
        call('score',employee=emp,salesActual=str(sales*1000),payActual='79200',source='演示月报-'+num,version=1)
        r=call('review',employee=emp,version=2,note='已核对销售明细与回款',actor='manager',supervisor=owner)
        if not i:
            review=next(x for x in r['reviews'] if x['employee']==emp and x['month']==DEC)
            call('publish',employee=emp,version=review['version'],basis=review['basis'],confirmed=True)
    call('plan',employee='HR-EMP-0012',salesTarget='200000',payTarget='160000')
    call('score',employee='HR-EMP-0012',version=1,salesActual='180000',payActual='160000',source='演示月报-0012')
    c=call('apply',name='方晴',email='sales.ready@example.org',requestRef='DEMO-J01',resume='有门店销售和回款跟进经历。')
    call('screen',id=c['result']['id'],note='请面试确认负责区域')
    install()


def populate_demo_resume(db):
    # Only the known fictional seed is eligible. Never replace an existing original.
    from base64 import b64encode
    from pathlib import Path
    from resume_batch import original_file
    from cy_hr import hire

    candidate_id='sales.ready@example.org'
    candidate=db.fetch('hire',candidate_id)
    if (not candidate or candidate.get('name')!='方晴'
            or candidate.get('requestRef')!='DEMO-J01'
            or candidate.get('resumeFile') or db.fetch('resume_file',candidate_id)):
        return
    path=Path(__file__).resolve().parents[1]/'assets/demo-resume-fangqing.pdf'
    if not path.is_file():
        return
    attachment=original_file('方晴_销售代表_虚构简历.pdf',b64encode(path.read_bytes()).decode('ascii'))
    hire.save_resume(candidate,attachment)
    db.put('hire',candidate_id,candidate)
