"""直播播报功能的唯一入口：拉起TTS常驻服务、放一句确认语音、然后接入真实房间开始跑。桌面快捷方式点的就是这个。

  python -I -X utf8 tools/live_launch.py [room_id]   # 不传room_id就用下面的默认值

启动顺序：
1. 检查TTS服务（8788端口）是不是已经在跑，没有就用IndexTTS venv的python拉起一个新窗口（后面不用管它）。
2. 等它就绪，顺带合成+播放一句"系统已就绪"确认语音——听到这句就说明TTS合成和Voicemeeter音频路由都是通的，
   不用再单独测；这次调用也顺便把模型预热了，真正开播后第一条播报不用再付模型加载的十几秒。
3. 启动真正的弹幕处理流程（tools/live_run.py 的 Runner），一直跑到你关掉这个窗口或按 Ctrl+C。
关掉这个窗口的时候会把TTS服务那个窗口也一起关掉，不用手动清理两个进程。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import live_play              # noqa: E402
from live_run import Runner   # noqa: E402

DEFAULT_ROOM_ID = 21933606
TTS_SYNTH_URL = 'http://localhost:8788/synth'
INDEXTTS_PYTHON = os.path.join(ROOT, 'third_party', 'index-tts', '.venv', 'Scripts', 'python.exe')
STARTUP_LINE = '系统已就绪，语音播报功能已启动。'


def tts_server_alive():
    try:
        urllib.request.urlopen('http://localhost:8788/', timeout=1)
        return True
    except urllib.error.HTTPError:
        return True   # 端口有服务在听，哪怕返回的是错误状态码
    except Exception:
        return False


def ensure_tts_server():
    if tts_server_alive():
        print('[launch] TTS服务已经在跑，直接复用。', flush=True)
        return None
    print('[launch] TTS服务没在跑，拉起一个新窗口...', flush=True)
    return subprocess.Popen(
        [INDEXTTS_PYTHON, '-I', '-X', 'utf8', os.path.join(HERE, 'live_tts_server.py')],
        cwd=ROOT, creationflags=subprocess.CREATE_NEW_CONSOLE)


def confirm_ready():
    print('[launch] 合成确认语音中（如果TTS模型还没加载过，这一步会等到半分钟左右）...', flush=True)
    req = urllib.request.Request(
        TTS_SYNTH_URL, data=json.dumps({'name': 'startup_check', 'text': STARTUP_LINE}).encode(),
        headers={'Content-Type': 'application/json'})
    deadline = time.time() + 90
    last_err = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                path = json.load(r)['path']
            live_play.play(path, block=True)
            print('[launch] 确认语音已经放出去了——听到了就说明TTS和音频路由都正常，没听到先别往下走。', flush=True)
            return True
        except Exception as e:
            last_err = e
            time.sleep(2)
    print(f'[launch] 确认语音一直失败，不往下启动了：{last_err!r}', flush=True)
    return False


def main():
    room_id = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ROOM_ID
    tts_proc = ensure_tts_server()
    try:
        if not confirm_ready():
            sys.exit(1)
        print(f'[launch] 开始连接房间 {room_id}，Ctrl+C 停止...', flush=True)
        asyncio.run(Runner(room_id).run())
    except KeyboardInterrupt:
        print('[launch] 收到停止信号，退出。', flush=True)
    finally:
        if tts_proc is not None:
            print('[launch] 关闭TTS服务窗口...', flush=True)
            tts_proc.terminate()


if __name__ == '__main__':
    main()
