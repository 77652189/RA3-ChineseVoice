"""Candidate voices for the two English pairs that sound alike in A4 (tools/audit_voices.py, 2026-11-03):
司令 / 科尔 (two men, 0.63) and 沃斯 / 播报 (two women, 0.73). One of each pair gets three new, clearly different candidates.

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/voice_swap.py design        -> work/voice_design/en/<id>/cand_<a|b|c>.wav (VoiceDesign)
  $ix -I -X utf8 tools/voice_swap.py trial         -> work/voice_design/en/swap/<group>_<name>.wav: every candidate, the voice in
                                                      use now, and the OTHER character's voice, all saying the same line
  python -I -X utf8 tools/voice_swap.py page       -> work/voice_design/en/swap/index.html
  python -I -X utf8 tools/voice_swap.py choose ft_security=b   -> a candidate becomes ref_<k> of the character and the pick

Picking a candidate: it is copied over as `ref_<4+>` of the character and written to chosen_en.json; lines dubbed with the old
voice then need `campaign_lines.py dub index --lang en --ids ...` again (the voice tag of the line changes).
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
SWAP = os.path.join(EN, 'swap')
GROUPS = {
    'cole': dict(
        cid='ft_security', other='allied_commander', name='科尔（盟军司令的声音太像他）', other_name='司令（现用）', line='A4_023',
        cands={
            'a': 'A smooth, mid-pitched Australian man in his late thirties, a charming but slippery corporate fixer. Warm, amused, '
                 'unhurried, almost smiling while he talks about money. Clear Australian accent.',
            'b': 'A tall, lean British man in his forties, polished upper-class accent, cold and precise. Speaks softly, each word '
                 'chosen like a banker closing a deal. Light tenor-baritone.',
            'c': 'A sharp-tongued American man around thirty-five, light tenor, fast and sardonic, a salesman\'s cadence with a '
                 'smirk in the voice. Higher and quicker than an older general.'}),
    'eva': dict(
        cid='allied_eva', other='allied_intel', name='播报（沃斯的声音太像它）', other_name='沃斯（现用）', line='A4_014',
        cands={
            'a': 'A very low, calm contralto female voice, slow and evenly paced, sounds processed like a mainframe computer. '
                 'Deep for a woman, slightly metallic, no emotion.',
            'b': 'A male synthetic battlefield computer voice, mid-low pitch, neutral, crisp and evenly paced with no emotion, '
                 'a military system announcer.',
            'c': 'A mature American woman around fifty, flat and official like an airport public-address announcer, mid-low pitch, '
                 'slow, completely emotionless.'}),
}
ENV = vl.LANGS['en']['chars']


def cand_wav(cid, name):
    return os.path.join(EN, cid, f'cand_{name}.wav')


def design():
    torch, throttle, model = vd._qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')

    def synth(seed, text, instruct):
        torch.manual_seed(seed)
        with throttle.work():
            wavs, sr = model.generate_voice_design(text=text, language='English', instruct=instruct)
        return wavs[0], sr
    vd._run([(cand_wav(g['cid'], n), vd.BASE_SEED + 50 + i, ENV[g['cid']]['ref'], ins)
             for g in GROUPS.values() for i, (n, ins) in enumerate(g['cands'].items())], synth)


def now(cid):
    return vl.ref_wav('en', cid, vl.selected('en')[cid])


def trial():
    jobs = []
    for key, g in GROUPS.items():
        text = vl.line_text('en', g['line'])
        c = {**{c['id']: c for c in vd.pilot()}[g['cid']], 'ref': ENV[g['cid']]['ref'], 'route': 'index'}
        o = {**{c['id']: c for c in vd.pilot()}[g['other']], 'ref': ENV[g['other']]['ref'], 'route': 'index'}
        for n in g['cands']:
            jobs.append((os.path.join(SWAP, f'{key}_{n}.wav'), vd.BASE_SEED, c, cand_wav(g['cid'], n), text))
        jobs.append((os.path.join(SWAP, f'{key}_now.wav'), vd.BASE_SEED, c, now(g['cid']), text))
        jobs.append((os.path.join(SWAP, f'{key}_other.wav'), vd.BASE_SEED, o, now(g['other']), text))
    print(len(jobs), 'trial lines', flush=True)
    vd.index(1, jobs, 'en')


def page():
    import choose_takes
    choose_takes.OUT = SWAP
    os.makedirs(SWAP, exist_ok=True)
    rows = []
    for key, g in GROUPS.items():
        text = vl.line_text('en', g['line'])

        def cell(name, label, extra=''):
            p = os.path.join(SWAP, f'{key}_{name}.wav')
            if not os.path.exists(p):
                return ''
            src = choose_takes.mp3(f'{key}_{name}.mp3', p)
            pick = (f'<label><input type=radio name="{g["cid"]}" value="{name}"> 选这个</label>' if name in g['cands'] else '')
            return (f'<tr><td><b>{html.escape(label)}</b>{extra}</td><td><audio controls preload=none src="{src}"></audio></td>'
                    f'<td>{pick}</td></tr>')
        desc = ''.join(f'<div class=mut>{n}：{html.escape(d)}</div>' for n, d in g['cands'].items())
        rows.append(f'<tr><td colspan=3><h2>{html.escape(g["name"])}</h2><div class=mut>同一句台词（{g["line"]}）：{html.escape(text)}</div>{desc}</td></tr>'
                    + cell('other', f'对照：{g["other_name"]}说这句', ' <span class=mut>（别的角色，听区分度）</span>')
                    + cell('now', '现用的音色（不换就保持）', ' <span class=mut>（选「保持」就不选）</span>')
                    + ''.join(cell(n, f'候选 {n}') for n in g['cands']))
    doc = (f'<!doctype html><meta charset=utf-8><title>换音色候选</title>{vd.STYLE}<h1>英文里两对声音太像：换一个</h1>'
           '<p>用 CAMPPlus 声纹量过：司令和科尔（男）相似度 0.63，播报和沃斯（女）0.73，听起来分不清是谁在说。每组换其中一个：'
           '先听「对照」和「现用」，再听三个候选，哪个和对照最好区分、又像这个角色就选哪个；都不行就不选。'
           '选完点「复制结果」发给我。</p>'
           '<div id=bar><button id=copy>复制结果</button><span id=n></span></div>'
           f'<table>{"".join(rows)}</table>' + vd._script('voice-swap', 2, '换音色'))
    dst = os.path.join(SWAP, 'index.html')
    open(dst, 'w', encoding='utf-8').write(doc)
    print('->', dst)


def choose(pairs):
    pick = vl._json('en', 'chosen')
    for p in pairs:
        cid, n = p.split('=')
        k = f'{n}'
        dst = os.path.join(EN, cid, f'ref_cand_{n}.wav')
        shutil.copyfile(cand_wav(cid, n), dst)          # a stable name; chosen_en.json then points at it
        pick[cid] = f'cand_{n}'
    json.dump(pick, open(os.path.join(vd.OUT, 'chosen_en.json'), 'w', encoding='utf-8'), indent=1)
    print(pick)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['design', 'trial', 'page', 'choose'])
    ap.add_argument('pairs', nargs='*')
    a = ap.parse_args()
    {'design': design, 'trial': trial, 'page': page, 'choose': lambda: choose(a.pairs)}[a.cmd]()
