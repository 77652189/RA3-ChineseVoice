"""Voice consistency of a level's delivered lines (run with the IndexTTS venv python, like tools/speakers.py):

  third_party/index-tts/.venv/Scripts/python.exe -I -X utf8 tools/audit_voices.py [A4]

Per language and speaker: CAMPPlus fingerprint + median pitch of every delivered clip; flags a clip whose fingerprint is
far from its speaker's centre, or whose pitch is more than 4 semitones from the speaker's median, and any two speakers
whose centres are closer than 0.6 (hard to tell apart / a voice swapped). Writes work/campaign/audit_voices_<level>.json.
"""
import glob
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import speakers  # noqa: E402


def main(level='A4'):
    fp = speakers.Fingerprint()
    out = {'speakers': {}, 'flags': []}
    for lang in ('zh', 'en'):
        d = os.path.join(ROOT, 'work', 'campaign', lang, level)
        man = {e['event']: e for e in json.load(open(os.path.join(d, 'manifest.json'), encoding='utf-8')) if 'event' in e}
        by = {}
        for ev, e in man.items():
            p = os.path.join(d, ev + '.wav')
            if not os.path.exists(p):
                continue
            y = speakers.load_16k(p)
            if len(y) < 16000 * 0.8:
                continue
            by.setdefault(e['who'], []).append((ev, fp(y), speakers.median_f0(y)))
        cent = {}
        for who, rows in by.items():
            E = np.array([r[1] for r in rows])
            c = E.mean(0)
            c /= np.linalg.norm(c) + 1e-9
            cent[who] = c
            f0 = np.array([r[2] for r in rows if r[2] > 0])
            med = float(np.median(f0)) if len(f0) else 0
            sims = E @ c
            out['speakers'][f'{lang}/{who}'] = {'n': len(rows), 'f0_median': round(med, 1), 'sim_mean': round(float(sims.mean()), 3),
                                                'sim_min': round(float(sims.min()), 3)}
            for (ev, e, f0v), s in zip(rows, sims):
                semis = 12 * np.log2(f0v / med) if f0v > 0 and med > 0 else 0
                if s < 0.6:
                    out['flags'].append(f'{lang} {ev} {who}: 指纹离本人中心远 sim={s:.2f}')
                if abs(semis) > 4:
                    out['flags'].append(f'{lang} {ev} {who}: 音高偏离中位 {semis:+.1f} 半音')
        ws = sorted(cent)
        for i in range(len(ws)):
            for j in range(i + 1, len(ws)):
                s = float(cent[ws[i]] @ cent[ws[j]])
                out['speakers'][f'{lang}/{ws[i]}~{ws[j]}'] = round(s, 3)
                if s > 0.6:
                    out['flags'].append(f'{lang}: {ws[i]} 和 {ws[j]} 的音色太像 sim={s:.2f}')
    json.dump(out, open(os.path.join(ROOT, 'work', 'campaign', f'audit_voices_{level}.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for k, v in out['speakers'].items():
        print(k, v)
    print(len(out['flags']), 'flags')
    for f in out['flags'][:40]:
        print('  ', f)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'A4')
