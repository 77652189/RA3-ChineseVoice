"""直播弹幕高频问题库：命中就直接套用预设答案，不占用DeepSeek调用额度，也没有转述失真的风险。

  python -I -X utf8 tools/live_faq.py test     # 对 work/live/danmaku_bench.json 跑一遍命中情况

匹配规则很简单：work/live/faq.json 每条有若干关键词组（keywords），一条弹幕命中任意一组（组内关键词全部
出现在弹幕里）就算命中该FAQ。先用关键词覆盖最常见的问题；等攒了真实弹幕数据，再考虑升级成embedding匹配。
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAQ_PATH = os.path.join(ROOT, 'work', 'live', 'faq.json')


def load_faq(path=FAQ_PATH):
    return json.load(open(path, encoding='utf-8'))


def match(text, faq=None):
    """Return the first FAQ entry whose keyword group is fully contained in text, or None."""
    faq = faq if faq is not None else load_faq()
    for entry in faq:
        if any(all(k in text for k in group) for group in entry['keywords']):
            return entry
    return None


def test():
    faq = load_faq()
    bench = json.load(open(os.path.join(ROOT, 'work', 'live', 'danmaku_bench.json'), encoding='utf-8'))
    ok = 0
    for row in bench:
        hit = match(row['text'], faq)
        got = hit['id'] if hit else None
        want = row.get('faq_id')
        mark = 'OK' if got == want else 'MISS'
        ok += mark == 'OK'
        print(f"{mark:4s} {row['text']!r:45s} want={want} got={got}")
    print(f'{ok}/{len(bench)} correct')


if __name__ == '__main__':
    test()
