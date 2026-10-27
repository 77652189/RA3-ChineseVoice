"""Run: python -I tests/test_live.py   (or pytest)"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import live_faq                                 # noqa: E402
from live_queue import LiveQueue                # noqa: E402
from live_run import PREVIEW_DIR, Runner, load_blocklist   # noqa: E402


def _runner():
    r = Runner.__new__(Runner)   # skip __init__: Digest() needs the DeepSeek key
    r.queue, r.blocklist = LiveQueue(), load_blocklist()
    return r


def test_digest_filter_drops_blocked_and_long():
    r = _runner()
    r._push_digest({'questions': [{'text': '盟军和苏军哪个难度曲线更陡', 'count': 1},
                                  {'text': '主播是不是SB', 'count': 3},
                                  {'text': '去隔壁直播间看看', 'count': 1},
                                  {'text': '问' * 61, 'count': 1}],
                    'chat_summary': '有人在刷加群链接'})
    assert r.queue.pop_next()[1] == '盟军和苏军哪个难度曲线更陡'
    assert r.queue.pop_next() is None


def test_every_faq_answer_has_audio():
    missing = [e['id'] for e in live_faq.load_faq()
               if not os.path.exists(os.path.join(PREVIEW_DIR, e['id'] + '.wav'))]
    assert not missing, f'FAQ without pre-synthesized audio (run tools/live_tts.py faq {" ".join(missing)})'


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
