"""
snapshot.py — write snapshot.json from alldata.json

Usage:
  python snapshot.py          → snapshot = current standings (no arrows until new cup)
  python snapshot.py 130      → snapshot = standings as of cup 130
"""
import json, os, sys

base = os.path.dirname(os.path.abspath(__file__))
def _p(f): return os.path.join(base, f)

DECAY = 0.995
GRACE = 3

with open(_p('alldata.json')) as f:
    data = json.load(f)

std_players  = data.get('standard')
if std_players is None:
    sys.exit("ERROR: alldata.json has no 'standard' key — it is half-written "
             "(elo_engine.py ran without build_altrank.py after it). "
             "Run: python build_altrank.py, then retry.")
w_players    = data['weighted']
std_pure     = data.get('standard_pure', [])
w_pure       = data.get('weighted_pure', [])
season       = data.get('season', [])
# cups needed to show on the race table, set in elo_engine.SEASON
SEASON_MIN_CUPS = data.get('season_meta', {}).get('min_cups', 4)

# Find highest cup number across all history entries
def max_cup(players):
    if not players: return 0
    return max(h['c'] for p in players for h in p['h'])

current_cup = max(max_cup(std_players), max_cup(w_players))

target_cup = int(sys.argv[1]) if len(sys.argv) > 1 else current_cup
print(f"Current cup: {current_cup}  |  Snapshot at cup: {target_cup}")

# Ghost players: real player is hidden from snapshot when they played
# under a ghost account in the NEXT cup (target+1), so arrows don't reveal them
# Format: cup_number → real_player_name
GHOST_HIDE = {133: 'Kernkob'}

def build_snap_at(players, target, no_decay=False, season_mode=False):
    """Qualification (any one of):
       1. 10+ cups, OR
       2. 1+ lifetime podium, OR
       3. 4+ cups with at least one in the last 20 events at the target cup.
       Season mode: SEASON_MIN_CUPS cups OR any podium.
    """
    # Last 20 events at the target cup (across all players' histories)
    all_cs = sorted({h['c'] for p in players for h in (p.get('h') or p.get('history', [])) if h['c'] <= target})
    last_20 = set(all_cs[-20:])

    entries = []
    for p in players:
        name = p.get('n') or p.get('name')
        hist = p.get('h') or p.get('history', [])
        hist_before = [h for h in hist if h['c'] <= target]
        if not hist_before:
            continue
        last = max(hist_before, key=lambda h: h['c'])
        raw = last['r']
        missed = target - last['c']
        if no_decay:
            active = round(raw, 1)
        else:
            active = round(1500 + (raw - 1500) * (DECAY ** (missed - GRACE)), 1) if missed > GRACE else round(raw, 1)
        wins = sum(1 for h in hist_before if h['p'] == 1)
        pods = sum(1 for h in hist_before if h['p'] <= 3 and not (h['c'] == 41.5 and h['p'] == 3))
        cups_played = len(hist_before)

        if season_mode:
            qualified = cups_played >= SEASON_MIN_CUPS or pods > 0
        else:
            qualified = (cups_played >= 10
                         or pods > 0
                         or (cups_played >= 4 and any(h['c'] in last_20 for h in hist_before)))

        if qualified:
            entries.append((name, raw, active, wins, pods))
    entries.sort(key=lambda x: x[2], reverse=True)  # rank by active
    return {name: [i + 1, active, wins, pods] for i, (name, _, active, wins, pods) in enumerate(entries[:150])}

with open(_p('lexercurse.json')) as f:
    curse_players = json.load(f).get('l', [])

# Backup existing snapshot before overwriting
snap_path = _p('snapshot.json')
backup_dir = _p('old snapshots')
if os.path.exists(snap_path):
    import shutil
    # Detect what cup the old snapshot was built at by checking ranked players vs history
    with open(snap_path) as f:
        old_snap = json.load(f)
    old_cup = None
    w_snap = old_snap.get('w', {})
    if w_snap and w_players:
        # Find the cup where the #1 ranked player's rating matches the snapshot
        top_name = next((n for n, v in w_snap.items() if v[0] == 1), None)
        if top_name:
            tp = next((p for p in w_players if p['n'] == top_name), None)
            if tp:
                for h in reversed(tp['h']):
                    if round(h['r'], 1) == round(w_snap[top_name][1], 1):
                        old_cup = h['c']; break
    os.makedirs(backup_dir, exist_ok=True)
    label = f'snapshot {old_cup}.json' if old_cup else f'snapshot backup.json'
    backup_path = os.path.join(backup_dir, label)
    i = 0
    while os.path.exists(backup_path):
        i += 1
        stem = f'snapshot {old_cup}' if old_cup else 'snapshot backup'
        backup_path = os.path.join(backup_dir, f'{stem}_{i}.json')
    shutil.copy2(snap_path, backup_path)
    print(f"Backed up old snapshot -> old snapshots/{os.path.basename(backup_path)}")

# Check if next cup has a ghost player whose real identity should be hidden
ghost_hide_name = GHOST_HIDE.get(target_cup + 1)

snap = {
    'std':      build_snap_at(std_players, target_cup),
    'w':        build_snap_at(w_players,   target_cup),
    'std_pure': build_snap_at(std_pure,    target_cup),
    'w_pure':   build_snap_at(w_pure,      target_cup),
    'curse':    build_snap_at(curse_players, target_cup),
    'season':   build_snap_at(season,      target_cup, no_decay=True, season_mode=True),
}

# ── Merge alt rankings (TrueSkill + Glicko-2) into the same snapshot ──────
# Both systems store history in the same {c, r, p} shape so build_snap_at works directly.
ts_data = data.get('trueskill', [])
g2_data = data.get('glicko2', [])
ts_pure_data = data.get('trueskill_pure', [])
g2_pure_data = data.get('glicko2_pure', [])
if ts_data or g2_data:
    snap['ts']      = build_snap_at(ts_data,      target_cup)
    snap['g2']      = build_snap_at(g2_data,      target_cup)
    snap['ts_pure'] = build_snap_at(ts_pure_data, target_cup)
    snap['g2_pure'] = build_snap_at(g2_pure_data, target_cup)
    print("Merged trueskill + glicko2 snapshots into snap")
else:
    print("(no trueskill/glicko2 keys in alldata.json — run build_altrank.py first)")

if ghost_hide_name:
    for key in snap:
        snap[key].pop(ghost_hide_name, None)
    print(f"Hidden from snapshot: {ghost_hide_name} (ghost in cup {target_cup + 1})")

tmp = _p('snapshot.json') + '.tmp'
with open(tmp, 'w') as f:
    json.dump(snap, f, separators=(',', ':'))
os.replace(tmp, _p('snapshot.json'))
print(f"snapshot.json written (cup {target_cup}, {len(snap)} keys)")
