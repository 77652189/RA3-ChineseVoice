"""A stand-alone AudioFile stream at data\\additionalmaps\\mapmetadata_<name>.* (works next to big mods).

The game opens every data\\additionalmaps\\mapmetadata_*.manifest it finds in the loaded archives (the retail
MapsExtra.big carries mapmetadata_ra3bonus this way), whatever config listed the archive. An AudioFile in such a
stream with the same type and instance id as one in the audio stream replaces it -- also when a mod (Corona) ships its
own copy of that AudioFile. So a mod launched with -modConfig, which brings its own data\\audio.* or mod.* stream and
puts it ahead of ours in the file search, still plays our clips, without a mod.manifest slot of our own and without
touching the mod's files. (Idea from Abgetrennter/RA3-VoicePacker; this is our own writer, no code taken.)

Engine rules for these streams (from RA3-VoicePacker's notes):
  - no referenced manifests (ReferencedManifestNameBuffer empty), or the boot crashes;
  - a unique stream name: never mapmetadata_mod / _global / _static / _audio;
  - no data\\mod.* stubs and no mod.str in the archive.

Layout written here (RA3 1.12 manifest v6, as data\\audio.manifest):
  manifest: 48-byte header, 48-byte entries, then the asset-reference, referenced-manifest-name, asset-name and
            source-file-name buffers; .bin / .relo / .imp each start with the stream checksum, then the chunks of
            each asset in manifest order.
  AudioFile instance: u32 0, u32 subtitle length, u32 subtitle pointer (relocated), u32 sample count, u32 rate,
            u32 header offset (relocated when set) + u32 header length (streamed clips keep their 8-byte SNR header
            here), u32 channels, then the strings / header. Its relocation chunk lists the pointer offsets.
  cdata:    data\\additionalmaps\\mapmetadata_<name>\\cdata\\<TypeId>.<TypeHash>.<InstanceId>.<InstanceHash>.cdata
"""
import re
import struct
import zlib

from . import refpack
from .game import AF_NUM_SAMPLES, AudioStream
from . import snr

HEADER = '<BBHIIIIIIIIIII'
ENTRY = '<12I'
RESERVED = {'mod', 'global', 'static', 'audio'}
SOURCE = b'audio:cnvoice.xml\0'


def _unpack(d):
    return refpack.decompress(d) if refpack.is_refpack(d) else d


def stream_prefix(name):
    if not re.fullmatch(r'[a-z0-9_]{1,40}', name) or name in RESERVED:
        raise ValueError(f'stream name must be unique lower-case ASCII, not {name!r}')
    return f'data\\additionalmaps\\mapmetadata_{name}'


class Retail:
    """The retail audio stream with each AudioFile's instance and relocation chunk, by short name."""

    def __init__(self, stream: AudioStream):
        self.stream = stream
        names = [f'data\\{stream.stream}.{x}' for x in ('manifest', 'relo')]
        f = stream.chain.read(names)
        m, r = (_unpack(f[n]) for n in names)
        self.header = struct.unpack_from(HEADER, m, 0)
        count = self.header[5]
        self.entries = [struct.unpack_from(ENTRY, m, 48 + k * 48) for k in range(count)]
        self.chunks = {}
        pb = pr = 4
        for a, e in zip(stream.assets, self.entries):
            assert (a.type_id, a.inst_id) == (e[0], e[1]) and e[10] == 0
            self.chunks[a.short_name.lower()] = (e, bytes(stream.bin[pb:pb + e[8]]), r[pr:pr + e[9]])
            pb, pr = pb + e[8], pr + e[9]


def build(name, retail: Retail, clips):
    """clips: {short_name: (cdata blob, sample count)} -> [(path, bytes)] of the whole stream.

    Each AudioFile keeps its type and instance id (that is what replaces the original) and gets a new instance hash,
    so its cdata name is our own. Streamed clips (header in the instance) get their in-instance SNR header rewritten
    for XAS and the new length, as AudioStream.bin_file does for the audio.bin."""
    prefix = stream_prefix(name)
    s = retail.stream
    entries, datas, relos, cdata, names = [], [], [], [], bytearray()
    for short in sorted(clips, key=str.lower):
        blob, n = clips[short]
        e, data, relo = retail.chunks[short.lower()]
        a = s.get(short)
        data = bytearray(data)
        struct.pack_into('<I', data, AF_NUM_SAMPLES, int(n))
        hp = s.header_in_bin(a)
        if hp is not None:
            sr, ch = s._layout(a)
            off = hp - a.bin_offset
            flags = struct.unpack_from('>I', data, off + 4)[0] >> 30
            struct.pack_into('>II', data, off, (snr.CODEC_XAS1 << 24) | ((ch - 1) << 18) | sr, (flags << 30) | int(n))
        ihash = zlib.crc32(bytes(data) + blob) ^ e[3]
        nm = a.name.encode('latin-1') + b'\0'
        entries.append([e[0], e[1], e[2], ihash, 0, 0, len(names), 0, len(data), len(relo), 0, 0])
        names += nm
        datas.append(bytes(data))
        relos.append(relo)
        cdata.append((f'{prefix}\\cdata\\{e[0]:08x}.{e[2]:08x}.{e[1]:08x}.{ihash:08x}.cdata', blob))
    checksum = zlib.crc32(b''.join(struct.pack('<4I', *x[:4]) for x in entries)) or 1
    h = list(retail.header)
    h[1] = retail.header[1]            # linked flag as the retail audio stream
    h[3] = checksum
    h[5] = len(entries)
    h[6] = sum(len(d) for d in datas)
    h[7] = max(len(d) for d in datas)
    h[8] = max(len(r) for r in relos)
    h[9] = 0
    h[10] = h[11] = 0                  # no asset references, no referenced manifests
    h[12] = len(names)
    h[13] = len(SOURCE)
    man = struct.pack(HEADER, *h) + b''.join(struct.pack(ENTRY, *e) for e in entries) + bytes(names) + SOURCE
    head = struct.pack('<I', checksum)
    return [(prefix + '.manifest', man), (prefix + '.bin', head + b''.join(datas)),
            (prefix + '.relo', head + b''.join(relos)), (prefix + '.imp', head)] + cdata


def encode(stream: AudioStream, short, pcm):
    """int16 mono at the asset's rate -> (cdata blob, sample count), laid out like AudioStream.cdata_files."""
    (path, blob), = stream.cdata_files({short: pcm})
    return blob, len(pcm)


def parse(man):
    """A written manifest -> (header, entries, names); for tests and checks."""
    man = _unpack(man)
    h = struct.unpack_from(HEADER, man, 0)
    E = [struct.unpack_from(ENTRY, man, 48 + k * 48) for k in range(h[5])]
    o = 48 + 48 * h[5] + h[10] + h[11]
    names = man[o:o + h[12]]
    return h, E, [names[e[6]:names.index(b'\0', e[6])].decode('latin-1') for e in E]


def clip_paths(big_path, stream: AudioStream):
    """{asset short name, lower case: path of its cdata inside one of our component archives}. Reads the slot-free
    stream's manifest when the archive has one, else (older builds, Uprising) the clips sit at the retail cdata paths."""
    from . import big
    inside = [n for n, _, _ in big.read_index(big_path)]
    mans = [n for n in inside if n.lower().startswith('data\\additionalmaps\\mapmetadata_') and n.lower().endswith('.manifest')]
    if not mans:
        have = {n.lower() for n in inside}
        return {a.short_name.lower(): a.cdata_path for a in stream.assets if a.cdata_path.lower() in have}
    out = {}
    for mp, raw in big.read_files(big_path, mans).items():
        prefix = mp[:-len('.manifest')]
        _, E, names = parse(raw)
        for e, n in zip(E, names):
            out[n.split(':', 1)[1].lower()] = f'{prefix}\\cdata\\{e[0]:08x}.{e[2]:08x}.{e[1]:08x}.{e[3]:08x}.cdata'
    return out
