"""Lines of our own campaign (RA3-CampaignLab docs/design/flow/<level>.md) -> a line table with stable ids, so a
rewrite of the script re-dubs only the lines it changed (docs/campaign_voice.md is the interface with the levels).

  python -I -X utf8 tools/campaign_lines.py sync [a4 s1 ...]   -> lines/campaign/<level>.json (every level by default);
                                                                 prints what is new, changed and gone
  python -I -X utf8 tools/campaign_lines.py status             -> per level: lines, who says them, what needs dubbing
  ix=third_party/index-tts/.venv/Scripts/python.exe  qw=third_party/qwen3-tts/.venv/Scripts/python.exe
  $ix -I -X utf8 tools/campaign_lines.py dub index [--takes 3] [--ids A4_004 ...] [--sample 3]
  $qw -I -X utf8 tools/campaign_lines.py dub qwen  [...]       -> work/campaign/takes/<level>/<id>_<text hash>_<k>.wav, the
                                                                 lines that need it of the characters on that route
  $qw -I -X utf8 tools/campaign_lines.py pick [--ids ...]      -> work/campaign/<level>/CNV_<id>.wav + manifest.json,
                                                                 done.json (the best take of each, as voice_design.Scorer)
  python -I -X utf8 tools/campaign_lines.py listen             -> work/campaign/listen.html (every dubbed line, to hear)
--sample N: only N lines per voice, spread over the levels (a few lines to hear a voice in its real script).

A line's id (A4_007) stays with it while its text is edited, moved within the level, or its speaker kept; a removed
line's id is retired, never given to another line. Its in-game event is CNV_<id> (CNV_A4_007).

播报 (the announcer) lines that read the same as a retail announcer line of the level's side (lines/eva_zh.json) are
played as that retail event and not dubbed: `eva` names it.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
FLOW = os.path.join(os.path.dirname(ROOT), 'RA3-CampaignLab', 'docs', 'design', 'flow')
TABLE = os.path.join(ROOT, 'lines', 'campaign')
PILOT = os.path.join(ROOT, 'work', 'voice_design', 'pilot.json')
WORK = os.path.join(ROOT, 'work', 'campaign')
DONE = os.path.join(WORK, 'done.json')     # {id: {text, voice}} of the audio made
ANNOUNCER = '播报'
EVA_PREFIX = {'盟军': 'Aeva_', '苏联': 'Seva_', '帝国': 'Ieva_'}
PUNCT = re.compile(r'[\s，。！？、；：…—“”‘’"\'.,!?]')
# a mapping in a list is named by its first key here (a segment by its name, an event by its moment ...)
LABELS = ('名', '时机', '原因')


def plan(level):
    import yaml
    with open(os.path.join(FLOW, f'{level}.md'), encoding='utf-8') as f:
        m = re.search(r'```yaml\n(.*?)```', f.read(), re.S)
    return yaml.safe_load(m.group(1))


def levels():
    return sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(FLOW, '*.md'))
                  if re.fullmatch(r'[asj]\d+', os.path.basename(p)[:-3]))


def spoken(node, where=''):
    """Every spoken line under node: (where, n, speaker, text), where = the path of names down to its 简报 / 台词
    list (段「会场」/事件「交还控制」/台词) and n its place in that list. Lines are one-key maps under 简报 or 台词."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ('简报', '台词') and isinstance(v, list):
                for n, item in enumerate(v):
                    if isinstance(item, dict) and len(item) == 1:
                        (who, text), = item.items()
                        yield f'{where}{k}', n, str(who), str(text)
            elif isinstance(v, (dict, list)):
                yield from spoken(v, f'{where}{k}/')
    elif isinstance(node, list):
        for i, v in enumerate(node):
            label = next((f'「{v[k]}」' for k in LABELS if isinstance(v, dict) and k in v), f'[{i}]')
            yield from spoken(v, f'{where[:-1]}{label}/')


def match(old, new):
    """old: the table's lines [{id, where, n, who, text}], new: [(where, n, who, text)] -> ids for new, in order (None:
    a new line). A new line keeps the id of the old one that has, in this order of preference: the same place, speaker
    and text; the same speaker and text anywhere (moved); the same place and speaker (its text was edited)."""
    free = {o['id']: o for o in old}
    ids = [None] * len(new)
    for keys in (('where', 'n', 'who', 'text'), ('who', 'text'), ('where', 'n', 'who')):
        for i, (where, n, who, text) in enumerate(new):
            if ids[i]:
                continue
            line = dict(where=where, n=n, who=who, text=text)
            hit = next((o for o in free.values() if all(o[k] == line[k] for k in keys)), None)
            if hit:
                ids[i] = hit['id']
                del free[hit['id']]
    return ids


def eva_lines(side):
    with open(os.path.join(ROOT, 'lines', 'eva_zh.json'), encoding='utf-8') as f:
        eva = json.load(f)
    prefix = EVA_PREFIX.get(side, '')
    return {PUNCT.sub('', v['zh']): k for k, v in eva.items() if k.startswith(prefix) and v.get('zh')}


def voices():
    """{cast key: voice id} from pilot.json, and {(cast key, side): voice id} for a voice of one side (播报)."""
    with open(PILOT, encoding='utf-8') as f:
        return {(c['cast'], c['side']) if c.get('side') else c['cast']: c['id']
                for c in json.load(f)['characters'] if c.get('cast')}


def sync(level):
    p = plan(level)
    tag = str(p['关']).upper()
    path = os.path.join(TABLE, f'{level}.json')
    table = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {'lines': [], 'retired': []}
    new = list(spoken(p))
    ids = match(table['lines'], new)
    used = [int(x.split('_')[-1]) for x in [o['id'] for o in table['lines']] + table['retired']]
    nxt = max(used, default=0) + 1
    eva, cast = eva_lines(p.get('阵营')), voices()
    before = {o['id']: o for o in table['lines']}
    lines = []
    for (where, n, who, text), lid in zip(new, ids):
        if lid is None:
            lid, nxt = f'{tag}_{nxt:03d}', nxt + 1
        line = dict(id=lid, where=where, n=n, who=who, text=text)
        if who == ANNOUNCER and PUNCT.sub('', text) in eva:
            line['eva'] = eva[PUNCT.sub('', text)]
        elif (who, p.get('阵营')) in cast or who in cast:
            line['voice'] = cast.get((who, p.get('阵营'))) or cast[who]
        lines.append(line)
    gone = sorted(set(before) - {o['id'] for o in lines})
    out = {'_note': f'{level} 的台词表（tools/campaign_lines.py sync 从 RA3-CampaignLab docs/design/flow/{level}.md 生成，'
                    '别手改）。id 跟着台词走，游戏里的事件名是 CNV_<id>；retired 里的 id 不再分配。',
           'level': tag, 'side': p.get('阵营'), 'lines': lines, 'retired': sorted(set(table['retired']) | set(gone))}
    os.makedirs(TABLE, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for o in lines:
        b = before.get(o['id'])
        if b is None:
            print(f'  新 {o["id"]} {o["who"]}: {o["text"]}')
        elif b['text'] != o['text'] or b['who'] != o['who']:
            print(f'  改 {o["id"]} {o["who"]}: {b["text"]} -> {o["text"]}')
    for g in gone:
        print(f'  删 {g} {before[g]["who"]}: {before[g]["text"]}')
    print(f'{level}: {len(lines)} 句 -> {path}')
    return out


def todo(table, done):
    """The lines of a table that need (re)dubbing: a voice, and no audio made for this text in this voice."""
    return [o for o in table['lines'] if o.get('voice') and done.get(o['id']) != {'text': o['text'], 'voice': o['voice']}]


def status():
    done = json.load(open(DONE, encoding='utf-8')) if os.path.exists(DONE) else {}
    for path in sorted(glob.glob(os.path.join(TABLE, '*.json'))):
        t = json.load(open(path, encoding='utf-8'))
        by = {}
        for o in t['lines']:
            by[o['who']] = by.get(o['who'], 0) + 1
        eva = sum(1 for o in t['lines'] if o.get('eva'))
        nobody = sorted({o['who'] for o in t['lines'] if not o.get('voice') and not o.get('eva')})
        print(f'{t["level"]}: {len(t["lines"])} 句（' + '、'.join(f'{k} {v}' for k, v in by.items()) + '）')
        print(f'  要配 {len(todo(t, done))} 句；播报用原版 {eva} 句' + (f'；还没有声线：{"、".join(nobody)}' if nobody else ''))


def tables():
    return [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(os.path.join(TABLE, '*.json')))]


def wanted(ids=None, sample=None):
    """[(level, line)] that need dubbing: those of `ids`, or with `sample` N per voice spread over the levels."""
    done = json.load(open(DONE, encoding='utf-8')) if os.path.exists(DONE) else {}
    out = [(t['level'], o) for t in tables() for o in todo(t, done)]
    if ids:
        out = [x for x in out if x[1]['id'] in ids]
    if sample:
        by = {}
        for x in out:
            by.setdefault(x[1]['voice'], []).append(x)
        out = [xs[round(i * (len(xs) - 1) / max(1, sample - 1))] for xs in by.values()
               for i in range(min(sample, len(xs)))]
    return out


def take_stem(level, o):
    h = hashlib.sha1(f'{o["voice"]}|{o["text"]}'.encode('utf-8')).hexdigest()[:6]
    return os.path.join(WORK, 'takes', level, f'{o["id"]}_{h}')


def dub(route, takes, ids=None, sample=None):
    import voice_design as vd
    chars, sel = {c['id']: c for c in vd.pilot()}, vd.chosen()
    jobs = [(f'{take_stem(lv, o)}_{k}.wav', vd.BASE_SEED + k, chars[o['voice']], vd.ref_path(o['voice'], sel[o['voice']]),
             o['text'])
            for lv, o in wanted(ids, sample) if o['voice'] in sel and chars[o['voice']].get('route', 'index') == route
            for k in range(takes)]
    missing = sorted({o['voice'] for _, o in wanted(ids, sample) if o['voice'] not in sel})
    if missing:
        print('no voice chosen yet, skipped:', ', '.join(missing))
    print(f'{len(jobs)} takes on {route}', flush=True)
    getattr(vd, 'clone' if route == 'qwen' else 'index')(takes, jobs)


def pick(ids=None, sample=None):
    import shutil
    import soundfile as sf
    import voice_design as vd
    sc = vd.Scorer(os.path.join(WORK, 'asr_cache.json'))
    sel = vd.chosen()
    done = json.load(open(DONE, encoding='utf-8')) if os.path.exists(DONE) else {}
    hz = {}
    for lv, o in wanted(ids, sample):
        paths = sorted(glob.glob(take_stem(lv, o) + '_*.wav'))
        if not paths or o['voice'] not in sel:
            continue
        if o['voice'] not in hz:
            hz[o['voice']] = sc.ref_hz(vd.ref_path(o['voice'], sel[o['voice']]))
        best = sc.best(paths, o['text'], hz[o['voice']])
        if not best:
            print(f'{o["id"]}: no usable take', flush=True)
            continue
        dst = os.path.join(WORK, lv, f'CNV_{o["id"]}.wav')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(best[1], dst)
        done[o['id']] = {'text': o['text'], 'voice': o['voice']}
        print(f'{o["id"]} {os.path.basename(best[1])} cer={best[2]:.2f}', flush=True)
    sc.save()
    json.dump(done, open(DONE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for t in tables():                  # each level's manifest: every line that can be played now
        man = []
        for o in current(t, done):
            if o.get('eva'):
                man.append({'eva': o['eva'], 'who': o['who'], 'text': o['text']})
            else:
                man.append({'event': f'CNV_{o["id"]}', 'who': o['who'], 'text': o['text'],
                            'seconds': round(sf.info(os.path.join(WORK, t['level'], f'CNV_{o["id"]}.wav')).duration, 2)})
        if man:
            json.dump(man, open(os.path.join(WORK, t['level'], 'manifest.json'), 'w', encoding='utf-8'),
                      ensure_ascii=False, indent=1)


def current(t, done):
    """The lines of a table with audio for their text and voice now, or played as a retail announcer line."""
    return [o for o in t['lines'] if o.get('eva') or (o.get('voice') and done.get(o['id']) == {'text': o['text'], 'voice': o['voice']})]


def listen():
    """work/campaign/listen.html: every dubbed line of every level, to hear (mp3s next to it)."""
    import html
    import choose_takes
    import voice_design as vd
    choose_takes.OUT = WORK
    names = {c['id']: c['name'] for c in vd.pilot()}
    done = json.load(open(DONE, encoding='utf-8')) if os.path.exists(DONE) else {}
    rows = []
    for t in tables():
        for o in current(t, done):
            if o.get('eva'):
                continue
            src = choose_takes.mp3(f'CNV_{o["id"]}.mp3', os.path.join(WORK, t['level'], f'CNV_{o["id"]}.wav'))
            rows.append(f'<tr><td>{html.escape(names[o["voice"]])}</td><td class=zh>{html.escape(o["text"])}</td>'
                        f'<td><audio controls preload=none src="{src}"></audio></td>'
                        f'<td class=mut>{o["id"]} · {html.escape(o["where"])}</td></tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>自制战役配音</title>{vd.STYLE}<h1>自制战役台词试听（{len(rows)} 句）</h1>'
           '<p>台词取自关卡线的流程剧本（还没定稿），每句配三遍、自动挑出读得最准的一遍。听人设和语速对不对。</p>'
           f'<table>{"".join(rows)}</table>')
    open(os.path.join(WORK, 'listen.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(WORK, 'listen.html'))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('sync').add_argument('levels', nargs='*')
    sub.add_parser('status')
    sub.add_parser('listen')
    for name in ('dub', 'pick'):
        p = sub.add_parser(name)
        if name == 'dub':
            p.add_argument('route', choices=('index', 'qwen'))
            p.add_argument('--takes', type=int, default=3)
        p.add_argument('--ids', nargs='*')
        p.add_argument('--sample', type=int)
    args = ap.parse_args()
    if args.cmd == 'sync':
        for lv in args.levels or levels():
            sync(lv)
    elif args.cmd == 'dub':
        dub(args.route, args.takes, args.ids, args.sample)
    elif args.cmd == 'pick':
        pick(args.ids, args.sample)
    elif args.cmd == 'listen':
        listen()
    else:
        status()


if __name__ == '__main__':
    main()
