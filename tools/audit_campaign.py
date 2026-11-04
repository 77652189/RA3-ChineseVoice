"""Systematic audit of a campaign level's voice (default A4), both versions (zh / intl). Counts problems by type and keeps the
ids in work/campaign/audit_<level>.json; nothing is printed per line.

  python -X utf8 tools/audit_campaign.py [A4]

Checks: missing / interim audio, retail-announcer lines, subtitle gaps, audio language vs ADR 0013, speaker -> voice map,
lines in the level plan (RA3-CampaignLab docs/story/plans/<level>.md) that have no recording or no speaker, recordings the
plan never plays, stale audio (text changed after dubbing), reading errors (ASR error from the last `pick`), speaking-rate
outliers per speaker, leading/trailing silence, loudness / true-peak, numbers or Latin letters in Chinese text.
What it cannot judge: emotion and fit to the scene (no reliable automatic measure; see HANDOFF) - it lists the rate outliers only.
"""
import json
import os
import re
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import campaign_lines as c      # noqa: E402
import loudness as L             # noqa: E402
from ra3voice import audio_io    # noqa: E402

PLANS = os.path.join(os.path.dirname(ROOT), 'RA3-CampaignLab', 'docs', 'story', 'plans')
NORM = c.PUNCT


def norm(s):
    return NORM.sub('', s or '')


def plan_lines(level):
    """[(speaker or None, text)] of every `通报:` in the level plan (the lines the level plays)."""
    p = os.path.join(PLANS, level.lower() + '.md')
    if not os.path.exists(p):
        return None
    out = []
    for m in re.finditer(r'\{([^{}]*通报:[^{}]*)\}', open(p, encoding='utf-8').read()):
        body = m.group(1)
        t = re.search(r'通报:\s*(.*?)(?:,\s*说:|$)', body)
        w = re.search(r'说:\s*([^,}]+)', body)
        if t:
            out.append((w.group(1).strip() if w else None, t.group(1).strip()))
    return out


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def en_norm(t):
    t = t.lower().replace('’', "'")
    t = re.sub(r"(it|that|there|here|he|she|what|who|where|how)'s", r' is', t)
    return re.sub(r'[^a-z0-9]', '', t)


def asr_cer(level, lang, ids_text, hyps=None):
    """{id: error rate} of the delivered clips against their text, from the Whisper results `pick` cached: each delivered
    clip is a copy (before loudness) of one take, found by size + content; its transcript is in work/campaign/asr_cache.json."""
    import glob
    import hashlib
    cache = json.load(open(os.path.join(ROOT, 'work', 'campaign', 'asr_cache.json'), encoding='utf-8'))
    back = os.path.join(ROOT, 'work', 'campaign', '_prefix_loudness', lang, level)
    out = {}
    for i, text in ids_text.items():
        bp = os.path.join(back, f'CNV_{i}.wav')
        if not os.path.exists(bp):
            continue
        h = hashlib.md5(open(bp, 'rb').read()).hexdigest()
        for tp in glob.glob(os.path.join(ROOT, 'work', 'campaign', 'takes', lang, level, f'{i}_*.wav')):
            if os.path.getsize(tp) == os.path.getsize(bp) and hashlib.md5(open(tp, 'rb').read()).hexdigest() == h:
                key = f'../campaign/takes/{lang}/{level}/{os.path.basename(tp)}|{os.path.getsize(tp)}'
                hyp = cache.get(key)
                if hyp is not None:
                    if lang == 'zh':          # compare by pinyin: Whisper writes traditional characters and homophones freely
                        from pypinyin import lazy_pinyin
                        a, b = lazy_pinyin(norm(text)), lazy_pinyin(norm(hyp))
                    else:
                        a, b = en_norm(text), en_norm(hyp)     # contractions expanded, spaces dropped (Future Tech = Futuretech)
                    out[i] = lev(a, b) / max(len(a), 1)
                    if hyps is not None:
                        hyps[(lang, i)] = hyp
                break
    return out


def main(level='A4'):
    t = next(x for x in c.tables() if x['level'] == level.upper())
    lines = {o['id']: o for o in t['lines']}
    res, ids = {}, {}

    def add(kind, i, note=''):
        ids.setdefault(kind, []).append(f'{i}{(" " + note) if note else ""}')

    # ---- per version
    for v in ('zh', 'intl'):
        rows = c.route(t, v)
        for r in rows:
            i = r['event'].replace('CNV_', '')
            o = lines.get(i) or next((x for x in t['lines'] if x.get('eva') == r['event']), None)
            if o and o.get('eva'):
                add(f'{v}: 原版播报（不配，用原版那条）', i)
                continue
            if not r['exists']:
                add(f'{v}: 漏配（有字幕没有音频）', i)
            if r['interim']:
                add(f'{v}: 用旧录音顶替（interim）', i)
            if not r['subtitle']:
                add(f'{v}: 没有字幕文本', i)
            want = c.SOURCE if v == 'zh' and c.localized(t, o) else c.voice_lang(t, o)
            if r['audio_lang'] != want and r['exists'] and not r['interim']:
                add(f'{v}: 音频语言和 ADR 0013 不符', i)
        res[v] = {'lines': len(rows)}

    # ---- speaker -> voice
    by_who = {}
    for o in t['lines']:
        by_who.setdefault(o['who'], set()).add(o.get('voice') or ('eva:' + o['eva'] if o.get('eva') else None))
    for who, vs in by_who.items():
        if len(vs - {None}) > 1 and not all(str(x).startswith('eva:') or x is None or x for x in vs):
            add('说话人对应多个音色', who)
        if None in vs:
            for o in t['lines']:
                if o['who'] == who and not o.get('voice') and not o.get('eva'):
                    add('台词表里没有音色也不是原版播报（永远不会被配）', o['id'], who)
    voice_users = {}
    for o in t['lines']:
        if o.get('voice'):
            voice_users.setdefault(o['voice'], set()).add(o['who'])
    for vid, ws in voice_users.items():
        if len(ws) > 1:
            add('一个音色被多个说话人共用', vid, '/'.join(sorted(ws)))

    # ---- level plan vs table
    pl = plan_lines(level)
    if pl is None:
        ids['策划案不存在，没比对'] = [level]
    else:
        tab = {norm(o['text']['zh']): o for o in t['lines']}
        used = set()
        for who, text in pl:
            o = tab.get(norm(text))
            if not o:
                add('策划案里的台词，台词表里没有（没有录音）', text[:24], who or '没写说话人')
                continue
            used.add(o['id'])
            if who is None:
                add('策划案里的台词没写说话人', o['id'])
            elif who != o['who']:
                add('策划案和台词表的说话人不同', o['id'], f'{who} vs {o["who"]}')
        for o in t['lines']:
            if o['id'] not in used:
                add('台词表里有、策划案没播的句子', o['id'], o['who'])

    # ---- delivered audio
    cer = {lang: asr_cer(t['level'], lang, {o['id']: o['text'][lang] for o in t['lines'] if o.get('text', {}).get(lang)})
           for lang in ('zh', 'en')}
    rate = {}
    for lang in ('zh', 'en'):
        d = c.delivered(t['level'], lang)
        mpath = os.path.join(d, 'manifest.json')
        if not os.path.exists(mpath):
            continue
        man = {e['event']: e for e in json.load(open(mpath, encoding='utf-8')) if 'event' in e}
        for ev, e in man.items():
            i = ev.replace('CNV_', '')
            o = lines.get(i)
            p = os.path.join(d, ev + '.wav')
            if not o:
                add(f'{lang}: 音频对应的句子已不在台词表（废音频）', i)
                continue
            if norm(e['text']) != norm(o['text'].get(lang, '')):
                add(f'{lang}: 过期音频（改字后没重配）', i)
            if not os.path.exists(p):
                add(f'{lang}: manifest 有、wav 不在', i)
                continue
            with wave.open(p) as w:
                sec = w.getnframes() / w.getframerate()
            if abs(sec - e['seconds']) > 0.05:
                add(f'{lang}: manifest 时长和 wav 不符', i)
            x = audio_io.load_mono(p, 48000)
            lufs, tp = L.measure_array(x, 48000)
            if lufs is not None and abs(lufs - L.TARGET_LUFS) > 1.5:
                add(f'{lang}: 响度偏离目标 > 1.5 LU', i, f'{lufs:.1f}')
            if tp > L.CEILING_DBTP + 0.05:
                add(f'{lang}: 真峰值超过 -1 dBTP', i, f'{tp:.1f}')
            a = np.abs(x)
            on = np.where(a > 10 ** (-45 / 20))[0]
            if len(on):
                head, tail = on[0] / 48000, (len(x) - on[-1]) / 48000
                if head > 0.6 or tail > 0.9:
                    add(f'{lang}: 开头/结尾静音过长', i, f'{head:.1f}s/{tail:.1f}s')
            n = len(re.sub(r'[\s，。！？、；：…—“”‘’"\'.,!?]', '', e['text'])) if lang == 'zh' else len(e['text'].split())
            rate.setdefault((lang, e['who']), []).append((i, n / max(sec, 0.1)))
            if lang == 'zh' and re.search(r'[0-9A-Za-z]', o['text']['zh']):
                add('中文台词里有数字或字母（要核对读法）', i)
            if cer[lang].get(i, 0) > 0.06:
                add(f'{lang}: 语音识别核对有出入（错误率>6%）', i, f'{cer[lang][i]:.2f}')
    for (lang, who), rows in rate.items():
        if len(rows) >= 4:
            med = float(np.median([r for _, r in rows]))
            for i, r in rows:
                if r > med * 1.35 or r < med * 0.65:
                    add(f'{lang}: 语速和同一角色的中位数差 35% 以上（语气/节奏要人听）', i, f'{who} {r:.1f} vs {med:.1f}')

    json.dump(ids, open(os.path.join(ROOT, 'work', 'campaign', f'audit_{level.upper()}.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    total = sum(len(v) for v in ids.values())
    print(f'{level}: {len(t["lines"])} 句，发现 {total} 条（{len(ids)} 类）')
    for k, v in sorted(ids.items()):
        print(f'  {len(v):3d}  {k}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'A4')
