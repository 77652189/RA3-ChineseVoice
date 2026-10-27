"""直播播报总控：把弹幕抓取、FAQ命中、DeepSeek摘要、排队、语音合成、播放串成一条跑在直播时的服务。

  python -I -X utf8 tools/live_run.py 21933606      # 连真实房间
  python -I -X utf8 tools/live_run.py --simulate    # 不连真实房间，用 work/live/danmaku_bench.json 过一遍模拟弹幕

前置条件（这个脚本本身跑在系统python下，不是IndexTTS venv）：
- tools/live_tts_server.py 已经在IndexTTS venv下跑起来，监听 8788。
- Voicemeeter（或别的虚拟声卡）已经装好、AUX Input已经路由到真实输出。
- .env 里有 DEEPSEEK_API_KEY（tools/live_digest.py 会用）。

三条并发任务：ingest（收弹幕，FAQ命中直接进队列，没命中的攒进buffer）、batch（每隔BATCH_SECONDS把buffer
送DeepSeek摘要，结果进队列）、play（不断从队列取下一条该播的，FAQ读预合成好的文件，其它现合成现播）。
播放和TTS请求都是阻塞调用，丢进线程池执行，不然会卡住另外两条任务（弹幕不能因为正在念播报就停止接收）。

播放这条路有预取：当前这条播放的同时，就提前把下一条从队列取出来开始合成，而不是等播完了才动手——
合成一条新鲜文本常常要好几秒，纯串行的话（播完→合成下一条→播下一条）这段合成时间会一条条叠加，
排队靠后的内容很容易在真正轮到它之前就超过 live_queue.MAX_AGE 被丢弃。重叠起来之后，合成时间大部分
会被"藏"在上一条的播放时长里，不是纯粹的时间叠加。
"""
import argparse
import asyncio
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import live_faq                    # noqa: E402
import live_play                   # noqa: E402
from live_queue import LiveQueue   # noqa: E402
from live_danmaku import Client    # noqa: E402
from live_digest import Digest     # noqa: E402

BATCH_SECONDS = 20
PREVIEW_DIR = os.path.join(ROOT, 'work', 'live', 'tts_preview')
BLOCKLIST_PATH = os.path.join(ROOT, 'work', 'live', 'blocklist.json')
TTS_SERVER = 'http://localhost:8788/synth'
MAX_QUESTION_CHARS = 60   # 观众问题是近乎原话念出来的，太长的念出来既拖节奏又容易夹带私货，直接不播


def load_blocklist(path=BLOCKLIST_PATH):
    return [w.lower() for w in json.load(open(path, encoding='utf-8'))]


def blocked(text, words):
    """DeepSeek 判垃圾之外的兜底：要念出来的文本含任何一个词就整条不播（不做局部打码，念半句更怪）。"""
    low = text.lower()
    return next((w for w in words if w in low), None)


class Runner:
    def __init__(self, room_id=None, simulate=False):
        self.room_id = room_id
        self.simulate = simulate
        self.faq = live_faq.load_faq()
        self.queue = LiveQueue()
        self.buffer = []
        self.blocklist = load_blocklist()
        self.digest = Digest()

    def _push_digest(self, out):
        """DeepSeek 摘要结果进队列；过不了兜底检查的整条丢掉并打日志。"""
        for q in out.get('questions', []):
            word = blocked(q['text'], self.blocklist)
            if word or len(q['text']) > MAX_QUESTION_CHARS:
                print(f'[filter] 不播（{"含「" + word + "」" if word else "太长"}）: {q["text"]}', flush=True)
                continue
            lead = f"有{q['count']}位观众都在问" if q['count'] > 1 else '有观众问'
            self.queue.push('question', q['text'], f"{lead}：{q['text']}")
        summary = out.get('chat_summary')
        if summary:
            word = blocked(summary, self.blocklist)
            if word:
                print(f'[filter] 不播（含「{word}」）: {summary}', flush=True)
            else:
                self.queue.push('chat', 'latest', f"弹幕反馈：{summary}")

    def _on_message(self, text, user):
        hit = live_faq.match(text, self.faq)
        if hit:
            self.queue.push('faq', hit['id'], hit['answer'])
            print(f'[faq] {user}: {text} -> {hit["id"]}', flush=True)
        else:
            self.buffer.append(text)

    async def ingest(self):
        async for text, user in Client(self.room_id).listen():
            self._on_message(text, user)

    async def batch_loop(self):
        while True:
            await asyncio.sleep(BATCH_SECONDS)
            if not self.buffer:
                continue
            pending, self.buffer = self.buffer, []
            try:
                out = self.digest.classify(pending)
            except Exception as e:
                print(f'[digest] 调用失败，这{len(pending)}条弹幕丢弃: {e!r}', flush=True)
                continue
            self._push_digest(out)

    async def play_loop(self):
        await self._drain(forever=True)

    async def _drain(self, forever):
        """不断播放队列里的内容；forever=False 时队列空了就返回（模拟测试用，不是常驻服务）。

        pending 存着"已经取出队列、正在后台合成"的下一条 (kind, key, text, synth_task)——当前这条还在播的
        时候，它就已经在合成了，等当前这条播完，直接等它合成完（通常已经好了）就能接着播，不用再等一次。
        """
        loop = asyncio.get_event_loop()
        pending = None
        while True:
            if pending is None:
                item = self.queue.pop_next()
                if item is None:
                    if not forever:
                        return
                    await asyncio.sleep(1)
                    continue
                kind, key, text = item
                pending = (kind, key, text, asyncio.ensure_future(self._wav_for(loop, kind, key, text)))
            kind, key, text, synth_task = pending
            pending = None
            try:
                wav = await synth_task
            except Exception as e:
                print(f'[play] 合成失败，跳过: {e!r}', flush=True)
                continue
            if not wav:
                continue
            print(f'[play] {kind} {key}: {text}', flush=True)
            play_task = asyncio.ensure_future(loop.run_in_executor(None, live_play.play, wav))
            nxt = self.queue.pop_next()   # 播的同时，提前把下一条取出来开始合成
            if nxt:
                nk, nkey, ntext = nxt
                pending = (nk, nkey, ntext, asyncio.ensure_future(self._wav_for(loop, nk, nkey, ntext)))
            try:
                await play_task
            except Exception as e:
                print(f'[play] 播放失败，跳过: {e!r}', flush=True)

    async def _wav_for(self, loop, kind, key, text):
        if kind == 'faq':
            path = os.path.join(PREVIEW_DIR, f'{key}.wav')
            if not os.path.exists(path):
                print(f'[play] 找不到预合成的FAQ音频：{path}（FAQ改了但没重新合成？）', flush=True)
                return None
            return path
        name = f'{kind}_{int(time.time() * 1000)}'
        return await loop.run_in_executor(None, self._tts_request, name, text)

    @staticmethod
    def _tts_request(name, text):
        req = urllib.request.Request(
            TTS_SERVER, data=json.dumps({'name': name, 'text': text}).encode(),
            headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)['path']

    async def run(self):
        await asyncio.gather(self.ingest(), self.batch_loop(), self.play_loop())

    async def run_simulate(self):
        """不连真实房间：一次性灌入 danmaku_bench.json，摘要一次，把队列播完就退出（不是常驻服务）。"""
        rows = json.load(open(os.path.join(ROOT, 'work', 'live', 'danmaku_bench.json'), encoding='utf-8'))
        for r in rows:
            self._on_message(r['text'], 'sim')
        print(f'[ingest] 模拟灌入{len(rows)}条弹幕，{len(self.buffer)}条没被FAQ拦住，送一次DeepSeek摘要', flush=True)
        if self.buffer:
            pending, self.buffer = self.buffer, []
            self._push_digest(self.digest.classify(pending))
        await self._drain(forever=False)
        print('[done] 队列播完了，退出。丢弃记录：', flush=True)
        for action, kind, key, text in self.queue.log:
            print(f'  {action:20s} {kind:10s} {key}', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('room_id', type=int, nargs='?')
    ap.add_argument('--simulate', action='store_true')
    args = ap.parse_args()
    if not args.simulate and not args.room_id:
        ap.error('要么给个room_id连真实房间，要么用 --simulate')
    runner = Runner(args.room_id, args.simulate)
    asyncio.run(runner.run_simulate() if args.simulate else runner.run())
