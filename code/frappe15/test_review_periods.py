"""Pure in-memory checks for cross-year ownership, review locks and roster projections."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

with patch.dict(sys.modules, frappe=SimpleNamespace(session=SimpleNamespace(user='HR')),
                workbench_actions=SimpleNamespace(STAFF={}, COMPANY='Demo', TEMPLATE='T', WEIGHTS={})):
    from cy_hr import performance, moves, release, roster, career

NOV, DEC, JAN, FEB = '2026-11','2026-12','2027-01','2027-02'


class ReviewPeriods(unittest.TestCase):
    def setUp(self):
        self.person = dict(employee='E1', number='0012', name='演示员工', joined='2026-11-01',
                           owner='甲', role='采购员', department='采购部', legacy=False,
                           eligibleMonths={}, assignments=[], positions=[], training=[])
        self.state = dict(people=[self.person], reviews=[])
        self.store = {}
        db = patch.multiple(performance, fetch=lambda k,r:self.store.get((k,r)),
                            put=lambda k,r,v:self.store.__setitem__((k,r),v),stamp=lambda:'test')
        db.start()
        self.addCleanup(db.stop)

    def assign(self,month,previous,owner):
        record = performance.assign(dict(month=month,previous=previous,owner=owner,reason='原单'),self.person)
        self.person['assignments'].append(record)

    def test_visibility_and_plan(self):
        self.assign(DEC,'甲','乙')
        self.assertEqual(performance.owner_at(self.person,JAN),'乙')
        self.assign(FEB,'乙','丙')
        self.person['assignments'].reverse()
        self.assertEqual([performance.owner_at(self.person,m) for m in release.MONTHS],['甲','乙','乙','丙'])
        self.store['review','E1|2027-02']={'owner':'丙'}
        self.assign(JAN,'乙','丁')
        self.assertEqual(performance.owner_at(self.person,FEB),'丙')
        with self.assertRaises(ValueError):
            self.assign(FEB,'丙','甲')

    def test_backdating(self):
        self.store['review','E1|2027-02']={'owner':'甲'}
        with self.assertRaises(ValueError):
            self.assign(DEC,'甲','乙')
        self.state['reviews']=[dict(month=FEB,employee='E1')]
        self.assertTrue(moves.refusal(self.state,self.person,JAN))
        self.state['reviews']=[]
        self.person['eligibleMonths'][FEB]=True
        self.assertTrue(moves.refusal(self.state,self.person,JAN))
        self.person['eligibleMonths']={}
        self.person['positions']=[dict(month=FEB)]
        self.assertTrue(moves.refusal(self.state,self.person,JAN))

    def test_roster(self):
        self.assign(DEC,'甲','乙')
        row = dict(number='0012',name='演示员工',row=2,owner='乙')
        left = dict(self.person,employee='E2',number='0022',exitMonth=JAN)
        data = dict(month=FEB,rows=[row],_view=dict(role='hr',month=FEB))
        with patch.object(roster,'entries',return_value=[]):
            preview=roster.handle('roster_preview',data,[self.person,left])
            self.assertFalse(preview['outside'])
            row['owner']='甲'
            with self.assertRaises(ValueError):
                roster.handle('roster_preview',data,[self.person,left])
            row['number']='0022'
            with self.assertRaises(ValueError):
                roster.handle('roster_preview',data,[self.person,left])

    def test_summary_gap(self):
        old = dict(employee='E1',month=DEC,score='90',stage='scored')
        new = dict(employee='E1',month=FEB,score='80',stage='scored')
        with patch.object(release,'entries',return_value=[]):
            release.enrich([self.person],[old,new])
            self.assertEqual(new['summaryKey'],release.digest(['',new['basis']]))

    def test_february(self):
        docs=[]
        def document(fields):
            docs.append(fields)
            return SimpleNamespace(insert=lambda:SimpleNamespace(name='C'))
        fake=SimpleNamespace(session=SimpleNamespace(user='HR'),get_doc=document,
                             db=SimpleNamespace(exists=lambda *args:False))
        with patch.multiple(performance,frappe=fake,stamp=lambda:'test',WEIGHTS={'销售':70,'回款':30}):
            performance.plan(dict(salesTarget='200',payTarget='100'),self.person,'unused',FEB)
        self.assertEqual(len(docs),3)
        self.assertTrue(all(d['end_date']=='2027-02-28' for d in docs))


if __name__=='__main__':
    unittest.main(verbosity=2)
