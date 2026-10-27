"""副官语音合成小样：把FAQ答案和弹幕摘要合成语音，试听效果用（不是正式播出流程，就是听个感觉）。

  third_party/index-tts/.venv/Scripts/python tools/live_tts.py faq              # 合成 work/live/faq.json 每条答案
  third_party/index-tts/.venv/Scripts/python tools/live_tts.py faq corona_compat  # 只重新合成改过的那一条
  third_party/index-tts/.venv/Scripts/python tools/live_tts.py digest           # 合成 tools/live_digest.py 的输出
  third_party/index-tts/.venv/Scripts/python tools/live_tts.py text "随便一句话"   # 合成任意一句话

digest 子命令读 work/live/digest_preview.json（tools/live_digest.py bench 跑完会自动存一份），给问题类和
氛围摘要套一层简单的播报措辞再合成——DeepSeek 输出的是抽取出来的文本，不是现成的播报稿。

音色参考用帝国EVA一条已发布的台词（voices/eva/Ieva_BaseUndAttack.wav，"基地遭受攻击！"），平稳的播报
语气，贴近这个功能想要的"周期战报"调性。输出到 work/live/tts_preview/，跑在IndexTTS venv下（同 tools/dub.py）。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)  # -I 不会自动把脚本所在目录加进 sys.path，这里手动补上才能 `from dub import ...`
from dub import tts_text  # noqa: E402

TTS_DIR = os.path.join(ROOT, 'third_party', 'index-tts')
REF = os.path.join(ROOT, 'voices', 'eva', 'Ieva_BaseUndAttack.wav')
OUT = os.path.join(ROOT, 'work', 'live', 'tts_preview')


def synth(items):
    """items: [(name, text), ...]. Writes work/live/tts_preview/<name>.wav."""
    os.makedirs(OUT, exist_ok=True)
    os.chdir(TTS_DIR)  # indextts 的 checkpoints 路径是相对路径
    sys.path.insert(0, TTS_DIR)
    import torch
    sys.path.insert(0, ROOT)
    from ra3voice import throttle
    throttle.setup(torch)
    from indextts.infer_v2 import IndexTTS2
    tts = IndexTTS2(cfg_path='checkpoints/config.yaml', model_dir='checkpoints',
                     use_fp16=True, use_cuda_kernel=False, use_qwen_emo=False)
    for name, text in items:
        dst = os.path.join(OUT, f'{name}.wav')
        with throttle.work():
            tts.infer(spk_audio_prompt=REF, text=tts_text(text), output_path=dst,
                      emo_audio_prompt=REF, emo_alpha=0.6)
        print('->', dst, flush=True)


def faq(only=None):
    rows = json.load(open(os.path.join(ROOT, 'work', 'live', 'faq.json'), encoding='utf-8'))
    if only:
        rows = [r for r in rows if r['id'] in only]
    synth([(r['id'], r['answer']) for r in rows])


def digest():
    d = json.load(open(os.path.join(ROOT, 'work', 'live', 'digest_preview.json'), encoding='utf-8'))
    items = []
    for i, q in enumerate(d.get('questions', []), 1):
        lead = f"有{q['count']}位观众都在问" if q['count'] > 1 else '有观众问'
        items.append((f'question_{i}', f"{lead}：{q['text']}"))
    if d.get('chat_summary'):
        items.append(('chat_summary', f"弹幕反馈：{d['chat_summary']}"))
    synth(items)


if __name__ == '__main__':
    if sys.argv[1] == 'faq':
        faq(only=set(sys.argv[2:]) or None)
    elif sys.argv[1] == 'digest':
        digest()
    else:
        synth([('adhoc', sys.argv[2])])
