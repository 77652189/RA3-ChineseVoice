"""把合成好的播报音频播放到虚拟声卡设备（默认 Voicemeeter AUX Input），直播姬/OBS 从另一头采集这路声音。

  python -I -X utf8 tools/live_play.py work/live/tts_preview/ai_or_human.wav
  python -I -X utf8 tools/live_play.py --list                       # 看看当前系统里有哪些播放设备
  python -I -X utf8 tools/live_play.py --device "CABLE Input" x.wav  # 换成别的虚拟声卡

设备按名字模糊匹配，不认索引——同一个虚拟设备在MME/WDM-KS/WASAPI下会各出现一个名字相同、index不同的
实例，重启或者换一台机器index都会变，名字才是稳定的。几个实例里优先选WASAPI那个，不用处理独占模式。

从非主线程（比如 asyncio 的 run_in_executor 线程池）调用 play() 时，Windows的WASAPI走COM，而COM在
一个线程里第一次用之前必须显式初始化，不然会报一个看起来毫不相关的底层错误（GetNameFromCategory /
usbTerminalGUID 这种）——物理设备本身是好的，问题出在调用它的线程没初始化COM，不是设备或驱动坏了。
"""
import argparse
import ctypes
import sys
import threading
import wave

import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly


_com_state = threading.local()


def _ensure_com():
    """每个线程只需要做一次；主线程一般已经被COM初始化过，重复调用也无害。"""
    if not getattr(_com_state, 'done', False):
        ctypes.windll.ole32.CoInitializeEx(None, 0)   # COINIT_MULTITHREADED
        _com_state.done = True


def find_device(name_substr):
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()
    matches = [(i, d) for i, d in enumerate(devices)
               if d['max_output_channels'] > 0 and name_substr.lower() in d['name'].lower()]
    if not matches:
        raise RuntimeError(f'没找到名字包含"{name_substr}"的播放设备，用 --list 看看当前都有哪些')
    for i, d in matches:
        if 'wasapi' in hostapis[d['hostapi']]['name'].lower():
            return i, d
    return matches[0]


def list_devices():
    for i, d in enumerate(sd.query_devices()):
        if d['max_output_channels'] > 0:
            print(i, d['name'], f"{d['max_output_channels']}ch", f"{d['default_samplerate']:.0f}Hz")


def read_wav(path):
    w = wave.open(path, 'rb')
    raw = w.readframes(w.getnframes())
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if w.getnchannels() > 1:
        data = data.reshape(-1, w.getnchannels())
    return data, w.getframerate()


def play(path, device_name='Voicemeeter AUX Input', block=True, retries=2):
    _ensure_com()
    idx, dev = find_device(device_name)
    data, rate = read_wav(path)
    target = int(dev['default_samplerate'])   # 虚拟声卡大多是WASAPI固定采样率，不接受任意值，这里对齐它
    if rate != target:
        from math import gcd
        g = gcd(rate, target)
        data = resample_poly(data, target // g, rate // g)
        rate = target
    print(f'-> 设备[{idx}] {dev["name"]}，{rate}Hz', file=sys.stderr, flush=True)
    # 虚拟声卡偶尔会抛一次性的驱动层错误（观察到的是VB-Audio底层转USB设备时的瞬时故障），重试一两次就好，
    # 不该让一次播报失败就把整条直播播报服务崩掉
    for attempt in range(retries + 1):
        try:
            sd.play(data, samplerate=rate, device=idx, blocking=block)
            return
        except sd.PortAudioError as e:
            if attempt == retries:
                raise
            print(f'播放出错（第{attempt + 1}次），0.5秒后重试: {e}', file=sys.stderr, flush=True)
            import time
            time.sleep(0.5)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('wav', nargs='?')
    ap.add_argument('--device', default='Voicemeeter AUX Input')
    ap.add_argument('--list', action='store_true')
    args = ap.parse_args()
    if args.list:
        list_devices()
    else:
        play(args.wav, args.device)
