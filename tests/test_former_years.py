"""Former Years: the race of every closed year (former_years.json).

Unit tests cover the two pure helpers in build_former_years.py; the data
tests check the built file, when it exists, against the rules the page relies
on (closed years only, contiguous cup ranges, the main page's 4-cups-or-podium
filter, sorted by rating).
"""
import json
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import build_former_years as fy  # noqa: E402


def cup_num(name):
    return int(name.split()[-1])


def _cups(*names):
    return [{'name': n, 'players': []} for n in names]


def test_group_cups_by_year_splits_on_date_and_drops_the_current_year():
    cups = _cups('COTD 3', 'COTD 1', 'COTD 2', 'COTD 4', 'COTD 5')
    dates = {'COTD 1': '2023-03-05', 'COTD 2': '2023-12-30', 'COTD 3': '2024-01-06',
             'COTD 4': '2025-01-04', 'COTD 5': None}
    years, current = fy.group_cups_by_year(cups, dates, cup_num)
    assert current == 2025
    assert sorted(years) == [2023, 2024]
    assert [c['name'] for c in years[2023]] == ['COTD 1', 'COTD 2']  # sorted by number
    assert [c['name'] for c in years[2024]] == ['COTD 3']


def test_group_cups_by_year_without_dates_returns_nothing():
    assert fy.group_cups_by_year(_cups('COTD 1'), {}, cup_num) == ({}, None)


def test_lead_changes_keep_absent_players_at_their_last_rating():
    players = [
        {'n': 'A', 'h': [{'c': 1, 'r': 1550, 'p': 1}, {'c': 3, 'r': 1540, 'p': 3}]},
        {'n': 'B', 'h': [{'c': 1, 'r': 1520, 'p': 2}, {'c': 2, 'r': 1560, 'p': 1},
                         {'c': 3, 'r': 1530, 'p': 4}]},
    ]
    # cup 1: A leads; cup 2: B jumps ahead while A sits out; cup 3: B still ahead
    # (1540 vs 1530 -> A back in front).
    assert fy.lead_changes(players, [1, 2, 3]) == [[1, 'A'], [2, 'B'], [3, 'A']]


def test_lead_changes_first_cup_is_always_listed():
    players = [{'n': 'Solo', 'h': [{'c': 7, 'r': 1600, 'p': 1}]}]
    assert fy.lead_changes(players, [7, 8]) == [[7, 'Solo']]


@pytest.fixture(scope='module')
def data():
    path = os.path.join(REPO, 'former_years.json')
    if not os.path.exists(path):
        pytest.skip('former_years.json not built')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def test_only_closed_years_are_written(data):
    years = sorted(int(y) for y in data['years'])
    assert years[:3] == [2023, 2024, 2025]
    assert all(y < data['current_year'] for y in years)


def test_each_year_is_a_contiguous_cup_range(data):
    for y, Y in data['years'].items():
        assert Y['last_cup'] - Y['first_cup'] + 1 == Y['n_cups'], y
        assert Y['first_date'][:4] == y and Y['last_date'][:4] == y
        cups = {h['c'] for p in Y['players'] for h in p['h']}
        assert min(cups) == Y['first_cup'] and max(cups) == Y['last_cup'], y


def test_players_pass_the_race_filter_and_are_sorted(data):
    for y, Y in data['years'].items():
        ps = Y['players']
        names = [p['n'] for p in ps]
        assert len(names) == len(set(names)), y
        assert all(p['c'] >= fy.MIN_CUPS or p['g'] + p['s'] + p['z'] > 0 for p in ps), y
        assert [p['a'] for p in ps] == sorted((p['a'] for p in ps), reverse=True), y
        assert Y['lead_changes'][-1][1] == ps[0]['n'], y  # the final leader is the champion


def test_shared_accounts_are_not_listed_as_players(data):
    """A ghost account ("clycl (elo=Kernkob)" in the xlsx) is credited to the
    real player, as on the main page's race; the account itself must not appear
    with that result. COTD 93: clycl's win is Kernkob's."""
    path = os.path.join(REPO, 'elo_results.json')
    if not os.path.exists(path):
        pytest.skip('elo_results.json not built')
    with open(path, encoding='utf-8') as f:
        ghosts = json.load(f).get('ghosts', {})
    for y, Y in data['years'].items():
        by_name = {p['n']: p for p in Y['players']}
        for cup, entries in ghosts.items():
            for pos, ghost, real in entries:
                g = by_name.get(ghost)
                if g is None:
                    continue
                num = cup_num(cup)
                assert not any(h['c'] == num and h['p'] == pos for h in g['h']), (y, cup, ghost)
