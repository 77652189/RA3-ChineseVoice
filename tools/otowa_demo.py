"""Voice sample for Otowa (Empire line, original character, a shrine maiden who chants the names of the fallen over the
battlefield broadcast): a Japanese VoiceDesign voice, 18 names read flat and slow, one mp3 each.

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/otowa_demo.py ref        -> work/voice_design/otowa_demo/_work/ref_<k>.wav (VoiceDesign, picked: flat, low, slow)
  $qw -I -X utf8 tools/otowa_demo.py names      -> _work/<nn>_<k>.wav (Qwen3 Base cloned from the picked reference, several takes)
  $qw -I -X utf8 tools/otowa_demo.py pick       -> NN.mp3 (mono, 64k) + manifest.json, the flattest / slowest clean take of each

Everything resumable (existing files are kept). The GPU goes through ra3voice.throttle (gpu_limit.json).
No recording of anyone is used: the voice comes from a text description only.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
OUT = os.path.join(ROOT, 'work', 'voice_design', 'otowa_demo')
WORK = os.path.join(OUT, '_work')
QWEN = os.path.join(ROOT, 'third_party', 'qwen3-tts', 'models')
FFMPEG = os.path.join(ROOT, 'third_party', 'ffmpeg', 'ffmpeg.exe')

NAMES = ['くろだ、まこと', 'さえき、おさむ', 'もり、たくみ', 'かわむら、つよし', 'いまい、ゆう', 'ふじわら、かつや',
         'いしだ、れん', 'おの、だいち', 'たかぎ、しょう', 'まつもと、りょう', 'なかじま、ようた', 'よしかわ、はやと',
         'のぐち、ひかる', 'おかだ、わたる', 'にしむら、はやて', 'はせがわ、まもる', 'むらかみ、はる', 'いのうえ、せいじ']
INSTRUCT = ('A young Japanese woman in her twenties, a shrine maiden (miko). Calm, quiet, low-pitched voice with no '
            'emotional ups and downs, completely monotone, held on one steady pitch like a ritual chant (reading a '
            'prayer or a list of names) in a shrine. Very slow, even pace with a clear pause between words, soft and '
            'solemn, no smile, no sadness shown. Native Japanese speaker.')
REF_TEXT = 'くろだ、まこと。さえき、おさむ。もり、たくみ。'
VARIANTS = ['{}。', '{}……']   # how the pause between family and given name is written: comma / ellipsis
BASE_SEED = 7000
SLOW = 0.8   # the picked takes are played at 80 % speed (pitch unchanged): chanting, not speaking


def _qwen(name):
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='otowa_demo')
    from qwen_tts import Qwen3TTSModel
    model = Qwen3TTSModel.from_pretrained(os.path.join(QWEN, name), device_map='cuda:0', dtype=torch.bfloat16,
                                          attn_implementation='sdpa')
    return torch, throttle, model


def measure(path):
    """(median Hz, F0 spread in semitones, voiced fraction, seconds, peak) of a take."""
    import librosa
    import numpy as np
    import soundfile as sf
    x, sr = sf.read(path)
    if x.ndim > 1:
        x = x.mean(1)
    x = x.astype(np.float32)
    f0, voiced, _ = librosa.pyin(x, fmin=70, fmax=450, sr=sr, frame_length=2048)
    v = f0[~np.isnan(f0)]
    if len(v) < 5:
        return 0.0, 99.0, 0.0, len(x) / sr, float(np.abs(x).max())
    st = 12 * np.log2(v / np.median(v))
    spread = float(np.percentile(st, 90) - np.percentile(st, 10))     # robust against octave slips of single frames
    return float(np.median(v)), spread, float(len(v) / len(f0)), len(x) / sr, float(np.abs(x).max())


def score(m, chant=False):
    hz, spread, vfrac, dur, peak = m
    if vfrac < 0.2 or peak >= 0.99:
        return 99.0
    s = spread - 0.4 * min(dur, 6.0)        # flat first, slower (longer) second
    if chant:
        s += 0.02 * max(0.0, hz - 200)       # low
    return s


def ref():
    import soundfile as sf
    os.makedirs(WORK, exist_ok=True)
    torch, throttle, model = _qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')
    for k in range(6):
        dst = os.path.join(WORK, f'ref_{k}.wav')
        if os.path.exists(dst):
            continue
        torch.manual_seed(BASE_SEED + k)
        with throttle.work():
            wavs, sr = model.generate_voice_design(text=REF_TEXT, language='Japanese', instruct=INSTRUCT)
        sf.write(dst, wavs[0], sr)
    rows = []
    for k in range(6):
        m = measure(os.path.join(WORK, f'ref_{k}.wav'))
        rows.append((score(m, True), k, m))
        print(f'ref_{k}: median {m[0]:.0f} Hz, spread {m[1]:.1f} st, voiced {m[2]:.2f}, {m[3]:.1f} s, peak {m[4]:.2f}, score {rows[-1][0]:.2f}')
    best = min(rows)
    json.dump({'ref': f'ref_{best[1]}.wav', 'text': REF_TEXT}, open(os.path.join(WORK, 'ref_pick.json'), 'w'), indent=1)
    print('picked ref', best[1])


def names(takes=3, only=None):
    """only: numbers of the names to make more takes of (python otowa_demo.py names 6 2,6,12: takes 0..5 of those)."""
    import soundfile as sf
    pick = json.load(open(os.path.join(WORK, 'ref_pick.json'), encoding='utf-8'))
    torch, throttle, model = _qwen('Qwen3-TTS-12Hz-1.7B-Base')
    prompt = model.create_voice_clone_prompt(ref_audio=os.path.join(WORK, pick['ref']), ref_text=pick['text'],
                                             x_vector_only_mode=False)
    for i, name in enumerate(NAMES, 1):
        if only and i not in only:
            continue
        for v, tpl in enumerate(VARIANTS):
            for k in range(takes):
                dst = os.path.join(WORK, f'{i:02d}_v{v}_{k}.wav')
                if os.path.exists(dst):
                    continue
                torch.manual_seed(BASE_SEED + 100 * i + 10 * v + k)
                try:
                    with throttle.work():
                        wavs, sr = model.generate_voice_clone(text=tpl.format(name), language='Japanese', voice_clone_prompt=prompt)
                    sf.write(dst, wavs[0], sr)
                except Exception as e:
                    print(f'FAILED {dst}: {e!r}', flush=True)
        print('done', i, name, flush=True)


def trim(path, out):
    """Cut leading / trailing silence (below -45 dB), keep 0.15 s of it."""
    import numpy as np
    import soundfile as sf
    x, sr = sf.read(path)
    if x.ndim > 1:
        x = x.mean(1)
    a = np.abs(x)
    idx = np.where(a > 10 ** (-45 / 20) * max(a.max(), 1e-6))[0]
    pad = int(0.15 * sr)
    x = x[max(0, idx[0] - pad): idx[-1] + pad] if len(idx) else x
    sf.write(out, x.astype(np.float32), sr)


def pick_all():
    import glob
    manifest = {}
    report = []
    for i, name in enumerate(NAMES, 1):
        rows = []
        for p in sorted(glob.glob(os.path.join(WORK, f'{i:02d}_v*_*.wav'))):
            m = measure(p)
            if m[3] > 9.0:          # babbling past the name
                continue
            rows.append((score(m), p, m))
        if not rows:
            print('NO TAKE for', i, name)
            continue
        s, p, m = min(rows)
        tmp = os.path.join(WORK, f'{i:02d}_best.wav')
        trim(p, tmp)
        dst = os.path.join(OUT, f'{i:02d}.mp3')
        subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', tmp, '-af', 'atempo=%s' % SLOW, '-ac', '1', '-b:a', '64k', dst], check=True)
        manifest[f'{i:02d}'] = name
        report.append((i, name, os.path.basename(p), m))
        print(f'{i:02d} {name}: {os.path.basename(p)} median {m[0]:.0f} Hz spread {m[1]:.1f} st {m[3]:.1f} s (score {s:.2f}, {len(rows)} takes)')
    json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump([dict(n=r[0], name=r[1], take=r[2], hz=r[3][0], spread_st=r[3][1], seconds=r[3][3]) for r in report],
              open(os.path.join(WORK, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    a = sys.argv
    if a[1] == 'names' and len(a) > 2:
        names(int(a[2]), [int(x) for x in a[3].split(',')] if len(a) > 3 else None)
    else:
        {'ref': ref, 'names': names, 'pick': pick_all}[a[1]]()
