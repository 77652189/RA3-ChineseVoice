"""Narration of the AI-episode video (总控 2026-12-11): GPT-SoVITS v2ProPlus + the Chinese Gigafortress dub as reference (the combination the
user picked from work/qa/electric/index.html: "这个质量可以作为成品了").  Per sentence N takes, auto-pick, per-shot files, a page of the doubtful ones.

Script: RA3-CampaignLab/work/re/video/ai_episode_voiceover.md (second, shortened version 12-11).  '>' lines are the narration, the
'#N' in the heading above them is the shot.  Ids: S<shot>_<line>_<sentence>, e.g. S03_02_01, S07a_01_01.
Spoken text differs from the script where TTS needs it (SPOKEN: names, digits -> Chinese numerals); subtitles keep the script.

  gsv=third_party/gpt-sovits/.venv/Scripts/python.exe
  $gsv -I -X utf8 tools/narr_episode.py gen [--takes 5]     -> work/narr/ai_episode/takes/<id>_<k>.wav   (resumable)
  $gsv -I -X utf8 tools/narr_episode.py pick                 -> final/<id>.wav, final/S<shot>.wav (sentences joined), manifest.json
  python -I -X utf8 tools/narr_episode.py page               -> review.html (only doubtful sentences)
"""
import argparse
import glob
import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
SCRIPT = os.path.join(os.path.dirname(ROOT), 'RA3-CampaignLab', 'work', 're', 'video', 'ai_episode_voiceover.md')
OUT = os.path.join(ROOT, 'work', 'narr', 'ai_episode')
ELEC = os.path.join(ROOT, 'work', 'qa', 'narr_gigafort')
GSV = os.path.join(ROOT, 'third_party', 'gpt-sovits')
FFMPEG = os.path.join(ROOT, 'third_party', 'ffmpeg', 'ffmpeg.exe')
ZH_PROMPT = '超级要塞，已激活，随时待命。目标即将被摧毁。等待分配任务。'
# how the narrator says foreign names (the model reads Latin names badly: AlphaStar -> "Elfist"); change here, re-run gen for those lines
NAMES = {'AlphaStar': '阿尔法斯塔', 'DeepMind': '深度思维', 'Shinzo': '新佐', 'Giles': '吉尔斯'}
DIGIT = dict(zip('0123456789', '零一二三四五六七八九'))
TAKES, RETRIES = 5, 4
GAP_SENT, GAP_LINE, GAP_SHOT = 0.30, 0.50, 0.0


def spoken(s):
    for k, v in NAMES.items():
        s = s.replace(k, v)
    s = re.sub(r'(\d) +年', r'\1年', s)
    s = re.sub(r'\d+(\.\d+)?', lambda m: ''.join(DIGIT.get(c, '点') for c in m.group()), s)
    s = re.sub(r'(?<=[一-鿿]) +(?=[一-鿿])', '', s)
    return s.replace('"', '').replace('“', '').replace('”', '')


def parse():
    """[{id, shot, line, sent, text, tts}] in script order.  Shot = the '#N' of the '###'/'## #N' heading above the '>' lines (#7a too)."""
    shot, line, out = None, 0, []
    for raw in open(SCRIPT, encoding='utf-8').read().split('\n'):
        if raw.startswith('## 备注'):
            break
        h = re.match(r'#{2,3} #(\d+)([a-z]?)', raw)
        if h:
            shot, line = f'{int(h.group(1)):02d}{h.group(2)}', 0
        elif raw.startswith('>') and shot:
            line += 1
            body = re.sub(r'【.*?】', '', raw[1:].strip())
            sents = []
            for x in [x.strip() for x in re.findall(r'[^。！？]+[。！？]?', body) if x.strip()]:
                if sents and len(re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', sents[-1])) < 6:      # a lone 挺厉害？ is too short for the model
                    sents[-1] += x
                else:
                    sents.append(x)
            if len(sents) > 1 and len(re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', sents[-1])) < 6:
                sents[-2] += sents.pop()
            for n, s in enumerate(sents, 1):
                out.append(dict(id=f'S{shot}_{line:02d}_{n:02d}', shot=shot, line=line, sent=n, text=s, tts=spoken(s)))
    return out


def gen(takes):
    os.chdir(GSV)
    sys.path[:0] = [GSV, os.path.join(GSV, 'GPT_SoVITS')]
    import numpy as np
    import soundfile as sf
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='narr_episode')
    from TTS_infer_pack.TTS import TTS, TTS_Config
    tts = TTS(TTS_Config({'custom': {
        'device': 'cuda', 'is_half': False, 'version': 'v2ProPlus', 't2s_weights_path': 'GPT_SoVITS/pretrained_models/s1v3.ckpt',
        'vits_weights_path': 'GPT_SoVITS/pretrained_models/v2Pro/s2Gv2ProPlus.pth',
        'bert_base_path': 'GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large',
        'cnhuhbert_base_path': 'GPT_SoVITS/pretrained_models/chinese-hubert-base'}}))
    d = os.path.join(OUT, 'takes')
    os.makedirs(d, exist_ok=True)
    ref = os.path.join(ELEC, 'ref_zh.wav')
    items = parse()
    for i, it in enumerate(items, 1):
        for k in range(takes):
            dst = os.path.join(d, f"{it['id']}_{k}.wav")
            if os.path.exists(dst):
                continue
            for seed in range(2000 + k, 2000 + k + RETRIES * takes, takes):
                with throttle.work():
                    ch = list(tts.run({'text': it['tts'], 'text_lang': 'zh', 'ref_audio_path': ref, 'prompt_text': ZH_PROMPT,
                                       'prompt_lang': 'zh', 'text_split_method': 'cut0', 'batch_size': 1, 'seed': seed, 'parallel_infer': False}))
                sr, y = ch[0][0], np.concatenate([c[1] for c in ch])
                if len(y) >= max(0.5, 0.1 * len(re.sub(r'[^一-鿿]', '', it['tts']))) * sr:
                    sf.write(dst, y, sr)
                    break
                print('SHORT', it['id'], k, seed, flush=True)
        print(f'done {i}/{len(items)} {it["id"]}', flush=True)


def pick_all():
    import numpy as np
    import soundfile as sf
    import torch
    from scipy.io import wavfile
    from transformers import pipeline
    import pick
    import electric_mos
    from ra3voice import audio_io, pauses, throttle
    throttle.setup(torch, owner='narr_episode')
    asr = pipeline('automatic-speech-recognition', model=pick.MODEL, torch_dtype=torch.float16, device='cuda:0')
    cache_p = os.path.join(OUT, 'scores.json')
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    items = parse()
    fin = os.path.join(OUT, 'final')
    os.makedirs(fin, exist_ok=True)
    manifest, audio = [], {}
    for it in items:
        rows = []
        for p in sorted(glob.glob(os.path.join(OUT, 'takes', it['id'] + '_*.wav'))):
            key = os.path.basename(p)
            if key not in cache:
                x16 = pick.trim(audio_io.load_mono(p, 16000), 16000)
                said = asr({'raw': x16.astype(np.float32), 'sampling_rate': 16000}, generate_kwargs={'language': 'zh', 'task': 'transcribe'})['text'].strip()
                said = re.sub(r'(?<!\d)20(\d)(\d)(?!\d)', lambda m: '二零' + DIGIT[m.group(1)] + DIGIT[m.group(2)], said)
                cache[key] = dict(said=said, utmos=electric_mos.score(p), secs=len(x16) / 16000,
                                  extra=pauses.extra(x16, 16000, it['tts'])[0], longest=pauses.extra(x16, 16000, it['tts'])[1])
            c = cache[key]
            rows.append(dict(take=key, cer=pick.cer(it['tts'], c['said']), **{k: c[k] for k in ('said', 'utmos', 'secs', 'extra')}))
        med = float(np.median([r['secs'] for r in rows])) if rows else 0
        for r in rows:
            r['valid'] = r['cer'] <= 0.25 and 0.65 * med <= r['secs'] <= 1.5 * med
            r['score'] = r['cer'] + pick.PAUSE_PENALTY * r['extra'] - 0.04 * r['utmos']
        ok = sorted([r for r in rows if r['valid']], key=lambda r: r['score'])
        best = ok[0] if ok else None
        flags = []
        if best is None:
            flags.append('没有合格的遍')
        else:
            if best['cer'] > 0.08:
                flags.append(f'字错率 {best["cer"]:.0%}：听成「{best["said"]}」')
            if best['extra']:
                flags.append('句中有多余停顿')
            if best['utmos'] < 2.4:
                flags.append(f'自然度分偏低 {best["utmos"]:.2f}')
            if len(ok) < 2:
                flags.append('只有 1 遍合格')
        if any(n in it['text'] for n in NAMES):
            flags.append('含外文专名，读法要听')
        if re.search(r'\d', it['text']) and best and best['cer'] > 0.03:      # 红警3 -> 红警三 is fixed text, Whisper confirms it
            flags.append('含数字，读法要听')
        m = dict(it, best=best['take'] if best else None, flags=flags, takes=rows)
        manifest.append(m)
        if best:
            x, sr = sf.read(os.path.join(OUT, 'takes', best['take']))
            x = pick.trim(x.astype(np.float32), sr, thresh_db=-42, pad=0.03)
            audio[it['id']] = (x, sr)
            wavfile.write(os.path.join(fin, it['id'] + '.wav'), sr, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    json.dump(cache, open(cache_p, 'w'))
    for shot in dict.fromkeys(i['shot'] for i in items):
        parts, last = [], None
        for k, it in enumerate([i for i in items if i['shot'] == shot and i['id'] in audio], 1):   # shot<NN>_<k>: k-th sentence of the shot
            x, sr = audio[it['id']]
            wavfile.write(os.path.join(fin, f'shot{shot}_{k}.wav'), sr, (np.clip(x, -1, 1) * 32767).astype(np.int16))
        for it in items:
            if it['shot'] != shot or it['id'] not in audio:
                continue
            x, sr = audio[it['id']]
            if last is not None:
                parts.append(np.zeros(int((GAP_LINE if it['line'] != last else GAP_SENT) * sr), np.float32))
            parts.append(x.astype(np.float32))
            last = it['line']
        if parts:
            wavfile.write(os.path.join(fin, f'shot{shot}.wav'), sr, (np.clip(np.concatenate(parts), -1, 1) * 32767).astype(np.int16))
    json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(items), 'sentences,', sum(bool(m['flags']) for m in manifest), 'flagged,', sum(m['best'] is None for m in manifest), 'without a valid take')


def page():
    man = json.load(open(os.path.join(OUT, 'manifest.json'), encoding='utf-8'))
    os.makedirs(os.path.join(OUT, 'mp3'), exist_ok=True)

    def mp3(src, name):
        dst = os.path.join(OUT, 'mp3', name + '.mp3')
        if not os.path.exists(dst):
            subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', src, '-b:a', '96k', dst], check=True)
        return f'mp3/{name}.mp3'
    # only what is really doubtful: a name / digit reading is flagged for listening, a take that Whisper merely mishears by one syllable is not
    rows = []
    for m in man:
        real = [f for f in m['flags'] if not f.startswith('含')] or [f for f in m['flags'] if f.startswith('含')]
        if not m['flags']:
            continue
        b = next((t for t in m['takes'] if t['take'] == m['best']), None)
        cells = ''
        if b:
            cells += f'<div><b>选中</b><audio controls preload=none src="{mp3(os.path.join(OUT, "takes", b["take"]), "pick_" + m["id"])}"></audio></div>'
        for t in [t for t in m['takes'] if t['valid'] and t['take'] != m['best']][:2]:
            cells += f'<div class=mut>备选 字错 {t["cer"]:.0%}<audio controls preload=none src="{mp3(os.path.join(OUT, "takes", t["take"]), "alt_" + t["take"][:-4])}"></audio></div>'
        rows.append(f'<tr><td class=n>{m["id"]}</td><td class=zh>{html.escape(m["text"])}'
                    f'<div class=mut>念成：{html.escape(m["tts"])}</div></td><td>{cells}</td><td>{html.escape("；".join(real))}</td></tr>')
    shots = list(dict.fromkeys(m['shot'] for m in man))
    play = ''.join(f'<tr><td class=n>#{sh}</td><td class=zh>{html.escape("".join(m["text"] for m in man if m["shot"] == sh))}</td>'
                   f'<td><audio controls preload=none src="{mp3(os.path.join(OUT, "final", f"shot{sh}.wav"), "shot" + sh)}"></audio></td></tr>' for sh in shots)
    doc = f'''<!doctype html><meta charset=utf-8><title>AI 那期旁白：待听的句子</title>
<style>
:root{{--bg:#15171b;--fg:#ddd;--mut:#999;--line:#333}}
@media (prefers-color-scheme: light){{:root{{--bg:#fafafa;--fg:#222;--mut:#666;--line:#ddd}}}}
body{{font-family:"Microsoft YaHei UI",sans-serif;background:var(--bg);color:var(--fg);margin:24px;max-width:1200px}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:6px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left;font-size:14px}}
.zh{{width:34%}}.mut{{color:var(--mut);font-size:12px}}.n{{color:var(--mut)}}audio{{width:230px;height:30px;display:block}}
</style>
<h1>AI 那期旁白：待听的句子（共 {len(man)} 句，其余 {len(man) - len(rows)} 句自动挑选，没有可疑点）</h1>
<p>声线：GPT-SoVITS v2ProPlus + 中文超级要塞参考。每句 5 遍，按字错率、停顿、UTMOS 挑。成品在 work/narr/ai_episode/final/（每镜头一个拼好的 shot02.wav，逐句 shot02_1.wav，k 是镜头内第几句；S02_01_01.wav 是按稿里行号的同一批文件）。</p>
<h2>可疑句（{len(rows)}）</h2>
<table><tr><th>编号</th><th>句子</th><th>试听</th><th>为什么列在这</th></tr>{"".join(rows)}</table>
<h2>按镜头顺序连播</h2><table>{play}</table>'''
    open(os.path.join(OUT, 'review.html'), 'w', encoding='utf-8').write(doc)
    print(os.path.join(OUT, 'review.html'), len(rows), 'rows')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['gen', 'pick', 'page', 'show'])
    ap.add_argument('--takes', type=int, default=TAKES)
    a = ap.parse_args()
    if a.cmd == 'show':
        for it in parse():
            print(it['id'], it['tts'])
    else:
        {'gen': lambda: gen(a.takes), 'pick': pick_all, 'page': page}[a.cmd]()
