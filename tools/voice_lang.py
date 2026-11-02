"""Voices of the other dub languages of the campaign (docs/campaign_voice.md 7.5): each language has its own reference
voices, made by VoiceDesign from a description of the character in that language (no recording of anyone), and picked by
a person on a page. The Chinese voice of the character, speaking the language, is offered next to them.

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/voice_lang.py design en [--takes 4] [--ids allied_intel ...]  -> work/voice_design/en/<id>/ref_<k>.wav
  $ix -I -X utf8 tools/voice_lang.py trial en index                -> <id>/trial/index_<k>_<line>.wav: every candidate (ref_0..3
  $qw -I -X utf8 tools/voice_lang.py trial en qwen                    and "zh", the Chinese voice) dubbing two lines of the
                                                                     character, on IndexTTS2 / on Qwen3-TTS Base
  python -I -X utf8 tools/voice_lang.py page en                    -> work/voice_design/en/index.html (the person picks)
  python -I -X utf8 tools/voice_lang.py choose en allied_intel=2:index ...  -> chosen_en.json (id: 2 | zh), route_en.json

The pick is read by tools/campaign_lines.py (`dub --lang en`).
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import voice_design as vd  # noqa: E402

CANDIDATES = ('0', '1', '2', '3', 'zh')
# per language: Qwen3's name for it, and per character the sentence its reference says, two wordings of the description
# (candidate k uses wording k % 2: which of the two makes the better voice is part of the pick) and the lines (ids of
# lines/campaign/*.json) it dubs in the trial.
LANGS = {
    'en': dict(
        qwen='English', label='英语',
        chars={
            'allied_commander': dict(
                ref='Commander, Hokkaido has impounded a batch of clones Shimada left behind. '
                    'You get the convoy to the port. Stick to the plan.',
                instruct=['A man in his fifties, an American army general. Deep, gravelly, authoritative voice; short, clipped, '
                          'forceful delivery, a man who gives orders. American accent, measured pace.',
                          'An older American commander, around fifty-five, low and slightly husky. Speaks slowly and flatly, '
                          'no wasted words, like a man used to being obeyed.'],
                lines=['A4_001', 'A4_073']),
            'allied_intel': dict(
                ref="One more thing. The Imperial remnants don't trust us, and they trust whoever collects the cargo even "
                    "less. An ice wall can seal a gate, but ice melts.",
                instruct=['A woman around thirty, a British Allied intelligence officer. Bright, crisp, quick voice; dry, '
                          'matter-of-fact delivery with a touch of understated sarcasm. Light British accent.',
                          'A young British woman, clear and brisk, deadpan. Plays things down as they get worse, slightly ironic.'],
                lines=['A4_020', 'A4_085']),
            'ft_security': dict(
                ref="Road's blocked? My ship doesn't wait, little Commander. I used the peacekeepers' old rulebook long "
                    "before you did.",
                instruct=['An American man around forty, a former army officer, now head of security at a big corporation. '
                          'Low, slightly raspy voice, unhurried and condescending, like lecturing a green recruit.',
                          'A gruff American man in his forties with a lazy drawl, contemptuous; talks about money and contracts '
                          'as if everything has a price.'],
                lines=['A4_023', 'A4_049']),
            'allied_eva': dict(
                ref='Ice wall in place. Enemy forces massing. Convoy departing shortly.',
                instruct=['The battlefield AI announcer of the Allied forces, a female voice; calm, crisp, emotionless and '
                          'precise, like a computer system. Standard American accent.',
                          'A synthetic female military computer voice, neutral and clear, evenly paced, without emotion.'],
                lines=['A4_014', 'A4_026']),
            'ice_engineer': dict(
                ref="Ice Engineer, standing by. Where to freeze? Timer's set, don't keep the ice waiting.",
                instruct=['An American army technician around thirty. Calm, few words, unhurried, dry humour, like an engineer '
                          'always counting seconds in his head.',
                          'A young American engineer, relaxed and deadpan, a little wry, speaks quietly and precisely.'],
                lines=['ICEENG_009', 'ICEENG_015']),
        }),
    # 2026-11-01: no level needs them yet, so a few lines of S1 (Belezin, Katya) and J7 (Chitose, the announcer) are the trial
    'ru': dict(
        qwen='Russian', label='俄语',
        chars={
            'soviet_leader': dict(
                ref='Товарищи, это наш новый командир. Советский Союз проиграл войну, но не потерял своих людей.',
                instruct=['A Russian man around sixty, leader of an underground resistance. Hoarse, deep voice, like addressing '
                          'a crowd in a square, passionate and rousing. Native Russian speaker.',
                          'An old Soviet commander, deep and gravelly, slow and heavy; speaks like a man who lost a war and '
                          'will not lose his people. Native Russian speaker.'],
                lines=['S1_001', 'S1_002', 'J7_030']),
            'soviet_intel': dict(
                ref='Командир колонны — фон Штайн, самый холодный человек в оккупационной армии. Колонна идёт через озеро '
                    'завтра в полдень.',
                instruct=['A Russian woman in her early twenties, an intelligence officer of an underground resistance. Clear '
                          'voice, plain and direct, quick, capable and a little wary. Native Russian speaker.',
                          'A young Russian woman, brisk and practical, slightly tense; speaks fast and to the point. Native '
                          'Russian speaker.'],
                lines=['S1_004', 'S1_015', 'S1_009']),
        }),
    'ja': dict(
        qwen='Japanese', label='日语',
        chars={
            'japan_intel': dict(
                ref='指揮官、黒田将軍の件のあと、命令は太子殿下から直接届きます。まず折り鶴を一周させて、どの谷の守りが一番薄いか確かめましょう。',
                instruct=['A Japanese woman in her twenties, an Imperial army intelligence officer. Soft, clear voice, polite and '
                          'respectful, crisp and precise when reporting. Native Japanese speaker.',
                          'A young Japanese woman, formal and courteous, calm and exact, with the occasional dry remark. Native '
                          'Japanese speaker.'],
                lines=['J7_001', 'J7_008', 'J7_035']),
            'empire_eva': dict(
                ref='増援部隊が到着しました。発射カウントダウン、残り半分です。敵の衛星が発射されました。',
                instruct=['The battlefield AI announcer of the Empire of the Rising Sun, a female voice; calm, crisp, polite and '
                          'emotionless, like a computer system. Native Japanese speaker.',
                          'A synthetic female voice, neutral and courteous, evenly paced. Native Japanese speaker.'],
                lines=['J7_027', 'J7_042']),
        }),
}


def lang_dir(lang):
    return os.path.join(vd.OUT, lang)


def _json(lang, name):
    p = os.path.join(vd.OUT, f'{name}_{lang}.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def selected(lang):
    """{voice id: candidate} of the picked reference voices of `lang` (a number, or 'zh': the Chinese voice speaking it)."""
    return _json(lang, 'chosen')


def route(lang, cid):
    return _json(lang, 'route').get(cid, 'index')


def ref_wav(lang, cid, k):
    """The speaker reference of candidate k: the designed English one, or the Chinese pick of the character."""
    if str(k) == 'zh':
        return vd.ref_path(cid, vd.chosen()[cid])
    return os.path.join(lang_dir(lang), cid, f'ref_{k}.wav')


def ref_text(lang, cid, k):
    zh = {c['id']: c for c in vd.pilot()}[cid]['ref']
    return zh if str(k) == 'zh' else LANGS[lang]['chars'][cid]['ref']


def character(lang, cid, k):
    """The character of pilot.json as the dubbing of `lang` needs it: ref is the text its reference wav says."""
    c = {c['id']: c for c in vd.pilot()}[cid]
    return {**c, 'ref': ref_text(lang, cid, k), 'route': route(lang, cid)}


def design(lang, takes, ids=None):
    torch, throttle, model = vd._qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')

    def synth(seed, text, instruct):
        torch.manual_seed(seed)
        with throttle.work():
            wavs, sr = model.generate_voice_design(text=text, language=LANGS[lang]['qwen'], instruct=instruct)
        return wavs[0], sr
    vd._run([(ref_wav(lang, cid, k), vd.BASE_SEED + k, d['ref'], d['instruct'][k % len(d['instruct'])])
             for cid, d in LANGS[lang]['chars'].items() if not ids or cid in ids for k in range(takes)], synth)


def gloss(lang, lid):
    """The English subtitle of a line, for the pages of the languages the person does not read."""
    from campaign_lines import tables
    return next(o['text'].get('en', '') for t in tables() for o in t['lines'] if o['id'] == lid)


def line_text(lang, lid):
    from campaign_lines import tables
    return next(o['text'][lang] for t in tables() for o in t['lines'] if o['id'] == lid)


def trial_dst(lang, cid, r, k, lid):
    return os.path.join(lang_dir(lang), cid, 'trial', f'{r}_{k}_{lid}.wav')


def trial(lang, r, takes=1):
    jobs = [(trial_dst(lang, cid, r, k, lid), vd.BASE_SEED, character(lang, cid, k), ref_wav(lang, cid, k), line_text(lang, lid))
            for cid, d in LANGS[lang]['chars'].items() for k in CANDIDATES if os.path.exists(ref_wav(lang, cid, k))
            for lid in d['lines']]
    print(f'{len(jobs)} trial lines on {r}', flush=True)
    if r == 'index':
        vd.index(takes, jobs, lang)
    else:
        vd.clone(takes, jobs, LANGS[lang]['qwen'])


def tried(lang, r):
    """Has any trial line of this route been dubbed in this language (so a missing one is "to do", not "not tried")?"""
    return bool(glob.glob(os.path.join(lang_dir(lang), '*', 'trial', f'{r}_*.wav')))


SHORT = {'ft_security': '科尔', 'allied_eva': '盟军播报', 'ice_engineer': '冰幕工兵', 'allied_commander': '司令',
         'allied_intel': '沃斯', 'soviet_leader': '别列津', 'soviet_intel': '卡佳', 'japan_intel': '千岁', 'empire_eva': '帝国播报'}


def page(lang, only=None, recommend=None, out='index.html'):
    """only: the characters of the page (default all of the language); recommend: {id: candidate} marked 推荐. A page
    of `only` characters is replied to by Chinese short names ("科尔=0") and has no route question (IndexTTS2)."""
    import html
    import choose_takes
    choose_takes.OUT = lang_dir(lang)
    os.makedirs(lang_dir(lang), exist_ok=True)
    names = {c['id']: c['name'] for c in vd.pilot()}
    rows = []
    chars = {cid: d for cid, d in LANGS[lang]['chars'].items() if not only or cid in only}
    recommend = recommend or {}
    for cid, d in chars.items():
        cells = []
        for k in CANDIDATES:
            if not os.path.exists(ref_wav(lang, cid, k)):
                continue
            label = f'中文音色说{LANGS[lang]["label"]}（本来的音色）' if k == 'zh' else f'新造 {k}（描述{"甲乙"[int(k) % 2]}）'
            star = ' <span class=rec>★ 推荐</span>' if recommend.get(cid) == k else ''
            ref = choose_takes.mp3(f'{cid}_ref{k}.mp3', ref_wav(lang, cid, k))
            lines = ''
            for lid in d['lines']:
                lines += (f'<div class=mut>{html.escape(line_text(lang, lid))}'
                          + (f'　（字幕：{html.escape(gloss(lang, lid))}）' if lang != 'en' else '') + '</div>')
                for r, tag in (('index', '配音一'), ('qwen', '配音二')):
                    p = trial_dst(lang, cid, r, k, lid)
                    if os.path.exists(p):
                        src = choose_takes.mp3(f'{cid}_{r}_{k}_{lid}.mp3', p)
                        lines += f'{tag} <audio controls preload=none src="{src}"></audio> '
                    elif tried(lang, r) or (r == 'qwen' and lang != 'en'):
                        lines += f'{tag} <span class=mut>待配</span> '
            cells.append(f'<tr><td><b>{html.escape(label)}</b>{star}<div class=mut>参考音</div>'
                         f'<audio controls preload=none src="{ref}"></audio>'
                         f'<div><label><input type=radio name="{cid}" value="{k}"> 选这个音色</label></div></td>'
                         f'<td>{lines}</td></tr>')
        words = ''.join(f'<div class=mut>描述{"甲乙"[i]}：{html.escape(w)}</div>' for i, w in enumerate(d['instruct']))
        rows.append(f'<tr><td colspan=2><h2>{html.escape(names[cid])}</h2>{words}'
                    f'<div class=mut>参考句：{html.escape(d["ref"])}</div>'
                    + ('' if only else f'<div>配音用哪条路线：<label><input type=radio name="{cid}|route" value="index"> 配音一</label>'
                       f'<label><input type=radio name="{cid}|route" value="qwen"> 配音二</label></div>')
                    + '</td></tr>' + ''.join(cells))
    n = len(chars)
    head = ('<p><b>怎么回复：</b>每个角色选一个音色，点最上面的「复制结果」发给我，或者直接回「' + '　'.join(f'{SHORT[c]}={recommend.get(c, 0)}' for c in chars)
            + '」这样的编号（编号就是每个候选名字里的数字；「中文音色说…」写 zh）。★ 推荐是我按音高和描述替你先选的，没有听过，不满意就换。</p>') if only else ''
    doc = (f'<!doctype html><meta charset=utf-8><title>{LANGS[lang]["label"]}音色</title>{vd.STYLE}<style>.rec{{color:#2a9d3f;font-weight:bold}}</style>'
           f'<h1>国际版{LANGS[lang]["label"]}：挑音色{"（只剩这几个角色）" if only else ""}</h1>{head}'
           f'<p>每个角色一个音色，和中文版是同一个人设，音色不必相同。「新造」是按英文描述凭空造的声音；「中文音色说{LANGS[lang]["label"]}」是'
           '中文版选定的那个音色直接念外语。右边是同一个音色配同样几句台词，配音一 = IndexTTS2，配音二 = Qwen3 克隆。'
           '每个角色选一个音色、一条路线，选完点「复制结果」发给我；都不行就不选，并告诉我差在哪。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           f'''<script>
const KEY='voice-lang-{lang}{'-only' if only else ''}';let saved={{}};try{{saved=JSON.parse(localStorage.getItem(KEY)||'{{}}')}}catch(e){{}}
const inputs=[...document.querySelectorAll('input[type=radio]')];
function upd(){{const s={{}};inputs.filter(i=>i.checked).forEach(i=>s[i.name]=i.value);try{{localStorage.setItem(KEY,JSON.stringify(s))}}catch(e){{}}
const ids=Object.keys(s).filter(k=>!k.includes('|'));
document.getElementById('n').textContent='已选 '+ids.length+' / {n}';return s}}
inputs.forEach(i=>{{if(saved[i.name]===i.value)i.checked=true;i.onchange=upd}});upd();
document.getElementById('copy').onclick=async()=>{{const s=upd();const SH={json.dumps(SHORT, ensure_ascii=False)};const ONLY={'true' if only else 'false'};
const t='英文音色 '+Object.keys(s).filter(k=>!k.includes('|'))
.map(k=>ONLY?(SH[k]||k)+'='+s[k]:k+'='+s[k]+':'+(s[k+'|route']||'index')).join(' ');
try{{await navigator.clipboard.writeText(t)}}catch(e){{prompt('复制下面这行',t)}}document.getElementById('copy').textContent='已复制'}};
</script>''')
    dst = os.path.join(lang_dir(lang), out)
    open(dst, 'w', encoding='utf-8').write(doc)
    print('->', dst)


def choose(lang, pairs):
    pick, routes = _json(lang, 'chosen'), _json(lang, 'route')
    for p in pairs:
        cid, v = p.split('=')
        cid = {zh: i for i, zh in SHORT.items()}.get(cid, cid)
        k, _, r = v.partition(':')
        assert k in CANDIDATES and os.path.exists(ref_wav(lang, cid, k)), p
        pick[cid], routes[cid] = k, r or 'index'
    for name, data in (('chosen', pick), ('route', routes)):
        json.dump(data, open(os.path.join(vd.OUT, f'{name}_{lang}.json'), 'w', encoding='utf-8'), indent=1)
    print(pick, routes)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('design')
    p.add_argument('lang')
    p.add_argument('--takes', type=int, default=4)
    p.add_argument('--ids', nargs='*')
    p = sub.add_parser('trial')
    p.add_argument('lang')
    p.add_argument('route', choices=('index', 'qwen'))
    p = sub.add_parser('page')
    p.add_argument('lang')
    p.add_argument('--only', nargs='*', help='characters of the page (id), default all')
    p.add_argument('--recommend', nargs='*', default=[], help='id=k, marked 推荐')
    p.add_argument('--out', default='index.html')
    p = sub.add_parser('choose')
    p.add_argument('lang')
    p.add_argument('pairs', nargs='+', help='id=k:route, e.g. allied_intel=2:index (k: 0..3 or zh)')
    a = ap.parse_args()
    if a.cmd == 'design':
        design(a.lang, a.takes, a.ids)
    elif a.cmd == 'trial':
        trial(a.lang, a.route)
    elif a.cmd == 'page':
        page(a.lang, a.only, dict(x.split('=') for x in a.recommend), a.out)
    else:
        choose(a.lang, a.pairs)


if __name__ == '__main__':
    main()
