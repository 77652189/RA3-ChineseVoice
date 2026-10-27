"""本地小网页：点按钮就把试听样本播到Voicemeeter，边调推子边听，不用每次都发消息让我重新跑命令。

  python -I -X utf8 tools/live_play_server.py        # 启动后打开 http://localhost:8787

页面按钮对应 work/live/tts_preview/ 下已经合成好的试听样本，点哪个播哪个（异步播放，不卡住页面）。
"""
import http.server
import os
import socketserver
import sys
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # -I 不会自动把脚本目录加进 sys.path
import live_play  # noqa: E402

PREVIEW_DIR = os.path.join(ROOT, 'work', 'live', 'tts_preview')
PORT = 8787

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>播报试听</title>
<style>
body {{ font-family: -apple-system, "Microsoft YaHei", sans-serif; background:#1b1f24; color:#eee; padding:24px; }}
button {{ display:block; width:100%; max-width:420px; margin:8px 0; padding:14px 18px; font-size:16px;
  background:#2d3340; color:#fff; border:1px solid #475066; border-radius:8px; cursor:pointer; text-align:left; }}
button:hover {{ background:#3a4255; }}
button:active {{ background:#4a90d9; }}
#status {{ margin-top:16px; color:#9fd38a; min-height:1.4em; }}
</style></head>
<body>
<h2>点按钮试听（播到 Voicemeeter AUX Input）</h2>
{buttons}
<div id="status"></div>
<script>
async function play(name) {{
  document.getElementById('status').textContent = '正在播放：' + name + ' ...';
  try {{
    const r = await fetch('/play?name=' + encodeURIComponent(name));
    document.getElementById('status').textContent = await r.text();
  }} catch (e) {{
    document.getElementById('status').textContent = '出错了：' + e;
  }}
}}
</script>
</body></html>
"""


def list_clips():
    return sorted(f[:-4] for f in os.listdir(PREVIEW_DIR) if f.endswith('.wav'))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _respond(self, code, body, content_type='text/plain; charset=utf-8'):
        data = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/':
            buttons = '\n'.join(f'<button onclick="play(\'{name}\')">{name}</button>' for name in list_clips())
            self._respond(200, PAGE.format(buttons=buttons), 'text/html; charset=utf-8')
        elif path == '/play':
            name = parse_qs(urlparse(self.path).query).get('name', [''])[0]
            wav = os.path.join(PREVIEW_DIR, name + '.wav')
            if not os.path.exists(wav):
                self._respond(404, f'没有这个文件：{name}')
                return
            try:
                live_play.play(wav, block=False)
                self._respond(200, f'已发送：{name}')
            except Exception as e:
                self._respond(500, f'播放出错：{e}')
        else:
            self._respond(404, 'not found')


if __name__ == '__main__':
    with socketserver.TCPServer(('127.0.0.1', PORT), Handler) as httpd:
        print(f'http://localhost:{PORT}/', flush=True)
        httpd.serve_forever()
