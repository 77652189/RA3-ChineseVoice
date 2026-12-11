"""Listening page for the GPT-SoVITS electric-noise trial: reference / v5dev (current) / v5dev cfg 1.8 / v2ProPlus (English ref) /
v2ProPlus (Chinese ref, Gigafortress only), with UTMOS.  python -I -X utf8 tools/electric_page.py  (default python; needs ffmpeg)
-> work/qa/electric/index.html"""
import html
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, ROOT)
import gsv_electric as ge  # noqa: E402
import narr_gigafort as ng  # noqa: E402
W = os.path.join(ROOT, 'work', 'qa', 'electric')
FF = ng.FFMPEG
COLS = [('base', 'v5dev（现用）'), ('cfg18', 'v5dev 引导强度 1.8'), ('v2pp', 'v2ProPlus（英文参考）'), ('v5_zh', 'v5dev（中文参考）'), ('v2pp_zh', 'v2ProPlus（中文参考）')]


def mp3(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        subprocess.run([FF, '-y', '-loglevel', 'error', '-i', src, '-b:a', '112k', dst], check=True)


def main():
    sys.path.insert(0, os.path.join(ROOT, 'third_party', 'gpt-sovits', '.venv', 'Lib', 'site-packages'))
    mos = {}
    for f in ('mos2.json', 'mos3.json'):
        mos.update(json.load(open(os.path.join(W, f))))
    rows = []
    for tag, name, text, ref, ptext, plang in ge.sets():
        cells = f'<td><audio controls preload=none src="mp3/ref_{tag}_{name}.mp3"></audio><div class=mut>参考</div></td>'
        mp3(ref, os.path.join(W, 'mp3', f'ref_{tag}_{name}.mp3'))
        for c, _ in COLS:
            ps = [os.path.join(W, 'gen', c, f'{tag}_{name}_{k}.wav') for k in range(2)]
            if not os.path.exists(ps[0]):
                cells += '<td class=mut>—</td>'
                continue
            a = ''
            for k, p in enumerate(ps):
                mp3(p, os.path.join(W, 'mp3', f'{c}_{tag}_{name}_{k}.mp3'))
                a += f'<audio controls preload=none src="mp3/{c}_{tag}_{name}_{k}.mp3"></audio>'
            cells += f'<td>{a}</td>'
        rows.append(f'<tr><td class=n>{"旁白" if tag == "ng" else "电影"}</td><td class=zh>{html.escape(text)}</td>{cells}</tr>')
    sm = lambda k: f'{mos[k]["mean"]:.2f}' if k in mos else '—'
    stat = '<tr><th colspan=2>UTMOS 平均（越高越像自然人声）</th><th>参考 电影 3.36 / 要塞 2.44</th>' + ''.join(
        f'<th>电影 {sm(c + "_mv")} · 旁白 {sm(c + "_ng")}</th>' for c, _ in COLS) + '</tr>'
    doc = f'''<!doctype html><meta charset=utf-8><title>GPT-SoVITS 电音定位</title>
<style>
:root{{--bg:#15171b;--fg:#ddd;--mut:#999;--line:#333}}
@media (prefers-color-scheme: light){{:root{{--bg:#fafafa;--fg:#222;--mut:#666;--line:#ddd}}}}
body{{font-family:"Microsoft YaHei UI",sans-serif;background:var(--bg);color:var(--fg);margin:24px;max-width:1500px}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:6px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left;font-size:13px}}
.zh{{width:18%}}.mut{{color:var(--mut);font-size:12px}}.n{{color:var(--mut)}}audio{{width:190px;height:30px;display:block;margin-bottom:2px}}
</style>
<h1>GPT-SoVITS 电音定位</h1>
<p>每格两遍（同一句、不同随机种子）。请重点听：现用的 v5dev 那列有没有电音，v2ProPlus 两列是不是干净。「电影」行的参考是干净的英文真人原声，「旁白」行的参考是超级要塞原声（它自带机械处理）。<br>
结论先说：引导强度调 0/0.6 会崩（UTMOS 掉到 1.3~1.6），调 1.8/2.5 或步数 64 没有改善；换 v2ProPlus 在同样的参考下 UTMOS 明显更高。「v5dev（中文参考）」只有旁白行（中文参考只有超级要塞的）。UTMOS 是旁证，最终以耳朵为准。</p>
<table><tr><th>类型</th><th>句子</th><th>参考原声</th>{"".join(f"<th>{n}</th>" for _, n in COLS)}</tr>{stat}{"".join(rows)}</table>'''
    open(os.path.join(W, 'index.html'), 'w', encoding='utf-8').write(doc)
    print(os.path.join(W, 'index.html'))


main()
