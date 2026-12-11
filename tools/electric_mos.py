"""UTMOS (tarepan/SpeechMOS utmos22_strong, reference-free MOS predictor trained on TTS artefacts) as an electric-noise gauge.
  gsv venv:  python -I -X utf8 tools/electric_mos.py <out.json> label=glob [...] [--n 40]
Weights cache: work/qa/electric/hub (torch hub).  Scores are 1-5, higher = more natural; compare groups, not absolutes.
"""
import glob
import json
import os
import random
import sys
import numpy as np
import torch
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ra3voice import audio_io  # noqa: E402
torch.hub.set_dir(os.path.join(ROOT, 'work', 'qa', 'electric', 'hub'))
_M = None


def model():
    global _M
    if _M is None:
        _M = torch.hub.load('tarepan/SpeechMOS:v1.2.0', 'utmos22_strong', trust_repo=True).cuda().eval()
    return _M


def score(path):
    x = audio_io.load_mono(path, 16000)
    if len(x) < 8000:
        return None
    with torch.no_grad():
        return float(model()(torch.from_numpy(x)[None].cuda(), 16000)[0])


if __name__ == '__main__':
    a = sys.argv[1:]
    nmax = 40
    if '--n' in a:
        i = a.index('--n'); nmax = int(a[i + 1]); del a[i:i + 2]
    out, groups = a[0], a[1:]
    random.seed(1)
    res = {}
    for g in groups:
        lab, pat = g.split('=', 1)
        fs = sorted(glob.glob(pat))
        if len(fs) > nmax:
            fs = random.sample(fs, nmax)
        sc = [s for s in (score(f) for f in fs) if s is not None]
        res[lab] = dict(mean=round(float(np.mean(sc)), 3), sd=round(float(np.std(sc)), 3), n=len(sc))
        print(lab, res[lab], flush=True)
    json.dump(res, open(out, 'w'), indent=1)
