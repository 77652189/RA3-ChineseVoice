"""Slot-free AudioFile streams (ra3voice/slotfree.py). Run: python -I tests/test_slotfree.py   (or pytest)"""
import os
import struct
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ra3voice import big, refpack, slotfree, snr                          # noqa: E402
from ra3voice.game import AF_NUM_SAMPLES, AudioStream, chain_for_game     # noqa: E402

RA3 = r'C:\Program Files (x86)\Steam\steamapps\common\Command and Conquer Red Alert 3'
_stream = []


def stream():
    if not _stream:
        _stream.append(AudioStream(chain_for_game(RA3)) if os.path.isdir(RA3) else None)
    return _stream[0]


def tone(n, hz=1000.0, sr=48000):
    return (np.sin(2 * np.pi * hz * np.arange(n) / sr) * 8000).astype(np.int16)


def test_stream_names():
    assert slotfree.stream_prefix('cnvoice_eva') == 'data\\additionalmaps\\mapmetadata_cnvoice_eva'
    for bad in ('mod', 'global', 'static', 'audio', 'Has Space', 'UPPER', ''):
        try:
            slotfree.stream_prefix(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_build_layout():
    s = stream()
    if s is None:
        print('skip: RA3 not installed')
        return
    retail = slotfree.Retail(s)
    unit, mission = 'AUPeace_VoiSelUndFirb', 'MA01_AlliedIntel01'      # header in the cdata / in the instance
    assert s.header_in_bin(s.get(unit)) is None and s.header_in_bin(s.get(mission)) is not None
    clips = {n: slotfree.encode(s, n, tone(n_)) for n, n_ in ((unit, 30001), (mission, 50003))}
    files = dict(slotfree.build('cnvoice_test', retail, clips))
    pre = 'data\\additionalmaps\\mapmetadata_cnvoice_test'
    assert {pre + x for x in ('.manifest', '.bin', '.relo', '.imp')} <= set(files)
    assert not any(n.lower().startswith('data\\mod') or n.lower().endswith('.str') for n in files)
    h, E, names = slotfree.parse(files[pre + '.manifest'])
    assert h[2] == 6 and h[4] == retail.header[4]          # manifest v6, the audio stream's AllTypesHash
    assert h[10] == 0 and h[11] == 0                       # no asset references, no referenced manifests
    assert names == ['AudioFile:' + unit, 'AudioFile:' + mission]       # by short name, case ignored
    for x in ('.bin', '.relo', '.imp'):                    # each starts with the stream checksum
        assert struct.unpack_from('<I', files[pre + x], 0)[0] == h[3]
    b, pos = files[pre + '.bin'], 4
    for e, n in zip(E, names):
        a = s.get(n.split(':')[1])
        orig = slotfree.Retail(s).chunks[a.short_name.lower()][0]
        assert (e[0], e[1], e[2]) == (orig[0], orig[1], orig[2]) and e[3] != orig[3]   # same asset, our own hash
        data = b[pos:pos + e[8]]
        pos += e[8]
        want = len(tone(30001 if a.short_name == unit else 50003))
        assert struct.unpack_from('<I', data, AF_NUM_SAMPLES)[0] == want
        cd = f'{pre}\\cdata\\{e[0]:08x}.{e[2]:08x}.{e[1]:08x}.{e[3]:08x}.cdata'
        assert files[cd] == clips[a.short_name][0]
        if a.short_name == mission:                         # in-instance SNR header: XAS, new length
            off = s.header_in_bin(a) - a.bin_offset
            w0, w1 = struct.unpack_from('>II', data, off)
            assert w0 >> 24 == snr.CODEC_XAS1 and w1 & 0x3FFFFFFF == want
    assert pos == len(b)
    # clip_paths finds every clip, and the old layout still resolves through the retail paths
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'CNVoice_test.big')
        big.write(p, list(files.items()))
        at = slotfree.clip_paths(p, s)
        assert set(at) == {unit.lower(), mission.lower()} and all(v in files for v in at.values())
        pcm, _ = s.decode_replacement(s.get(mission), big.read_files(p, [at[mission.lower()]])[at[mission.lower()]])
        assert len(pcm) == 50003
        q = os.path.join(d, 'old.big')
        big.write(q, s.cdata_files({unit: tone(1000)}))
        assert slotfree.clip_paths(q, s) == {unit.lower(): s.get(unit).cdata_path}


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            f()
            print('ok', k)
