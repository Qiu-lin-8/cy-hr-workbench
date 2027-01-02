"""Original resume retention, by candidate and across service restarts."""
import base64
import tempfile
import unittest
from pathlib import Path
import test_archive
from test_resume_preview import _pdf


class ResumeOriginalTest(unittest.TestCase):
    def test_file_persistence_and_role(self):
        def candidate(number):
            return dict(action='apply',name='虚构候选人'+number,email='resume'+number+'@example.org',
                        resume='候选人摘要',source='文件导入',resumeOriginal='核对后的文字')
        raw=_pdf()
        content=base64.b64encode(raw).decode()
        body=dict(action='apply',filename='原始简历.pdf',content=content,candidate=candidate('1'))
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root/'work') as directory:
            with test_archive.service(directory) as url:
                hr=test_archive.ArchiveTests().client(url)
                hr('/resume-save',dict(body,filename='错格式.txt'),expected=400)
                self.assertFalse(any(c['email']=='resume1@example.org' for c in hr('/flow',dict(action='read'))['candidates']))
                state=hr('/resume-save',body)
                ref=state['result']['id']
                item=next(c for c in state['candidates'] if c['id']==ref)
                self.assertEqual(item['resumeOriginal'],'核对后的文字')
                self.assertEqual(item['resumeFile']['name'],'原始简历.pdf')
                self.assertNotIn('content',item['resumeFile'])
                record=hr('/resume-original',dict(id=ref))
                self.assertEqual(base64.b64decode(record['content']),raw)
                for role,subject in [('boss',''),('manager','周岑'),('employee','0126')]:
                    peer=test_archive.ArchiveTests().client(url,role,subject)
                    peer('/resume-original',dict(id=ref),expected=403)
                    peer('/resume-save',body,expected=403)
                prior=hr('/flow',candidate('2'))['result']['id']
                hr('/resume-original',dict(id=prior),expected=400)
                old_text='姓名：旧候选人\n原文内容\n'.encode()
                attach=dict(action='attach',id=prior,filename='补传.txt',content=base64.b64encode(old_text).decode())
                hr('/resume-save',attach)
                hr('/resume-save',attach,expected=400)
                hr('/flow',dict(action='resume_original',id=ref),expected=400)
            with test_archive.service(directory) as url:
                hr=test_archive.ArchiveTests().client(url)
                self.assertEqual(base64.b64decode(hr('/resume-original',dict(id=ref))['content']),raw)
                self.assertEqual(base64.b64decode(hr('/resume-original',dict(id=prior))['content']),old_text)
                state=hr('/flow',dict(action='read'))
                self.assertTrue(all('content' not in c.get('resumeFile',{}) for c in state['candidates']))


if __name__=='__main__':
    unittest.main()
