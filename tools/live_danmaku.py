"""B站直播弹幕WebSocket客户端。协议官方不正式公开，字段照当前仍在维护的开源实现 xfgryujk/blivedm
（2026-08）核对过；社区文档仓库 bilibili-API-collect 已在2026年初被下架，不能再当权威源头。

  python -I -X utf8 tools/live_danmaku.py selftest        # 不连网，自造一个压缩包验证解析逻辑
  python -I -X utf8 tools/live_danmaku.py connect ROOMID  # 连真实房间，打印收到的弹幕（调试用，Ctrl+C退出）

接入链路：getDanmuInfo现在要求Wbi签名（w_rid+wts，签名key算法是B站前端写死的常量表，不是房间级别的东西，
协议大改才会变）；弹幕走op=5，可能被brotli(ver=3，web端现在的主力)或zlib(ver=2，开放平台在用)压缩，解压出
来的内容本身还是一个完整的包（可能还嵌着好几条，要递归再解析一遍包头）——这是最容易漏写的地方，selftest
专门覆盖了这条路径。未知cmd直接跳过而不是假设全是JSON，防着弹幕协议以后换成protobuf那种有过先例的风险。
"""
import argparse
import asyncio
import hashlib
import json
import struct
import sys
import time
import zlib

import aiohttp
import brotli
from yarl import URL

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
HEADER = struct.Struct('>I2H2I')   # packet_length, header_length, proto_version(ver), operation, sequence_id

OP_HEARTBEAT = 2
OP_HEARTBEAT_REPLY = 3
OP_SEND_MSG_REPLY = 5     # 弹幕/礼物/SC等业务消息都走这个
OP_AUTH = 7
OP_AUTH_REPLY = 8

# B站前端写死的Wbi签名混淆表，房间无关、账号无关，协议大改才会变
WBI_KEY_TABLE = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
                 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
                 61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
                 36, 20, 34, 44, 52]


def mixin_key(img_url, sub_url):
    raw = img_url.rsplit('/', 1)[-1].split('.')[0] + sub_url.rsplit('/', 1)[-1].split('.')[0]
    return ''.join(raw[i] for i in WBI_KEY_TABLE if i < len(raw))[:32]


def wbi_sign(params, key):
    params = dict(params)
    params['wts'] = int(time.time())
    query = '&'.join(f'{k}=' + ''.join(c for c in str(v) if c not in "!'()*") for k, v in sorted(params.items()))
    params['w_rid'] = hashlib.md5((query + key).encode()).hexdigest()
    return params


def pack(op, body: bytes, ver=1):
    return HEADER.pack(16 + len(body), 16, ver, op, 1) + body


def unpack(data):
    """递归切分+解压，产出 (operation, body_bytes)。处理一帧里粘连多个包、以及brotli/zlib压缩的子包。"""
    offset = 0
    while offset < len(data):
        packet_len, header_len, ver, op, _seq = HEADER.unpack_from(data, offset)
        body = data[offset + header_len:offset + packet_len]
        if ver == 2:
            yield from unpack(zlib.decompress(body))
        elif ver == 3:
            yield from unpack(brotli.decompress(body))
        else:
            yield op, body
        offset += packet_len


def danmaku_messages(op, body):
    """从一个 SEND_MSG_REPLY 包里拿出 (text, username)；不是聊天弹幕（礼物/SC/其它cmd）的跳过。"""
    if op != OP_SEND_MSG_REPLY:
        return
    try:
        msg = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return
    if msg.get('cmd', '').startswith('DANMU_MSG'):
        info = msg['info']
        yield info[1], info[2][1]


class Client:
    """listen() 是异步生成器，yield (text, username)；调用方负责接到FAQ/digest/queue那条流水线上。"""

    def __init__(self, room_id):
        self.room_id = room_id
        self.session = None

    async def _buvid3(self):
        async with self.session.get('https://www.bilibili.com/', headers={'User-Agent': UA}) as r:
            await r.read()
        cookie = self.session.cookie_jar.filter_cookies(URL('https://www.bilibili.com')).get('buvid3')
        return cookie.value if cookie else ''

    async def _wbi_key(self):
        async with self.session.get('https://api.bilibili.com/x/web-interface/nav', headers={'User-Agent': UA}) as r:
            data = await r.json()
        img = data['data']['wbi_img']
        return mixin_key(img['img_url'], img['sub_url'])

    async def _danmu_info(self):
        key = await self._wbi_key()
        params = wbi_sign({'id': self.room_id, 'type': 0}, key)
        async with self.session.get('https://api.live.bilibili.com/xlive/web-room/v1/index/getDanmuInfo',
                                     params=params, headers={'User-Agent': UA}) as r:
            data = await r.json()
        if data['code'] != 0:
            raise RuntimeError(f'getDanmuInfo failed: {data}')
        host = data['data']['host_list'][0]
        return data['data']['token'], host['host'], host['wss_port']

    async def listen(self):
        self.session = aiohttp.ClientSession()
        try:
            buvid3 = await self._buvid3()
            token, host, port = await self._danmu_info()
            async with self.session.ws_connect(f'wss://{host}:{port}/sub', headers={'User-Agent': UA}) as ws:
                auth = {'uid': 0, 'roomid': self.room_id, 'protover': 3, 'platform': 'web',
                        'type': 2, 'buvid': buvid3, 'key': token}
                await ws.send_bytes(pack(OP_AUTH, json.dumps(auth).encode()))
                hb = asyncio.create_task(self._heartbeat(ws))
                try:
                    async for raw in ws:
                        if raw.type != aiohttp.WSMsgType.BINARY:
                            continue
                        for op, body in unpack(raw.data):
                            if op == OP_AUTH_REPLY:
                                code = json.loads(body).get('code')
                                print(f'[auth] code={code}', file=sys.stderr, flush=True)
                            elif op == OP_HEARTBEAT_REPLY:
                                popularity = struct.unpack_from('>I', body)[0]
                                print(f'[heartbeat] popularity={popularity}', file=sys.stderr, flush=True)
                            for text, user in danmaku_messages(op, body):
                                yield text, user
                finally:
                    hb.cancel()
        finally:
            await self.session.close()

    async def _heartbeat(self, ws):
        while True:
            await asyncio.sleep(30)
            await ws.send_bytes(pack(OP_HEARTBEAT, b''))


def selftest():
    fake_img = 'https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png'
    fake_sub = 'https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png'
    key = mixin_key(fake_img, fake_sub)
    assert len(key) == 32, key
    print('mixin_key ok:', key)

    signed = wbi_sign({'id': 123, 'type': 0}, key)
    assert 'w_rid' in signed and 'wts' in signed
    print('wbi_sign ok:', signed)

    inner_msg = {'cmd': 'DANMU_MSG', 'info': [[0, 1, 25, 16777215], '你好指挥官', [12345, '测试用户']]}
    inner_packet = pack(OP_SEND_MSG_REPLY, json.dumps(inner_msg).encode(), ver=0)
    outer_packet = pack(OP_SEND_MSG_REPLY, brotli.compress(inner_packet), ver=3)
    hb_reply = pack(OP_HEARTBEAT_REPLY, struct.pack('>I', 8888))
    frame = outer_packet + hb_reply   # 模拟一帧里粘连两个包

    got = []
    seen_hb = False
    for op, body in unpack(frame):
        if op == OP_HEARTBEAT_REPLY:
            seen_hb = struct.unpack_from('>I', body)[0] == 8888
        got.extend(danmaku_messages(op, body))
    assert got == [('你好指挥官', '测试用户')], got
    assert seen_hb
    print('unpack + brotli解压 + 粘包切分 + 心跳解析 全部正确:', got)
    print('ALL SELFTEST PASSED')


async def connect(room_id):
    async for text, user in Client(room_id).listen():
        print(f'{user}: {text}', flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('selftest')
    p = sub.add_parser('connect')
    p.add_argument('room_id', type=int)
    args = ap.parse_args()
    if args.cmd == 'selftest':
        selftest()
    else:
        asyncio.run(connect(args.room_id))
