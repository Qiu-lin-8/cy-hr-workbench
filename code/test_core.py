import unittest
from core import example,parse,calculate,review,review_many,export,load_workbook,saved,BytesIO
from ding_probe import probe,TOKEN,MEMBERS

class Rules(unittest.TestCase):
    def setUp(self):
        self.raw=example(True)
    def changed(self,points):
        b=load_workbook(BytesIO(self.raw))
        for sheet,cell,value in points:
            b.worksheets[sheet][cell]=value
        return parse(saved(b))

    def test_namesake(self):
        a,_,b,*_=calculate(parse(self.raw),70)['rows']
        self.assertEqual(a['name'],b['name'])
        self.assertEqual((a['emp'],b['emp'],a['score'],b['score']),('0012','0021','91.70','88.00'))

    def test_unknown_id_missing_payment_and_absent_record(self):
        d=calculate(parse(example()),70)
        self.assertEqual((d['people'],d['sales'],len(d['rows'])),(6,6,7))
        self.assertEqual([x['issues'][0] for x in d['rows'] if x['issues']],['缺少实际回款','缺经营记录','编号未匹配人员'])
        for i in (3,5,6):
            self.assertIsNone(d['rows'][i]['score'])
            with self.assertRaises(ValueError):review(d,i)

    def test_batch_review_is_atomic(self):
        d=calculate(parse(example()),70)
        for keys in ([0,3],[1,1],[],[1,True],[1,-1],[1,100],{},None):
            with self.assertRaises(ValueError):review_many(d,keys)
            self.assertFalse(any(r['reviewed'] for r in d['rows']))
        review_many(d,[0,2])
        self.assertEqual([r['emp'] for r in d['rows'] if r['reviewed']],['0012','0021'])
        with self.assertRaises(ValueError):review_many(d,[1,2])
        self.assertFalse(d['rows'][1]['reviewed'])
        fresh=calculate(parse(example()),69)
        self.assertFalse(any(r['reviewed'] for r in fresh['rows']))

    def test_capped(self):
        d=calculate(parse(self.raw),70)
        self.assertEqual(d['rows'][1]['score'],'98.35')
        self.assertEqual(d['rows'][1]['points'][0],'70.00')
        self.assertEqual(d['rows'][5]['score'],'93.00')

    def test_malformed_values(self):
        for cell,value in [('C2',0),('F2',-1),('D2','丢失'),('E2','1.333'),('F2','NaN'),('D2',None)]:
            with self.subTest(value=value):
                r=calculate(self.changed([(1,cell,value)]),70)['rows'][0]
                self.assertIsNone(r['score'])
                self.assertTrue(r['issues'])

    def test_zero_actual(self):
        r=calculate(self.changed([(1,'F2',0)]),70)['rows'][0]
        self.assertEqual(r['score'],'66.50')

    def test_optional_reference_and_legacy(self):
        empty=[(1,'G'+str(i),None) for i in range(2,8)]
        old=calculate(self.changed([(1,'G1',None),*empty]),70)
        blank=calculate(self.changed([(1,'G1','原表得分'),*empty]),70)
        self.assertEqual(old,blank)
        self.assertTrue(all(r['referenceScore'] is None and r['scoreDelta'] is None for r in old['rows']))
        self.assertEqual(load_workbook(BytesIO(export(old))).active.max_column,16)
        for changes in [[(1,'G1',None),(1,'G2',91.7)],[(1,'G1','其他得分')],
                        [(1,'G1','原表得分'),(1,'H2',1)],[(1,'G1','原表得分'),(1,'G2','=91+0.7')]]:
            with self.assertRaises(ValueError):
                self.changed(changes)

    def test_reference_difference_and_export(self):
        d=calculate(self.changed([(1,'G1','原表得分'),(1,'G2','90.00'),(1,'G3',100),(1,'G4',0)]),70)
        for i,(raw,score,delta) in enumerate([('90.00','91.70','1.70'),('100','98.35','-1.65'),('0','88.00','88.00')]):
            r=d['rows'][i]
            self.assertEqual((r['referenceScore'],r['score'],r['scoreDelta']),(raw,score,delta))
            self.assertEqual(r['salesRows'],[i+2])
            self.assertEqual(len(r['values']),4)
            self.assertEqual(r['issues'],['试算分与原表得分不一致'])
            with self.assertRaises(ValueError):review(d,i)
        sheet=load_workbook(BytesIO(export(d))).active
        self.assertEqual((sheet['F2'].value,sheet['Q2'].value,sheet['R2'].value),('待核查','90.00',1.7))
        self.assertEqual(sheet['R3'].value,-1.65)

    def test_reference_rounding_zero_and_recalculate(self):
        src=self.changed([(1,'G1','原表得分'),(1,'G2',91.7),(1,'D3',0),(1,'F3',0),(1,'G3',0),
                          (1,'G6','88.87')])
        d=calculate(src,70)
        for i in (0,1,4):
            self.assertEqual(d['rows'][i]['scoreDelta'],'0.00')
            review(d,i)
        self.assertEqual(d['rows'][1]['score'],'0.00')
        new=calculate(src,50)
        self.assertEqual(new['rows'][0]['scoreDelta'],'-2.20')
        self.assertFalse(new['rows'][0]['reviewed'])
        with self.assertRaises(ValueError):review(new,0)

    def test_invalid_reference_or_missing_metrics(self):
        for value in [-1,100.01,'0.123','NaN',True,'原值有误']:
            with self.subTest(value=value):
                d=calculate(self.changed([(1,'G1','原表得分'),(1,'G2',value)]),70)
                r=d['rows'][0]
                self.assertEqual(r['referenceScore'],str(value))
                self.assertEqual(r['issues'],['原表得分格式有误'])
                self.assertIsNone(r['scoreDelta'])
                with self.assertRaises(ValueError):review(d,0)
        r=calculate(self.changed([(1,'G1','原表得分'),(1,'G2',80),(1,'F2',None)]),70)['rows'][0]
        self.assertEqual((r['score'],r['referenceScore'],r['scoreDelta']),(None,'80',None))
        self.assertEqual(r['issues'],['缺少实际回款'])

    def test_missing_assessor(self):
        r=calculate(self.changed([(0,'D2',None)]),70)['rows'][0]
        self.assertIn('缺少考核人',r['issues'])

    def test_duplicate(self):
        for sheet,cell,value in [(0,'A2','0015'),(0,'C2','S-104'),(1,'B2','S-104')]:
            rows=calculate(self.changed([(sheet,cell,value)]),70)['rows']
            self.assertIsNone(rows[0]['score'])
            self.assertIsNone(rows[1]['score'])

    def test_wrong_source(self):
        for args in [(1,'A2','2026-12'),(1,'B2',None),(1,'C2','=1+2'),(0,'A2',12),(1,'C1','错误表头')]:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):calculate(self.changed([args]),70)
        with self.assertRaises(ValueError):parse(b'abc')

    def test_weight_invalid(self):
        for n in (0,True,100,-1,70.1,'50'):
            with self.assertRaises(ValueError):calculate(parse(self.raw),n)

    def test_recalculate_and_export(self):
        source=parse(self.raw)
        d=calculate(source,70)
        review(d,0)
        self.assertTrue(d['rows'][0]['reviewed'])
        x=load_workbook(BytesIO(export(d)))
        self.assertEqual(x.active['F2'].value,'已复核')
        self.assertEqual(x.active['G2'].value,91.70)
        self.assertEqual(x.active['B2'].value,'0012')
        new=calculate(source,50)
        self.assertEqual(new['rows'][0]['score'],'89.50')
        self.assertFalse(new['rows'][0]['reviewed'])

    def test_xlsx_text_not_formula(self):
        d=calculate(parse(self.raw),70)
        d['rows'][0]['name']='=1+2'
        x=load_workbook(BytesIO(export(d)))
        self.assertEqual(x.active['C2'].data_type,'s')

class Connector(unittest.TestCase):
    env=dict(DINGTALK_APP_KEY='demo',DINGTALK_APP_SECRET='only-local-test',DINGTALK_DEPT_ID='15')
    def test_no_access(self):
        calls=[]
        self.assertFalse(probe({},lambda *args:calls.append(args))[0])
        self.assertEqual(calls,[])

    def test_readonly(self):
        calls=[]
        def mock(url,payload):
            calls.append((url,payload))
            return {'accessToken':'testToken'} if len(calls)==1 else {'errcode':0,'result':{'list':[{'userid':'testUser'}]}}
        ok,msg=probe(self.env,mock)
        self.assertTrue(ok)
        self.assertTrue('testUser' not in msg and 'testToken' not in msg)
        self.assertEqual(calls[0][0],TOKEN)
        self.assertEqual(calls[1],(MEMBERS+'?access_token=testToken',{'dept_id':15,'cursor':0,'size':10}))
    def test_denied_or_empty(self):
        for response in [{'errcode':400},{'errcode':0,'result':{'list':[]}},{}]:
            self.assertFalse(probe(self.env,lambda url,_:{'accessToken':'t'} if url==TOKEN else response)[0])
    def test_suppress_credentials(self):
        def fail(*args):raise RuntimeError('only-local-test')
        self.assertNotIn('only-local-test',probe(self.env,fail)[1])

if __name__=='__main__':
    unittest.main(verbosity=2)
