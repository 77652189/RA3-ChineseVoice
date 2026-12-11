"""Re-run of the 2026-10-21 GPT-SoVITS test (tools/gsv_ab.py, work/gsv_ab/set.json: 25 movie lines, English original as
reference) under four settings, to see whether the electric noise / the lines that stop at once come from our setup
(总控 2026-12-10, after the Gigafortress trial of tools/narr_gigafort.py found none of it):
  A v5dev, fp16, English original reference (what gsv_ab.py did)   B v5dev, fp32
  C v5dev fp16, reference = our released Chinese dub of the same reference line (prompt_lang zh)   D v2ProPlus fp32
E (the same actor's clean in-game voice as reference) is not possible: nothing maps a movie speaker to a unit voice.

  gsv=third_party/gpt-sovits/.venv/Scripts/python.exe
  $gsv -I -X utf8 tools/gsv_ablate_movie.py dub A|B|C|D [--takes 3]     -> work/qa/gsv_ablate_movie/<cond>/<asset>_<k>.wav, stats_<cond>.json
  python -I -X utf8 tools/gsv_ablate_movie.py score                       -> summary.json (Whisper CER of every take, empty rate, 6 kHz+ share)
"""
import argparse
import csv
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gsv_ab  # noqa: E402

OUT = os.path.join(ROOT, 'work', 'qa', 'gsv_ablate_movie')
CONDS = {'A': dict(version='v5dev', half=True, ref='en'), 'B': dict(version='v5dev', half=False, ref='en'),
         'C': dict(version='v5dev', half=True, ref='zh'), 'D': dict(version='v2ProPlus', half=False, ref='en')}


def dub(cond, takes):
    c = CONDS[cond]
    items = json.load(open(os.path.join(gsv_ab.OUT, 'set.json'), encoding='utf-8'))
    zh = {r['asset']: r['zh'] for r in csv.DictReader(open(os.path.join(ROOT, 'lines', 'movie.csv'), encoding='utf-8-sig'))}
    out = os.path.join(OUT, cond)
    os.makedirs(out, exist_ok=True)
    os.chdir(gsv_ab.GSV)
    sys.path[:0] = [gsv_ab.GSV, os.path.join(gsv_ab.GSV, 'GPT_SoVITS')]
    import numpy as np
    import soundfile as sf
    import torch
    from ra3voice import throttle
    throttle.setup(torch, owner='gsv_ablate')
    from TTS_infer_pack.TTS import TTS, TTS_Config
    tag = c['version']
    vits = 'GPT_SoVITS/pretrained_models/' + ('v2Pro/s2Gv2ProPlus.pth' if tag == 'v2ProPlus' else f'gsv-v5-pretrained/s2G{tag}.pth')
    tts = TTS(TTS_Config({'custom': {
        'device': 'cuda', 'is_half': c['half'], 'version': tag, 't2s_weights_path': 'GPT_SoVITS/pretrained_models/s1v3.ckpt',
        'vits_weights_path': vits, 'bert_base_path': 'GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large',
        'cnhuhbert_base_path': 'GPT_SoVITS/pretrained_models/chinese-hubert-base'}}))
    st = {'cond': cond, 'takes': 0, 'retries': 0, 'failed': 0, 'skipped_ref': 0}
    for it in items:
        if c['ref'] == 'zh':
            ref, ptext, plang = os.path.join(gsv_ab.DUB, it['ref'] + '.wav'), zh.get(it['ref'], ''), 'zh'
            d = sf.info(ref).duration if os.path.exists(ref) else 0
            if not ptext or not gsv_ab.REF_S[0] <= d <= gsv_ab.REF_S[1]:
                st['skipped_ref'] += 1          # the dub of the reference line is not a usable 3-10 s reference
                continue
        else:
            ref, ptext, plang = os.path.join(gsv_ab.REF, it['ref'] + '.wav'), it['ref_text'], 'en'
        for k in range(takes):
            dst = os.path.join(out, f"{it['asset']}_{k}.wav")
            if os.path.exists(dst):
                continue
            try:
                for seed in range(1000 + k, 1000 + k + gsv_ab.RETRIES * takes, takes):
                    with throttle.work():
                        chunks = list(tts.run({'text': gsv_ab.gsv_text(it['zh'], it['asset']), 'text_lang': 'zh', 'ref_audio_path': ref,
                                               'prompt_text': ptext, 'prompt_lang': plang, 'text_split_method': 'cut0',
                                               'batch_size': 1, 'seed': seed, 'parallel_infer': False}))
                    sr, y = chunks[0][0], np.concatenate([x[1] for x in chunks])
                    if len(y) >= gsv_ab.MIN_OUT_S * sr:
                        break
                    st['retries'] += 1
                    print(f"EMPTY {it['asset']}_{k} seed {seed}", flush=True)
                else:
                    raise RuntimeError('empty after all seeds')
                sf.write(dst, y, sr)
                st['takes'] += 1
            except Exception as e:
                st['failed'] += 1
                print(f"FAILED {it['asset']}_{k}: {e!r}", flush=True)
    json.dump(st, open(os.path.join(OUT, f'stats_{cond}.json'), 'w'))
    print('FINISHED', st, flush=True)


def score():
    import numpy as np
    import torch
    from scipy.signal import welch
    from transformers import pipeline
    import pick
    from ra3voice import audio_io, throttle
    throttle.setup(torch, owner='gsv_ablate')
    items = {it['asset']: it for it in json.load(open(os.path.join(gsv_ab.OUT, 'set.json'), encoding='utf-8'))}
    asr = pipeline('automatic-speech-recognition', model=pick.MODEL, torch_dtype=torch.float16, device='cuda:0')
    res = {}
    for cond in CONDS:
        cers, hfs, best = [], [], {}
        for p in sorted(glob.glob(os.path.join(OUT, cond, '*.wav'))):
            a = os.path.basename(p).rsplit('_', 1)[0]
            x = pick.trim(audio_io.load_mono(p, 16000), 16000)
            said = asr({'raw': x.astype(np.float32), 'sampling_rate': 16000}, generate_kwargs={'language': 'zh', 'task': 'transcribe'})['text'].strip()
            e = pick.cer(items[a]['zh'], said)
            cers.append(e)
            best[a] = min(best.get(a, 9), e)
            f, P = welch(audio_io.load_mono(p, 24000), 24000, nperseg=2048)
            hfs.append(float(P[f > 6000].sum() / P.sum()))
        st = json.load(open(os.path.join(OUT, f'stats_{cond}.json')))
        att = st['takes'] + st['retries'] + st['failed']
        res[cond] = dict(lines=len(best), takes=len(cers), mean_cer=round(float(np.mean(cers)), 3),
                         takes_over_30pct=int(sum(c > 0.3 for c in cers)), best_of_3=round(float(np.mean(list(best.values()))), 3),
                         hf6k=round(float(np.mean(hfs)), 4), empty_rate=round(st['retries'] / att, 3) if att else None, gen=st)
        print(cond, res[cond], flush=True)
    json.dump(res, open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('dub')
    d.add_argument('cond', choices=list(CONDS))
    d.add_argument('--takes', type=int, default=3)
    sub.add_parser('score')
    a = ap.parse_args()
    dub(a.cond, a.takes) if a.cmd == 'dub' else score()
