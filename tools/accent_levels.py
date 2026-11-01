"""How much accent? (用户 2026-10-30 on the native-reference trial: "效果还不错，就是有点用力过度")

The trial made each character speak a sentence in their own language (a native reference), then dubbed Chinese from
it: the accent came through, too strongly. Here the strength is turned down by mixing: the speaker reference for
IndexTTS2 is the character's own Mandarin reference followed by a part of their native-language sentence, so the
model hears less of the native speech.

  level 0  标准   the Mandarin reference alone (what the pipeline does now)
  level 1  轻     Mandarin + the first third of the native sentence's length
  level 2  中     Mandarin + the first half of it
  level 3  重     the native sentence alone (as the trial did)

The native sentence is the same voice speaking its own language: Qwen3 Base cloning the chosen Mandarin reference
(so the timbre stays the one the user picked); for the British intelligence officer, who needs a British accent that a
clone of a Chinese reference will not have, a Qwen3 VoiceDesign voice described in English (a different timbre).

  qw=third_party/qwen3-tts/.venv/Scripts/python.exe  ix=third_party/index-tts/.venv/Scripts/python.exe
  $qw -I -X utf8 tools/accent_levels.py native    -> work/voice_design/accent_levels/<id>/native.wav
  $qw -I -X utf8 tools/accent_levels.py mix       -> <id>/spk_<level>.wav
  $ix -I -X utf8 tools/accent_levels.py gen       -> <id>/take_<level>_<k>.wav  (IndexTTS2, spk = emo = the mix)
  python -I -X utf8 tools/accent_levels.py pick   -> <id>/best_<level>.wav (Whisper CER, pitch)
  python -I -X utf8 tools/accent_levels.py page   -> work/voice_design/accent_levels/index.html
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import voice_design as vd

OUT = os.path.join(vd.OUT, 'accent_levels')
TAKES = 3
LEVELS = {0: ('标准', None), 1: ('轻', 1 / 3), 2: ('中', 1 / 2), 3: ('重', 1.0)}   # the share of the native sentence
CHARS = {   # id: (language, native sentence, the Chinese line to dub, designed in English instead of cloned)
    'allied_commander': ('English', 'Listen up, Commander. Hokkaido has seized a batch of clones that Shimada left behind.',
                         '听好了，指挥官。北海道查封了一批岛田留下的克隆体。', None),
    'allied_intel': ('English', "Bit of trouble, I'm afraid. The bridge at the harbour is blocked, and the convoy cannot "
                                "get through.", '有点小麻烦。港口桥头被堵了，车过不去。',
                     'A young British woman, a military intelligence officer in her twenties, a clear educated '
                     'southern English accent. Bright, crisp voice, quick and matter-of-fact with a touch of sarcasm.'),
    'tomb_general': ('Japanese', '未来科技の機械は、必ず破壊しなければならない。帝国は誰にも作り変えさせはしない。',
                     '未来科技的机器，必须毁掉。帝国不能被任何人改没。', None),
    'ice_engineer': ('English', "The ice wall is up. Don't expect it to last long.", '冰墙起来了，别指望它待太久。', None),
    'ft_security': ('English', 'Roadblock? Every extra hour that ship sits here costs money, little commander.',
                    '路堵了？船多停一个钟头都是钱，小指挥官。', None),   # added 10-31 for A4's full dub (Cole is American)
}


def p(cid, name):
    return os.path.join(OUT, cid, name)


def native():
    import soundfile as sf
    sel, chars = vd.chosen(), {c['id']: c for c in vd.pilot()}
    torch, throttle, base = vd._qwen('Qwen3-TTS-12Hz-1.7B-Base')
    for cid, (lang, text, _, design) in CHARS.items():
        if design or os.path.exists(p(cid, 'native.wav')):
            continue
        c = chars[cid]
        prompt = base.create_voice_clone_prompt(ref_audio=vd.ref_path(cid, sel[cid]), ref_text=c['ref'],
                                                x_vector_only_mode=False)
        torch.manual_seed(vd.BASE_SEED)
        with throttle.work():
            wavs, sr = base.generate_voice_clone(text=text, language=lang, voice_clone_prompt=prompt)
        os.makedirs(os.path.dirname(p(cid, 'native.wav')), exist_ok=True)
        sf.write(p(cid, 'native.wav'), wavs[0], sr)
        print('native', cid, lang, flush=True)
    del base
    import gc
    gc.collect()
    torch.cuda.empty_cache()
    todo = [cid for cid, v in CHARS.items() if v[3] and not os.path.exists(p(cid, 'native.wav'))]
    if todo:
        torch, throttle, design = vd._qwen('Qwen3-TTS-12Hz-1.7B-VoiceDesign')
        for cid in todo:
            lang, text, _, instruct = CHARS[cid]
            torch.manual_seed(vd.BASE_SEED)
            with throttle.work():
                wavs, sr = design.generate_voice_design(text=text, language=lang, instruct=instruct)
            os.makedirs(os.path.dirname(p(cid, 'native.wav')), exist_ok=True)
            sf.write(p(cid, 'native.wav'), wavs[0], sr)
            print('native (designed)', cid, lang, flush=True)


def mix():
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    from math import gcd
    sel = vd.chosen()
    for cid in CHARS:
        m, msr = sf.read(vd.ref_path(cid, sel[cid]), dtype='float32')
        n, nsr = sf.read(p(cid, 'native.wav'), dtype='float32')
        if nsr != msr:
            g = gcd(nsr, msr)
            n = resample_poly(n, msr // g, nsr // g).astype('float32')
        gap = np.zeros(int(0.25 * msr), 'float32')
        for lv, (_, share) in LEVELS.items():
            if share is None:
                x = m
            elif share >= 1:
                x = n
            else:
                x = np.concatenate([m, gap, n[:int(len(n) * share)]])
            sf.write(p(cid, f'spk_{lv}.wav'), x, msr)
    print('mixed', len(CHARS) * len(LEVELS))


def gen():
    import tempfile
    import soundfile as sf
    from dub import tts_text
    os.chdir(vd.TTS_DIR)
    sys.path.insert(0, vd.TTS_DIR)
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='accent_levels')
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints', use_fp16=True, use_cuda_kernel=False,
                    use_qwen_emo=False)
    tmp = os.path.join(tempfile.gettempdir(), 'accent_levels.wav')
    for cid, (_, _, line, _) in CHARS.items():
        for lv in LEVELS:
            for k in range(TAKES):
                dst = p(cid, f'take_{lv}_{k}.wav')
                if os.path.exists(dst):
                    continue
                torch.manual_seed(vd.BASE_SEED + k)
                with throttle.work():
                    tts.infer(spk_audio_prompt=p(cid, f'spk_{lv}.wav'), text=tts_text(line), output_path=tmp,
                              emo_audio_prompt=p(cid, f'spk_{lv}.wav'), emo_alpha=0.6)
                wav, sr = sf.read(tmp)
                sf.write(dst, wav, sr)
    print('FINISHED', flush=True)


def pick():
    import glob
    import shutil
    sc = vd.Scorer(os.path.join(OUT, 'asr_cache.json'))
    sel = vd.chosen()
    for cid, (_, _, line, _) in CHARS.items():
        hz = sc.ref_hz(vd.ref_path(cid, sel[cid]))
        for lv in LEVELS:
            b = sc.best(sorted(glob.glob(p(cid, f'take_{lv}_*.wav'))), line, hz)
            shutil.copyfile(b[1], p(cid, f'best_{lv}.wav'))
            print(cid, LEVELS[lv][0], os.path.basename(b[1]), f'cer={b[2]:.2f}', flush=True)
    sc.save()


def page():
    import html
    import choose_takes
    choose_takes.OUT = OUT
    names = {c['id']: c['name'] for c in vd.pilot()}
    au = lambda nm, path: f'<audio controls preload=none src="{choose_takes.mp3(nm, path)}"></audio>'
    rows = []
    for cid, (lang, text, line, design) in CHARS.items():
        note = '（英国口音是用英文描述新造的声音，音色和标准那一档不同）' if design else ''
        rows.append(f'<tr><td colspan=4><h2>{html.escape(names[cid])}</h2><div class=zh>{html.escape(line)}</div>'
                    f'<div class=mut>母语样本（{lang}）{au(f"{cid}_native.mp3", p(cid, "native.wav"))} {note}</div></td></tr>')
        rows.append('<tr>' + ''.join(
            f'<td><b>{lv}　{LEVELS[lv][0]}</b><br>{au(f"{cid}_{lv}.mp3", p(cid, f"best_{lv}.wav"))}<br>'
            f'<label><input type=radio name="{cid}" value="{lv}"> 选这档</label></td>' for lv in LEVELS) + '</tr>')
    doc = (f'<!doctype html><meta charset=utf-8><title>口音强度</title>{vd.STYLE}<h1>口音强度：四档</h1>'
           '<p>同一句台词、同一个人（你挑好的音色），把说话人参考音里的母语成分从 0 调到全部：'
           '0 标准普通话，1 轻，2 中，3 重（上次那种）。每个角色选一档你想要的口音强度；'
           '都不满意就不选，告诉我哪里不对。选完点「复制结果」发给我。</p>'
           f'<div id=bar><button id=copy>复制结果</button><span id=n></span></div><table>{"".join(rows)}</table>'
           + vd._script('accent-levels', len(CHARS), '口音强度'))
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(doc)
    print('->', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    {'native': native, 'mix': mix, 'gen': gen, 'pick': pick, 'page': page}[sys.argv[1]]()
