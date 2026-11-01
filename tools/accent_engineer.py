"""Why is the ice engineer's accent not audible? (用户 2026-10-31: "工兵的口音不太明显，其他的还可以")

What the accent_levels trial gave the engineer, against the characters the user found fine:
  - a short native sample: 4.3 s of English (the commander 6.1 s, the general 7.6 s), so level 1 and 2 only mixed in
    1.4 s and 2.1 s of it;
  - a short line to carry it: 「冰墙起来了，别指望它待太久。」, about 2.5 s;
  - a native sample that is the chosen Mandarin voice cloned into English, which the engineer's own description
    (a *light* American accent) does not push towards a strong American accent.
This tries each of the three: a long native sample (three sentences, ~11 s), a native sample designed in English for a
strong General American accent (the engineer's timbre was never picked by the user, so a new one is fine), and a longer
line next to the short one. Four sources x two lines x two takes, plus the plain Mandarin control of the long line:

  A  clone-half    the Mandarin reference + the first half of the long native sample, cloned from the chosen voice
  B  clone-full    that native sample alone
  C  design-half   the Mandarin reference + the first half of the designed strong-American sample
  D  design-full   the designed sample alone

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/accent_engineer.py native / mix     ->  work/voice_design/accent_engineer/
  $ix -I -X utf8 tools/accent_engineer.py gen
  python -I -X utf8 tools/accent_engineer.py pick / page    (the system python: pick needs pypinyin)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import voice_design as vd

OUT = os.path.join(vd.OUT, 'accent_engineer')
CID = 'ice_engineer'
TAKES = 2
TEXT = ("The ice wall is up, so don't expect it to last long. You'd better move fast, because the clock is already "
        "running. I'll freeze the next gap while you cover the street.")
INSTRUCT = ('A man around thirty, an American army engineer with a strong, unmistakable General American accent: '
            'relaxed and slightly drawling, calm, with dry humour.')
LINES = {'短': '冰墙起来了，别指望它待太久。', '长': '冰墙起来了，别指望它待太久。你们抓紧时间，我去冻下一个口子。'}
SOURCES = {'0': ('标准', None, None), 'A': ('克隆·一半', 'clone', 0.5), 'B': ('克隆·全部', 'clone', 1.0),
           'C': ('新造·一半', 'design', 0.5), 'D': ('新造·全部', 'design', 1.0)}


def p(name):
    return os.path.join(OUT, name)


def native():
    import soundfile as sf
    sel = vd.chosen()
    c = {c['id']: c for c in vd.pilot()}[CID]
    os.makedirs(OUT, exist_ok=True)
    torch, throttle, base = vd._qwen('Qwen3-TTS-12Hz-1.7B-Base')
    prompt = base.create_voice_clone_prompt(ref_audio=vd.ref_path(CID, sel[CID]), ref_text=c['ref'], x_vector_only_mode=False)
    torch.manual_seed(vd.BASE_SEED)
    with throttle.work():
        wavs, sr = base.generate_voice_clone(text=TEXT, language='English', voice_clone_prompt=prompt)
    sf.write(p('native_clone.wav'), wavs[0], sr)
    del base
    import gc
    gc.collect()
    torch.cuda.empty_cache()
    torch, throttle, design = vd._qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')
    torch.manual_seed(vd.BASE_SEED)
    with throttle.work():
        wavs, sr = design.generate_voice_design(text=TEXT, language='English', instruct=INSTRUCT)
    sf.write(p('native_design.wav'), wavs[0], sr)
    print('native made', flush=True)


def mix():
    import numpy as np
    import soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly
    sel = vd.chosen()
    m, msr = sf.read(vd.ref_path(CID, sel[CID]), dtype='float32')
    gap = np.zeros(int(0.25 * msr), 'float32')
    for key, (_, kind, share) in SOURCES.items():
        if kind is None:
            sf.write(p('spk_0.wav'), m, msr)
            continue
        n, nsr = sf.read(p(f'native_{kind}.wav'), dtype='float32')
        if nsr != msr:
            g = gcd(nsr, msr)
            n = resample_poly(n, msr // g, nsr // g).astype('float32')
        x = n if share >= 1 else np.concatenate([m, gap, n[:int(len(n) * share)]])
        sf.write(p(f'spk_{key}.wav'), x, msr)
    print('mixed', len(SOURCES), flush=True)


def gen():
    import tempfile
    import soundfile as sf
    from dub import tts_text
    os.chdir(vd.TTS_DIR)
    sys.path.insert(0, vd.TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='accent_engineer')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints', use_fp16=True, use_cuda_kernel=False,
                    use_qwen_emo=False)
    tmp = os.path.join(tempfile.gettempdir(), 'accent_engineer.wav')
    for key in SOURCES:
        for ln, text in LINES.items():
            for k in range(TAKES):
                dst = p(f'take_{key}_{ln}_{k}.wav')
                if os.path.exists(dst):
                    continue
                torch.manual_seed(vd.BASE_SEED + k)
                with throttle.work():
                    tts.infer(spk_audio_prompt=p(f'spk_{key}.wav'), text=tts_text(text), output_path=tmp,
                              emo_audio_prompt=p(f'spk_{key}.wav'), emo_alpha=0.6)
                wav, sr = sf.read(tmp)
                sf.write(dst, wav, sr)
    print('FINISHED', flush=True)


def pick():
    import glob
    import shutil
    sc = vd.Scorer(os.path.join(OUT, 'asr_cache.json'))
    hz = sc.ref_hz(vd.ref_path(CID, vd.chosen()[CID]))
    for key in SOURCES:
        for ln, text in LINES.items():
            b = sc.best(sorted(glob.glob(p(f'take_{key}_{ln}_*.wav'))), text, hz)
            shutil.copyfile(b[1], p(f'best_{key}_{ln}.wav'))
            print(key, ln, os.path.basename(b[1]), f'cer={b[2]:.2f}', flush=True)
    sc.save()


def page():
    import html
    import wave
    import choose_takes
    choose_takes.OUT = OUT
    au = lambda nm, path: f'<audio controls preload=none src="{choose_takes.mp3(nm, path)}"></audio>'
    dur = lambda path: (lambda w: f'{w.getnframes() / w.getframerate():.1f} 秒')(wave.open(path))
    rows = [f'<tr><td colspan=3><div class=mut>新造的强美国口音样本 {au("nd.mp3", p("native_design.wav"))}　'
            f'克隆的英文样本 {au("nc.mp3", p("native_clone.wav"))}（{html.escape(TEXT)}）</div></td></tr>']
    for key, (name, kind, share) in SOURCES.items():
        cells = ''.join(f'<td><div class=zh>{html.escape(LINES[ln])}</div>{au(f"{key}_{ln}.mp3", p(f"best_{key}_{ln}.wav"))}</td>'
                        for ln in LINES)
        rows.append(f'<tr><td><b>{key}　{name}</b><div class=mut>说话人参考 {dur(p(f"spk_{key}.wav"))}</div>'
                    f'<label><input type=radio name=pick value="{key}"> 选这档</label></td>{cells}</tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>冰幕工兵口音</title>{vd.STYLE}<h1>冰幕工兵：口音更明显的几档</h1>'
           '<p>上次几档都听不出口音。可能的原因有三个，这一页一起试：母语样本太短（上次 4 秒），所以这次用 11 秒；'
           '样本是克隆的，口音不够，所以另造了一个口音很重的美国人（音色会不同，工兵的音色你没挑过，可以换）；'
           '台词太短，所以每档配一句短的、一句长的。0 是标准普通话（对照），A 到 D 口音由轻到重。'
           '选「刚好听得出」的一档，再选一档「明显」的也行，发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + vd._script('accent-engineer', 1, '工兵口音'))
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    {'native': native, 'mix': mix, 'gen': gen, 'pick': pick, 'page': page}[sys.argv[1]]()
