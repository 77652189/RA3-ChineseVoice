"""The accents the user could not hear (用户 2026-10-31: "司令和工兵的口音不明显，老将口音重了之后也不明显") -- the
commander, the old general and the ice engineer. accent_levels mixed part of a native-language sentence into the
speaker reference; for these three it was not enough, and for the general the heaviest level was *less* audible.

Two guesses, tried together:
  1. the native sample was too short or too plain (4-8 s, a clone of the Mandarin voice reading English / Japanese):
     here it is ~10 s, three sentences, and also a voice *designed* in the native language for a strong accent;
  2. a speaker reference made wholly of native speech is taken as another speaker, not as the same person with an
     accent: so here the accent can also go in IndexTTS2's *emotion* input (how it is said) while the speaker input
     stays the chosen Mandarin voice (who says it).

  0  标准       spk = emo = the chosen Mandarin reference (the control)
  A  混合       spk = emo = Mandarin + the first half of the cloned long native sample
  D  母语        spk = emo = the designed strong-accent native sample alone
  E  口音放情感  spk = the Mandarin reference, emo = the designed native sample, emo_alpha 0.6
  F  口音放情感·满  the same at emo_alpha 1.0

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/accent_trio.py native / mix  ->  work/voice_design/accent_trio/<id>/
  $ix -I -X utf8 tools/accent_trio.py gen
  python -I -X utf8 tools/accent_trio.py pick / page   (the system python: pick needs pypinyin)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import voice_design as vd

OUT = os.path.join(vd.OUT, 'accent_trio')
TAKES = 2
CHARS = {   # id: (language, long native text, designed-voice description, {short, long line to dub})
    'allied_commander': (
        'English',
        'Listen up, Commander. Hokkaido has seized a batch of clones that Shimada left behind. You will get the convoy '
        'to the harbour, and you will stick to the plan.',
        'A man in his fifties, an American army general with a strong, unmistakable General American accent: deep, '
        'slightly husky voice, short and forceful commands.',
        {'短': '车队出发。按计划办。', '长': '听好了，指挥官。北海道查封了一批岛田留下的克隆体。'}),
    'tomb_general': (
        'Japanese',
        '若者よ、よく聞け。この陵墓を、私は三十年守ってきた。未来科技の機械は、必ず破壊しなければならない。'
        '帝国は、誰にも作り変えさせはしない。',
        'A Japanese man around seventy speaking Japanese slowly and solemnly in a deep old voice, a stern, '
        'traditional general with a thick, old-fashioned Japanese way of speaking.',
        {'短': '你还年轻，不懂失去是什么滋味。', '长': '未来科技的机器，必须毁掉。帝国不能被任何人改没。'}),
    'ice_engineer': (
        'English',
        "The ice wall is up, so don't expect it to last long. You'd better move fast, because the clock is already "
        "running. I'll freeze the next gap while you cover the street.",
        'A man around thirty, an American army engineer with a strong, unmistakable General American accent: relaxed '
        'and slightly drawling, calm, with dry humour.',
        {'短': '冰墙起来了，别指望它待太久。', '长': '冰墙起来了，别指望它待太久。你们抓紧时间，我去冻下一个口子。'}),
}
# key: (label, speaker input, emotion input, emo_alpha); 'M' the Mandarin reference, files are in each id's folder
SOURCES = {'0': ('标准', 'M', 'M', 0.6), 'A': ('混合', 'spk_A', 'spk_A', 0.6), 'D': ('母语', 'native_design', 'native_design', 0.6),
           'E': ('口音放情感', 'M', 'native_design', 0.6), 'F': ('口音放情感·满', 'M', 'native_design', 1.0)}


def p(cid, name):
    return os.path.join(OUT, cid, name)


def source(cid, name):
    return vd.ref_path(cid, vd.chosen()[cid]) if name == 'M' else p(cid, name + '.wav')


def native():
    import gc
    import soundfile as sf
    sel, chars = vd.chosen(), {c['id']: c for c in vd.pilot()}
    torch, throttle, base = vd._qwen('Qwen3-TTS-12Hz-1.7B-Base')
    for cid, (lang, text, _, _) in CHARS.items():
        os.makedirs(p(cid, ''), exist_ok=True)
        if os.path.exists(p(cid, 'native_clone.wav')):
            continue
        prompt = base.create_voice_clone_prompt(ref_audio=vd.ref_path(cid, sel[cid]), ref_text=chars[cid]['ref'],
                                                x_vector_only_mode=False)
        torch.manual_seed(vd.BASE_SEED)
        with throttle.work():
            wavs, sr = base.generate_voice_clone(text=text, language=lang, voice_clone_prompt=prompt)
        sf.write(p(cid, 'native_clone.wav'), wavs[0], sr)
    del base
    gc.collect()
    torch.cuda.empty_cache()
    torch, throttle, design = vd._qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')
    for cid, (lang, text, instruct, _) in CHARS.items():
        if os.path.exists(p(cid, 'native_design.wav')):
            continue
        torch.manual_seed(vd.BASE_SEED)
        with throttle.work():
            wavs, sr = design.generate_voice_design(text=text, language=lang, instruct=instruct)
        sf.write(p(cid, 'native_design.wav'), wavs[0], sr)
    print('native made', flush=True)


def mix():
    import numpy as np
    import soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly
    for cid in CHARS:
        m, msr = sf.read(source(cid, 'M'), dtype='float32')
        n, nsr = sf.read(p(cid, 'native_clone.wav'), dtype='float32')
        if nsr != msr:
            g = gcd(nsr, msr)
            n = resample_poly(n, msr // g, nsr // g).astype('float32')
        sf.write(p(cid, 'spk_A.wav'), np.concatenate([m, np.zeros(int(0.25 * msr), 'float32'), n[:len(n) // 2]]), msr)
    print('mixed', len(CHARS), flush=True)


def gen():
    import tempfile
    import soundfile as sf
    from dub import tts_text
    os.chdir(vd.TTS_DIR)
    sys.path.insert(0, vd.TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='accent_trio')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints', use_fp16=True, use_cuda_kernel=False,
                    use_qwen_emo=False)
    tmp = os.path.join(tempfile.gettempdir(), 'accent_trio.wav')
    for cid, (_, _, _, lines) in CHARS.items():
        for key, (_, spk, emo, alpha) in SOURCES.items():
            for ln, text in lines.items():
                for k in range(TAKES):
                    dst = p(cid, f'take_{key}_{ln}_{k}.wav')
                    if os.path.exists(dst):
                        continue
                    torch.manual_seed(vd.BASE_SEED + k)
                    with throttle.work():
                        tts.infer(spk_audio_prompt=source(cid, spk), text=tts_text(text), output_path=tmp,
                                  emo_audio_prompt=source(cid, emo), emo_alpha=alpha)
                    wav, sr = sf.read(tmp)
                    sf.write(dst, wav, sr)
    print('FINISHED', flush=True)


def pick():
    import glob
    import shutil
    sc = vd.Scorer(os.path.join(OUT, 'asr_cache.json'))
    for cid, (_, _, _, lines) in CHARS.items():
        hz = sc.ref_hz(vd.ref_path(cid, vd.chosen()[cid]))
        for key in SOURCES:
            for ln, text in lines.items():
                b = sc.best(sorted(glob.glob(p(cid, f'take_{key}_{ln}_*.wav'))), text, hz)
                shutil.copyfile(b[1], p(cid, f'best_{key}_{ln}.wav'))
                print(cid, key, ln, os.path.basename(b[1]), f'cer={b[2]:.2f}', flush=True)
    sc.save()


def page():
    import html
    import choose_takes
    choose_takes.OUT = OUT
    names = {c['id']: c['name'] for c in vd.pilot()}
    au = lambda nm, path: f'<audio controls preload=none src="{choose_takes.mp3(nm, path)}"></audio>'
    rows = []
    for cid, (lang, text, _, lines) in CHARS.items():
        rows.append(f'<tr><td colspan=3><h2>{html.escape(names[cid])}</h2><div class=mut>母语样本（{lang}）：'
                    f'新造的口音很重的 {au(f"{cid}_nd.mp3", p(cid, "native_design.wav"))}　克隆的 '
                    f'{au(f"{cid}_nc.mp3", p(cid, "native_clone.wav"))}</div></td></tr>')
        for key, (label, *_ ) in SOURCES.items():
            cells = ''.join(f'<td><div class=zh>{html.escape(t)}</div>{au(f"{cid}_{key}_{ln}.mp3", p(cid, f"best_{key}_{ln}.wav"))}</td>'
                            for ln, t in lines.items())
            rows.append(f'<tr><td><b>{key}　{label}</b><br><label><input type=radio name="{cid}" value="{key}"> 选这档</label></td>'
                        f'{cells}</tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>口音更明显</title>{vd.STYLE}<h1>口音更明显：司令、老将、工兵</h1>'
           '<p>上次这三个人的口音不够明显（老将调重了反而听不出）。这次试两件事：①母语样本换成更长、口音更重的；'
           '②把口音放到"怎么说"（情感）那一路，"谁在说"（音色）仍然是你挑的那个标准音色，免得模型把重口音当成换了个人。'
           '0 是标准普通话（对照），A 是把一半长的母语样本接在标准参考后面，D 是整个换成新造的重口音母语样本，'
           'E、F 是口音放情感那一路（F 更满）。每档两句，一短一长。每个角色选一档你觉得口音"刚好听得出又不过分"的，'
           '都不行就不选。选完点「复制结果」发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + vd._script('accent-trio', len(CHARS), '口音更明显'))
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    {'native': native, 'mix': mix, 'gen': gen, 'pick': pick, 'page': page}[sys.argv[1]]()
