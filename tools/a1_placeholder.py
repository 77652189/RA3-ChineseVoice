"""A1 white-box placeholder dub with GPT-SoVITS (总控 2026-11-29: the white-box stage is dubbed with GPT-SoVITS, not
polished). Lines = every `说:` line of RA3-CampaignLab docs/story/plans/a1.md (origin/main), each speaker one existing
VoiceDesign reference of ours (the user's pick, work/voice_design/chosen.json), delivered in the shape experimental/voice/
pack.py takes: work/campaign/zh/A1/CNV_A1_<nnn>.wav + manifest.json, plus lines/campaign/a1.json so that
`campaign_lines.py route A1` (cnv/langs.py) finds them. A 播报 line that is a retail announcer line is the retail event.

  python -I -X utf8 tools/a1_placeholder.py prep            -> work/a1_placeholder/lines.json, refs.json (refs cut to <10 s)
  gsv=third_party/gpt-sovits/.venv/Scripts/python.exe
  $gsv -I -X utf8 tools/a1_placeholder.py dub [--takes 4] [--only A1_003 ...]    -> work/a1_placeholder/takes/<id>_<k>.wav
  python -I -X utf8 tools/a1_placeholder.py pick            -> the zh/A1 delivery, report.json (lines to look at)

Takes that stop at once (empty audio) are made again with other seeds; the pick is Whisper CER + extra pauses + pitch near
the reference, as voice_design.Scorer. Electric noise is not measured: a person listens to the lines `report.json` marks
and to the rest as time allows.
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
LAB = os.path.join(os.path.dirname(ROOT), 'RA3-CampaignLab')
WORK = os.path.join(ROOT, 'work', 'a1_placeholder')
VD = os.path.join(ROOT, 'work', 'voice_design')
OUT = os.path.join(ROOT, 'work', 'campaign', 'zh', 'A1')
TABLE = os.path.join(ROOT, 'lines', 'campaign', 'a1.json')
GSV = os.path.join(ROOT, 'third_party', 'gpt-sovits')
FFMPEG = os.path.join(ROOT, 'third_party', 'ffmpeg', 'ffmpeg.exe')
PLAN = 'docs/story/plans/a1.md'
# SET=shell: the pre-mission briefing of A1 (总控 2026-11-29): explicit event names, spoken by 沃斯 with the same reference
SET = os.environ.get('A1_SET', 'a1')
SHELL = [('CNV_SHELL_I_010100', '指挥官，别列津的抵抗军昨夜夺下了旧金山的要塞，连同我们的零件车队。', None),
         ('CNV_SHELL_I_010200', '目标1：守住四座电站', '目标一：守住四座电站'),
         ('CNV_SHELL_I_010300', '城东南角的步兵基地还在我们手里。苏军占着城里的电站，夺回四座，未来科技的原型机就能把谭雅送进要塞。', None),
         ('CNV_SHELL_I_010400', '目标2：夺回要塞，在桥头截住车队', '目标二：夺回要塞，在桥头截住车队'),
         ('CNV_SHELL_I_010500', '指挥官，两个目标都已标在地图上。', None)]
if SET == 'shell':
    WORK_SET, OUT = WORK + '_shell', os.path.join(ROOT, 'work', 'campaign', 'zh', 'SHELL')
else:
    WORK_SET = WORK
# speaker in the plan -> voice id of work/voice_design (pilot.json); the announcer of a level played as the Allies
VOICE = {'沃斯': 'allied_intel', '播报': 'allied_eva', '黑尔': 'hale', '普雷斯顿': 'hale_aide', '别列津': 'soviet_leader'}
REF_MAX = 9.8
MIN_OUT_S, RETRIES, TAKES = 0.5, 6, 4
PUNCT = re.compile(r'[\s，。！？、；：…—“”‘’"\'.,!?]')


def plan_lines():
    """[(who, text, functional)] of the plan's 说 lines in order, the same (who, text) once."""
    import yaml
    src = subprocess.run(['git', '-C', LAB, 'show', f'origin/main:{PLAN}'], capture_output=True, text=True,
                         encoding='utf-8', check=True).stdout
    seen, out = set(), []
    for ln in src.splitlines():
        m = re.match(r'\s*- (\{说:.*\})\s*$', ln)
        if not m:
            continue
        d = yaml.safe_load(m.group(1))
        key = (str(d['说']), str(d['通报']))
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def prep():
    import numpy as np
    import torch
    from transformers import pipeline
    import pick
    from ra3voice import audio_io
    os.makedirs(os.path.join(WORK, 'refs'), exist_ok=True)
    chosen = json.load(open(os.path.join(VD, 'chosen.json'), encoding='utf-8'))
    pilot = {c['id']: c for c in json.load(open(os.path.join(VD, 'pilot.json'), encoding='utf-8'))['characters']}
    eva = {PUNCT.sub('', v['zh']): k for k, v in json.load(open(os.path.join(ROOT, 'lines', 'eva_zh.json'), encoding='utf-8')).items()
           if k.startswith('Aeva_') and v.get('zh')}
    lines = []
    if SET == 'shell':
        lines = [dict(id=ev[4:], who='沃斯', text=t, voice='allied_intel', **({'say': say} if say else {})) for ev, t, say in SHELL]
    for n, (who, text) in enumerate([] if SET == 'shell' else plan_lines(), 1):
        o = dict(id=f'A1_{n:03d}', who=who, text=text, voice=VOICE[who])
        if who == '播报' and PUNCT.sub('', text) in eva:
            o['eva'] = eva[PUNCT.sub('', text)]
        lines.append(o)
    if SET == 'shell':      # same references as A1 (refs.json stays as it is)
        os.makedirs(WORK_SET, exist_ok=True)
        json.dump(lines, open(os.path.join(WORK_SET, 'lines.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(len(lines), 'briefing lines')
        return
    refs, asr = {}, None
    for who, vid in VOICE.items():
        src = os.path.join(VD, vid, f'ref_{chosen[vid]}.wav')
        x = audio_io.load_mono(src, 16000)
        dur = len(x) / 16000
        dst = os.path.join(WORK, 'refs', f'{vid}.wav')
        if dur <= REF_MAX:
            subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', src, dst], check=True)
            refs[vid] = dict(wav=dst, text=pilot[vid]['ref'], cut=False, source=os.path.relpath(src, ROOT))
        else:      # cut at the quietest 50 ms between 5 s and REF_MAX, then read what is left
            fr = 800
            lo, hi = 5 * 16000, int(REF_MAX * 16000)
            e = [float(np.sqrt(np.mean(x[i:i + fr] ** 2))) for i in range(lo, hi - fr, fr // 2)]
            cut = (lo + int(np.argmin(e)) * (fr // 2) + fr // 2) / 16000
            subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', src, '-t', f'{cut:.3f}', dst], check=True)
            if asr is None:
                asr = pipeline('automatic-speech-recognition', model=pick.MODEL, torch_dtype=torch.float16, device='cuda:0')
            y = audio_io.load_mono(dst, 16000)
            text = asr({'raw': y.astype(np.float32), 'sampling_rate': 16000}, generate_kwargs={'language': 'zh', 'task': 'transcribe'})['text'].strip()
            refs[vid] = dict(wav=dst, text=text, cut=True, seconds=round(cut, 2), source=os.path.relpath(src, ROOT))
        print(vid, refs[vid])
    os.makedirs(WORK_SET, exist_ok=True)
    json.dump(lines, open(os.path.join(WORK_SET, 'lines.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(refs, open(os.path.join(WORK, 'refs.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(lines), 'lines,', sum(1 for o in lines if o.get('eva')), 'retail announcer')


def dub(takes, only):
    lines = json.load(open(os.path.join(WORK_SET, 'lines.json'), encoding='utf-8'))
    refs = json.load(open(os.path.join(WORK, 'refs.json'), encoding='utf-8'))
    out = os.path.join(WORK_SET, 'takes')
    os.makedirs(out, exist_ok=True)
    os.chdir(GSV)
    sys.path[:0] = [GSV, os.path.join(GSV, 'GPT_SoVITS'), ROOT]
    import numpy as np
    import soundfile as sf
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='a1_placeholder')
    from TTS_infer_pack.TTS import TTS, TTS_Config
    tag = 'v5dev'
    cfg = TTS_Config({'custom': {
        'device': 'cuda', 'is_half': True, 'version': tag,
        't2s_weights_path': 'GPT_SoVITS/pretrained_models/s1v3.ckpt',
        'vits_weights_path': f'GPT_SoVITS/pretrained_models/gsv-v5-pretrained/s2G{tag}.pth',
        'bert_base_path': 'GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large',
        'cnhuhbert_base_path': 'GPT_SoVITS/pretrained_models/chinese-hubert-base'}})
    tts = TTS(cfg)
    made = failed = 0
    for o in lines:
        if o.get('eva') or (only and o['id'] not in only):
            continue
        r = refs[o['voice']]
        for k in range(takes):
            dst = os.path.join(out, f"{o['id']}_{k}.wav")
            if os.path.exists(dst):
                continue
            try:
                for seed in range(1000 + k, 1000 + k + RETRIES * takes, takes):
                    with throttle.work():
                        chunks = list(tts.run({'text': o.get('say', o['text']), 'text_lang': 'zh', 'ref_audio_path': r['wav'],
                                               'prompt_text': r['text'], 'prompt_lang': 'zh', 'text_split_method': 'cut0',
                                               'batch_size': 1, 'seed': seed, 'parallel_infer': False}))
                    sr, y = chunks[0][0], np.concatenate([c[1] for c in chunks])
                    # a line of n characters is not shorter than ~0.12 s per character; shorter = it stopped early
                    if len(y) >= max(MIN_OUT_S, 0.12 * len(PUNCT.sub('', o.get('say', o['text'])))) * sr:
                        break
                    print(f"SHORT {o['id']}_{k} seed {seed} ({len(y) / sr:.2f} s)", flush=True)
                else:
                    raise RuntimeError(f'too short / empty after {RETRIES} seeds')
                sf.write(dst, y, sr)
                made += 1
            except Exception as e:
                failed += 1
                print(f"FAILED {o['id']}_{k}: {e!r}", flush=True)
    print(f'FINISHED made={made} failed={failed}', flush=True)


def pick_all():
    import shutil
    import wave
    import numpy as np
    import torch
    import voice_design as vd
    import loudness
    lines = json.load(open(os.path.join(WORK_SET, 'lines.json'), encoding='utf-8'))
    refs = json.load(open(os.path.join(WORK, 'refs.json'), encoding='utf-8'))
    sc = vd.Scorer(os.path.join(WORK, 'asr_cache.json'))
    os.makedirs(WORK_SET, exist_ok=True)
    hz = {v: sc.ref_hz(r['wav']) for v, r in refs.items()}
    os.makedirs(OUT, exist_ok=True)
    manifest, report, table = [], [], []
    for o in lines:
        row = dict(id=o['id'], where='plans/a1.md 说', n=0, who=o['who'], text={'zh': o['text']})
        if o.get('eva'):
            row['eva'] = o['eva']
            manifest.append({'eva': o['eva'], 'who': o['who'], 'text': o['text']})
            table.append(row)
            report.append(dict(id=o['id'], who=o['who'], text=o['text'], note='retail announcer event ' + o['eva']))
            continue
        row['voice'] = o['voice']
        table.append(row)
        paths = sorted(glob.glob(os.path.join(WORK_SET, 'takes', o['id'] + '_*.wav')))
        best = sc.best(paths, o.get('say', o['text']), hz[o['voice']], 'zh') if paths else None
        if not best:
            report.append(dict(id=o['id'], who=o['who'], text=o['text'], problem='no usable take'))
            print(o['id'], 'NO USABLE TAKE', flush=True)
            continue
        dst = os.path.join(OUT, f"CNV_{o['id']}.wav")
        shutil.copyfile(best[1], dst)
        loudness.normalize_file(dst)
        with wave.open(dst) as w:
            seconds = round(w.getnframes() / w.getframerate(), 2)
        manifest.append({'event': f"CNV_{o['id']}", 'who': o['who'], 'text': o['text'], 'seconds': seconds, 'voice_lang': 'zh'})
        rep = dict(id=o['id'], who=o['who'], text=o['text'], take=os.path.basename(best[1]), cer=round(best[2], 2),
                   seconds=seconds, voice=o['voice'])
        if best[2] > 0.25:
            rep['problem'] = f'Whisper reads it with CER {best[2]:.2f}: misread or noisy'
        if seconds < 0.12 * len(PUNCT.sub('', o.get('say', o['text']))):
            rep['problem'] = (rep.get('problem', '') + ' very short for its length').strip()
        report.append(rep)
        print(o['id'], rep['take'], f'cer={best[2]:.2f}', f'{seconds}s', rep.get('problem', ''), flush=True)
    sc.save()
    json.dump(manifest, open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(report, open(os.path.join(WORK_SET, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if SET == 'shell':      # the briefing is not a level table
        print(f'{len(manifest)} lines delivered to {OUT}; {len([r for r in report if r.get("problem")])} to look at')
        return
    os.makedirs(os.path.dirname(TABLE), exist_ok=True)
    json.dump({'_note': 'A1 台词表（占位：tools/a1_placeholder.py 从 RA3-CampaignLab docs/story/plans/a1.md 的 说: 行生成，'
                        'GPT-SoVITS 占位配音；不是 campaign_lines.py sync 生成的，sync 会按 flow 脚本重写它）。',
               'level': 'A1', 'side': '盟军', 'lines': table, 'retired': []},
              open(TABLE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    bad = [r for r in report if r.get('problem')]
    print(f'{len(manifest)} lines delivered to {OUT}; {len(bad)} to look at')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('prep')
    d = sub.add_parser('dub')
    d.add_argument('--takes', type=int, default=TAKES)
    d.add_argument('--only', nargs='*')
    sub.add_parser('pick')
    a = ap.parse_args()
    {'prep': prep, 'dub': lambda: dub(a.takes, a.only), 'pick': pick_all}[a.cmd]()


if __name__ == '__main__':
    main()
