"""I14: English announcer (EVA) and Voss sound alike (CAMPPlus 0.76). A listening page for the user to pick one candidate
voice per character, or "keep" -- nothing is played or recorded here, files are only written.

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/voice_i14.py design   -> work/voice_design/en/allied_intel/cand_<a|b>.wav (VoiceDesign, two new Voss voices;
                                                the two EVA candidates are cand_b / cand_c made by voice_swap.py design)
  $ix -I -X utf8 tools/voice_i14.py trial    -> work/voice_design/en/i14/<cand>_<line>.wav (2 lines per candidate, IndexTTS, as dubbed)
  $ix -I -X utf8 tools/voice_i14.py sim      -> work/voice_design/en/i14/sim.json (CAMPPlus similarity of each candidate to the OTHER
                                                character's current voice; CPU only)
  python -I -X utf8 tools/voice_i14.py page  -> work/campaign/loudness_ab/i14.html (the delivered lines of both voices as they
                                                are now, then the candidates, all at the delivered loudness)

GPU work goes through ra3voice.throttle (shared gpu_limit.json duty cycle). Choosing: voice_swap.py choose allied_intel=a
(copies cand_<k> over as ref_cand_<k> and writes chosen_en.json), then `campaign_lines.py dub index --lang en --ids ...` again.
"""
import argparse
import html
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import voice_design as vd  # noqa: E402
import voice_lang as vl    # noqa: E402

EN = os.path.join(vd.OUT, 'en')
TRIAL = os.path.join(EN, 'i14')
PAGE_DIR = os.path.join(ROOT, 'work', 'campaign', 'loudness_ab')
DELIVERED = os.path.join(ROOT, 'work', 'campaign', 'en', 'A4')
ENV = vl.LANGS['en']['chars']

# what the player hears now, and which lines each candidate dubs (two each)
GROUPS = {
    'voss': dict(
        cid='allied_intel', name='沃斯（英国情报官）', now_lines=['A4_006', 'A4_033', 'A4_090', 'A4_091'],
        cand_lines=['A4_033', 'A4_090'],
        cands={
            'a': 'A young British woman in her mid twenties, light and bright, high-mid pitch, quick and crisp, a dry smile in '
                 'the voice. Clear posh southern English accent, lively and energetic.',
            'b': 'A Scottish woman around thirty-five, warm mid-pitched voice with a soft burr, relaxed and deadpan, '
                 'understated humour, medium pace. Clearly Scottish.'}),
    'eva': dict(
        cid='allied_eva', name='播报（盟军战场电脑）', now_lines=['A4_014', 'A4_016', 'A4_026', 'A4_037'],
        cand_lines=['A4_026', 'A4_037'],
        cands={     # designed by voice_swap.py design (work/voice_design/en/allied_eva/cand_<b|c>.wav)
            'b': 'A male synthetic battlefield computer voice, mid-low pitch, neutral, crisp and evenly paced with no emotion, '
                 'a military system announcer.',
            'c': 'A mature American woman around fifty, flat and official like an airport public-address announcer, mid-low '
                 'pitch, slow, completely emotionless.'}),
}


def cand_wav(cid, name):
    return os.path.join(EN, cid, f'cand_{name}.wav')


def trial_wav(key, name, lid):
    return os.path.join(TRIAL, f'{key}_{name}_{lid}.wav')


def design():
    torch, throttle, model = vd._qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')

    def synth(seed, text, instruct):
        torch.manual_seed(seed)
        with throttle.work():
            wavs, sr = model.generate_voice_design(text=text, language='English', instruct=instruct)
        return wavs[0], sr
    g = GROUPS['voss']
    vd._run([(cand_wav(g['cid'], n), vd.BASE_SEED + 60 + i, ENV[g['cid']]['ref'], ins)
             for i, (n, ins) in enumerate(g['cands'].items())], synth)


def trial():
    pilot = {c['id']: c for c in vd.pilot()}
    jobs = []
    for key, g in GROUPS.items():
        c = {**pilot[g['cid']], 'ref': ENV[g['cid']]['ref'], 'route': 'index'}
        for n in g['cands']:
            for lid in g['cand_lines']:
                jobs.append((trial_wav(key, n, lid), vd.BASE_SEED, c, cand_wav(g['cid'], n), vl.line_text('en', lid)))
    print(len(jobs), 'trial lines', flush=True)
    vd.index(1, jobs, 'en')


def _centroid(fp, speakers, paths):
    import numpy as np
    E = np.array([fp(speakers.load_16k(p)) for p in paths])
    c = E.mean(0)
    return c / (np.linalg.norm(c) + 1e-9)


def sim():
    """Cosine similarity of centroids: current voss vs current eva (the 0.76 problem), and every candidate vs the other
    character's current voice (lower = easier to tell apart)."""
    import speakers
    fp = speakers.Fingerprint()
    now = {k: _centroid(fp, speakers, [os.path.join(DELIVERED, f'CNV_{l}.wav') for l in g['now_lines']]) for k, g in GROUPS.items()}
    out = {'now': round(float(now['voss'] @ now['eva']), 3)}
    for key, other in (('voss', 'eva'), ('eva', 'voss')):
        for n in GROUPS[key]['cands']:
            c = _centroid(fp, speakers, [trial_wav(key, n, l) for l in GROUPS[key]['cand_lines']])
            out[f'{key}_{n}'] = round(float(c @ now[other]), 3)
    json.dump(out, open(os.path.join(TRIAL, 'sim.json'), 'w'), indent=1)
    print(out)


def page():
    import choose_takes
    import loudness
    choose_takes.OUT = PAGE_DIR
    os.makedirs(PAGE_DIR, exist_ok=True)
    work = os.path.join(TRIAL, 'normalized')
    os.makedirs(work, exist_ok=True)

    def clip(label, wav, name, text):
        if not os.path.exists(wav):
            return ''
        return (f'<tr><td><b>{html.escape(label)}</b><div class=mut>{html.escape(text)}</div></td>'
                f'<td><audio controls preload=none src="{choose_takes.mp3(name, wav)}"></audio></td></tr>')

    sims = json.load(open(os.path.join(TRIAL, 'sim.json'))) if os.path.exists(os.path.join(TRIAL, 'sim.json')) else {}
    body = []
    for key, g in GROUPS.items():
        rows = [f'<tr><td colspan=2><h2>{html.escape(g["name"])}</h2></td></tr>',
                '<tr><td colspan=2><b>现用的声音</b>（游戏里实际放的，已调到统一响度）</td></tr>']
        for lid in g['now_lines']:
            rows.append(clip(f'现用 · {lid}', os.path.join(DELIVERED, f'CNV_{lid}.wav'), f'i14_{key}_now_{lid}.mp3',
                             vl.line_text('en', lid)))
        for n, desc in g['cands'].items():
            rows.append(f'<tr><td colspan=2><h3>候选 {key}-{n}</h3><div class=mut>{html.escape(desc)}</div>'
                        + (f'<div class=mut>和{"播报" if key == "voss" else "沃斯"}现用声音的声纹相似度 {sims[f"{key}_{n}"]:.2f}'
                           f'（现在两人之间是 {sims["now"]:.2f}，越低越好分）</div>' if f'{key}_{n}' in sims else '') + '</td></tr>')
            for lid in g['cand_lines']:
                raw = trial_wav(key, n, lid)
                if not os.path.exists(raw):
                    continue
                norm = os.path.join(work, os.path.basename(raw))
                shutil.copyfile(raw, norm)
                loudness.normalize_file(norm)       # the same step every delivered line gets: same loudness, so no bias
                rows.append(clip(f'候选 {key}-{n} · {lid}', norm, f'i14_{key}_{n}_{lid}.mp3', vl.line_text('en', lid)))
        pick = ''.join(f'<label><input type=radio name="{key}" value="{n}"> 候选 {key}-{n}</label>' for n in g['cands'])
        rows.append(f'<tr><td colspan=2 class=pick><b>{html.escape(g["name"])}的结果：</b>{pick}'
                    f'<label><input type=radio name="{key}" value="keep"> 不换</label></td></tr>')
        body.append(''.join(rows))
    doc = (f'<!doctype html><meta charset=utf-8><title>I14 英文播报与沃斯音色</title>{vd.STYLE}'
           '<style>h2{margin:24px 0 4px}h3{margin:12px 0 2px}.pick{padding:14px 8px}</style>'
           '<h1>I14：英文版播报和沃斯声音太像</h1>'
           '<p>声纹量下来两个声音相似度 0.76，听起来容易分不清是谁在说。先听两个角色「现用」的几句，感受一下像不像；'
           '再听各自的 2 个候选（同样的台词），看哪个和对方最好区分、又像这个角色。'
           '每组选一个候选，或者选「不换」。选完点「复制结果」发给我。</p>'
           '<p class=mut>候选是现场合成的单次结果，没有挑过最好的一条；真换了会按整套流程重配并挑条。'
           '两个角色只要有一个换了就能拉开，不必两组都选候选；都选了我会按听感取舍。</p>'
           '<div id=bar><button id=copy>复制结果</button><span id=n></span></div>'
           f'<table>{"".join(body)}</table>' + vd._script('voice-i14', len(GROUPS), 'I14'))
    dst = os.path.join(PAGE_DIR, 'i14.html')
    open(dst, 'w', encoding='utf-8').write(doc)
    print('->', dst)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['design', 'trial', 'sim', 'page'])
    a = ap.parse_args()
    {'design': design, 'trial': trial, 'sim': sim, 'page': page}[a.cmd]()
