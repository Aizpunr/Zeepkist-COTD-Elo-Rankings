"""
build_former_years.py - the race of every closed year.

Runs the same computation as the main page's yearly race (weighted ELO from
1500, no decay, regular cups only) over each past calendar year on its own and
writes former_years.json for former_years.html.

The year of a cup is the year of its date in cups.json. Only years before the
year of the newest dated cup are written, so the current race stays on the
main page until the year closes and then moves here by itself.
"""
import json, os, sys
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')

base = os.path.dirname(os.path.abspath(__file__))
def _p(f): return os.path.join(base, f)

MIN_CUPS = 4  # main page race filter: 4+ cups or any podium


def group_cups_by_year(pure_cups, dates, cup_num, season_year=None):
    """Return ({year: [cups in cup order]}, current_year).

    dates maps cup id ('COTD 12') to 'YYYY-MM-DD'. Cups without a date are
    skipped. current_year is the year of the newest dated cup and is not in
    the returned dict. season_year is the year of the race on the main page
    (elo_engine.SEASON): once it is ahead of the newest cup, in the days
    between the last cup of December and the first of January, the year that
    just ended is closed too.
    """
    by_year = defaultdict(list)
    newest = None
    for cup in pure_cups:
        d = dates.get(cup['name'])
        if not d:
            continue
        y = int(d[:4])
        by_year[y].append(cup)
        if newest is None or (d, cup_num(cup['name'])) > newest:
            newest = (d, cup_num(cup['name']))
    if newest is None:
        return {}, None
    current = int(newest[0][:4])
    if season_year is not None and season_year > current:
        current = season_year
    closed = {y: sorted(c, key=lambda cup: cup_num(cup['name']))
              for y, c in by_year.items() if y < current}
    return closed, current


def lead_changes(players, cup_nums):
    """Leader after every cup of the year.

    players: build_all_list entries (h = [{'c','r','p'}]). A player keeps the
    last rating when absent. Returns the list of [cup, leader] where the
    leader changes (the first cup included).
    """
    last = {}
    changes = []
    leader = None
    hist = {p['n']: {h['c']: h['r'] for h in p['h']} for p in players}
    for c in cup_nums:
        for name, hh in hist.items():
            if c in hh:
                last[name] = hh[c]
        if not last:
            continue
        top = max(last.items(), key=lambda kv: (kv[1], kv[0]))[0]
        if top != leader:
            leader = top
            changes.append([c, top])
    return changes


def main():
    import elo_engine as E

    with open(_p('cups.json'), encoding='utf-8') as f:
        dates = {c['id']: c.get('date') for c in json.load(f)}

    all_cups, pure_cups, _elo_cups = E.load_all_cups()
    names = {n for cup in all_cups for _, n in cup['players']}
    E.apply_aliases(all_cups, E.build_name_map(names))

    years, current = group_cups_by_year(pure_cups, dates, E.cup_num,
                                        season_year=E.SEASON['year'])
    if not years:
        print('former years: no closed year found, nothing written')
        return

    out = {'years': {}, 'current_year': current}
    for y in sorted(years):
        cups = years[y]
        # no_ghosts, as the main page's race: a shared account's result is
        # credited to the real player only (clycl's COTD 93 win is Kernkob's)
        # own_prov: each year keeps the rule its race was run with
        w = E.compute_weighted_elo(cups, no_ghosts=True,
                                   own_prov=E.season_own_prov(y))
        st = E.compute_player_stats(cups, no_ghosts=True)
        lst = E.build_all_list(w, st, cups, min_cups=1, no_decay=True)
        lst = [p for p in lst if not p.get('x')  # opted out of rankings
               and (p['c'] >= MIN_CUPS or (p['g'] + p['s'] + p['z']) > 0)]
        nums = [E.cup_num(c['name']) for c in cups]
        cup_dates = sorted(dates[c['name']] for c in cups)
        changes = lead_changes(lst, nums)
        out['years'][str(y)] = {
            'first_cup': nums[0], 'last_cup': nums[-1], 'n_cups': len(nums),
            'first_date': cup_dates[0], 'last_date': cup_dates[-1],
            'lead_changes': changes,
            'players': lst,
        }
        gap = round(lst[0]['a'] - lst[1]['a'], 1) if len(lst) > 1 else 0
        print(f"{y}: COTD {nums[0]}-{nums[-1]} ({len(nums)} cups), {len(lst)} players, "
              f"champion {lst[0]['n']} {lst[0]['a']} by {gap}, {len(changes) - 1} lead changes, "
              f"led from COTD {changes[-1][0]}")

    with open(_p('former_years.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print(f"Wrote former_years.json ({len(out['years'])} years, current {current})")


if __name__ == '__main__':
    main()
