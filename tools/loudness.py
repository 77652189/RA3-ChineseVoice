"""Loudness of the campaign voices: measure (LUFS, sample/true peak), compare with the retail audio, normalise.

  python -X utf8 tools/loudness.py ref                 -> work/campaign/loudness_ref.json: retail EVA, unit voices, mission
                                                          dialogue by speaker group (integrated LUFS, true peak)
  python -X utf8 tools/loudness.py report [--lang zh] [--level A4]  -> per speaker table of our delivered lines
  python -X utf8 tools/loudness.py fix [--lang zh] [--level A4]     -> normalise the delivered CNV_*.wav in place
                                                                       (same step `campaign_lines.py pick` runs on every line)

Target (TARGET_LUFS, CEILING_DBTP): measured on the retail lines of the same kind (see work/campaign/loudness_ref.json and
docs/campaign_voice.md section 8). One gain per clip, then a plain peak limit; no compression, so the performance stays as is.
`normalize` is idempotent: a clip already at the target is left (within TOLERANCE_LU).
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ra3voice import audio_io  # noqa: E402

TARGET_LUFS = -14.0       # 2026-11-03: retail dialogue sits at -12.3 (EVA, intel officers) .. -14.6 (commanders), see ref
CEILING_DBTP = -1.0
TOLERANCE_LU = 0.5
REF_JSON = os.path.join(ROOT, 'work', 'campaign', 'loudness_ref.json')
SR = 48000


def _meter(sr):
    import pyloudnorm as pyln
    return pyln.Meter(sr)


def true_peak_db(x, sr):
    from scipy.signal import resample_poly
    y = resample_poly(x, 4, 1)
    return 20 * np.log10(max(float(np.max(np.abs(y))), 1e-9))


def measure_array(x, sr):
    """(integrated LUFS, true peak dBTP) of a float mono signal; LUFS is None if the clip is too short or silent."""
    if len(x) < sr * 0.4 or not np.any(x):
        return None, true_peak_db(x, sr) if len(x) else -120.0
    lufs = _meter(sr).integrated_loudness(x.astype(np.float64))
    return (float(lufs) if np.isfinite(lufs) else None), true_peak_db(x, sr)


def measure(path):
    x = audio_io.load_mono(path, SR)
    return measure_array(x, SR)


def limit(x, sr, ceiling_db=CEILING_DBTP):
    """Lookahead peak limiter: only the samples that would pass the ceiling are pulled down, smoothly (3 ms lookahead,
    80 ms release). Retail dialogue is limited the same way (peaks at 0 dBFS at -12 LUFS)."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    c = 10 ** ((ceiling_db - 0.3) / 20)          # a little under, the true-peak check below does the rest
    need = np.minimum(1.0, c / np.maximum(np.abs(x), 1e-9))
    look = max(1, int(0.003 * sr))
    g = minimum_filter1d(need, size=2 * look + 1, origin=-look)       # look ahead: the gain is already down when the peak arrives
    g = uniform_filter1d(g, size=2 * look + 1)
    g = np.minimum(g, need)
    a = np.exp(-1.0 / (0.08 * sr))
    out = np.empty_like(g)
    prev = 1.0
    for i, v in enumerate(g):                    # release: the gain comes back up slowly, never above what the peak allows
        prev = v if v < prev else prev * a + (1 - a)
        out[i] = prev if prev < 1.0 else 1.0
    y = x * out
    tp = true_peak_db(y, sr)
    if tp > ceiling_db:
        y = y * 10 ** ((ceiling_db - tp) / 20)
    return y.astype(np.float32)


def compress(x, sr, lufs, ratio=4.0, over_db=2.0):
    """Gentle feed-forward compressor ahead of the limiter: levels more than `over_db` above the clip's own loudness are
    pulled down by (1 - 1/ratio) of the excess (10 ms attack, 120 ms release on the peak envelope). Retail dialogue has
    a peak-to-loudness ratio of about 12 dB; the TTS clips are around 20 dB, so reaching retail loudness under a
    -1 dBTP ceiling needs the top few dB brought in, and this does it by ear-friendly slow gain instead of letting
    the limiter chop the peaks."""
    a = np.abs(x).astype(np.float64)
    att, rel = np.exp(-1 / (0.010 * sr)), np.exp(-1 / (0.120 * sr))
    env = np.empty_like(a)
    prev = 0.0
    for i, v in enumerate(a):
        prev = v + att * (prev - v) if v > prev else v + rel * (prev - v)
        env[i] = prev
    env_db = 20 * np.log10(np.maximum(env, 1e-6))
    thr = lufs + over_db
    gr_db = -np.maximum(env_db - thr, 0.0) * (1 - 1 / ratio)
    return (x * 10 ** (gr_db / 20)).astype(np.float32)


def normalize(x, sr=SR, target=TARGET_LUFS, ceiling=CEILING_DBTP):
    """compress -> gain -> limiter so the clip reads `target` LUFS with true peak <= `ceiling`. Returns (y, lufs_in, gain_db).
    Loops a few times because compression and limiting lower the loudness a little; a clip that cannot reach the target
    ends a bit under it, never over the ceiling."""
    lufs, tp = measure_array(x, sr)
    if lufs is None:
        return x, None, 0.0
    c = compress(x, sr, lufs) if tp - lufs > 14 else x    # only the peaky ones; a clip already close to retail's range is left alone
    gain = target - (measure_array(c, sr)[0] or lufs)
    y = c
    for _ in range(5):
        y = limit((c * 10 ** (gain / 20)).astype(np.float32), sr, ceiling - 0.4)   # margin: resampling shifts the true peak a little
        got = measure_array(y, sr)[0]
        if got is None or abs(got - target) < 0.15:
            break
        gain += target - got
    return y, lufs, gain


def normalize_file(path, **kw):
    """Normalise a 16-bit wav in place; returns (lufs_in, gain_db, lufs_out). Keeps the file's sample rate."""
    import wave
    with wave.open(path) as w:
        sr = w.getframerate()
    x = audio_io.load_mono(path, sr)
    lufs, tp = measure_array(x, sr)
    if lufs is None:
        return None, 0.0, None
    target = kw.get('target', TARGET_LUFS)
    if abs(lufs - target) <= TOLERANCE_LU and tp <= CEILING_DBTP + 0.05:
        return lufs, 0.0, lufs
    y, lufs_in, gain = normalize(x, sr, **kw)
    audio_io.save_wav(path, audio_io.to_int16(y), sr)
    out = measure_array(y, sr)[0]
    return lufs_in, gain, out


# ---------------------------------------------------------------- reports
def ref_groups():
    """Retail audio extracted by the catalogs: original/<kind>/*.wav -> {group: [paths]}."""
    out = {}
    for p in glob.glob(os.path.join(ROOT, 'original', 'eva', '*.wav')):
        out.setdefault('EVA（原版播报）', []).append(p)
    for side in ('allied', 'soviet', 'empire', 'commander'):
        for p in glob.glob(os.path.join(ROOT, 'original', side, '*.wav')):
            out.setdefault('单位语音：' + side, []).append(p)
    for p in glob.glob(os.path.join(ROOT, 'original', 'mission', '*.wav')):
        n = os.path.basename(p)[:-4]
        m = re.match(r'^(M[A-Za-z]{1,6}\d*_[A-Za-z]+?)(?=\d|$)', n)
        g = m[1] if m else n
        g = re.sub(r'^M[A-Z]\d+_', 'MxNN_', g)         # MA01_AlliedIntel -> MxNN_AlliedIntel
        g = re.sub(r'^MX[A-Za-z]*\d*_', 'MXlevel_', g)
        out.setdefault('任务对白：' + g, []).append(p)
    return out


def stats(paths, limit=60):
    rng = np.random.default_rng(1)
    paths = list(paths)
    if len(paths) > limit:
        paths = [paths[i] for i in sorted(rng.choice(len(paths), limit, replace=False))]
    ls, tps = [], []
    for p in paths:
        try:
            l, t = measure(p)
        except Exception:  # noqa: BLE001 — a clip that does not decode is just not counted
            continue
        if l is not None:
            ls.append(l)
            tps.append(t)
    if not ls:
        return None
    return {'n': len(ls), 'lufs_median': round(float(np.median(ls)), 1), 'lufs_p10': round(float(np.percentile(ls, 10)), 1),
            'lufs_p90': round(float(np.percentile(ls, 90)), 1), 'tp_max': round(float(max(tps)), 1)}


def cmd_ref():
    res = {}
    for g, ps in sorted(ref_groups().items()):
        s = stats(ps)
        if s:
            res[g] = s
    json.dump(res, open(REF_JSON, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for g, s in res.items():
        if s['n'] >= 8:
            print(f"{g:34s} n={s['n']:3d}  LUFS 中位 {s['lufs_median']:6.1f}  (P10 {s['lufs_p10']:6.1f} ~ P90 {s['lufs_p90']:6.1f})  峰值最大 {s['tp_max']:5.1f} dBTP")


def delivered_dirs(lang, level):
    base = os.path.join(ROOT, 'work', 'campaign', lang)
    return [d for d in sorted(glob.glob(os.path.join(base, level or '*'))) if os.path.isfile(os.path.join(d, 'manifest.json'))]


def cmd_report(lang, level):
    for d in delivered_dirs(lang, level):
        man = json.load(open(os.path.join(d, 'manifest.json'), encoding='utf-8'))
        by = {}
        for e in man:
            if 'event' not in e:
                continue
            p = os.path.join(d, e['event'] + '.wav')
            if os.path.exists(p):
                l, t = measure(p)
                by.setdefault(e['who'], []).append((e['event'], l, t))
        print(f'## {lang}/{os.path.basename(d)}  目标 {TARGET_LUFS} LUFS')
        for who, rows in sorted(by.items()):
            ls = [r[1] for r in rows if r[1] is not None]
            if ls:
                print(f'{who:8s} n={len(rows):3d}  LUFS 中位 {np.median(ls):6.1f}  最小 {min(ls):6.1f}  最大 {max(ls):6.1f}  '
                      f'峰值最大 {max(r[2] for r in rows):5.1f} dBTP')


def cmd_fix(lang, level):
    for d in delivered_dirs(lang, level):
        n = 0
        for p in sorted(glob.glob(os.path.join(d, 'CNV_*.wav'))):
            lin, gain, lout = normalize_file(p)
            if gain:
                n += 1
        # manifest durations do not change (gain only)
        print(f'{lang}/{os.path.basename(d)}: {n} clips changed')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['ref', 'report', 'fix'])
    ap.add_argument('--lang', default='zh')
    ap.add_argument('--level')
    a = ap.parse_args()
    {'ref': cmd_ref, 'report': lambda: cmd_report(a.lang, a.level), 'fix': lambda: cmd_fix(a.lang, a.level)}[a.cmd]()
