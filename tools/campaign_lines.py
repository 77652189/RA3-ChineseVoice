"""Lines of our own campaign (RA3-CampaignLab docs/design/flow/<level>.md) -> a line table with stable ids, so a
rewrite of the script re-dubs only the lines it changed (docs/campaign_voice.md is the interface with the levels).

  python -I -X utf8 tools/campaign_lines.py sync [a4 s1 ...]   -> lines/campaign/<level>.json (every level by default);
                                                                 prints what is new, changed and gone
  python -I -X utf8 tools/campaign_lines.py route A4 [--version zh|intl] -> json: the recording each line plays in a version
  python -I -X utf8 tools/campaign_lines.py translate en file.json -> text.en of the lines {id: text} in the json
  python -I -X utf8 tools/campaign_lines.py status [--lang zh] -> per level: lines, who says them, what needs dubbing
  ix=third_party/index-tts/.venv/Scripts/python.exe  qw=third_party/qwen3-tts/.venv/Scripts/python.exe
  $ix -I -X utf8 tools/campaign_lines.py dub index [--takes 3] [--ids A4_004 ...] [--sample 3] [--lang zh]
  $qw -I -X utf8 tools/campaign_lines.py dub qwen  [...]       -> work/campaign/takes/<lang>/<level>/<id>_<hash>_<k>.wav,
                                                                 the lines that need it of the characters on that route
  python -I -X utf8 tools/campaign_lines.py pick [--ids ...]   -> work/campaign/<lang>/<level>/CNV_<id>.wav + manifest.json,
                                                                 done.json (the best take of each, as voice_design.Scorer)
  python -I -X utf8 tools/campaign_lines.py listen [--lang zh] -> work/campaign/<lang>/listen.html (every dubbed line)
--sample N: only N lines per voice, spread over the levels (a few lines to hear a voice in its real script).

A line's id (A4_007) stays with it while its text is edited, moved within the level, or its speaker kept; a removed
line's id is retired, never given to another line. Its in-game event is CNV_<id> (CNV_A4_007), the same in every
language: a line holds its text per language (text: {zh: ...}), and its audio is made, kept and shipped per language
(an English version would be a patch pack of its own, 总控 2026-10-29). The flow scripts are Chinese; a line's other
languages are dropped when its Chinese text changes (they were translated from the old one).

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
DONE = os.path.join(WORK, 'done.json')     # {lang: {id: {text, voice}}} of the audio made
SOURCE = 'zh'                               # the language of the flow scripts
ANNOUNCER = '播报'
# a role's native language by faction (ADR 0013, 用户 2026-11-01): the story roles speak it in both versions
FACTION_LANG = {'盟军': 'en', '未来科技': 'en', '苏联': 'ru', '帝国': 'ja'}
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
    for o in table['lines']:            # tables written before the language column (2026-10-29)
        if isinstance(o['text'], str):
            o['text'] = {SOURCE: o['text']}
    new = list(spoken(p))
    ids = match([{**o, 'text': o['text'][SOURCE]} for o in table['lines']], new)
    used = [int(x.split('_')[-1]) for x in [o['id'] for o in table['lines']] + table['retired']]
    nxt = max(used, default=0) + 1
    eva, cast = eva_lines(p.get('阵营')), voices()
    before = {o['id']: o for o in table['lines']}
    lines = []
    for (where, n, who, text), lid in zip(new, ids):
        if lid is None:
            lid, nxt = f'{tag}_{nxt:03d}', nxt + 1
        old = before.get(lid)
        texts = dict(old['text']) if old and old['text'][SOURCE] == text else {}
        texts[SOURCE] = text
        line = dict(id=lid, where=where, n=n, who=who, text=texts)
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
        b, s = before.get(o['id']), o['text'][SOURCE]
        if b is None:
            print(f'  新 {o["id"]} {o["who"]}: {s}')
        elif b['text'][SOURCE] != s or b['who'] != o['who']:
            print(f'  改 {o["id"]} {o["who"]}: {b["text"][SOURCE]} -> {s}'
                  + (f'（{"、".join(sorted(set(b["text"]) - {SOURCE}))} 要重译）' if set(b['text']) - {SOURCE} else ''))
    for g in gone:
        print(f'  删 {g} {before[g]["who"]}: {before[g]["text"][SOURCE]}')
    print(f'{level}: {len(lines)} 句 -> {path}')
    return out


def translate(lang, path):
    """Put the translations of {line id: text} (a json file) into the tables as text[lang]; an id no table has, or the
    source language, is refused. The Chinese text is never touched (a changed one drops the translations at sync)."""
    if lang == SOURCE:
        sys.exit(f'{SOURCE} is the source of every translation, edit the flow script')
    with open(path, encoding='utf-8') as f:
        given = json.load(f)
    for p in sorted(glob.glob(os.path.join(TABLE, '*.json'))):
        t = json.load(open(p, encoding='utf-8'))
        hit = [o for o in t['lines'] if o['id'] in given]
        for o in hit:
            if isinstance(o['text'], str):
                o['text'] = {SOURCE: o['text']}
            o['text'][lang] = given.pop(o['id'])
        if hit:
            with open(p, 'w', encoding='utf-8') as f:
                json.dump(t, f, ensure_ascii=False, indent=1)
            print(f'{t["level"]}: {len(hit)} lines get text.{lang}')
    if given:
        sys.exit('no such line: ' + ', '.join(sorted(given)))


def load_done():
    return json.load(open(DONE, encoding='utf-8')) if os.path.exists(DONE) else {}


ACCENT = os.path.join(os.path.dirname(PILOT), 'accent.json')


def accent_refs():
    """{voice id: speaker reference wav, relative to work/voice_design} for the voices that speak with a trace of
    their nation's accent (tools/accent_levels.py: the Mandarin reference with part of a native-language sentence
    after it; its spk_<level>.wav). A voice not listed uses the reference the user picked."""
    return json.load(open(ACCENT, encoding='utf-8')) if os.path.exists(ACCENT) else {}


def voice_ref(voice, sel):
    import voice_design as vd
    ref = accent_refs().get(voice)
    return os.path.join(vd.OUT, ref) if ref else vd.ref_path(voice, sel[voice])


def cast_factions():
    """{role key: faction} from the 阵营 column of the flow scripts' cast table (cast.md)."""
    out = {}
    with open(os.path.join(FLOW, 'cast.md'), encoding='utf-8') as f:
        for ln in f:
            c = [x.strip() for x in ln.strip().strip('|').split('|')]
            if ln.startswith('|') and len(c) >= 3 and c[2] in FACTION_LANG:
                out.setdefault(c[0], c[2])
    return out


def intel_officers():
    """The role keys whose 身份 in cast.md is 情报官 (沃斯、卡佳、千岁): they are dubbed in zh too."""
    out = set()
    with open(os.path.join(FLOW, 'cast.md'), encoding='utf-8') as f:
        for ln in f:
            c = [x.strip() for x in ln.strip().strip('|').split('|')]
            if ln.startswith('|') and len(c) >= 4 and c[3] == '情报官':
                out.add(c[0])
    return out


def voice_lang(t, o):
    """The native language of a line: its own `voice_lang`, else its speaker's faction, else (announcer, unit voices)
    the side the level is played from."""
    return o.get('voice_lang') or FACTION_LANG.get(cast_factions().get(o.get('who')) or t.get('side'))


def localized(t, o):
    """Is the line one of the three kinds that also get a Chinese recording (ADR 0013): the announcer, an intelligence
    officer, a new unit's voice? The story roles' dialogue is recorded once, in their native language, for both versions."""
    return o.get('who') == ANNOUNCER or bool(t.get('unit')) or o.get('who') in intel_officers()


def dub_langs(t, o):
    """The languages this line has to be recorded in."""
    return [SOURCE, voice_lang(t, o)] if localized(t, o) else [voice_lang(t, o)]


def spoken_in(t, o, lang):
    """Does `lang`'s audio contain this line?"""
    return lang in dub_langs(t, o)


def route(t, version):
    """Which recording each line of a level plays in a version of the game ('zh': Chinese subtitles, 'intl': English
    subtitles; ADR 0013). [{event, who, audio_lang, wav, exists, interim, subtitle_lang, subtitle}], in table order. A
    story role's line is its native recording in both versions; the announcer, the intelligence officers and a new unit's
    voice are zh in the Chinese version and native in the international one. In the Chinese version a role line without
    a native recording yet plays its zh recording from before ADR 0013 (`interim`, the A4 playtest), if there is one.
    A retail announcer line (`eva`) has no wav: the event is the retail one."""
    sub = SOURCE if version == 'zh' else 'en'
    out = []
    for o in t['lines']:
        row = dict(event=f'CNV_{o["id"]}', who=o['who'], subtitle_lang=sub, subtitle=o['text'].get(sub, ''))
        if o.get('eva'):
            out.append({**row, 'event': o['eva'], 'audio_lang': None, 'wav': None, 'exists': True, 'interim': False})
            continue
        want = SOURCE if version == 'zh' and localized(t, o) else voice_lang(t, o)
        for lang in [want] + ([SOURCE] if version == 'zh' and want != SOURCE else []):
            wav = os.path.join(delivered(t['level'], lang), f'CNV_{o["id"]}.wav')
            if os.path.exists(wav) or lang == want:
                row.update(audio_lang=lang, wav=wav, exists=os.path.exists(wav), interim=lang != want)
                if row['exists']:
                    break
        out.append(row)
    return out


def translate(lang, path):
    """Put the translations of {line id: text} (a json file) into the tables as text[lang]; an id no table has, or the
    source language, is refused. The Chinese text is never touched (a changed one drops the translations at sync)."""
    if lang == SOURCE:
        sys.exit(f'{SOURCE} is the source of every translation, edit the flow script')
    with open(path, encoding='utf-8') as f:
        given = json.load(f)
    for p in sorted(glob.glob(os.path.join(TABLE, '*.json'))):
        t = json.load(open(p, encoding='utf-8'))
        hit = [o for o in t['lines'] if o['id'] in given]
        for o in hit:
            if isinstance(o['text'], str):
                o['text'] = {SOURCE: o['text']}
            o['text'][lang] = given.pop(o['id'])
        if hit:
            with open(p, 'w', encoding='utf-8') as f:
                json.dump(t, f, ensure_ascii=False, indent=1)
            print(f'{t["level"]}: {len(hit)} lines get text.{lang}')
    if given:
        sys.exit('no such line: ' + ', '.join(sorted(given)))


def load_done():
    return json.load(open(DONE, encoding='utf-8')) if os.path.exists(DONE) else {}


ACCENT = os.path.join(os.path.dirname(PILOT), 'accent.json')


def accent_refs():
    """{voice id: speaker reference wav, relative to work/voice_design} for the voices that speak with a trace of
    their nation's accent (tools/accent_levels.py: the Mandarin reference with part of a native-language sentence
    after it; its spk_<level>.wav). A voice not listed uses the reference the user picked."""
    return json.load(open(ACCENT, encoding='utf-8')) if os.path.exists(ACCENT) else {}


def voice_ref(voice, sel):
    import voice_design as vd
    ref = accent_refs().get(voice)
    return os.path.join(vd.OUT, ref) if ref else vd.ref_path(voice, sel[voice])


def cast_factions():
    """{role key: faction} from the 阵营 column of the flow scripts' cast table (cast.md)."""
    out = {}
    with open(os.path.join(FLOW, 'cast.md'), encoding='utf-8') as f:
        for ln in f:
            c = [x.strip() for x in ln.strip().strip('|').split('|')]
            if ln.startswith('|') and len(c) >= 3 and c[2] in FACTION_LANG:
                out.setdefault(c[0], c[2])
    return out


def intel_officers():
    """The role keys whose 身份 in cast.md is 情报官 (沃斯、卡佳、千岁): they are dubbed in zh too."""
    out = set()
    with open(os.path.join(FLOW, 'cast.md'), encoding='utf-8') as f:
        for ln in f:
            c = [x.strip() for x in ln.strip().strip('|').split('|')]
            if ln.startswith('|') and len(c) >= 4 and c[3] == '情报官':
                out.add(c[0])
    return out


def voice_lang(t, o):
    """The native language of a line: its own `voice_lang`, else its speaker's faction, else (announcer, unit voices)
    the side the level is played from."""
    return o.get('voice_lang') or FACTION_LANG.get(cast_factions().get(o.get('who')) or t.get('side'))


def localized(t, o):
    """Is the line one of the three kinds that also get a Chinese recording (ADR 0013): the announcer, an intelligence
    officer, a new unit's voice? The story roles' dialogue is recorded once, in their native language, for both versions."""
    return o.get('who') == ANNOUNCER or bool(t.get('unit')) or o.get('who') in intel_officers()


def dub_langs(t, o):
    """The languages this line has to be recorded in."""
    return [SOURCE, voice_lang(t, o)] if localized(t, o) else [voice_lang(t, o)]


def spoken_in(t, o, lang):
    """Does `lang`'s audio contain this line?"""
    return lang in dub_langs(t, o)


def version_lang(t, o, version, delivered_langs=()):
    """The language of the recording a version of the game plays for this line. version: 'zh' (Chinese subtitles) or
    'intl' (English subtitles). A story role's line is its native recording in both; localized lines are zh in the
    Chinese version and native in the international one. A role line not recorded in its native language yet falls back
    to its zh recording of before ADR 0013 (kept for the A4 playtest), if there is one: `delivered_langs`."""
    native = voice_lang(t, o)
    if version == 'zh' and localized(t, o):
        return SOURCE
    if native in delivered_langs or SOURCE not in delivered_langs:
        return native
    return SOURCE


def voice_tag(o, lang=SOURCE):
    """The voice as the audio record keeps it: changing a voice's accent reference (zh) or its picked reference of
    another language dubs its lines again."""
    if lang != SOURCE:
        import voice_lang
        k = voice_lang.selected(lang).get(o.get('voice'))
        return f'{o["voice"]}@{lang}{k}' if k is not None else o.get('voice')
    ref = accent_refs().get(o.get('voice'))
    return f'{o["voice"]}@{ref}' if ref else o.get('voice')


def made(o, lang):
    """The audio record a line's text and voice in `lang` would have."""
    return {'text': o['text'].get(lang), 'voice': voice_tag(o, lang)}


def todo(table, done, lang=SOURCE):
    """The lines of a table that need (re)dubbing in `lang`: a voice, a text in that language, and no audio made for
    this text in this voice. done: {lang: {id: {text, voice}}}."""
    have = done.get(lang, {})
    return [o for o in table['lines'] if o.get('voice') and spoken_in(table, o, lang) and o['text'].get(lang)
            and have.get(o['id']) != made(o, lang)]


def status(lang=SOURCE):
    done = load_done()
    for t in tables():
        by = {}
        for o in t['lines']:
            by[o['who']] = by.get(o['who'], 0) + 1
        eva = sum(1 for o in t['lines'] if o.get('eva'))
        nobody = sorted({o['who'] for o in t['lines'] if not o.get('voice') and not o.get('eva')})
        untranslated = sum(1 for o in t['lines'] if spoken_in(t, o, lang) and not o['text'].get(lang))
        print(f'{t["level"]}: {len(t["lines"])} 句（' + '、'.join(f'{k} {v}' for k, v in by.items()) + '）')
        print(f'  [{lang}] 要配 {len(todo(t, done, lang))} 句；播报用原版 {eva} 句'
              + (f'；没有这种语言的文本 {untranslated} 句' if untranslated else '')
              + (f'；还没有声线：{"、".join(nobody)}' if nobody else ''))


def tables():
    out = [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(os.path.join(TABLE, '*.json')))]
    for t in out:
        for o in t['lines']:
            if isinstance(o['text'], str):  # tables written before the language column (2026-10-29)
                o['text'] = {SOURCE: o['text']}
    return out


def wanted(ids=None, sample=None, lang=SOURCE):
    """[(level, line)] that need dubbing: those of `ids`, or with `sample` N per voice spread over the levels."""
    done = load_done()
    out = [(t['level'], o) for t in tables() for o in todo(t, done, lang)]
    if ids:
        out = [x for x in out if x[1]['id'] in ids]
    if sample:
        by = {}
        for x in out:
            by.setdefault(x[1]['voice'], []).append(x)
        out = [xs[round(i * (len(xs) - 1) / max(1, sample - 1))] for xs in by.values()
               for i in range(min(sample, len(xs)))]
    return out


def take_stem(level, o, lang):
    h = hashlib.sha1(f'{voice_tag(o, lang)}|{o["text"][lang]}'.encode('utf-8')).hexdigest()[:6]
    return os.path.join(WORK, 'takes', lang, level, f'{o["id"]}_{h}')


def delivered(level, lang):
    return os.path.join(WORK, lang, level)


def need_own_voices(lang):
    if lang != SOURCE:
        import voice_lang
        if not voice_lang.selected(lang):
            sys.exit(f'{lang}: no voice picked yet (work/voice_design/chosen_{lang}.json, docs/campaign_voice.md 7.5); '
                     'the zh references would dub it with the wrong voices')


def lang_voices(lang):
    """({voice id: character}, {voice id: picked reference}) of a dub language, and its Qwen3 language name."""
    import voice_design as vd
    if lang == SOURCE:
        return {c['id']: c for c in vd.pilot()}, vd.chosen(), 'Chinese'
    import voice_lang
    sel = voice_lang.selected(lang)
    return {cid: voice_lang.character(lang, cid, k) for cid, k in sel.items()}, sel, voice_lang.LANGS[lang]['qwen']


def lang_ref(lang, voice, sel):
    if lang == SOURCE:
        return voice_ref(voice, sel)
    import voice_lang
    return voice_lang.ref_wav(lang, voice, sel[voice])


def dub(route, takes, ids=None, sample=None, lang=SOURCE):
    need_own_voices(lang)
    import voice_design as vd
    chars, sel, qwen_lang = lang_voices(lang)
    todo_ = wanted(ids, sample, lang)
    jobs = [(f'{take_stem(lv, o, lang)}_{k}.wav', vd.BASE_SEED + k, chars[o['voice']],
             lang_ref(lang, o['voice'], sel), o['text'][lang])
            for lv, o in todo_ if o['voice'] in sel and chars[o['voice']].get('route', 'index') == route
            for k in range(takes)]
    missing = sorted({o['voice'] for _, o in todo_ if o['voice'] not in sel})
    if missing:
        print('no voice chosen yet, skipped:', ', '.join(missing))
    print(f'{len(jobs)} takes on {route}', flush=True)
    if route == 'qwen':
        vd.clone(takes, jobs, qwen_lang)
    else:
        vd.index(takes, jobs, lang)


def pick(ids=None, sample=None, lang=SOURCE):
    need_own_voices(lang)
    import shutil
    import wave
    import voice_design as vd
    import loudness
    sc = vd.Scorer(os.path.join(WORK, 'asr_cache.json'))   # needs pypinyin: the system python, not the model venvs
    _, sel, _ = lang_voices(lang)
    done = load_done()
    have = done.setdefault(lang, {})
    hz = {}
    for lv, o in wanted(ids, sample, lang):
        paths = sorted(glob.glob(take_stem(lv, o, lang) + '_*.wav'))
        if not paths or o['voice'] not in sel:
            continue
        if o['voice'] not in hz:
            hz[o['voice']] = sc.ref_hz(lang_ref(lang, o['voice'], sel) if lang != SOURCE else vd.ref_path(o['voice'], sel[o['voice']]))
        best = sc.best(paths, o['text'][lang], hz[o['voice']], lang)
        if not best:
            print(f'{o["id"]}: no usable take', flush=True)
            continue
        dst = os.path.join(delivered(lv, lang), f'CNV_{o["id"]}.wav')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(best[1], dst)
        loudness.normalize_file(dst)    # every delivered line is brought to the same loudness (docs/campaign_voice.md section 8)
        have[o['id']] = made(o, lang)
        print(f'{o["id"]} {os.path.basename(best[1])} cer={best[2]:.2f}', flush=True)
    sc.save()
    json.dump(done, open(DONE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for t in tables():                  # each level's manifest: every line that can be played now
        man = []
        for o in current(t, done, lang):
            if o.get('eva'):
                man.append({'eva': o['eva'], 'who': o['who'], 'text': o['text'].get(lang, '')})
            else:
                with wave.open(os.path.join(delivered(t['level'], lang), f'CNV_{o["id"]}.wav')) as w:
                    seconds = round(w.getnframes() / w.getframerate(), 2)
                e = {'event': f'CNV_{o["id"]}', 'who': o['who'], 'text': o['text'][lang], 'seconds': seconds,
                     'voice_lang': lang}
                if t.get('unit'):       # a unit's voice: the lines of one kind are the sounds of one event
                    e['group'] = unit_event(t['unit'], o['where'])
                man.append(e)
        if man:
            os.makedirs(delivered(t['level'], lang), exist_ok=True)
            json.dump(man, open(os.path.join(delivered(t['level'], lang), 'manifest.json'), 'w', encoding='utf-8'),
                      ensure_ascii=False, indent=1)


def unit_event(unit, kind):
    """The event a unit's voice lines of one kind share: CNV_IceEngineer + voiceSelect -> CNV_IceEngineer_VoiceSelect,
    + iceWall -> CNV_IceEngineer_VoiceIceWall."""
    kind = kind[0].upper() + kind[1:]
    return f'{unit}_{kind if kind.startswith("Voice") else "Voice" + kind}'


def current(t, done, lang=SOURCE):
    """The lines of a table with audio in `lang` for their text and voice now, or played as a retail announcer line."""
    have = done.get(lang, {})
    return [o for o in t['lines'] if (o.get('eva') and lang == SOURCE) or (o.get('voice') and o['text'].get(lang)
                                                                         and (spoken_in(t, o, lang) or lang == SOURCE)
                                                                         and have.get(o['id']) == made(o, lang))]


def listen(lang=SOURCE):
    """work/campaign/<lang>/listen.html: every dubbed line of every level, to hear (mp3s next to it)."""
    import html
    import choose_takes
    import voice_design as vd
    out = os.path.join(WORK, lang)
    choose_takes.OUT = out
    names = {c['id']: c['name'] for c in vd.pilot()}
    done = load_done()
    rows = []
    for t in tables():
        for o in current(t, done, lang):
            if o.get('eva'):
                continue
            src = choose_takes.mp3(f'CNV_{o["id"]}.mp3', os.path.join(delivered(t['level'], lang), f'CNV_{o["id"]}.wav'))
            rows.append(f'<tr><td>{html.escape(names[o["voice"]])}</td><td class=zh>{html.escape(o["text"][lang])}</td>'
                        f'<td><audio controls preload=none src="{src}"></audio></td>'
                        f'<td class=mut>{o["id"]} · {html.escape(o["where"])}</td></tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>自制战役配音</title>{vd.STYLE}<h1>自制战役台词试听（{len(rows)} 句）</h1>'
           '<p>台词取自关卡线的流程剧本，每句配三遍、自动挑出读得最准的一遍。听人设和语速对不对。</p>'
           f'<table>{"".join(rows)}</table>')
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'listen.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(out, 'listen.html'))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('sync').add_argument('levels', nargs='*')
    p = sub.add_parser('route')
    p.add_argument('level')
    p.add_argument('--version', choices=('zh', 'intl'), default='zh')
    p = sub.add_parser('translate')
    p.add_argument('lang')
    p.add_argument('file')
    for name in ('status', 'listen', 'dub', 'pick'):
        p = sub.add_parser(name)
        p.add_argument('--lang', default=SOURCE)
        if name == 'dub':
            p.add_argument('route', choices=('index', 'qwen'))
            p.add_argument('--takes', type=int, default=3)
        if name in ('dub', 'pick'):
            p.add_argument('--ids', nargs='*')
            p.add_argument('--sample', type=int)
    args = ap.parse_args()
    if args.cmd == 'sync':
        for lv in args.levels or levels():
            sync(lv)
    elif args.cmd == 'route':
        t = next(t for t in tables() if t['level'] == args.level.upper())
        rows = route(t, args.version)
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        print(f'{len(rows)} lines, {sum(1 for r in rows if not r["exists"])} without a recording yet, '
              f'{sum(1 for r in rows if r["interim"] and r["exists"])} on the old zh recording', file=sys.stderr)
    elif args.cmd == 'translate':
        translate(args.lang, args.file)
    elif args.cmd == 'dub':
        dub(args.route, args.takes, args.ids, args.sample, args.lang)
    elif args.cmd == 'pick':
        pick(args.ids, args.sample, args.lang)
    elif args.cmd == 'listen':
        listen(args.lang)
    else:
        status(args.lang)


if __name__ == '__main__':
    main()
