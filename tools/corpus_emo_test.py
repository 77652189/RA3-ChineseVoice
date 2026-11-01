"""Does a stronger emotion input give the dub a performed, film-like delivery? (user 2026-11-01: the read-aloud
references have no acting.) Same corpus voice (the middle candidate c2 of each role), same two lines, four ways of saying
"how":
  0  现状        emotion reference = the voice reference itself, alpha 0.6 (what the dub pipeline does)
  1  自身·满     the same at alpha 1.0
  2  文字情绪    IndexTTS2's QwenEmotion turns a written mood description into an emotion vector (no reference audio)
  3  手调情绪    a hand-set emotion vector per line (happy angry sad afraid disgusted melancholic surprised calm)

  $ix -I -X utf8 tools/corpus_emo_test.py gen   -> work/voice_corpus/emo_test/<role>/v<k>_<line>_<take>.wav  (GPU, gpu_limit.json)
  python -I -X utf8 tools/corpus_emo_test.py page -> work/voice_corpus/emo_test/index.html
"""
import glob
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import corpus_refs as cr

OUT = os.path.join(cr.BASE, 'emo_test')
VOICE = 'c2'
TAKES = 2
VARIANTS = {'0': '现状（情感参考=自己，强度 0.6）', '1': '情感参考=自己，强度 1.0', '2': '文字描述情绪', '3': '手调情绪向量'}
# role -> per line: (mood description for QwenEmotion, hand-set vector [happy, angry, sad, afraid, disgusted, melancholic, surprised, calm])
MOODS = {
    'tomb_general': [('沉痛苍凉的老将军，压抑着悲愤，一字一顿', [0, 0.2, 0.7, 0, 0, 0.6, 0, 0]),
                     ('愤怒而决绝的老将军，咬牙切齿地下令', [0, 0.8, 0.2, 0, 0.2, 0, 0, 0])],
    'allied_commander': [('冷静威严的将军，沉稳有力地下达命令', [0, 0.3, 0, 0, 0, 0, 0, 0.5]),
                         ('局势紧迫，将军果断而严厉地发布命令', [0, 0.5, 0, 0.1, 0, 0, 0.2, 0.2])],
    'ice_engineer': [('冷静放松的工程兵，带一点冷幽默，不紧不慢', [0.1, 0, 0, 0, 0, 0, 0, 0.8]),
                     ('冷静放松的工程兵，不紧不慢，略带提醒', [0.1, 0, 0, 0, 0, 0, 0, 0.8])],
    'allied_intel': [('干练冷静的情报官，语速偏快，带一点紧迫感', [0, 0.2, 0, 0.1, 0, 0, 0, 0.7]),
                     ('干练的情报官，语气凝重，带着隐隐的忧虑', [0, 0, 0.2, 0, 0, 0.5, 0, 0.4])],
}


def ref(rid, cfg):
    return os.path.join(cr.BASE, cfg[rid]['refs'][VOICE]['wav'])


def gen():
    import tempfile
    import soundfile as sf
    from dub import tts_text
    import voice_design as vd
    cfg = json.load(open(cr.CFG, encoding='utf-8'))
    os.chdir(vd.TTS_DIR)
    sys.path.insert(0, vd.TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='corpus_emo_test')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints', use_fp16=True, use_cuda_kernel=False,
                    use_qwen_emo=True)
    tmp = os.path.join(tempfile.gettempdir(), 'corpus_emo_test.wav')
    for rid, moods in MOODS.items():
        os.makedirs(os.path.join(OUT, rid), exist_ok=True)
        spk = ref(rid, cfg)
        for n, text in enumerate(cfg[rid]['lines'], 1):
            desc, vec = moods[n - 1]
            kw = {'0': dict(emo_audio_prompt=spk, emo_alpha=0.6), '1': dict(emo_audio_prompt=spk, emo_alpha=1.0),
                  '2': dict(use_emo_text=True, emo_text=desc, emo_alpha=1.0), '3': dict(emo_vector=vec, emo_alpha=1.0)}
            for v, args in kw.items():
                for k in range(TAKES):
                    dst = os.path.join(OUT, rid, f'v{v}_{n}_{k}.wav')
                    if os.path.exists(dst):
                        continue
                    torch.manual_seed(cr.SEED + k)
                    with throttle.work():
                        tts.infer(spk_audio_prompt=spk, text=tts_text(text), output_path=tmp, **args)
                    wav, sr = sf.read(tmp)
                    sf.write(dst, wav, sr)
        print(rid, 'done', flush=True)
    print('FINISHED', flush=True)


def page():
    import html
    import choose_takes
    import voice_design as vd
    cfg = json.load(open(cr.CFG, encoding='utf-8'))
    choose_takes.OUT = OUT
    sc = vd.Scorer(os.path.join(OUT, 'asr_cache.json'))
    au = lambda nm, path: f'<audio controls preload=none src="{choose_takes.mp3(nm, path)}"></audio>'
    rows = []
    for rid in MOODS:
        spk = ref(rid, cfg)
        hz = sc.ref_hz(spk)
        rows.append(f'<tr><td colspan=3><h2>{html.escape(cr.ROLES[rid][0])}</h2><div class=mut>音色：'
                    f'{html.escape(cfg[rid]["refs"][VOICE]["source"])}　英文参考原声 {au(f"{rid}_ref.mp3", spk)}</div></td></tr>')
        for v, label in VARIANTS.items():
            cells = ''
            for n, text in enumerate(cfg[rid]['lines'], 1):
                b = sc.best(sorted(glob.glob(os.path.join(OUT, rid, f'v{v}_{n}_*.wav'))), text, hz)
                best = os.path.join(OUT, rid, f'best_v{v}_{n}.wav')
                shutil.copyfile(b[1], best)
                note = f'<div class=mut>{html.escape(MOODS[rid][n - 1][0])}</div>' if v == '2' else \
                    f'<div class=mut>向量 {MOODS[rid][n - 1][1]}</div>' if v == '3' else ''
                cells += f'<td><div class=zh>{html.escape(text)}</div>{note}{au(f"{rid}_v{v}_{n}.mp3", best)}</td>'
            rows.append(f'<tr><td><b>{v}</b>　{html.escape(label)}<br>'
                        f'<label><input type=radio name="{rid}" value="{v}"> 最有表演感</label></td>{cells}</tr>')
    sc.save()
    doc = (f'<!doctype html><meta charset=utf-8><title>情感对照</title>{vd.STYLE}<h1>情感对照：能不能更有表演感</h1>'
           '<p>同一个真人音色（每个角色的候选 c2）、同样两句台词，只换"怎么说"的输入：0 是现在的做法；1 把情感强度拉到 1.0；'
           '2 用一句文字描述情绪（模型自动换算）；3 手调情绪向量。请听 0 和后三档比，有没有更像演员在演、更有电影感。'
           '每个角色选一档最有表演感的，都没有提升就不选。选完点「复制结果」发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + vd._script('corpus-emo-test', len(MOODS), '情感对照'))
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    {'gen': gen, 'page': page}[sys.argv[1]]()
