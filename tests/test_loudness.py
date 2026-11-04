"""Every delivered campaign line goes through tools/loudness.normalize (campaign_lines.pick): target loudness, true-peak
ceiling, and a second pass leaves the clip alone."""
import os
import sys
import tempfile

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
pytest.importorskip('pyloudnorm')
import loudness as L  # noqa: E402
from ra3voice import audio_io  # noqa: E402

SR = 24000


def speechlike(peaky, seed=0):
    """Voiced bursts (harmonics with a syllable envelope) plus a few transient spikes when `peaky`."""
    rng = np.random.default_rng(seed)
    t = np.arange(SR * 3) / SR
    f0 = 110 + 15 * np.sin(2 * np.pi * 0.7 * t)
    x = sum(np.sin(2 * np.pi * np.cumsum(f0) / SR * k) / k for k in range(1, 12))
    x = x * (0.5 + 0.5 * np.sin(2 * np.pi * 3.5 * t)) ** 2
    x = x + 0.003 * rng.standard_normal(len(x))
    if peaky:
        for i in rng.integers(1000, len(x) - 1000, 6):
            x[i:i + 20] += 6.0 * np.hanning(20)
    return (0.05 * x / np.max(np.abs(x))).astype(np.float32)


@pytest.mark.parametrize('peaky', [False, True])
def test_normalize_hits_target_under_ceiling(peaky):
    y, lin, gain = L.normalize(speechlike(peaky), SR)
    lufs, tp = L.measure_array(y, SR)
    assert tp <= L.CEILING_DBTP + 0.05
    assert abs(lufs - L.TARGET_LUFS) < 1.0 or tp > L.CEILING_DBTP - 0.5       # at the target, or limited by the ceiling


def test_second_pass_leaves_clip_alone():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'a.wav')
        audio_io.save_wav(p, audio_io.to_int16(speechlike(True)), SR)
        L.normalize_file(p)
        before = open(p, 'rb').read()
        lin, gain, lout = L.normalize_file(p)
        assert gain == 0.0 and open(p, 'rb').read() == before
