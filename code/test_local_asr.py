"""Tests never use real interview materials. Real model checks use an optional local TTS fixture."""
from pathlib import Path
import unittest
import wave
from unittest.mock import patch
import local_asr

SAMPLE = Path(__file__).resolve().parent.parent/'work'/'asr'/'rehearsal.wav'


class AsrTests(unittest.TestCase):
    def test_consent(self):
        for flag in (None, '', 'true', '0'):
            with self.assertRaisesRegex(ValueError, '同意'):
                local_asr.transcribe(b'\0'*32000, flag)

    def test_size(self):
        for clip in (b'',b'\0'*5,b'\0'*10001,b'\0'*800002):
            with self.assertRaisesRegex(ValueError,'分段'):
                local_asr.transcribe(clip,'1')

    def test_missing(self):
        with patch.object(local_asr, 'ROOT', Path(__file__).resolve().parent/'no-model'):
            self.assertFalse(local_asr.status()['available'])
            with self.assertRaisesRegex(ValueError, '转写文件'):
                local_asr.transcribe(b'\0'*32000,'1')

    def test_silence(self):
        with patch.object(local_asr, 'status', return_value=dict(available=True)):
            self.assertEqual(local_asr.transcribe(b'\0'*32000,'1')['text'],'')

    @unittest.skipUnless(SAMPLE.is_file() and local_asr.status()['available'], 'local Mandarin fixture and runtime required')
    def test_mandarin(self):
        with wave.open(str(SAMPLE),'rb') as file:
            self.assertEqual((file.getnchannels(),file.getsampwidth(),file.getframerate()),(1,2,16000))
            samples=file.readframes(file.getnframes())
        text=local_asr.transcribe(samples,'1')['text']
        for word in ('河南','经销商','12家','回款','报表'):
            self.assertIn(word,text)


if __name__=='__main__':
    unittest.main()
