"""TTS常驻服务：模型只加载一次，之后谁要合成一句话就发个HTTP请求过来，不用每次都付10多秒的模型加载成本。

  third_party/index-tts/.venv/Scripts/python tools/live_tts_server.py        # 常驻，监听 127.0.0.1:8788

  POST http://localhost:8788/synth   body: {"name": "question_3", "text": "..."}
  -> {"path": "C:\\...\\work\\live\\tts_live\\question_3.wav"}

这是直播实时流程专用的——FAQ那11条已经离线预合成好在 work/live/tts_preview/，不走这个服务；这个服务只处理
DeepSeek摘要出来的、运行时才知道内容的新鲜文本。输出单独放 work/live/tts_live/，跟 tts_preview/ 的试听
样本分开，这个目录里的文件是临时的、会被不断覆盖，不是要保留的东西。
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from dub import tts_text  # noqa: E402

TTS_DIR = os.path.join(ROOT, 'third_party', 'index-tts')
REF = os.path.join(ROOT, 'voices', 'eva', 'Ieva_BaseUndAttack.wav')
OUT = os.path.join(ROOT, 'work', 'live', 'tts_live')
PORT = 8788

_tts = None     # 懒加载：第一次收到请求才真正加载模型，之后常驻复用
_torch = None
_throttle = None


def _load_model():
    global _tts, _torch, _throttle
    if _tts is not None:
        return
    os.makedirs(OUT, exist_ok=True)
    os.chdir(TTS_DIR)
    sys.path.insert(0, TTS_DIR)
    import torch
    sys.path.insert(0, ROOT)
    from ra3voice import throttle
    throttle.setup(torch)
    from indextts.infer_v2 import IndexTTS2
    _tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints',
                      use_fp16=True, use_cuda_kernel=False, use_qwen_emo=False)
    _torch, _throttle = torch, throttle
    print('model loaded', flush=True)


def synth(name, text):
    _load_model()
    dst = os.path.join(OUT, f'{name}.wav')
    with _throttle.work():
        _tts.infer(spk_audio_prompt=REF, text=tts_text(text), output_path=dst,
                   emo_audio_prompt=REF, emo_alpha=0.6)
    return dst


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_POST(self):
        if self.path != '/synth':
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get('Content-Length', 0))
        try:
            req = json.loads(self.rfile.read(length))
            path = synth(req['name'], req['text'])
            body = json.dumps({'path': path}).encode('utf-8')
            self.send_response(200)
        except Exception as e:
            body = json.dumps({'error': str(e)}).encode('utf-8')
            self.send_response(500)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', PORT), Handler) as httpd:
        print(f'listening on :{PORT} (model loads lazily on first request)', flush=True)
        httpd.serve_forever()
