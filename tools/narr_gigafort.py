"""Narrator trial (总控 2026-12-10): the voice of the Uprising Gigafortress (IUGigaF) reading lines of the AI-episode script
(RA3-CampaignLab work/re/video/ai_episode_voiceover.md), GPT-SoVITS v5dev against IndexTTS2, same reference, 3 takes each.

  python -I -X utf8 tools/narr_gigafort.py ref                     -> work/qa/narr_gigafort/ref.wav (3 original lines joined)
  gsv=third_party/gpt-sovits/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $gsv -I -X utf8 tools/narr_gigafort.py gsv                       -> gsv/<n>_<k>.wav (too short / empty = other seeds, counted)
  $ix  -I -X utf8 tools/narr_gigafort.py index                     -> index/<n>_<k>.wav
  python -I -X utf8 tools/narr_gigafort.py page                    -> index.html + report.json (Whisper CER, best take per engine)
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
OUT = os.path.join(ROOT, 'work', 'qa', 'narr_gigafort')
ORIG = os.path.join(ROOT, 'original', 'empire')
GSV = os.path.join(ROOT, 'third_party', 'gpt-sovits')
FFMPEG = os.path.join(ROOT, 'third_party', 'ffmpeg', 'ffmpeg.exe')
REF_CLIPS = [('IUGigaF_voiCreateb', 'Gigafortress, alive and ready.'), ('IUGigaF_voiAttackd', 'Target destruction imminent.'),
             ('IUGigaF_voiCreatec', 'Ready for assignment.')]
LINES = ['前段时间，我们把大模型接进了红警3，让它来指挥电脑。',
         '表现最好的那组四局，它赢了三局。',
         '连最难的凶残，也只是在困难的基础上收入翻倍、扩张勤一点，打法和微操跟困难一样。',
         '比如日本的 Shinzo 有个"加强守家"的念头，它问的是：你的兵进到我家七百五十以内了没有？',
         '你打光它要比它打光你快五倍以上，而且它跑得过你，它才撤；离自己家近了还不撤。',
         '十三分钟，一次进攻都没有。',
         '它的网络大概一亿四千万个参数，比现在的大模型小得多。',
         '这就是强化学习。',
         '真正"边打边学"的只有几种兵，比如雅典娜炮这类拆房子的：拆楼的本事算不出来，它就看这局里这种兵实际打得怎么样。',
         '2019 年，DeepMind 的 AlphaStar 打星际2，三个种族都上了宗师。']
PUNCT = re.compile(r'[\s，。！？、；：…—“”‘’"\'.,!?]')
TAKES, RETRIES = 3, 6


def ref():
    import numpy as np
    from scipy.io import wavfile
    from ra3voice import audio_io
    os.makedirs(OUT, exist_ok=True)
    sr, gap, parts = 32000, np.zeros(int(0.25 * 32000), np.float32), []
    for i, (name, _) in enumerate(REF_CLIPS):
        x = audio_io.load_mono(os.path.join(ORIG, name + '.wav'), sr)
        parts += [x] + ([gap] if i < len(REF_CLIPS) - 1 else [])
    y = np.concatenate(parts)
    wavfile.write(os.path.join(OUT, 'ref.wav'), sr, (np.clip(y, -1, 1) * 32767).astype(np.int16))
    json.dump({'text': ' '.join(t for _, t in REF_CLIPS), 'seconds': round(len(y) / sr, 2), 'clips': [n for n, _ in REF_CLIPS],
               'lines': LINES}, open(os.path.join(OUT, 'ref.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('ref', round(len(y) / sr, 2), 's')


def gsv():
    r = json.load(open(os.path.join(OUT, 'ref.json'), encoding='utf-8'))
    out = os.path.join(OUT, 'gsv')
    os.makedirs(out, exist_ok=True)
    refwav = os.path.join(OUT, 'ref.wav')
    os.chdir(GSV)
    sys.path[:0] = [GSV, os.path.join(GSV, 'GPT_SoVITS'), ROOT]
    import numpy as np
    import soundfile as sf
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='narr_gigafort')
    from TTS_infer_pack.TTS import TTS, TTS_Config
    tag = 'v5dev'
    tts = TTS(TTS_Config({'custom': {
        'device': 'cuda', 'is_half': True, 'version': tag, 't2s_weights_path': 'GPT_SoVITS/pretrained_models/s1v3.ckpt',
        'vits_weights_path': f'GPT_SoVITS/pretrained_models/gsv-v5-pretrained/s2G{tag}.pth',
        'bert_base_path': 'GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large',
        'cnhuhbert_base_path': 'GPT_SoVITS/pretrained_models/chinese-hubert-base'}}))
    stats = {'takes': 0, 'retries': 0, 'failed': 0}
    for n, text in enumerate(LINES, 1):
        for k in range(TAKES):
            dst = os.path.join(out, f'{n:02d}_{k}.wav')
            if os.path.exists(dst):
                continue
            try:
                for seed in range(1000 + k, 1000 + k + RETRIES * TAKES, TAKES):
                    with throttle.work():
                        chunks = list(tts.run({'text': text, 'text_lang': 'zh', 'ref_audio_path': refwav, 'prompt_text': r['text'],
                                               'prompt_lang': 'en', 'text_split_method': 'cut0', 'batch_size': 1, 'seed': seed,
                                               'parallel_infer': False}))
                    sr, y = chunks[0][0], np.concatenate([c[1] for c in chunks])
                    if len(y) >= max(0.5, 0.12 * len(PUNCT.sub('', text))) * sr:     # shorter = it stopped early
                        break
                    stats['retries'] += 1
                    print(f'SHORT {n}_{k} seed {seed} ({len(y) / sr:.2f} s)', flush=True)
                else:
                    raise RuntimeError('too short after all seeds')
                sf.write(dst, y, sr)
                stats['takes'] += 1
            except Exception as e:
                stats['failed'] += 1
                print(f'FAILED {n}_{k}: {e!r}', flush=True)
    json.dump(stats, open(os.path.join(OUT, 'gsv_stats.json'), 'w'))
    print('FINISHED', stats, flush=True)


def index():
    import voice_design as vd
    r = json.load(open(os.path.join(OUT, 'ref.json'), encoding='utf-8'))
    refwav = os.path.join(OUT, 'ref.wav')
    jobs = [(os.path.join(OUT, 'index', f'{n:02d}_{k}.wav'), vd.BASE_SEED + k, None, refwav, text)
            for n, text in enumerate(LINES, 1) for k in range(TAKES)]
    vd.index(TAKES, jobs, 'zh')


def page():
    import html
    import numpy as np
    import torch
    from transformers import pipeline
    import pick
    from ra3voice import audio_io, pauses, throttle
    throttle.setup(torch, owner='narr_gigafort')
    asr = pipeline('automatic-speech-recognition', model=pick.MODEL, torch_dtype=torch.float16, device='cuda:0')
    rows, body = [], []
    stat = {}
    for eng in ('gsv', 'index'):
        stat[eng] = {'lines': 0, 'cer_sum': 0.0, 'bad': 0, 'takes': 0, 'takes_cer': 0.0}
    for n, text in enumerate(LINES, 1):
        row = {'n': n, 'text': text}
        cells = ''
        for eng in ('gsv', 'index'):
            best = None
            for p in sorted(glob.glob(os.path.join(OUT, eng, f'{n:02d}_*.wav'))):
                x = pick.trim(audio_io.load_mono(p, 16000), 16000)
                if len(x) < 0.4 * 16000:
                    continue
                said = asr({'raw': x.astype(np.float32), 'sampling_rate': 16000}, generate_kwargs={'language': 'zh', 'task': 'transcribe'})['text'].strip()
                e = pick.cer(re.sub(r'[A-Za-z]+', '', text), re.sub(r'[A-Za-z]+', '', said))   # Latin names are not scored
                stat[eng]['takes'] += 1
                stat[eng]['takes_cer'] += e
                score = e + pick.PAUSE_PENALTY * pauses.extra(x, 16000, text)[0]
                if best is None or score < best[0]:
                    best = (score, p, e, said, len(x) / 16000)
            if best:
                mp3 = os.path.join(OUT, 'mp3', f'{eng}_{n:02d}.mp3')
                os.makedirs(os.path.dirname(mp3), exist_ok=True)
                subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', best[1], '-b:a', '96k', mp3], check=True)
                row[eng] = dict(take=os.path.basename(best[1]), cer=round(best[2], 3), heard=best[3], seconds=round(best[4], 1))
                stat[eng]['lines'] += 1
                stat[eng]['cer_sum'] += best[2]
                stat[eng]['bad'] += best[2] > 0.15
                cells += (f'<td><audio controls preload=none src="mp3/{eng}_{n:02d}.mp3"></audio>'
                          f'<div class=mut>字错率 {best[2]:.0%} · {best[4]:.1f} 秒 · 听成：{html.escape(best[3])}</div></td>')
            else:
                row[eng] = None
                cells += '<td class=mut>三遍都没出来</td>'
        rows.append(row)
        body.append(f'<tr><td class=n>{n}</td><td class=zh>{html.escape(text)}</td>{cells}</tr>')
    for eng in stat:
        s = stat[eng]
        s['mean_cer_best'] = round(s['cer_sum'] / max(1, s['lines']), 3)
        s['mean_cer_all_takes'] = round(s['takes_cer'] / max(1, s['takes']), 3)
    gs = json.load(open(os.path.join(OUT, 'gsv_stats.json'))) if os.path.exists(os.path.join(OUT, 'gsv_stats.json')) else {}
    json.dump({'stat': stat, 'gsv_generation': gs, 'rows': rows}, open(os.path.join(OUT, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    doc = f'''<!doctype html><meta charset=utf-8><title>超级要塞声线旁白试音</title>
<style>
:root{{--bg:#15171b;--fg:#ddd;--mut:#999;--line:#333;--hi:#e8b04a}}
@media (prefers-color-scheme: light){{:root{{--bg:#fafafa;--fg:#222;--mut:#666;--line:#ddd;--hi:#b7791f}}}}
body{{font-family:"Microsoft YaHei UI",sans-serif;background:var(--bg);color:var(--fg);margin:24px;max-width:1200px}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:8px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}}
.zh{{font-size:16px;width:34%}}.mut{{color:var(--mut);font-size:12px;margin-top:2px}}.n{{color:var(--mut)}}audio{{width:230px;height:32px}}
</style>
<h1>超级要塞声线旁白试音</h1>
<p>参考音：起义时刻超级要塞英文原声 {len(REF_CLIPS)} 句拼成 {json.load(open(os.path.join(OUT, "ref.json"), encoding="utf-8"))["seconds"]} 秒（<audio controls preload=none src="ref.wav" style="width:230px"></audio>）。
每句每个引擎出 3 遍，挑字错率+停顿最好的一遍。字错率是 Whisper large-v3 听写后和稿子比（拉丁字母名字不计）。</p>
<table><tr><th>#</th><th>旁白</th><th>GPT-SoVITS v5dev（平均 {stat["gsv"]["mean_cer_best"]:.1%}）</th><th>IndexTTS2（平均 {stat["index"]["mean_cer_best"]:.1%}）</th></tr>
{chr(10).join(body)}</table>'''
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print(json.dumps(stat, ensure_ascii=False), '->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    {'ref': ref, 'gsv': gsv, 'index': index, 'page': page}[sys.argv[1]]()
