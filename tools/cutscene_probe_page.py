"""读 work/cutscene_probe/results.json 和 notes.json，出试听页 work/cutscene_probe/index.html。"""
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, 'work', 'cutscene_probe')
TEXT = {}
for lang in ('zh', 'en'):
    for it in json.load(open(os.path.join(ROOT, 'work', 'campaign', lang, 'A4', 'manifest.json'), encoding='utf8')):
        if 'event' in it:
            TEXT[f"{lang}_{it['event']}"] = it['text']
CLIPS = ['zh_CNV_A4_004', 'zh_CNV_A4_050', 'en_CNV_A4_050', 'en_CNV_A4_021']
MODELS = [('infinitetalk', 'InfiniteTalk（Wan2.1 14B Q4_K_M，6 步，480x480 生成）'),
          ('echomimic', 'EchoMimicV3 Flash（1.3B，8 步，512x512 生成）')]


def card(key, rec):
    if not rec:
        return '<div class="card"><p class="bad">没有结果</p></div>'
    if not rec.get('ok'):
        return f'<div class="card"><p class="bad">失败：{html.escape(rec.get("error", "")[:300])}</p></div>'
    mm = round((rec['vram_peak_mib'] - rec['vram_base_mib']) / 1024, 1)
    cold = '（含模型冷加载）' if rec.get('cold_start') else ''
    return (f'<div class="card"><video src="{rec["file"]}" controls loop preload="metadata" width="288" height="288"></video>'
            f'<p><b>{rec["seconds"] / 60:.1f} 分钟</b>{cold}　显存峰值 {rec["vram_peak_mib"] / 1024:.1f} GB'
            f'（比空闲多 {mm} GB）</p></div>')


def main():
    res = json.load(open(os.path.join(PROBE, 'results.json'), encoding='utf8'))
    notes = {}
    p = os.path.join(PROBE, 'notes.json')
    if os.path.exists(p):
        notes = json.load(open(p, encoding='utf8'))
    out = ['<!doctype html><meta charset="utf-8"><title>通讯画面试验</title><style>',
           'body{font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif;max-width:1500px;margin:20px auto;padding:0 16px;background:#14181f;color:#dde}',
           'h2{margin-top:32px;border-bottom:1px solid #345;padding-bottom:4px}.row{display:flex;flex-wrap:wrap;gap:16px}',
           '.card{background:#1d2430;padding:10px;border-radius:6px;width:300px}.bad{color:#f88}.txt{color:#9ab;font-size:13px;min-height:3.2em}',
           '.note{background:#1d2430;padding:8px 14px;border-left:3px solid #58a;margin:8px 0}video{background:#000;display:block}</style>',
           '<h1>通讯画面试验：说话头像 + H3 过场镜头</h1>',
           '<p>同一张沃斯定妆照，每句话各跑一遍，输出 288×288 / 24 fps。耗时是 ComfyUI 里整条 workflow 的时间；显存是整张卡的峰值（nvidia-smi 轮询，含桌面约 2 GB）。显卡 RTX 5060 Ti 16 GB。</p>']
    for m, title in MODELS:
        out.append(f'<h2>{html.escape(title)}</h2>')
        if notes.get(m):
            out.append(f'<div class="note">{html.escape(notes[m])}</div>')
        out.append('<div class="row">')
        for c in CLIPS:
            out.append(f'<div><div class="txt">{html.escape(c)}<br>{html.escape(TEXT.get(c, ""))}</div>{card(c, res.get(f"{m}/{c}"))}</div>')
        out.append('</div>')
    out.append('<h2>MiniMax H3 本地试跑：A4 雪祭会场（纯文字生成，turbo 8 步，INT4 W4A8 版）</h2>')
    if notes.get('h3'):
        out.append(f'<div class="note">{html.escape(notes["h3"])}</div>')
    out.append('<div class="row">')
    for key, rec in res.items():
        if not key.startswith('h3/'):
            continue
        title = html.escape(key[3:] + '　' + rec.get('size', ''))
        if rec.get('ok'):
            w = 768 if '720p' in key else 520
            ram = f'　内存峰值 {rec["ram_used_peak_mib"] / 1024:.1f} / {rec["ram_total_mib"] / 1024:.0f} GB' if rec.get('ram_used_peak_mib') else ''
            step = f'　{rec["sec_per_step"]} 秒/步' if rec.get('sec_per_step') else ''
            note = f'<br>{html.escape(rec["note"])}' if rec.get('note') else ''
            out.append(f'<div class="card" style="width:{w + 20}px"><div class="txt">{title}</div>'
                       f'<video src="{rec["file"]}" controls loop width="{w}"></video>'
                       f'<p><b>{rec["seconds"] / 60:.1f} 分钟</b>{step}　显存峰值 {rec["vram_peak_mib"] / 1024:.1f} GB{ram}{note}</p></div>')
        else:
            out.append(f'<div class="card" style="width:520px"><div class="txt">{title}</div><p class="bad">{html.escape(rec.get("error", ""))}</p></div>')
    out.append('</div>')
    open(os.path.join(PROBE, 'index.html'), 'w', encoding='utf8').write('\n'.join(out))
    print('写出', os.path.join(PROBE, 'index.html'))


if __name__ == '__main__':
    main()
