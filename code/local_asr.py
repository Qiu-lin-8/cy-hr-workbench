"""Offline interview transcription. Only the recognizer is cached across requests."""
import array
from functools import lru_cache
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parent.parent/'assets'/'asr'
RUNTIME = 'win-amd64-cp313'
RATE = 16000
ENGINE_LOCK = threading.Lock()
UNAVAILABLE = '此安装未配备中文语音模型或匹配的运行时。可导入转写文件或手工填写答复。'


def status():
    library = ROOT/RUNTIME/'sherpa_onnx'/'lib'
    supported = (sys.platform == 'win32' and sys.implementation.cache_tag == 'cpython-313'
                 and (library/'_sherpa_onnx.cp313-win_amd64.pyd').is_file()
                 and (library/'onnxruntime.dll').is_file()
                 and (ROOT/'model.int8.onnx').is_file() and (ROOT/'model.int8.onnx').stat().st_size == 239233841
                 and (ROOT/'tokens.txt').is_file() and (ROOT/'tokens.txt').stat().st_size == 315894)
    return dict(available=supported, message='SenseVoice · 本机中文转写' if supported else UNAVAILABLE)


@lru_cache(maxsize=1)
def _recognizer():
    sys.path.insert(0, str(ROOT/RUNTIME))
    try:
        from sherpa_onnx import OfflineRecognizer
    finally:
        sys.path.remove(str(ROOT/RUNTIME))
    return OfflineRecognizer.from_sense_voice(
        model=str(ROOT/'model.int8.onnx'), tokens=str(ROOT/'tokens.txt'),
        num_threads=2, language='zh', use_itn=True)


def transcribe(payload, consent):
    if consent != '1':
        raise ValueError('请先确认候选人同意处理录音。')
    if not RATE//5 <= len(payload) <= RATE*2*25 or len(payload)%2:
        raise ValueError('请将音频分段为 0.1 至 25 秒的单声道 16 kHz PCM16。')
    if not status()['available']:
        raise ValueError(UNAVAILABLE)
    pcm = array.array('h', payload)
    if max(map(abs, pcm)) < 96:
        return dict(text='')
    if not ENGINE_LOCK.acquire(timeout=20):
        raise ValueError('本机转写繁忙，请稍后继续。')
    try:
        engine = _recognizer()
        stream = engine.create_stream()
        stream.accept_waveform(RATE, [v/32768.0 for v in pcm])
        engine.decode_stream(stream)
        return dict(text=stream.result.text.strip())
    except (ImportError, OSError, RuntimeError, AttributeError) as exc:
        raise ValueError('本机语音模型未能完成转写，请重试或导入转写文件。') from exc
    finally:
        ENGINE_LOCK.release()
