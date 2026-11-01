"""Reference voices from real recordings (GLOBE_V2, English, CC0) instead of Qwen3-TTS VoiceDesign voices.
Why: designed voices were barely distinguishable by age or character (user 2026-11-01). IndexTTS2 dubs the Chinese lines
cross-lingually from an English reference (timbre, age and mood carry over; the accent does not -- accepted).
Study: docs/voice_corpus_survey.md. Data: work/voice_corpus/globe_v2/*.parquet (6 shards of 164).

  python -I -X utf8 tools/corpus_refs.py clips          -> speakers.csv + clips/<speaker>/*.flac for each role's pool
  $ix    -I -X utf8 tools/corpus_refs.py build          -> refs/<role>/c1..c3.wav + roles.json (3 candidates per role)
  $ix    -I -X utf8 tools/corpus_refs.py gen            -> out/<role>/<ref>_<line>_<k>.wav  (IndexTTS2, GPU, gpu_limit.json)
  python -I -X utf8 tools/corpus_refs.py page           -> out/index.html (pick one per role, "复制结果")
  $ix shortlist / python refpage                        -> out/refs.html: listen-only references (12 cleanest per role);
  python choose <role>=<key,key> ...                    a person ticks the good-sounding ones, choose puts them in roles.json
  ix=third_party/index-tts/.venv/Scripts/python.exe   (the system python for clips/page: pyarrow, pypinyin)

work/voice_corpus/roles.json is the config: which reference wav each role uses, per candidate. To use a volunteer's
recording, add an entry under the role's "refs" (a wav path relative to work/voice_corpus/) and run gen/page again;
existing outputs are kept, so only the new reference is dubbed.
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
BASE = os.path.join(ROOT, 'work', 'voice_corpus')
SHARDS = os.path.join(BASE, 'globe_v2')
CFG = os.path.join(BASE, 'roles.json')
OUT = os.path.join(BASE, 'out')
VD = os.path.join(ROOT, 'work', 'voice_design')
TAKES = 2
SEED = 1000
SR = 16000
# role: (name, gender, ages, extra-accent filter, the two lines every candidate dubs); the first ages listed win
ROLES = {
    'tomb_general': ('守陵老将（黑田，约 70 岁男）', 'male', ['seventies'],
                     ['你还年轻，不懂失去是什么滋味。', '未来科技的机器，必须毁掉。帝国不能被任何人改没。']),
    'allied_commander': ('司令（哈洛韦，50 多岁男）', 'male', ['fifties'],
                         ['车队出发。按计划办。', '计划有变。给你一座基地。拆掉北营的指挥所，把路打通。']),
    'ice_engineer': ('冰幕工兵（约 30 岁男）', 'male', ['thirties'],
                     ['冻上了，开始计时。别指望它待太久。', '冰墙起来了，别指望它待太久。你们抓紧时间，我去冻下一个口子。']),
    'allied_intel': ('沃斯（情报官，约 30 岁女）', 'female', ['thirties'],
                     ['北营开始出海啸坦克了。你的防线该换换了。', '补充一句。帝国残部不信我们，更不信接货的人。冰墙能封住冰雕的门，可冰会化。']),
}
F0_RANGE = {'male': (75, 165), 'female': (150, 300)}   # median Hz kept per gender
CLIPS_PER_SPK = 14
MIN_TOTAL_S = 12.0
REF_S = (7.0, 10.0)


def pool_filter(df, gender, ages):
    d = df[(df.gender == gender) & df.age.isin(ages) & (df.dur >= MIN_TOTAL_S)]
    return d[~d.accent.str.contains('Non native', case=False)]


def clips():
    import pandas as pd
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    shards = sorted(glob.glob(os.path.join(SHARDS, '*.parquet')))
    meta = pd.concat([pq.read_table(p, columns=['speaker_id', 'duration', 'age', 'gender', 'accent']).to_pandas()
                      for p in shards])
    spk = meta.groupby('speaker_id').agg(n=('duration', 'size'), dur=('duration', 'sum'), age=('age', 'first'),
                                         gender=('gender', 'first'), accent=('accent', 'first'))
    spk.to_csv(os.path.join(BASE, 'speakers.csv'), encoding='utf-8')
    pool = {}
    for rid, (_, gender, ages, _) in ROLES.items():
        ids = list(pool_filter(spk, gender, ages).index)
        pool[rid] = ids
        print(rid, len(ids), 'speakers in the pool', flush=True)
    want = pa.array(sorted({s for ids in pool.values() for s in ids}))
    done = {}
    for p in shards:
        t = pq.read_table(p)
        t = t.filter(pc.and_(pc.is_in(t['speaker_id'], want), pc.and_(pc.greater_equal(t['duration'], 2.5),
                                                                       pc.less_equal(t['duration'], 9.0))))
        for row in t.to_pylist():
            sid = row['speaker_id']
            k = done.get(sid, 0)
            if k >= CLIPS_PER_SPK:
                continue
            d = os.path.join(BASE, 'clips', sid)
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, f'{k:02d}.flac'), 'wb').write(row['audio']['bytes'])
            open(os.path.join(d, f'{k:02d}.txt'), 'w', encoding='utf-8').write(row['transcript'])
            done[sid] = k + 1
    json.dump(pool, open(os.path.join(BASE, 'pool.json'), 'w'), indent=1)
    print('clips for', len(done), 'speakers', flush=True)


def _load(path):
    import soundfile as sf
    x, sr = sf.read(path, dtype='float32')
    return (x.mean(axis=1) if x.ndim == 2 else x), sr


def _quality(x, sr):
    """(noise floor dB below the peak -- more negative is cleaner, voiced share, median F0 Hz) at 16 kHz."""
    from math import gcd
    from scipy.signal import resample_poly
    from qa_features import f0_db
    g = gcd(sr, SR)
    y = resample_poly(x, SR // g, sr // g).astype('float32') if sr != SR else x
    f0, db = f0_db(y)
    import numpy as np
    v = f0[f0 > 0]
    return float(np.percentile(db, 10)), len(v) / max(1, len(f0)), float(np.median(v)) if len(v) else 0.0


def _ranked(rid, spk, pool, used):
    """The role's pool, cleanest first: [(speaker, noise floor dB, voiced share, median F0, [(quality, file, wav, sr)])]."""
    import numpy as np
    gender = ROLES[rid][1]
    rows = []
    for sid in pool[rid]:
        if sid in used:
            continue
        files = sorted(glob.glob(os.path.join(BASE, 'clips', sid, '*.flac')))
        if not files:
            continue
        clipq = []
        for f in files:
            x, sr = _load(f)
            clipq.append((_quality(x, sr), f, x, sr))
        floor = float(np.median([c[0][0] for c in clipq]))
        voiced = float(np.mean([c[0][1] for c in clipq]))
        hz = float(np.median([c[0][2] for c in clipq if c[0][2] > 0] or [0]))
        rows.append((sid, floor, voiced, hz, clipq))
    lo, hi = F0_RANGE[gender]       # the gender/age labels are partly model guesses: a "man" at 210 Hz is no man
    rows = [r for r in rows if lo <= r[3] <= hi]
    rows.sort(key=lambda r: r[1] - 20 * r[2])
    return rows


def _make_ref(rid, name, row, spk):
    """Concatenate the speaker's cleanest clips into a 7-10 s reference; returns the roles.json entry."""
    import numpy as np
    import soundfile as sf
    sid, floor, voiced, hz, clipq = row
    clipq = sorted(clipq, key=lambda c: c[0][0])           # cleanest clips first
    parts, total, texts = [], 0.0, []
    for q, f, x, sr in clipq:
        if total >= REF_S[0]:
            break
        if total + len(x) / sr > REF_S[1]:
            continue
        x = x / (np.sqrt(np.mean(x ** 2)) + 1e-9) * 0.08
        parts += [x, np.zeros(int(0.25 * sr), 'float32')]
        total += len(x) / sr + 0.25
        texts.append(open(f[:-5] + '.txt', encoding='utf-8').read())
    d = os.path.join(BASE, 'refs', rid)
    os.makedirs(d, exist_ok=True)
    sf.write(os.path.join(d, f'{name}.wav'), np.concatenate(parts[:-1]), clipq[0][3])
    r = spk.loc[sid]
    return {'wav': f'refs/{rid}/{name}.wav', 'text': ' '.join(texts), 'speaker': sid,
            'source': f'GLOBE_V2 说话人 {sid}（标注 {r.age}、{r.gender}、{r.accent}，{int(r.n)} 条）',
            'median_f0_hz': round(hz), 'noise_floor_db': round(floor, 1), 'seconds': round(total, 1)}


def build():
    import pandas as pd
    spk = pd.read_csv(os.path.join(BASE, 'speakers.csv'), index_col=0)
    pool = json.load(open(os.path.join(BASE, 'pool.json')))
    cfg, used = {}, set()
    for rid, (name, gender, ages, lines) in ROLES.items():
        rows = _ranked(rid, spk, pool, used)
        # the cleanest voices first (low noise floor, mostly voiced), then spread over pitch so the three differ
        top = sorted(rows[:9], key=lambda r: r[3])
        picks = [top[0], top[len(top) // 2], top[-1]] if len(top) >= 3 else top
        cfg[rid] = {'name': name, 'lines': lines, 'refs': {}}
        for i, row in enumerate(picks, 1):
            used.add(row[0])
            cfg[rid]['refs'][f'c{i}'] = e = _make_ref(rid, f'c{i}', row, spk)
            print(rid, f'c{i}', e['source'], flush=True)
    json.dump(cfg, open(CFG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('->', CFG)


SHORT = os.path.join(BASE, 'shortlist.json')


def _sid_key(sid):
    return 's' + sid.split('_')[-1]


def shortlist(n=12):
    """The n cleanest voices per role as listen-only references (no GPU): a person picks by ear, `choose` applies it."""
    import pandas as pd
    spk = pd.read_csv(os.path.join(BASE, 'speakers.csv'), index_col=0)
    pool = json.load(open(os.path.join(BASE, 'pool.json')))
    out = {}
    for rid in ROLES:
        rows = sorted(_ranked(rid, spk, pool, set())[:int(n)], key=lambda r: r[3])
        out[rid] = {_sid_key(r[0]): _make_ref(rid, _sid_key(r[0]), r, spk) for r in rows}
        print(rid, len(rows), 'listen-only references', flush=True)
    json.dump(out, open(SHORT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


REFPAGE_JS = """<script>
const KEY='corpus-refs-short';let saved={};try{saved=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
const bx=[...document.querySelectorAll('input[type=checkbox]')];
function upd(){const s={};bx.filter(i=>i.checked).forEach(i=>(s[i.name]=s[i.name]||[]).push(i.value));
try{localStorage.setItem(KEY,JSON.stringify(s))}catch(e){}document.getElementById('n').textContent='已勾 '+bx.filter(i=>i.checked).length+' 个';return s}
bx.forEach(i=>{if((saved[i.name]||[]).includes(i.value))i.checked=true;i.onchange=upd});upd();
document.getElementById('copy').onclick=async()=>{const t='参考音选择 '+Object.entries(upd()).map(([k,v])=>k+'='+v.join(',')).join(' ');
try{await navigator.clipboard.writeText(t)}catch(e){prompt('复制下面这行',t)}document.getElementById('copy').textContent='已复制'};
</script>"""


def refpage():
    import html
    import choose_takes
    import voice_design as vd
    short = json.load(open(SHORT, encoding='utf-8'))
    choose_takes.OUT = OUT
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for rid, refs in short.items():
        rows.append(f'<tr><td colspan=2><h2>{html.escape(ROLES[rid][0])}</h2></td></tr>')
        for key, r in refs.items():
            mp3 = choose_takes.mp3(f'ref_{rid}_{key}.mp3', os.path.join(BASE, r['wav']))
            rows.append(f'<tr><td><b>{key}</b> <span class=mut>音高约 {r["median_f0_hz"]} Hz</span>'
                        f'<div class=mut>{html.escape(r["source"])}</div></td><td>'
                        f'<audio controls preload=none src="{mp3}"></audio>'
                        f'<div class=mut>{html.escape(r["text"][:120])}</div>'
                        f'<label><input type=checkbox name="{rid}" value="{key}"> 要这个</label></td></tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>挑参考音</title>{vd.STYLE}<h1>先听参考音本身：哪些好听</h1>'
           '<p>这些是真人英文原录音（GLOBE_V2，网友录的，部分有降噪）。每个角色按年龄、性别标注选出录音最干净的 12 个，只放原声，没有配音。'
           '请只凭"这个声音像不像这个角色、好不好听"勾 2～3 个；一个都不行就不勾，并告诉我差在哪（太闷、太沙、太年轻……）。'
           '选完点「复制结果」发给我，我再用勾选的去配音。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + REFPAGE_JS)
    open(os.path.join(OUT, 'refs.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'refs.html'))


def choose(pairs):
    """choose tomb_general=s010333,s006999 ...: roles.json takes exactly these shortlisted references for the role."""
    short = json.load(open(SHORT, encoding='utf-8'))
    cfg = json.load(open(CFG, encoding='utf-8'))
    for pr in pairs:
        rid, keys = pr.split('=')
        cfg[rid]['refs'] = {k: short[rid][k] for k in keys.split(',')}
    json.dump(cfg, open(CFG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print({r: list(c['refs']) for r, c in cfg.items()})


def refs_of(rid, cfg):
    """candidate key -> (reference wav, label): the current designed voice first, then the corpus candidates."""
    import voice_design as vd
    out = {'cur': (vd.ref_path(rid, vd.chosen()[rid]), '现在的音色（VoiceDesign 造的）')}
    for k, r in cfg[rid]['refs'].items():
        out[k] = (os.path.join(BASE, r['wav']), r['source'])
    return out


def gen():
    import tempfile
    import soundfile as sf
    from dub import tts_text
    import voice_design as vd
    cfg = json.load(open(CFG, encoding='utf-8'))
    os.chdir(vd.TTS_DIR)
    sys.path.insert(0, vd.TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='corpus_refs')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints', use_fp16=True, use_cuda_kernel=False,
                    use_qwen_emo=False)
    tmp = os.path.join(tempfile.gettempdir(), 'corpus_refs.wav')
    for rid in cfg:
        os.makedirs(os.path.join(OUT, rid), exist_ok=True)
        for key, (ref, _) in refs_of(rid, cfg).items():
            for n, text in enumerate(cfg[rid]['lines'], 1):
                for k in range(TAKES):
                    dst = os.path.join(OUT, rid, f'{key}_{n}_{k}.wav')
                    if os.path.exists(dst):
                        continue
                    torch.manual_seed(SEED + k)
                    with throttle.work():
                        tts.infer(spk_audio_prompt=ref, text=tts_text(text), output_path=tmp,
                                  emo_audio_prompt=ref, emo_alpha=0.6)
                    wav, sr = sf.read(tmp)
                    sf.write(dst, wav, sr)
        print(rid, 'done', flush=True)
    print('FINISHED', flush=True)


def page():
    import html
    import shutil
    import choose_takes
    import voice_design as vd
    cfg = json.load(open(CFG, encoding='utf-8'))
    choose_takes.OUT = OUT
    sc = vd.Scorer(os.path.join(OUT, 'asr_cache.json'))
    au = lambda nm, path: f'<audio controls preload=none src="{choose_takes.mp3(nm, path)}"></audio>'
    rows = []
    for rid, c in cfg.items():
        rows.append(f'<tr><td colspan=4><h2>{html.escape(c["name"])}</h2></td></tr>')
        for key, (ref, label) in refs_of(rid, cfg).items():
            hz = sc.ref_hz(ref)
            cells = ''
            for n, text in enumerate(c['lines'], 1):
                b = sc.best(sorted(glob.glob(os.path.join(OUT, rid, f'{key}_{n}_*.wav'))), text, hz)
                best = os.path.join(OUT, rid, f'best_{key}_{n}.wav')
                shutil.copyfile(b[1], best)
                cells += f'<td><div class=zh>{html.escape(text)}</div>{au(f"{rid}_{key}_{n}.mp3", best)}</td>'
            r = cfg[rid]['refs'].get(key)
            extra = (f'<div class=mut>参考音：{au(f"{rid}_{key}_ref.mp3", ref)}</div>'
                     f'<div class=mut>英文原话：{html.escape(r["text"][:90])}…</div>') if r else \
                f'<div class=mut>参考音：{au(f"{rid}_{key}_ref.mp3", ref)}</div>'
            rows.append(f'<tr><td><b>{"现音色" if key == "cur" else key}</b><br><span class=mut>{html.escape(label)}</span>'
                        f'{extra}<label><input type=radio name="{rid}" value="{key}"> 选这个</label></td>{cells}</tr>')
    sc.save()
    doc = (f'<!doctype html><meta charset=utf-8><title>真人参考音试听</title>{vd.STYLE}<h1>真人参考音：区分度上来了吗</h1>'
           '<p>每个角色一行是现在的音色（凭文字描述造的），其余是从真人英文语料（GLOBE_V2，CC0，按年龄、性别标注挑）里选的三个参考音，'
           '用同一套 IndexTTS2 念同样的两句中文。英文原音的口音带不过去（只会是标准普通话），音色、年龄感、语气带得过去。'
           '请判断：①和现音色比，年龄感、性格是不是更分得开了；②每个角色选一个最像的（"现音色"也可以选）。'
           '参考音那一行可以先听原始的英文参考，对照配出来的中文。选完点「复制结果」发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + vd._script('corpus-refs', len(cfg), '真人参考音选择'))
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'choose':
        choose(sys.argv[2:])
    else:
        {'clips': clips, 'build': build, 'shortlist': shortlist, 'refpage': refpage, 'gen': gen, 'page': page}[cmd]()
