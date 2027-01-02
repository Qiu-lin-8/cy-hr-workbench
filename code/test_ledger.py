"""End-to-end checks against a disposable SQLite service, including payroll dependency invalidation."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import json, unittest
from urllib import request,error
from test_layout_flow import start,root
import sales_sheet
from io import BytesIO

class Ledger(unittest.TestCase):
    def test_link(self):
        with TemporaryDirectory(dir=root/'work') as base:
            with start(base) as url:
                self.url=url
                self.view('hr')
                preview=self.post('/ledger-preview',sales_sheet.link_example())
                self.assertTrue(preview['ready'],preview)
                self.assertEqual(preview['items'][0]['score'],'95.75')
                def commit(ticket,status=200):
                    return self.post('/ledger-commit',dict(confirmed=True,reference='TEST-01',ticket=ticket),status)
                first=commit(preview['ticket'])
                self.assertEqual(first['result']['changed'],2)
                commit(preview['ticket'],400)
                self.assertFalse(self.post('/ledger-preview',sales_sheet.link_example())['ready'])
                book=first['ledger']
                self.assertEqual(book['version'],1)
                emp=book['progress'][0]['employee']
                def review(d):return next(x for x in d['reviews'] if x['month']=='2026-12' and x['employee']==emp)
                self.assertEqual(review(first)['stage'],'scored')
                wb=sales_sheet.load_workbook(BytesIO(sales_sheet.link_example()))
                def put(col,value):
                    wb.active[col]=value
                    stream=BytesIO()
                    wb.save(stream)
                    return self.post('/ledger-preview',stream.getvalue())
                self.assertFalse(put('F2',50)['ready'])
                put('F2',120000)
                bad=put('D4','MISSING')
                self.assertFalse(bad['ready'])
                commit(bad['ticket'],400)
                put('D4','0107')
                replacement=put('G2',114000)
                r=review(self.flow(action='review',employee=emp,month='2026-12',note='已核对',version=review(first)['version']))
                commit(replacement['ticket'],400)
                keys=dict(employee=emp,number='0012',reviewVersion=r['version'],basis=r['basis'],month=r['month'])
                self.flow(action='incentive_save',**keys,revision=0,source='虚构凭据测试',parts=[dict(label='绩效激励',amount='700')],total='700')
                self.flow(action='incentive_confirm',**keys,revision=1,reviewer='测试HR')
                after=commit(put('G2',114000)['ticket'])
                self.assertEqual(after['result']['changed'],1)
                self.assertEqual(review(after)['stage'],'scored')
                self.assertEqual(after['incentives']['stale'],first['incentives']['stale']+1)
                self.assertEqual(after['ledger']['history'][0]['rows'][0]['sales'],115000)
                self.view('boss')
                self.assertEqual(len(self.flow(action='read')['ledger']['rows']),3)
                self.assertNotIn('history',self.flow(action='read')['ledger'])
                self.post('/ledger-preview',sales_sheet.link_example(),403)
                self.view('employee','0126')
                self.assertNotIn('ledger',self.flow(action='read'))
                self.post('/ledger-commit',{},403)
            with start(base) as url:
                self.url=url
                self.view('hr')
                self.assertEqual(self.flow(action='read')['ledger']['version'],2)
    def view(self,role,subject=''):
        self.token=self.post('/view',dict(month='2026-12',role=role,subject=subject))['token']
    def flow(self,**data):return self.post('/flow',data)
    def post(self,path,body,status=200):
        headers={'X-View':getattr(self,'token',''),'X-HR-Demo':'1'}
        req=request.Request(self.url+path, data=body if isinstance(body,bytes) else json.dumps(body).encode(),headers=headers)
        try:
            with request.build_opener(request.ProxyHandler({})).open(req,timeout=20) as r:
                self.assertEqual(r.status,status)
                return json.load(r)
        except error.HTTPError as e:
            self.assertEqual(e.code,status,e.read().decode())
if __name__=='__main__':unittest.main()
