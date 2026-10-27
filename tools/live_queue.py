"""播报排队策略：FAQ命中、DeepSeek摘要出来的问题、弹幕氛围摘要，三种东西要播成一条连贯的播报流，而不是
收到什么就念什么——同一个FAQ被反复问不该反复念，内容放久了没意义就该丢，氛围摘要优先级最低可以被挤掉。

  python -I -X utf8 tools/live_queue.py demo     # 跑一段构造的时间线，打印哪些播了、哪些被丢了、为什么

规则：
- 优先级 faq > question > chat，一次只播一条，播完才看下一条，同类按先进先出。
- 同一个FAQ id、或同一个（归一化后）问题文本，COOLDOWN秒内只播一次，不管这期间被问了多少次。
- chat摘要只保留最新一条——旧的未播摘要被新的直接覆盖，反正只是氛围描述，不需要攒着播。
- 排队超过MAX_AGE还没播到的条目直接丢弃，放太久的内容对直播没意义了（弹幕早过去了）。
这几个数字（COOLDOWN/MAX_AGE）都是拍的，真正接上实时弹幕之后要按实际节奏回头调。
"""
import time

COOLDOWN = {'faq': 180, 'question': 240}   # 秒：同一个key在这段时间内只播一次
MAX_AGE = 90                               # 秒：排队超过这么久还没播到，丢弃


class LiveQueue:
    """kind: 'faq' | 'question' | 'chat'。key 是去重用的标识——faq传FAQ id，question传归一化后的问题文本。"""

    def __init__(self, now=None):
        self._now = now or time.time
        self._last_played = {}                       # (kind, key) -> 上次播放时间
        self._pending = {'faq': [], 'question': []}   # kind -> [(key, text, pushed_at), ...]
        self._chat = None                             # 只留最新一条：(key, text, pushed_at)
        self.log = []                                 # [(action, kind, key, text), ...] 方便demo和测试观察

    def push(self, kind, key, text, at=None):
        at = at if at is not None else self._now()
        last = self._last_played.get((kind, key))
        if last is not None and at - last < COOLDOWN.get(kind, 0):
            self.log.append(('dropped_cooldown', kind, key, text))
            return
        if kind == 'chat':
            if self._chat:
                self.log.append(('dropped_overwritten', 'chat', self._chat[0], self._chat[1]))
            self._chat = (key, text, at)
            return
        if any(k == key for k, _, _ in self._pending[kind]):
            self.log.append(('dropped_dup_pending', kind, key, text))
            return
        self._pending[kind].append((key, text, at))

    def pop_next(self, at=None):
        """返回下一条该播的 (kind, key, text)，没有可播的就返回 None。过期的条目在这里被丢弃并记进log。"""
        at = at if at is not None else self._now()
        for kind in ('faq', 'question'):
            while self._pending[kind]:
                key, text, pushed_at = self._pending[kind].pop(0)
                if at - pushed_at > MAX_AGE:
                    self.log.append(('dropped_stale', kind, key, text))
                    continue
                self._last_played[(kind, key)] = at
                return kind, key, text
        if self._chat:
            key, text, pushed_at = self._chat
            self._chat = None
            if at - pushed_at > MAX_AGE:
                self.log.append(('dropped_stale', 'chat', key, text))
                return self.pop_next(at)
            self._last_played[('chat', key)] = at
            return 'chat', key, text
        return None


def demo():
    q = LiveQueue(now=lambda: demo.t)
    demo.t = 0
    timeline = [
        (0, 'push', 'faq', 'download', '下载链接看简介，不确定选哪个就下完整版。'),
        (5, 'push', 'faq', 'download', '下载链接看简介，不确定选哪个就下完整版。'),   # 短时间内又被问，走cooldown
        (10, 'push', 'question', '盟军苏军哪个难', '盟军和苏军哪个难度曲线更陡'),
        (12, 'push', 'chat', 'c1', '弹幕反馈：气氛热烈，大家在刷666和夸手速。'),
        (20, 'pop', None, None, None),       # 该轮到谁播了
        (20, 'pop', None, None, None),
        (20, 'pop', None, None, None),
        (20, 'pop', None, None, None),       # 队列空了，应该是 None
        (30, 'push', 'chat', 'c2', '弹幕反馈：有人在讨论起义时刻支不支持。'),
        (31, 'push', 'chat', 'c3', '弹幕反馈：话题转到配音语气上了，有人说像台配。'),  # c2还没播就被c3覆盖
        (200, 'push', 'faq', 'download', '下载链接看简介，不确定选哪个就下完整版。'),  # cooldown已过，可以再播
        (250, 'push', 'question', '日冕兼容', '支持日冕吗，兼容性怎么样'),
        (400, 'pop', None, None, None),      # question放了150秒还没播到，该项已超MAX_AGE，应该被丢
        (400, 'pop', None, None, None),
    ]
    for t, action, kind, key, text in timeline:
        demo.t = t
        if action == 'push':
            q.push(kind, key, text)
        else:
            got = q.pop_next()
            print(f't={t:>4} pop -> {got}')
    print('\n丢弃记录：')
    for action, kind, key, text in q.log:
        print(f'  {action:20s} {kind:10s} {key}')


if __name__ == '__main__':
    demo()
