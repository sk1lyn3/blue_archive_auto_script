import logging
from types import SimpleNamespace

import pytest

from module import friend


def task(**settings):
    defaults = dict(clear_friend_white_list=[], clear_friend_level_limit=-1,
                    clear_friend_last_login_time_days=-1,
                    clear_friend_last_total_assault_rank_limit=-1)
    defaults.update(settings)
    return SimpleNamespace(config=SimpleNamespace(**defaults), logger=logging.getLogger(__name__))


@pytest.mark.parametrize('text, expected', [
    ('49178位', 49178), ('12,345', 12345), ('１２，３４５位', 12345),
    ('12  345', 12345), ('12.345', 12345), ('--', None), ('未参加', None), ('0', None),
])
def test_parse_rank(text, expected):
    assert friend.parse_rank(text) == expected


@pytest.mark.parametrize('text, expected', [
    ('2天前', 2), ('2日前', 2), ('２日前', 2), ('2 days ago', 2), ('2일 전', 2),
    ('23小时前', 0), ('23小時前', 0), ('23時間前', 0), ('23 hours ago', 0),
    ('23시간 전', 0), ('今日', 0), ('Today', 0), ('--', None), ('23', None),
])
def test_parse_login_time(text, expected):
    assert friend.parse_last_login_days(text) == expected


@pytest.mark.parametrize('rank, expected', [(100, False), (10000, False), (10001, True), (None, False)])
def test_rank_outside_limit(rank, expected):
    data = dict(id='AKZWJEJQ', level=None, last_login_days=None, last_total_assault_rank=rank)
    assert friend.judge_need_delete(task(clear_friend_last_total_assault_rank_limit=10000), data) is expected


def test_whitelist_and_missing_id_prevent_deletion():
    engine = task(clear_friend_white_list=['AKZWJEJQ'], clear_friend_level_limit=90,
                  clear_friend_last_login_time_days=1, clear_friend_last_total_assault_rank_limit=100)
    for code in ('AKZWJEJQ', '', None):
        data = dict(id=code, level=1, last_login_days=30, last_total_assault_rank=50000)
        assert not friend.judge_need_delete(engine, data)


def test_conditions_are_alternatives_and_unreadable_values_are_skipped():
    engine = task(clear_friend_level_limit=20, clear_friend_last_login_time_days=7)
    data = dict(id='AKZWJEJQ', level=None, last_login_days=None, last_total_assault_rank=None)
    assert not friend.judge_need_delete(engine, data)
    data['level'] = 20
    assert friend.judge_need_delete(engine, data)
    data.update(level=90, last_login_days=7)
    assert friend.judge_need_delete(engine, data)
    data['last_login_days'] = 0
    assert not friend.judge_need_delete(engine, data)


def test_disabled_cleanup_does_not_navigate():
    assert friend.implement(task())


@pytest.mark.parametrize('server, language, rank_region, id_region, text, rank', [
    ('JP', 'ja-jp', (469, 390, 580, 430), (715, 394, 855, 419), '49178位', 49178),
    ('CN', 'zh-cn', (458, 390, 602, 430), (711, 390, 796, 416), '第46055名', 46055),
    ('Global', 'zh-tw', (458, 390, 602, 430), (711, 394, 855, 419), '第29392名', 29392),
])
def test_rank_reads_total_assault_instead_of_arena(monkeypatch, server, language, rank_region, id_region, text, rank):
    engine = task(clear_friend_last_total_assault_rank_limit=10000)
    engine.server = server
    engine.ocr_language = language
    reads = []

    def read(_task, region, language, label):
        reads.append((region, label))
        return 'AKZWJEJQ' if label == 'Friend ID' else text

    engine.ocr = SimpleNamespace(get_region_res=read)
    monkeypatch.setattr(friend, 'to_player_info', lambda *_: 'friend_player-info')
    monkeypatch.setattr(friend, 'select_player_info', lambda *_: None)
    monkeypatch.setattr(friend, 'to_friend_management', lambda *_: None)
    data = friend.get_friend_data(engine, (1144, 241))
    assert reads == [(id_region, 'Friend ID'), (rank_region, 'Last Total Assault Rank')]
    assert data['last_total_assault_rank'] == rank
    assert data['last_login_days'] is None and data['level'] is None
