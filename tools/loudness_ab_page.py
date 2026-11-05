"""Before/after page for the loudness step: work/campaign/loudness_ab/index.html (our clips as delivered before and after,
next to a retail clip, so the ear can judge level and limiter artefacts)."""
import glob
import html
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loudness as L  # noqa: E402

ROOT = L.ROOT
OUT = os.path.join(ROOT, 'work', 'campaign', 'loudness_ab')
PICKS = [('en', 'A4', 'A4_022', '司令（男声，英文）'), ('en', 'A4', 'A4_070', '科尔（男声，英文）'),
         ('en', 'A4', 'A4_012', '司令（男声，英文，变化最大的一句）'), ('zh', 'A4', 'A4_058', '沃斯（中文）'),
         ('en', 'A4', 'A4_090', '沃斯（英文）'), ('zh', 'A4', 'A4_052', '播报（中文，新造的播报音色）')]


def lufs(p):
    v = L.measure(p)
    return f'{v[0]:.1f} LUFS，真峰值 {v[1]:.1f} dBTP' if v[0] is not None else ''


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for lang, level, lid, label in PICKS:
        old = os.path.join(ROOT, 'work', 'campaign', '_prefix_loudness', lang, level, f'CNV_{lid}.wav')
        new = os.path.join(ROOT, 'work', 'campaign', lang, level, f'CNV_{lid}.wav')
        if not (os.path.exists(old) and os.path.exists(new)):
            continue
        man = {e['event']: e for e in json.load(open(os.path.join(ROOT, 'work', 'campaign', lang, level, 'manifest.json'), encoding='utf-8')) if 'event' in e}
        text = man.get(f'CNV_{lid}', {}).get('text', '')
        for tag, p in (('before', old), ('after', new)):
            shutil.copy(p, os.path.join(OUT, f'{lang}_{lid}_{tag}.wav'))
        rows.append((label, text, f'{lang}_{lid}_before.wav', lufs(old), f'{lang}_{lid}_after.wav', lufs(new)))
    refs = []
    for tag, pat in (('原版：盟军情报官（任务对白）', 'original/mission/MA0*_AlliedIntel*.wav'), ('原版：EVA 播报', 'original/eva/Aeva_*.wav'),
                     ('原版：指挥官（单位语音）', 'original/commander/*.wav')):
        fs = sorted(glob.glob(os.path.join(ROOT, pat)))
        if fs:
            f = fs[len(fs) // 3]
            shutil.copy(f, os.path.join(OUT, os.path.basename(f)))
            refs.append((tag, os.path.basename(f), lufs(f)))
    h = ['<!doctype html><meta charset="utf-8"><title>响度处理前后</title><style>body{font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif;max-width:1000px;margin:20px auto;padding:0 16px;background:#14181f;color:#dde}',
         'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #345;padding:6px 8px;text-align:left;vertical-align:top}.s{color:#9ab;font-size:13px}audio{width:260px}</style>',
         f'<h1>A4 配音响度：处理前 / 处理后</h1><p>目标 {L.TARGET_LUFS} LUFS，真峰值 ≤ {L.CEILING_DBTP} dBTP。方法：太峰值的句子先轻压缩，再统一增益，最后前瞻限幅（原版对白也是这样母带的）。请耳朵判断：男声有没有被削得发糊、有没有"抽气"声。</p>',
         '<table><tr><th>角色 / 台词</th><th>处理前</th><th>处理后</th></tr>']
    for label, text, b, lb, a, la in rows:
        h.append(f'<tr><td><b>{html.escape(label)}</b><br><span class="s">{html.escape(text)}</span></td>'
                 f'<td><audio controls src="{b}"></audio><br><span class="s">{lb}</span></td><td><audio controls src="{a}"></audio><br><span class="s">{la}</span></td></tr>')
    h.append('</table><h2>原版对照（同一个页面里比大小声）</h2><table>')
    for tag, f, l in refs:
        h.append(f'<tr><td>{html.escape(tag)}</td><td><audio controls src="{f}"></audio><br><span class="s">{l}</span></td></tr>')
    h.append('</table>')
    if os.path.exists(os.path.join(OUT, 'i14.html')):      # tools/voice_i14.py page
        h.append('<p><a href="i14.html">I14：英文播报和沃斯音色候选试听 →</a></p>')
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write('\n'.join(h))
    print('写出', os.path.join(OUT, 'index.html'))


if __name__ == '__main__':
    main()
