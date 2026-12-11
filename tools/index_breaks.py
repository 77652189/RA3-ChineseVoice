"""IndexTTS2 sentence-break (断句) trial on the Gigafortress narrator lines (总控 2026-12-11).
Complaint: it reads clearly but pauses in the wrong places.  Suspects: (1) the reference is three clips joined with gaps, so the
model learns to pause; (2) emotion taken from the same reference (emo_alpha 0.6); (3) one long autoregressive pass lets the model
break wherever it likes -> synthesise clause by clause and join with a fixed gap.
  ix=third_party/index-tts/.venv/Scripts/python.exe
  $ix -I -X utf8 tools/index_breaks.py gen [cond ...]     -> work/qa/index_breaks/<cond>/<nn>_<k>.wav
  python -I -X utf8 tools/index_breaks.py score            -> summary.json (gaps beyond punctuation, longest gap, Whisper CER)
  conds: base (copy of narr_gigafort/index) emo0 (emo_alpha 0) tight (reference without gaps) clause (own clause split)
         clause_tight  clause_emo0
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import narr_gigafort as ng  # noqa: E402

OUT = os.path.join(ROOT, 'work', 'qa', 'index_breaks')
TTS_DIR = os.path.join(ROOT, 'third_party', 'index-tts')
TAKES, SEED = 2, 20261211
CONDS = {'mid': dict(gap=0.14), 'mid_clause': dict(gap=0.14, clause=True), 'emo0': dict(emo=0.0), 'tight': dict(tight=True), 'clause': dict(clause=True),
         'clause_tight': dict(clause=True, tight=True), 'clause_emo0': dict(clause=True, emo=0.0)}
GAP = {'，': 0.18, '；': 0.30, '：': 0.25, '。': 0.35, '！': 0.35, '？': 0.35}


def tight_ref(gap=0.06):
    import numpy as np
    from scipy.io import wavfile
    from ra3voice import audio_io
    p = os.path.join(OUT, 'ref_tight.wav' if gap == 0.06 else f'ref_gap{int(gap * 1000)}.wav')
    if os.path.exists(p):
        return p
    sr, parts = 22050, []
    for name, _ in ng.REF_CLIPS:
        x = audio_io.load_mono(os.path.join(ng.ORIG, name + '.wav'), sr)
        on = np.where(np.abs(x) > 0.02 * np.abs(x).max())[0]
        parts.append(x[on[0]:on[-1] + 1])
        parts.append(np.zeros(int(gap * sr), np.float32))
    y = np.concatenate(parts[:-1])
    os.makedirs(OUT, exist_ok=True)
    wavfile.write(p, sr, (np.clip(y, -1, 1) * 32767).astype(np.int16))
    return p


def clauses(text):
    """[(clause text with its punctuation, trailing mark)]; 、 does not split; clauses under 4 characters merge forward."""
    out = [(m.group(1), m.group(2)) for m in re.finditer(r'([^，；：。！？]+)([，；：。！？]?)', text)]
    merged = []
    for t, p in out:
        if merged and len(re.sub(r'[^一-鿿A-Za-z0-9]', '', merged[-1][0])) < 4:
            merged[-1] = (merged[-1][0] + merged[-1][1] + t, p)
        else:
            merged.append((t, p))
    return merged


def gen(conds):
    import numpy as np
    import soundfile as sf
    from dub import tts_text
    os.chdir(TTS_DIR)
    sys.path.insert(0, TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='index_breaks')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints', use_fp16=True, use_cuda_kernel=False, use_qwen_emo=False)
    ref0, tmp = os.path.join(ng.OUT, 'ref.wav'), os.path.join(OUT, '_tmp.wav')
    os.makedirs(OUT, exist_ok=True)
    reft = tight_ref()

    def say(text, ref, emo):
        with throttle.work():
            tts.infer(spk_audio_prompt=ref, text=tts_text(text), output_path=tmp, emo_audio_prompt=ref, emo_alpha=emo)
        return sf.read(tmp)

    def trim(x, sr):
        on = np.where(np.abs(x) > 0.02 * np.abs(x).max())[0]
        return x[on[0]:on[-1] + 1]
    for c in conds:
        o = CONDS[c]
        d = os.path.join(OUT, c)
        os.makedirs(d, exist_ok=True)
        ref = reft if o.get('tight') else tight_ref(o['gap']) if 'gap' in o else ref0
        emo = o.get('emo', 0.6)
        for n, text in enumerate(ng.LINES, 1):
            for k in range(TAKES):
                dst = os.path.join(d, f'{n:02d}_{k}.wav')
                if os.path.exists(dst):
                    continue
                torch.manual_seed(SEED + k)
                if not o.get('clause'):
                    y, sr = say(text, ref, emo)
                else:
                    parts, sr = [], 22050
                    for t, p in clauses(text):
                        y, sr = say(t, ref, emo)
                        parts += [trim(y, sr), np.zeros(int(GAP.get(p, 0.3) * sr))]
                    y = np.concatenate(parts[:-1])
                sf.write(dst, y, sr)
            print('done', c, n, flush=True)


def score():
    import numpy as np
    import torch
    from transformers import pipeline
    import pick
    from ra3voice import audio_io, pauses, throttle
    throttle.setup(torch, owner='index_breaks')
    asr = pipeline('automatic-speech-recognition', model=pick.MODEL, torch_dtype=torch.float16, device='cuda:0')
    res = {}
    for c in ['base'] + list(CONDS):
        d = os.path.join(ng.OUT, 'index') if c == 'base' else os.path.join(OUT, c)
        ex, lg, cer, tot, takes = [], [], [], [], 0
        for p in sorted(glob.glob(os.path.join(d, '*.wav'))):
            n, k = int(os.path.basename(p)[:2]), int(os.path.basename(p)[3])
            if c == 'base' and k >= TAKES:
                continue
            text = ng.LINES[n - 1]
            x = audio_io.load_mono(p, 16000)
            e, longest = pauses.extra(x, 16000, text)
            g = pauses.gaps(x, 16000, min_gap=0.15)
            ex.append(e); lg.append(longest); tot.append(sum(b for _, b in g) / (len(x) / 16000))
            if n != 10:
                said = asr({'raw': pick.trim(x, 16000).astype(np.float32), 'sampling_rate': 16000}, generate_kwargs={'language': 'zh', 'task': 'transcribe'})['text'].strip()
                cer.append(pick.cer(re.sub(r'[A-Za-z]+', '', text), re.sub(r'[A-Za-z]+', '', said)))
            takes += 1
        if not takes:
            continue
        res[c] = dict(takes=takes, extra_gaps_per_take=round(float(np.mean(ex)), 2), takes_with_extra=round(float(np.mean([e > 0 for e in ex])), 2),
                      mean_longest_gap=round(float(np.mean(lg)), 2), pause_share=round(float(np.mean(tot)), 3), mean_cer=round(float(np.mean(cer)), 3))
        print(c, res[c], flush=True)
    json.dump(res, open(os.path.join(OUT, 'summary.json'), 'w'), indent=1)


def page():
    import html
    import shutil
    import subprocess
    from ra3voice import audio_io, pauses
    cols = [('base', '现用（参考句间隔 0.25 秒）'), ('mid', '参考句间隔改 0.14 秒'), ('tight', '参考句间隔 0.06 秒'),
            ('clause', '按逗号分句合成（参考不变）'), ('mid_clause', '间隔 0.14 + 分句合成')]
    sm = json.load(open(os.path.join(OUT, 'summary.json')))
    rows = []
    for n, text in enumerate(ng.LINES, 1):
        cells = ''
        for c, _ in cols:
            a = ''
            for k in range(TAKES):
                src = os.path.join(ng.OUT, 'index', f'{n:02d}_{k}.wav') if c == 'base' else os.path.join(OUT, c, f'{n:02d}_{k}.wav')
                dst = os.path.join(OUT, 'mp3', f'{c}_{n:02d}_{k}.mp3')
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if not os.path.exists(dst):
                    subprocess.run([ng.FFMPEG, '-y', '-loglevel', 'error', '-i', src, '-b:a', '96k', dst], check=True)
                x = audio_io.load_mono(src, 16000)
                g = pauses.gaps(x, 16000, min_gap=0.15)
                a += (f'<audio controls preload=none src="mp3/{c}_{n:02d}_{k}.mp3"></audio><div class=mut>{len(x) / 16000:.1f} 秒，停顿 '
                      + (' '.join(f'{b:.2f}' for _, b in g) or '无') + '</div>')
            cells += f'<td>{a}</td>'
        rows.append(f'<tr><td class=n>{n}</td><td class=zh>{html.escape(text)}<div class=mut>标点处该停 {pauses.allowed(text)} 次</div></td>{cells}</tr>')
    head = ''.join(f'<th>{t}<div class=mut>多余停顿/遍 {sm[c]["extra_gaps_per_take"]}，停顿占比 {sm[c]["pause_share"]:.1%}，字错率 {sm[c]["mean_cer"]:.1%}</div></th>' for c, t in cols)
    doc = f'''<!doctype html><meta charset=utf-8><title>IndexTTS2 断句试验</title>
<style>
:root{{--bg:#15171b;--fg:#ddd;--mut:#999;--line:#333}}
@media (prefers-color-scheme: light){{:root{{--bg:#fafafa;--fg:#222;--mut:#666;--line:#ddd}}}}
body{{font-family:"Microsoft YaHei UI",sans-serif;background:var(--bg);color:var(--fg);margin:24px;max-width:1600px}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:6px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left;font-size:13px}}
.zh{{width:16%}}.mut{{color:var(--mut);font-size:12px}}.n{{color:var(--mut)}}audio{{width:180px;height:30px;display:block;margin-bottom:2px}}
</style>
<h1>IndexTTS2 断句试验（超级要塞声线旁白）</h1>
<p>每格两遍。看数字：「多余停顿」= 超出标点允许次数的句中停顿（数得越少越好）；「停顿占比」是停顿时间占全句的比例。请听逗号处的停顿是不是自然、有没有在词中间乱停、是不是一口气念过去没喘气。<br>
结论先说：现用设置约三分之一的遍数有多余停顿；参考音里句间空白缩短（0.14 / 0.06 秒）后多余停顿消失，但长句里逗号处也常常不停、一口气念过去（0.06 最明显）；按逗号分句合成并把参考间隔缩到 0.14 秒（最右列），停顿只出现在标点处、长度 0.16~0.32 秒，是我目前推荐的候选。「按逗号分句（参考不变）」那列分句处会出现 0.8~1 秒的长停顿，别选。</p>
<table><tr><th>#</th><th>旁白</th>{head}</tr>{"".join(rows)}</table>'''
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print(os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    if sys.argv[1] == 'gen':
        gen(sys.argv[2:] or list(CONDS))
    elif sys.argv[1] == 'page':
        page()
    else:
        score()
