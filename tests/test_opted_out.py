"""Players who asked to be left out of the rankings (opted_out.json).

The rule: an opted-out player keeps every result and stays in the rating
maths, because other players' numbers depend on them. They are flagged in
alldata.json ("x": 1), never qualify for a ranking or a stat list, and the
pages drop flagged entries from what they rank and search.
"""
import json
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import opted_out  # noqa: E402


def _load(name):
    path = os.path.join(REPO, name)
    if not os.path.exists(path):
        pytest.skip(f'{name} not built')
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _listed():
    path = os.path.join(REPO, 'opted_out.json')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return json.load(f)


# ── helper ──

def test_key_ignores_tag_and_case():
    assert opted_out.key('[TTR] Someone') == opted_out.key('someone') == 'someone'
    assert opted_out.key('[A]B [C]') == 'b [c]'  # only a leading tag is a clan tag


def test_missing_file_means_nobody_is_out(tmp_path):
    missing = str(tmp_path / 'nope.json')
    assert opted_out.keys(missing) == set()
    assert not opted_out.is_out('Kernkob', missing)
    assert opted_out.sids(missing) == set()


def test_is_out_matches_tagged_and_alias_forms(tmp_path):
    f = tmp_path / 'opted_out.json'
    # 'Vael' is an alias of B_ES in CANONICAL: listing one name covers the person.
    f.write_text(json.dumps(['[XYZ] Vael']), encoding='utf-8')
    path = str(f)
    assert opted_out.is_out('Vael', path)
    assert opted_out.is_out('[ABC]vael', path)
    assert opted_out.is_out('B_ES', path)
    assert not opted_out.is_out('Kernkob', path)


def test_sids_come_from_players_json(tmp_path):
    lst = tmp_path / 'opted_out.json'
    lst.write_text(json.dumps(['[T] Alpha']), encoding='utf-8')
    players = tmp_path / 'players.json'
    players.write_text(json.dumps({
        'Alpha': {'steam_id': '111', 'aliases': []},
        'Beta': {'steam_id': '222', 'aliases': ['alpha2']},
    }), encoding='utf-8')
    assert opted_out.sids(str(lst), str(players)) == {'111'}


# ── the engine flags and never drops ──

def test_build_all_list_flags_and_keeps_the_entry(monkeypatch):
    import elo_engine as E
    cups = [{'name': 'COTD 1', 'players': [(1, 'A'), (2, 'B'), (3, 'C')]},
            {'name': 'COTD 2', 'players': [(1, 'B'), (2, 'A'), (3, 'C')]}]
    w = E.compute_weighted_elo(cups)
    st = E.compute_player_stats(cups)
    plain = E.build_all_list(w, st, cups, min_cups=1)
    monkeypatch.setattr(E.opted_out, 'is_out', lambda name, path=None: name == 'B')
    flagged = E.build_all_list(w, st, cups, min_cups=1)
    assert [p['n'] for p in flagged] == [p['n'] for p in plain]
    for a, b in zip(plain, flagged):
        if b['n'] == 'B':
            assert b.pop('x') == 1
        assert a == b  # nothing else moved, for B or anyone
    # ... and the ranking list (rising, top 150) leaves B out
    site = E.build_site_list(w, st, cups, min_cups=1)
    assert 'B' not in [p['name'] for p in site]
    assert {'A', 'C'} <= {p['name'] for p in site}


# ── the built site data ──

LISTS = ('weighted', 'weighted_pure', 'season_2026', 'glicko2', 'glicko2_pure',
         'standard', 'standard_pure', 'trueskill', 'trueskill_pure')


@pytest.mark.parametrize('name', _listed() or [None])
def test_opted_out_player_keeps_results_and_is_flagged(name):
    if name is None:
        pytest.skip('nobody has opted out')
    cups = _load('cups.json')
    rows = [p for c in cups for p in c['players'] if opted_out.is_out(p['name'])]
    all_ = _load('alldata.json')
    seen = False
    for key in LISTS:
        for p in all_.get(key, []):
            if opted_out.is_out(p['n']):
                seen = True
                assert p.get('x') == 1, (key, p['n'])
            else:
                assert 'x' not in p, (key, p['n'])
    # someone with cup results must still be in the data, flagged
    assert seen == bool(rows)


def _names(obj):
    """Every string value under 'name', 'n', 'winner', 'player' keys, plus dict keys of name maps."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ('name', 'n', 'winner', 'player') and isinstance(v, str):
                out.append(v)
            out += _names(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _names(v)
    return out


@pytest.mark.parametrize('fname', ['consistency.json', 'elo_stability.json', 'whatif.json',
                                   'former_years.json', 'rising.json', 'streaks.json',
                                   'giantkillers.json', 'snapshot.json'])
def test_no_opted_out_player_in_a_ranking_file(fname):
    if not _listed():
        pytest.skip('nobody has opted out')
    data = _load(fname)
    bad = sorted({n for n in _names(data) if opted_out.is_out(n)})
    assert not bad, f'{fname} lists opted-out players: {bad}'


def test_no_opted_out_player_in_stability_history_or_last_cup_pbs():
    if not _listed():
        pytest.skip('nobody has opted out')
    sh = _load('stability_history.json')
    bad = sorted({n for w in sh['cups'].values() for n in w['p'] if opted_out.is_out(n)})
    assert not bad
    lc = _load('last_cup.json')
    for key in ('pbs', 'broken', 'active'):
        assert not [r for r in lc.get(key, []) if opted_out.is_out(r.get('name', ''))], key


@pytest.mark.parametrize('page', ['index.html', 'altrank.html'])
def test_pages_drop_flagged_players(page):
    with open(os.path.join(REPO, page), encoding='utf-8') as f:
        html = f.read()
    assert 'list.filter(p => !p.x).map(expandPlayer)' in html
    assert '.map(expandPlayer)' not in html.replace('list.filter(p => !p.x).map(expandPlayer)', '')
