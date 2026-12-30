"""No player may be split across a tagged and an untagged name.

The engine only strips a clan tag on its own when the bare name already appears
raw in some cup. A player who has always raced with a tag (LKat) is NOT merged
when the tag changes: [WNTR]LKat became a separate one-cup player at COTD 174
and stayed that way for two weeks. This test fails whenever the engine's own
"unresolved duplicates" report lists anyone beyond the known open cases.
"""
import os
import sys
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

# Open identity questions, left for aizpun to decide (not tag changes).
KNOWN_OPEN = {'tamersteak65167', 'veneficus'}


def test_no_new_tag_variant_duplicates(capsys):
    import elo_engine as E
    all_cups, _pure, _elo = E.load_all_cups()
    names = {n for cup in all_cups for _, n in cup['players']}
    E.apply_aliases(all_cups, E.build_name_map(names))
    capsys.readouterr()  # drop the engine's progress prints
    by_stripped = defaultdict(set)
    for cup in all_cups:
        for _, name in cup['players']:
            by_stripped[E.strip_tag(name).lower()].add(name)
    dup = {k: sorted(v) for k, v in by_stripped.items() if len(v) > 1 and k not in KNOWN_OPEN}
    assert not dup, f'players split by a tag change, add the tagged name to CANONICAL: {dup}'
