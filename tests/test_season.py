"""The current year's race (elo_engine.SEASON, alldata 'season' + 'season_meta').

One dict in elo_engine.py says which year is being raced, where it starts and
how many cups a player needs to show on the table. These tests check that the
built data, the snapshot rule, Former Years and the pages all follow it, and
that the yearly bump cannot be forgotten without a red test.
"""
import json
import os
import re
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import elo_engine as E  # noqa: E402
import build_former_years as fy  # noqa: E402


def _load(name):
    path = os.path.join(REPO, name)
    if not os.path.exists(path):
        pytest.skip(f'{name} not built')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _read(name):
    with open(os.path.join(REPO, name), encoding='utf-8') as f:
        return f.read()


# ── the provisional boost rule of the race (own_prov) ──

def _cup(n, order):
    return {'name': f'COTD {n}', 'players': [(i + 1, name) for i, name in enumerate(order)]}


REGULARS = ['A', 'B', 'C', 'D', 'E', 'F']


def _early_cups(count):
    # rotate the order so ratings spread out
    return [_cup(i + 1, REGULARS[i % 6:] + REGULARS[:i % 6]) for i in range(count)]


def test_both_rules_agree_while_everyone_is_provisional():
    cups = _early_cups(E.PROV_CUPS)
    old = E.compute_weighted_elo(cups, no_ghosts=True)
    new = E.compute_weighted_elo(cups, no_ghosts=True, own_prov=True)
    assert dict(old['ratings']) == dict(new['ratings'])


def test_own_prov_stops_a_newcomer_win_costing_the_regulars_extra():
    cups = _early_cups(E.PROV_CUPS)
    before = dict(E.compute_weighted_elo(cups, no_ghosts=True)['ratings'])
    cups.append(_cup(E.PROV_CUPS + 1, ['Newcomer'] + REGULARS))
    old = E.compute_weighted_elo(cups, no_ghosts=True)['ratings']
    new = E.compute_weighted_elo(cups, no_ghosts=True, own_prov=True)['ratings']
    # the newcomer won every pair while provisional: boosted under both rules
    assert old['Newcomer'] == pytest.approx(new['Newcomer'])
    assert new['Newcomer'] > E.STARTING
    # every regular lost that pair: x1.5 under the old rule, x1 under the new one
    for name in REGULARS:
        assert new[name] > old[name], name
    # the last regular lost every pair, so the whole change shrinks
    assert before['F'] - new['F'] < before['F'] - old['F']


def test_only_races_from_2027_use_the_new_rule():
    assert not E.season_own_prov(2026)
    assert E.season_own_prov(2027)
    assert E.season_own_prov(E.SEASON['year'])


# ── the built data ──

def test_season_meta_matches_the_engine():
    meta = _load('alldata.json').get('season_meta')
    assert meta, "alldata.json has no season_meta: run elo_engine.py then build_altrank.py"
    for key in ('year', 'first_cup', 'min_cups'):
        assert meta[key] == E.SEASON[key], key


def test_season_list_holds_only_cups_of_the_race():
    data = _load('alldata.json')
    first = E.SEASON['first_cup']
    seen = set()
    for p in data['season']:
        for h in p['h']:
            assert h['c'] >= first, (p['n'], h['c'])
            assert float(h['c']).is_integer(), (p['n'], h['c'])  # no Troll or Roulette
            seen.add(h['c'])
    assert data['season_meta']['n_cups'] == len(seen)


def test_race_start_agrees_with_the_cup_dates():
    """Fails when January's first cup is processed before SEASON was bumped."""
    year, first = E.SEASON['year'], E.SEASON['first_cup']
    for c in _load('cups.json'):
        m = re.fullmatch(r'COTD (\d+)', c['id'])
        if not m or not c.get('date'):
            continue
        n, y = int(m.group(1)), int(c['date'][:4])
        if n >= first:
            assert y == year, (f"{c['id']} is dated {c['date']} but sits in the {year} race: "
                               f"bump SEASON in elo_engine.py")
        else:
            assert y < year, f"{c['id']} is dated {c['date']}, before the {year} race starts at COTD {first}"


def test_former_years_stop_before_the_race_year():
    data = _load('former_years.json')
    years = sorted(int(y) for y in data['years'])
    assert data['current_year'] == E.SEASON['year']
    assert years and years[-1] == E.SEASON['year'] - 1
    assert data['years'][str(years[-1])]['last_cup'] == E.SEASON['first_cup'] - 1


def test_a_year_closes_when_the_race_moves_on_before_its_first_cup():
    cups = [{'name': n, 'players': []} for n in ('COTD 1', 'COTD 2', 'COTD 3')]
    dates = {'COTD 1': '2025-06-01', 'COTD 2': '2026-01-03', 'COTD 3': '2026-12-19'}
    num = lambda name: int(name.split()[-1])  # noqa: E731
    years, current = fy.group_cups_by_year(cups, dates, num, season_year=2027)
    assert current == 2027 and sorted(years) == [2025, 2026]
    # a stale season year never reopens a year the dates have closed
    years, current = fy.group_cups_by_year(cups, dates, num, season_year=2025)
    assert current == 2026 and sorted(years) == [2025]


# ── the pages ──

@pytest.mark.parametrize('page', ['index.html', 'altrank.html', 'lexertools.html', 'snapshot.py'])
def test_nothing_names_a_year_in_the_season_key(page):
    text = _read(page)
    assert 'season_2026' not in text
    assert '2026 Race' not in text


def test_pages_take_the_qualifying_rule_from_the_data():
    index = _read('index.html')
    assert 'p.cups >= seasonMeta.min_cups || hasPodium(p)' in index
    assert 'all.season_meta' in index
    assert "season_meta', {}).get('min_cups'" in _read('snapshot.py')
