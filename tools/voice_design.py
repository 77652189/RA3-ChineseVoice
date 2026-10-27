"""Original-character pilot: design a voice from a text description, then dub lines with it -- no recording of
anyone is used as a reference (characters and lines: work/voice_design/pilot.json).

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/voice_design.py design [--takes 4]     -> work/voice_design/<id>/ref_<k>.wav (Qwen3-TTS VoiceDesign)
  python -I -X utf8 tools/voice_design.py refpage             -> work/voice_design/refs.html (a person picks one per character)
  python -I -X utf8 tools/voice_design.py choose hale=2 ...   -> work/voice_design/chosen.json
  $qw -I -X utf8 tools/voice_design.py clone [--takes 3]      -> <id>/qwen/<n>_<k>.wav  (Qwen3-TTS Base, clone of the designed ref)
  third_party/index-tts/.venv/Scripts/python -I -X utf8 tools/voice_design.py index [--takes 3]
                                                              -> <id>/index/<n>_<k>.wav (IndexTTS2, same ref)
  python -I -X utf8 tools/voice_design.py page                -> work/voice_design/index.html (+ key.json, blind A/B)

The two dubbing routes answer "keep our IndexTTS2 pipeline and only swap the reference" against "move to Qwen3 end to
end". Takes are picked the way pick.py picks ours (Whisper CER + extra pauses); the page shuffles the columns.
"""
import argparse
import glob
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
OUT = os.path.join(ROOT, 'work', 'voice_design')
QWEN = os.path.join(ROOT, 'third_party', 'qwen3-tts', 'models')
TTS_DIR = os.path.join(ROOT, 'third_party', 'index-tts')
BASE_SEED = 1000
PITCH_PENALTY = 0.02   # per semitone: an octave off weighs about one misread character in ten


def pilot():
    return json.load(open(os.path.join(OUT, 'pilot.json'), encoding='utf-8'))['characters']


def chosen():
    p = os.path.join(OUT, 'chosen.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def ref_path(cid, k):
    return os.path.join(OUT, cid, f'ref_{k}.wav')


def _qwen(name):
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='voice_design')
    from qwen_tts import Qwen3TTSModel
    model = Qwen3TTSModel.from_pretrained(os.path.join(QWEN, name), device_map='cuda:0', dtype=torch.bfloat16,
                                          attn_implementation='sdpa')   # flash-attn has no Windows wheel
    return torch, throttle, model


def _run(jobs, synth):
    """jobs: [(dst, seed, *args)]; synth(seed, *args) -> (wav, sr). Existing outputs are kept (resumable)."""
    import soundfile as sf
    made = failed = 0
    for dst, seed, *args in jobs:
        if os.path.exists(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            wav, sr = synth(seed, *args)
            sf.write(dst, wav, sr)
            made += 1
        except Exception as e:          # one bad line must not stop the set
            failed += 1
            print(f'FAILED {dst}: {e!r}', flush=True)
    print(f'FINISHED made={made} failed={failed}', flush=True)


def design(takes):
    torch, throttle, model = _qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')

    def synth(seed, text, instruct):
        torch.manual_seed(seed)
        with throttle.work():
            wavs, sr = model.generate_voice_design(text=text, language='Chinese', instruct=instruct)
        return wavs[0], sr
    _run([(ref_path(c['id'], k), BASE_SEED + k, c['ref'], c['instruct']) for c in pilot() for k in range(takes)], synth)


def line_jobs(route, takes):
    pick = chosen()
    return [(os.path.join(OUT, c['id'], route, f'{n}_{k}.wav'), BASE_SEED + k, c, ref_path(c['id'], pick[c['id']]), text)
            for c in pilot() if c['id'] in pick for n, text in enumerate(c['lines'], 1) for k in range(takes)]


def clone(takes):
    torch, throttle, model = _qwen('Qwen3-TTS-12Hz-1.7B-Base')
    prompts = {}

    def synth(seed, c, ref, text):
        if c['id'] not in prompts:      # the reference's features are built once per character
            prompts[c['id']] = model.create_voice_clone_prompt(ref_audio=ref, ref_text=c['ref'], x_vector_only_mode=False)
        torch.manual_seed(seed)
        with throttle.work():
            wavs, sr = model.generate_voice_clone(text=text, language='Chinese', voice_clone_prompt=prompts[c['id']])
        return wavs[0], sr
    _run(line_jobs('qwen', takes), synth)


def index(takes):
    import tempfile
    import soundfile as sf
    from dub import tts_text
    os.chdir(TTS_DIR)
    sys.path.insert(0, TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='voice_design')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints',
                    use_fp16=True, use_cuda_kernel=False, use_qwen_emo=False)
    tmp = os.path.join(tempfile.gettempdir(), 'voice_design_index.wav')

    def synth(seed, c, ref, text):
        torch.manual_seed(seed)
        with throttle.work():
            tts.infer(spk_audio_prompt=ref, text=tts_text(text), output_path=tmp, emo_audio_prompt=ref, emo_alpha=0.6)
        wav, sr = sf.read(tmp)
        return wav, sr
    _run(line_jobs('index', takes), synth)


STYLE = '''<style>
:root{--bg:#15171b;--fg:#ddd;--mut:#999;--line:#333;--hi:#e8b04a}
@media (prefers-color-scheme: light){:root{--bg:#fafafa;--fg:#222;--mut:#666;--line:#ddd;--hi:#b7791f}}
body{font-family:"Microsoft YaHei UI",sans-serif;background:var(--bg);color:var(--fg);margin:24px}
table{border-collapse:collapse;width:100%}td{padding:8px;border-bottom:1px solid var(--line);vertical-align:middle}
.zh{font-size:18px}.mut{color:var(--mut);font-size:13px;margin-top:2px}.n{color:var(--mut)}b{color:var(--hi)}
audio{width:190px;height:32px;vertical-align:middle}label{margin-right:6px;white-space:nowrap}
#bar{position:sticky;top:0;background:var(--bg);padding:10px 0;display:flex;gap:12px;align-items:center;z-index:1}
button{font-size:15px;padding:6px 14px}
</style>'''


def _script(key, total, prefix):
    return f'''<script>
const KEY='{key}';let saved={{}};try{{saved=JSON.parse(localStorage.getItem(KEY)||'{{}}')}}catch(e){{}}
const inputs=[...document.querySelectorAll('input[type=radio]')];
function upd(){{const s={{}};inputs.filter(i=>i.checked).forEach(i=>s[i.name]=i.value);try{{localStorage.setItem(KEY,JSON.stringify(s))}}catch(e){{}}
document.getElementById('n').textContent='已选 '+Object.keys(s).length+' / {total}';return s}}
inputs.forEach(i=>{{if(saved[i.name]===i.value)i.checked=true;i.onchange=upd}});upd();
document.getElementById('copy').onclick=async()=>{{const t='{prefix} '+Object.entries(upd()).map(([k,v])=>k+'='+v).join(' ');
try{{await navigator.clipboard.writeText(t)}}catch(e){{prompt('复制下面这行',t)}}document.getElementById('copy').textContent='已复制'}};
</script>'''


def refpage():
    import html
    import choose_takes
    choose_takes.OUT = OUT
    rows, done = [], chosen()
    for c in pilot():
        if c['id'] in done:      # already decided: the page only asks about the open ones
            continue
        refs = sorted(glob.glob(os.path.join(OUT, c['id'], 'ref_*.wav')))
        players = ''.join(f'<td><b>{k}</b> <audio controls preload=none src="{choose_takes.mp3(c["id"] + f"_ref{k}.mp3", p)}">'
                          f'</audio><br><label><input type=radio name="{c["id"]}" value="{k}"> 选这个</label></td>'
                          for k, p in ((int(os.path.basename(p)[4:-4]), p) for p in refs))
        rows.append(f'<tr><td><div class=zh>{html.escape(c["name"])}</div><div class=mut>{html.escape(c["instruct"])}</div>'
                    f'<div class=mut>参考句：{html.escape(c["ref"])}</div></td>{players}</tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>原创角色音色</title>{STYLE}<h1>原创角色：挑音色</h1>'
           '<p>每个角色是按左边那段文字描述凭空造出来的声音，没有用任何人的录音。每个角色选一个最像这个人物的；'
           '都不行就不选，并告诉我差在哪。选完点「复制结果」发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + _script('voice-design-refs', len(rows), '音色选择'))
    dst = os.path.join(OUT, 'refs.html')
    open(dst, 'w', encoding='utf-8').write(doc)
    print('->', dst)


def choose(pairs):
    pick = dict(p.split('=') for p in pairs)
    for cid, k in pick.items():
        assert os.path.exists(ref_path(cid, k)), ref_path(cid, k)
    merged = {**chosen(), **{cid: int(k) for cid, k in pick.items()}}   # earlier choices stay
    json.dump(merged, open(os.path.join(OUT, 'chosen.json'), 'w', encoding='utf-8'), indent=1)
    print(merged)


def page():
    import html
    import numpy as np
    import torch
    from transformers import pipeline
    import choose_takes
    import pick
    from ra3voice import audio_io, pauses, throttle
    choose_takes.OUT = OUT
    throttle.setup(torch, owner='voice_design')
    asr = pipeline('automatic-speech-recognition', model=pick.MODEL, torch_dtype=torch.float16, device='cuda:0')
    cache_path = os.path.join(OUT, 'asr_cache.json')
    cache = json.load(open(cache_path, encoding='utf-8')) if os.path.exists(cache_path) else {}
    from qa_features import f0_db

    def semitones_off(x, ref_hz):
        """How far a take's median pitch is from the designed reference. Takes that are mostly unvoiced (breathy or
        cracked, Whisper still reads them right) count as an octave off."""
        f0 = f0_db(x)[0]
        v = f0[f0 > 0]
        return 12.0 if len(v) < 0.2 * len(f0) else abs(12 * np.log2(np.median(v) / ref_hz))

    rng, key, body = random.Random(11), {}, []
    sel = chosen()
    for c in pilot():
        if c['id'] not in sel:
            continue
        rf = f0_db(pick.trim(audio_io.load_mono(ref_path(c['id'], sel[c['id']]), 16000), 16000))[0]
        ref_hz = float(np.median(rf[rf > 0]))
        body.append(f'<tr><td colspan=4><h2>{html.escape(c["name"])}</h2>'
                    f'<b>造出来的参考音</b> <audio controls preload=none src="{choose_takes.mp3(c["id"] + "_ref.mp3", ref_path(c["id"], sel[c["id"]]))}"></audio></td></tr>')
        for n, text in enumerate(c['lines'], 1):
            a, cols = f'{c["id"]}_{n}', {}
            for route in ('qwen', 'index'):
                best = None
                for p in sorted(glob.glob(os.path.join(OUT, c['id'], route, f'{n}_*.wav'))):
                    x = pick.trim(audio_io.load_mono(p, 16000), 16000)
                    if len(x) < 0.4 * 16000:     # Whisper makes up a sentence for silence
                        continue
                    ck = f'{c["id"]}/{route}/{os.path.basename(p)}|{os.path.getsize(p)}'
                    if ck not in cache:
                        with throttle.work():
                            cache[ck] = asr({'raw': x.astype(np.float32), 'sampling_rate': 16000},
                                            generate_kwargs={'language': 'zh', 'task': 'transcribe'})['text'].strip()
                    e = pick.cer(text, cache[ck])
                    # reads right first; among takes that do, the one that keeps the character's pitch
                    score = e + pick.PAUSE_PENALTY * pauses.extra(x, 16000, text)[0] + PITCH_PENALTY * semitones_off(x, ref_hz)
                    if best is None or score < best[0]:
                        best = (score, p, e)
                if best:
                    cols[route] = best[1]
                    print(f'{a} {route} {os.path.basename(best[1])} cer={best[2]:.2f}', flush=True)
            if len(cols) < 2:
                print(f'{a}: a route has no usable take, left off the page', flush=True)
                continue
            names = list(cols)
            rng.shuffle(names)
            key[a] = names
            au = lambda nm, path: f'<audio controls preload=none src="{choose_takes.mp3(nm, path)}"></audio>'
            players = ''.join(f'<td><b>{L}</b> {au(f"{a}_{L}.mp3", cols[nm])}</td>' for L, nm in zip('AB', names))
            radios = lambda q: ''.join(f'<label><input type=radio name="{a}|{q}" value="{v}"> {v}</label> '
                                       for v in ('A', 'B', '差不多'))
            body.append(f'<tr><td class=zh>{html.escape(text)}</td>{players}'
                        f'<td><div>更像这个人物：{radios("人设")}</div><div>语速更合适：{radios("语速")}</div></td></tr>')
    json.dump(cache, open(cache_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    json.dump(key, open(os.path.join(OUT, 'key.json'), 'w', encoding='utf-8'), indent=1)
    doc = (f'<!doctype html><meta charset=utf-8><title>原创角色配音盲测</title>{STYLE}<h1>原创角色配音盲测（{len(key)} 句）</h1>'
           '<p>每个角色先听「造出来的参考音」，再听每句的 A / B：两种方法用同一个音色配的，顺序每句打乱。'
           '分别选更像这个人物的（音色、气质对不对得上人设）、语速更合适的；听不出差别就选「差不多」。选完点「复制结果」发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{chr(10).join(body)}</table>'
           + _script('voice-design-ab', len(key) * 2, '盲测结果'))
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, takes in (('design', 4), ('clone', 3), ('index', 3)):
        sub.add_parser(name).add_argument('--takes', type=int, default=takes)
    sub.add_parser('refpage')
    sub.add_parser('choose').add_argument('pairs', nargs='+', help='id=k, e.g. hale=2')
    sub.add_parser('page')
    args = ap.parse_args()
    if args.cmd in ('design', 'clone', 'index'):
        globals()[args.cmd](args.takes)
    elif args.cmd == 'choose':
        choose(args.pairs)
    else:
        globals()[args.cmd]()


if __name__ == '__main__':
    main()
