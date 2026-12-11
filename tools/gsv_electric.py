"""Where does GPT-SoVITS's electric noise (电音) come from?  Factorial on a few lines (总控 2026-12-11).
Factors: model (v5dev CFM vs v2ProPlus), v5dev's cfg_rate (default 1.30) and sample_steps (default 32), the reference (clean
human movie original / the Gigafortress original, which carries a machine effect itself).  UTMOS scores them (electric_mos.py).

  gsv=third_party/gpt-sovits/.venv/Scripts/python.exe
  $gsv -I -X utf8 tools/gsv_electric.py gen [cond ...]    -> work/qa/electric/gen/<cond>/<set>_<n>_<k>.wav
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gsv_ab  # noqa: E402
import narr_gigafort as ng  # noqa: E402

OUT = os.path.join(ROOT, 'work', 'qa', 'electric', 'gen')
# cond -> (model, kwargs for tts.run)
CONDS = {'base': ('v5dev', {}), 'cfg0': ('v5dev', {'cfg_rate': 0.0}), 'cfg06': ('v5dev', {'cfg_rate': 0.6}),
         'st64': ('v5dev', {'sample_steps': 64}), 'cfg0_st64': ('v5dev', {'cfg_rate': 0.0, 'sample_steps': 64}),
         'v2pp': ('v2ProPlus', {}), 'cfg18': ('v5dev', {'cfg_rate': 1.8}), 'cfg25': ('v5dev', {'cfg_rate': 2.5}),
         'v2pp_zh': ('v2ProPlus', {'_zh': 1}), 'v5_zh': ('v5dev', {'_zh': 1})}
MOVIE_N, NARR_LINES, TAKES, RETRIES = 8, [1, 2, 6, 8], 2, 5


def sets():
    items = json.load(open(os.path.join(gsv_ab.OUT, 'set.json'), encoding='utf-8'))
    # control lines first (ordinary ones) then bad ones, whichever have a clean English original 3-10 s
    items = sorted(items, key=lambda it: it.get('band') != 'control')[:MOVIE_N]
    out = [('mv', it['asset'], gsv_ab.gsv_text(it['zh'], it['asset']), os.path.join(gsv_ab.REF, it['ref'] + '.wav'), it['ref_text'], 'en')
           for it in items]
    r = json.load(open(os.path.join(ng.OUT, 'ref.json'), encoding='utf-8'))
    out += [('ng', f'{n:02d}', ng.LINES[n - 1], os.path.join(ng.OUT, 'ref.wav'), r['text'], 'en') for n in NARR_LINES]
    return out


def gen(conds):
    os.chdir(gsv_ab.GSV)
    sys.path[:0] = [gsv_ab.GSV, os.path.join(gsv_ab.GSV, 'GPT_SoVITS')]
    import numpy as np
    import soundfile as sf
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='gsv_electric')
    from TTS_infer_pack.TTS import TTS, TTS_Config
    todo = sets()
    for model in ('v5dev', 'v2ProPlus'):
        cs = [c for c in conds if CONDS[c][0] == model]
        if not cs:
            continue
        vits = 'GPT_SoVITS/pretrained_models/' + ('v2Pro/s2Gv2ProPlus.pth' if model == 'v2ProPlus' else 'gsv-v5-pretrained/s2Gv5dev.pth')
        tts = TTS(TTS_Config({'custom': {
            'device': 'cuda', 'is_half': model == 'v5dev', 'version': model, 't2s_weights_path': 'GPT_SoVITS/pretrained_models/s1v3.ckpt',
            'vits_weights_path': vits, 'bert_base_path': 'GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large',
            'cnhuhbert_base_path': 'GPT_SoVITS/pretrained_models/chinese-hubert-base'}}))
        for c in cs:
            d = os.path.join(OUT, c)
            os.makedirs(d, exist_ok=True)
            zh = CONDS[c][1].get('_zh')
            for tag, name, text, ref, ptext, plang in todo:
                if zh:
                    if tag != 'ng':
                        continue            # the Chinese reference exists for the Gigafortress only
                    ref, plang = os.path.join(ng.OUT, 'ref_zh.wav'), 'zh'
                    ptext = ''.join(t for _, t in ng.ZH_CLIPS)
                for k in range(TAKES):
                    dst = os.path.join(d, f'{tag}_{name}_{k}.wav')
                    if os.path.exists(dst):
                        continue
                    for seed in range(1000 + k, 1000 + k + RETRIES * TAKES, TAKES):
                        with throttle.work():
                            ch = list(tts.run(dict({'text': text, 'text_lang': 'zh', 'ref_audio_path': ref, 'prompt_text': ptext,
                                                    'prompt_lang': plang, 'text_split_method': 'cut0', 'batch_size': 1, 'seed': seed,
                                                    'parallel_infer': False}, **{a: b for a, b in CONDS[c][1].items() if a[0] != '_'})))
                        sr, y = ch[0][0], np.concatenate([x[1] for x in ch])
                        if len(y) >= 0.6 * sr:
                            sf.write(dst, y, sr)
                            break
                        print('SHORT', c, tag, name, k, seed, flush=True)
            print('done', c, flush=True)


if __name__ == '__main__':
    if sys.argv[1] == 'gen':
        gen(sys.argv[2:] or list(CONDS))
