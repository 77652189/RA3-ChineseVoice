"""Logic CRCs a RA3 replay recorded (order 0x1221, every 45 logic frames, also in solo games).

    python -I -X utf8 replay_crc.py A.RA3Replay [B.RA3Replay]
One file: header (map, seed), frame -> crc. Two files: the first frame where they differ.
"""
import re, struct, sys

END = b'\xff\xff\xff\x7fRA3 REPLAY FOOTER'


def chunks(d):
    end = d.rfind(END)
    head = re.search(rb'M=[^\x00]*', d).end()

    def ok(o):
        while o < end:
            if o + 13 > len(d):
                return False
            t, ty, sz = struct.unpack_from('<IBI', d, o)
            if ty not in (1, 2, 3, 4) or o + 13 + sz > len(d) or struct.unpack_from('<I', d, o + 9 + sz)[0]:
                return False
            o += 13 + sz
        return o == end
    o = next(o for o in range(head, end) if ok(o))
    while o < end:
        t, ty, sz = struct.unpack_from('<IBI', d, o)
        yield t, ty, d[o + 9:o + 9 + sz]
        o += 13 + sz


def load(path):
    d = open(path, 'rb').read()
    head = re.search(rb'M=[^\x00]*', d).group(0).decode('latin-1')
    crcs = {}
    for t, ty, body in chunks(d):
        # 01 <player u32> 21 12 00 <crc u32> 18 00 00 00 00 <frame u32> 12 00 00 ff
        if ty == 1 and body[5:8] == b'\x21\x12\x00':
            crc, frame = struct.unpack_from('<I', body, 8)[0], struct.unpack_from('<I', body, 17)[0]
            crcs[frame] = crc
    return head, crcs


if __name__ == '__main__':
    a = load(sys.argv[1])
    if len(sys.argv) == 2:
        print(a[0])
        for f, c in sorted(a[1].items()):
            print(f'{f:7d} {f / 15:7.1f}s {c:08X}')
    else:
        b = load(sys.argv[2])
        common = sorted(set(a[1]) & set(b[1]))
        bad = [f for f in common if a[1][f] != b[1][f]]
        print(f'{len(common)} CRCs in both, frames {common[0]}..{common[-1]}' if common else 'no common frames')
        print(f'first mismatch at frame {bad[0]} ({bad[0] / 15:.1f}s), {len(bad)} differ' if bad else 'all match')
