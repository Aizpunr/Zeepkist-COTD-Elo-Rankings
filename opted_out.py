"""opted_out.py - players who asked to be left out of the rankings.

opted_out.json is a list of player names. A listed player keeps every result:
cup tables, ratings and histories are computed exactly as before, because
other players' numbers depend on them. What changes is that the player never
qualifies for a ranking or a stat list, and the pages do not show or find
them. In alldata.json their entry carries "x": 1, which the pages read.

Matching ignores clan tags and case, and follows the CANONICAL aliases, so
one name per person is enough.

Importing this module is cheap and has no side effects.
"""
import json
import os
import re

_BASE = os.path.dirname(os.path.abspath(__file__))
_PATH = os.path.join(_BASE, 'opted_out.json')
_cache = {}


def key(name):
    """Tag-free, case-free form of a name: '[TTR] Tiger' -> 'tiger'."""
    return re.sub(r'^\[[^\]]*\]\s*', '', str(name)).strip().lower()


def _listed(path=None):
    try:
        with open(path or _PATH, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    return [n for n in data if isinstance(n, str) and n.strip()]


def keys(path=None):
    """Set of match keys for every opted-out player, aliases included."""
    ck = path or _PATH
    if ck in _cache:
        return _cache[ck]
    out = {key(n) for n in _listed(path)}
    if out:
        try:
            from elo_engine import CANONICAL
        except Exception:
            CANONICAL = {}
        for canon, aliases in CANONICAL.items():
            group = {key(canon)} | {key(a) for a in aliases}
            if group & out:
                out |= group
    _cache[ck] = out
    return out


def is_out(name, path=None):
    """True when this player asked to be left out of the rankings."""
    ks = keys(path)
    return bool(ks) and key(name) in ks


def sids(path=None, players_path=None):
    """Steam ids of the opted-out players, from players.json."""
    ks = keys(path)
    if not ks:
        return set()
    try:
        with open(players_path or os.path.join(_BASE, 'players.json'), encoding='utf-8') as f:
            players = json.load(f)
    except FileNotFoundError:
        return set()
    out = set()
    for canon, info in players.items():
        names = [canon] + list((info or {}).get('aliases') or [])
        if any(key(n) in ks for n in names) and (info or {}).get('steam_id'):
            out.add(str(info['steam_id']))
    return out
