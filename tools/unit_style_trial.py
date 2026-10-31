"""How should a unit of another nation speak Chinese? Three treatments of the same short lines of the ice engineer
(RA3-CampaignLab's A4 unit), for the user to hear side by side (总控 2026-10-30; the accent itself was tried and the
models cannot make one, HANDOFF「A4 配音」):

  A  plain standard Mandarin, nationality in the wording only -- what retail's Chinese unit voices do
  B  Mandarin with a word or two of the unit's own language in it ("Roger that，长官")
  C  A with a radio filter (band-limited, a little drive, a faint hiss)

  ix=third_party/index-tts/.venv/Scripts/python.exe  qw=third_party/qwen3-tts/.venv/Scripts/python.exe
  $ix -I -X utf8 tools/unit_style_trial.py gen      -> work/voice_design/unit_style/<k>_<style>_<take>.wav (IndexTTS2)
  python -I -X utf8 tools/unit_style_trial.py pick  -> the best take of A (Whisper CER, pitch), the radio-filtered C
  python -I -X utf8 tools/unit_style_trial.py page  -> work/voice_design/unit_style/index.html
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import voice_design as vd

OUT = os.path.join(vd.OUT, 'unit_style')
VOICE = 'ice_engineer'
TAKES = {'A': 3, 'B': 2}
LINES = [   # (what the line is for, A: plain, B: with the unit's own language)
    ('移动', '明白，长官。', 'Roger that，长官。'),
    ('冰墙', '冰墙起来了，别指望它待太久。', '冰墙起来了。Heads up，别指望它待太久。'),
    ('被打', '冰墙还没好！掩护我！', 'Cover me！冰墙还没好！'),
    ('上岸', '上岸了，冻哪儿？', '上岸了。Okay，冻哪儿？'),
]


def path(k, style, take=None):
    return os.path.join(OUT, f'{k}_{style}' + (f'_{take}' if take is not None else '') + '.wav')


def gen():
    chars, sel = {c['id']: c for c in vd.pilot()}, vd.chosen()
    c, ref = chars[VOICE], vd.ref_path(VOICE, sel[VOICE])
    jobs = [(path(k, s, t), vd.BASE_SEED + t, c, ref, a if s == 'A' else b)
            for k, (_, a, b) in enumerate(LINES) for s in 'AB' for t in range(TAKES[s])]
    vd.index(1, jobs)


def radio(x, sr):
    """Band-limit to a telephone-ish 400-3200 Hz, drive it a little, add a faint hiss."""
    import numpy as np
    from scipy.signal import butter, sosfilt
    sos = butter(4, [400, 3200], btype='band', fs=sr, output='sos')
    y = sosfilt(sos, x.astype(np.float64))
    y = np.tanh(2.2 * y / (np.abs(y).max() + 1e-9))
    y = y + np.random.default_rng(3).normal(0, 0.012, len(y))
    return (y / np.abs(y).max() * 0.85 * 32767).astype('<i2')


def pick():
    import glob
    import shutil
    from scipy.io import wavfile
    sc = vd.Scorer(os.path.join(OUT, 'asr_cache.json'))
    sel = vd.chosen()
    hz = sc.ref_hz(vd.ref_path(VOICE, sel[VOICE]))
    best = {}
    for k, (_, a, _) in enumerate(LINES):
        b = sc.best(sorted(glob.glob(path(k, 'A', '*'))), a, hz)
        shutil.copyfile(b[1], path(k, 'A'))
        sr, x = wavfile.read(path(k, 'A'))
        wavfile.write(path(k, 'C'), sr, radio(x.astype('float64') / 32768 if x.dtype == 'int16' else x, sr))
        best[k] = round(b[2], 2)
    sc.save()
    print('A takes picked, cer', best)


def page():
    import html
    import choose_takes
    choose_takes.OUT = OUT
    au = lambda name, p: f'<audio controls preload=none src="{choose_takes.mp3(name, p)}"></audio>'
    rows = []
    for k, (what, a, b) in enumerate(LINES):
        takes = ' '.join(au(f'{k}_B_{t}.mp3', path(k, 'B', t)) for t in range(TAKES['B']))
        rows.append(f'<tr><td class=n>{what}</td><td><div class=zh>{html.escape(a)}</div>'
                    f'<div>A　标准普通话 {au(f"{k}_A.mp3", path(k, "A"))}</div>'
                    f'<div>C　A 加无线电滤波 {au(f"{k}_C.mp3", path(k, "C"))}</div></td>'
                    f'<td><div class=zh>{html.escape(b)}</div><div>B　夹母语词（两遍）{takes}</div></td></tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>单位语音风格</title>{vd.STYLE}<h1>单位语音：三种做法</h1>'
           '<p>同一个冰幕工兵（盟军，美国人）、同一个音色。A 是纯标准普通话，国籍靠用词，原版中文单位语音就是这样做的；'
           'B 在中文里夹一两个英语词；C 是在 A 上加无线电滤波。单位语音很短，听听哪种放进游戏里不别扭。</p>'
           f'<table>{"".join(rows)}</table>')
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    {'gen': gen, 'pick': pick, 'page': page}[sys.argv[1]]()
