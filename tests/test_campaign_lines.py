"""Run: python -I tests/test_campaign_lines.py   (or pytest)"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import campaign_lines                                                      # noqa: E402
from campaign_lines import current, match, spoken, todo, unit_event   # noqa: E402

campaign_lines.accent_refs = lambda: {}     # the tests do not depend on the repository's accent.json

PLAN = {'简报': [{'司令': '按计划办。'}, {'沃斯': '补充一句。'}],
        '段': [{'名': '会场', '事件': [{'时机': '交还控制', '台词': [{'沃斯': '冰只撑半分钟。'}]}],
                '镜头': [{'看': '广场', '台词': [{'沃斯': '看见了？'}]}]}],
        '失败': [{'原因': '车被劫走', '台词': [{'播报': '我们的车队被摧毁了。'}]}]}


def _table(lines):
    return [dict(id=f'A4_{k:03d}', where=w, n=n, who=who, text=t) for k, (w, n, who, t) in enumerate(lines, 1)]


def test_spoken_names_each_place_by_its_moment():
    assert [w for w, *_ in spoken(PLAN)] == ['简报', '简报', '段「会场」/事件「交还控制」/台词',
                                              '段「会场」/镜头[0]/台词', '失败「车被劫走」/台词']


def test_ids_follow_lines_through_edits_moves_and_inserts():
    old = _table(list(spoken(PLAN)))
    new = list(spoken(PLAN))
    new[1] = ('简报', 1, '沃斯', '补充两句。')                       # edited in place
    new[2], new[3] = new[3], new[2]                                  # two lines swap places
    new.insert(0, ('简报', 0, '司令', '指挥官。'))                   # a new first line
    assert match(old, new) == [None, 'A4_001', 'A4_002', 'A4_004', 'A4_003', 'A4_005']


def test_a_speaker_change_is_a_new_line():
    old = _table([('简报', 0, '司令', '按计划办。')])
    assert match(old, [('简报', 0, '沃斯', '按计划办。')]) == [None]


def test_todo_redubs_only_changed_text_or_voice():
    table = {'lines': [dict(id='A4_001', text={'zh': '按计划办。'}, voice='allied_commander'),
                       dict(id='A4_002', text={'zh': '补充两句。'}, voice='allied_intel'),
                       dict(id='A4_003', text={'zh': '关键单位损失。'}, eva='Aeva_X')]}
    done = {'zh': {'A4_001': {'text': '按计划办。', 'voice': 'allied_commander'},
                   'A4_002': {'text': '补充一句。', 'voice': 'allied_intel'}}}
    assert [o['id'] for o in todo(table, done)] == ['A4_002']


def test_unit_voice_lines_share_one_event_per_kind():
    assert unit_event('CNV_IceEngineer', 'voiceSelect') == 'CNV_IceEngineer_VoiceSelect'
    assert unit_event('CNV_IceEngineer', 'voiceMoveLandToWater') == 'CNV_IceEngineer_VoiceMoveLandToWater'
    assert unit_event('CNV_IceEngineer', 'iceWall') == 'CNV_IceEngineer_VoiceIceWall'


def test_a_new_accent_reference_dubs_the_voice_again():
    table = {'lines': [dict(id='A4_001', text={'zh': '按计划办。'}, voice='allied_commander')]}
    done = {'zh': {'A4_001': {'text': '按计划办。', 'voice': 'allied_commander'}}}
    assert todo(table, done) == []
    campaign_lines.accent_refs = lambda: {'allied_commander': 'accent_levels/allied_commander/spk_1.wav'}
    try:
        assert [o['id'] for o in todo(table, done)] == ['A4_001']
    finally:
        campaign_lines.accent_refs = lambda: {}


def test_each_language_is_dubbed_on_its_own():
    table = {'lines': [dict(id='A4_001', text={'zh': '按计划办。', 'en': 'Stick to the plan.'}, voice='allied_commander'),
                       dict(id='A4_002', text={'zh': '补充一句。'}, voice='allied_intel')]}
    done = {'zh': {'A4_001': {'text': '按计划办。', 'voice': 'allied_commander'}}}
    assert [o['id'] for o in todo(table, done, 'zh')] == ['A4_002']
    assert [o['id'] for o in todo(table, done, 'en')] == ['A4_001']      # no English text, nothing to dub
    assert [o['id'] for o in current(table, done, 'zh')] == ['A4_001']
    assert current(table, done, 'en') == []


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
