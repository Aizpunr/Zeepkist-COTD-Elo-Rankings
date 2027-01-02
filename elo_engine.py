import json, re, sys, math, os
import results_store
import opted_out
from collections import defaultdict

# Importing this module is cheap and side-effect free: it defines CANONICAL,
# the book list (results/books.json), the pure parsing/rating helpers and nothing else. All
# workbook loading, rating computation, printing and JSON writing lives in
# main() and only runs when this file is executed as a script. Several
# scripts in this repo and in sibling repos do `from elo_engine import
# CANONICAL`; older ones text-parse the CANONICAL literal below, which is
# why it must stay a top-level dict literal with its closing brace at
# column 0.

def parse_file(filepath):
    wb = results_store.load_workbook(filepath, data_only=True)
    cups = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        position_cells = []
        for ri, row in enumerate(rows):
            for ci, val in enumerate(row):
                if val == 'Position':
                    position_cells.append((ri, ci))
        for pos_row, pos_col in position_cells:
            cup_name = None
            for sr in range(pos_row - 1, max(pos_row - 5, -1), -1):
                val = rows[sr][pos_col] if pos_col < len(rows[sr]) else None
                if val and (str(val).startswith('COTD') or str(val).startswith('COTW')):
                    cup_name = str(val).strip()
                    break
            if not cup_name: continue
            players = []
            last_pos = None
            for row in rows[pos_row + 1:]:
                if pos_col >= len(row) or pos_col + 1 >= len(row): continue
                pos, name = row[pos_col], row[pos_col + 1]
                if name is None: continue
                name_str = str(name).strip()
                if name_str.startswith('*'):  # Skip Lexer's spreadsheet notes
                    continue
                if pos is not None:
                    try:
                        pos_clean = str(pos).rstrip('*').strip()
                        last_pos = int(float(pos_clean))
                        players.append((last_pos, name_str))
                    except: continue
                elif last_pos is not None:
                    # No position number = tied with previous position
                    players.append((last_pos, name_str))
            if players:
                cups.append({'name': cup_name, 'players': sorted(players, key=lambda x: x[0])})
    return cups

def parse_troll_cups(filepath):
    wb = results_store.load_workbook(filepath, data_only=True)
    ws = wb['Troll COTDs']
    rows = list(ws.iter_rows(values_only=True))
    troll_defs = [
        ('Troll COTD 1', 15.5, 0), ('Troll COTD 2', 26.5, 6),
        ('Troll COTD 3', 36.5, 12), ('Troll COTD 4', 41.5, 17),
        ('Troll COTD 5', 44.5, 23), ('Troll COTD 6', 48.5, 29),
        ('Troll COTD 7', 50.5, 35), ('Troll COTD 8', 56.5, 41),
        ('Troll COTD 9', 63.5, 47), ('Troll COTD 10', 71.5, 53),
        ('Troll COTD 11', 88.5, 59),
    ]
    cups = []
    # Override troll cup 4 with reconstructed lobby from screenshots
    troll4_override = [
        (1, 'justMaki'), (2, 'Mark'), (3, 'Lexer'),
        (3, '[CTR]R0nanC'), (3, 'ButItRuns'), (3, 'St Nicholas'), (3, 'Hi Im Yolo'),
        (3, 'RoundNzt'), (3, '[CTR]L3it3R'), (3, 'FINSTER83'), (3, 'Neb'),
        (3, '[CTR]Hydro'), (3, '[RTR]Fwogiie'), (3, '[heyo]Mr. Hubub'), (3, 'agix'),
        (3, 'koz'), (3, '[6dog] schmxrg'), (3, 'Lynhardt'),
    ]
    for name, order, pc in troll_defs:
        players = []
        for row in rows[5:]:
            if pc >= len(row) or pc+1 >= len(row): continue
            pos, nm = row[pc], row[pc+1]
            if pos is None or nm is None: continue
            nm = str(nm).strip()
            if 'Other Player' in nm: continue
            # Fix malformed tags
            nm = nm.replace('[CTR[', '[CTR]').replace('[RTR[', '[RTR]')
            try: players.append((int(float(pos)), nm))
            except: continue
        if len(players) >= 2:
            cups.append({'name': name, 'players': sorted(players, key=lambda x: x[0])})
        # Override troll cup 4 with screenshot-reconstructed lobby
        if name == 'Troll COTD 4':
            cups[-1 if cups and cups[-1]['name'] == 'Troll COTD 4' else len(cups):] = []
            cups.append({'name': name, 'players': troll4_override})
    return cups

_dir = os.path.dirname(os.path.abspath(__file__))
_p = lambda f: os.path.join(_dir, f)

# Result books, oldest first. The cells live in results/ (results_store.py);
# these are the books' xlsx filenames there, which the xlsx backups share.
XLSX_FILES = results_store.book_files('cotd')
ROULETTE_XLSX = 'cup roulette.xlsx'
TROLL_XLSX = 'Troll cup.xlsx'
TROLL12_JSON = 'troll12.json'

# Extract cup number for sorting - handle both COTD and COTW and specials
SPECIAL_CUP_ORDER = {
    'COTD Roulette 1': 25.5,
    'COTD Roulette 2': 65.5,
    'COTD Roulette 3': 175.5,
    'Troll COTD 1': 15.5,
    'Troll COTD 2': 26.5,
    'Troll COTD 3': 36.5,
    'Troll COTD 4': 41.5,
    'Troll COTD 5': 44.5,
    'Troll COTD 6': 48.5,
    'Troll COTD 7': 50.5,
    'Troll COTD 8': 56.5,
    'Troll COTD 9': 63.5,
    'Troll COTD 10': 71.5,
    'Troll COTD 11': 88.5,
    'Troll COTD 12': 144.5,
}
def cup_num(name):
    if name in SPECIAL_CUP_ORDER:
        return SPECIAL_CUP_ORDER[name]
    m = re.search(r'(\d+)', name)
    return int(m.group(1)) if m else 0

# Filter non-standard cups (Troll COTDs, Roulette)
def is_nonstandard(cup_name):
    return cup_name.startswith('Troll ') or 'Roulette' in cup_name

# Exhibition cups: counted for stats (wins/podiums/attendance) and shown in
# each player's history at a FROZEN rating, but they apply no rating change.
# elo_cups drives the rating math + decay so these never move ELO.
EXHIBITION = {'Troll COTD 12'}

def strip_tag(name):
    return re.sub(r'\[.*?\]\s*', '', name).strip()

# Build comprehensive alias map
CANONICAL = {
    '376': ['376.0'],
    'AndMe': ['[ORIG]AndMe16', 'AndMe14', 'AndMe15', 'AndMe16', 'AndMe17', '[COMY]AndMe17', '[CSC]AndMe17', 'AndMe18', '[CSC]AndMe18'],
    'Azalea': ['Eclipse135'],
    'bjenk4': ['[AUz] bjenk4', '[Auz] Bjenk4', 'Bjenk4'],
    'B_ES': ['Vael', 'B_es', 'Sh4yde', 'Brume'],
    'bernhard': ['[Lord] bernhard'],
    'Butter': ['[ZST] Butter'],
    'Codewalt': ['CodeWalt'],
    'pannekoekbijter': ['Applejeice'],
    'Ruckooe': ['[FOOL] Ruckooe'],
    'DragonBoi': ['[Top3]DragonBoi'],
    'Naomi': ['[POIN]Fwogiie','[RTR]Fwogiie','[Tran]Fwogiie','[frog]Fwogiie','[RTR]Fwogiie.Kawaii','Fwogiie.Kawaii','Fwogiie','[ASJE]Naomi','Naomi :3'],
    'GuAlexItar': ['[RTR]GuAlexItar', '[CTR]GuAlexItar'],
    'Hi Im Yolo': ['[HRR]Hi Im Yolo','[RIP]Hi Im Yolo'],
    'Hydro': ['[BFP] Hydro','[CTR]Hydro','[RTR] Hydro','[SLOW] Hydro','k2blue','[WOW]Hydro','[ZOMN] Hydro','[CTR[Hydro','MystiCookies','MysticVoid','l3purple'],
    'I_stay_sideway': ['[RTR] I_stay_sideway','Istaysideway','[RTR]Istaysideway'],
    'ITz_WillleeMan': ['ITz_Willleeman','Itz_WillleeMan'],
    'jandje': ['[BFP] jandje','[CTR] jandje','[CTR]jandje'],
    'Joking': ['[BGR] Joking'],
    'justMaki': ['[test] justMaki'],
    'Kernkob': ['[CTR]Kernkob','[KBW]Kernkob'],
    'L3it3R': ['L3it3r','[CTR] L3it3R','[CTR]L3it3R','[CTR]L3it3r'],
    'Last': ['[dumb] Last'],
    'Lazy_Echidna': ['[NIL]Lazy_Echidna','[TOG]Lazy_Echidna','[TOG]Lazy_echidna','[TOG]Lazy-Echidna','[TOG[Lazy_Echidna','Lazy_Ecidna'],
    'Mark': ['[RTR]Mark'],
    'Metalted': ['[ZMS] Metalted','Matalted'],
    'Northwind/Noweki': ['Northwind', 'Noweki'],
    'Not That Guy': ['[GANS] Not That Guy','[RTR] Not That Guy'],
    'OccasionallyAmazingGamer': ['[CSC] OccasionallyAmazingGamer','[CSC]OccasionallyAmazingGamer'],
    'OwlPlague': ['[CTR] OwlPlague','[CTR]OwlPlague'],
    'Pants': ['[COLD]Pants'],
    'Phoenjx': ['[HUGS]Phoenjx'],
    'Pigbuy': ['[OREO] Pigbuy','[OREO]Pigbuy','[OR]Pigbuy'],
    'Principe': ['[GV] Principe'],
    'R0nanC': ['[CTR] R0nanC','[CTR]R0nanC','R0nanc','[GECK]RonanGeck','[GECK]R0nanGeck','RonanGeck','R0nanGeck'],
    'readfreak7': ['[HRR] readfreak7','[HRR]readfreak7','[PFE] readfreak7'],
    'Renergy': ['[TOOB] Renergy','[TOOB]Renergy','[UP] Renergy','[WSHD] Renergy','[just] Renergy','[meh] Renergy'],
    'rsgold': ['[OR] rsgold'],
    'rtube': ['[TOB] rtyyyyb','[ZET] rtyyyyb','[ZET]rtyyyyb','[TBD] rtyyyyb','rtyyyyb','r-tube','[SUCK] rtube','[TBD] rtube','[TBD]rtube','[BAP]rtube','[Toob]rtube','[dumb]rtube','[sad]rtube'],
    'Sandals': ['[CTR] Sandals'],
    'schmxrg': ['[6dog] schmxrg','[dogg] schmxrg','[goat] schmxrg'],
    'shadeely': ['Shadeely','[KBR] shadeely','[RonC] shadeely'],
    'St Nicholas': ['St NIcholas','[cozy]St Nicholas'],
    'TheBamboozler': ['[CTR] TheBamboozler','[CTR]TheBamboozler'],
    'TheBestMaidens': ['[TBR]TheBestMaidens','[WAM]TheBestMaidens','[WAM] TheBestMaidens'],
    'TraNin': ['[P50] TraNin','[TD38] TraNin'],
    'Tritonas1237': ['[zfwo]Tritonas1237'],
    'TwoFace': ['[CTR]TwoFace','[CTR]Twoface'],
    'Warsnac': ['[CHR]Warcans', 'Warcans', '[BAP]Warsnac', '[CHR]Warsnac', '[old]Warsnac'],
    'zivecef': ['[WAM] zivecef','[ZST] zivecef','[ZST]zivecef'],
    'ZOMAN': ['[ARMS] ZOMAN','[Bath] ZOMAN','[Blub] ZOMAN','[Choo] ZOMAN',
              '[DNF] Did Not DNF ZOMAN','DNF artist (ZOMAN)',
              '[KUNG] ZOMAN','[Kung] ZOMAN','[SLOW]ZOMAN','[SNTA] ZOMAN',
              '[TOOB] ZOMAN','[oOOo] ZOMAN','what_is_tatari_2008'],
    'Zodiak': ['im washed [zodiakism]', 'zodiak', 'User Data'],
    'Cbad Cruiser': ['[CTR]Cbad Cruiser'],
    'LupensCruor': ['[CTR] LupensCruor'],
    'NathWalt': ['[CTR] NathWalt', '[CRT]NathWalt', '[CTR]NathWalt'],
    '3rdseyeview': ['[vibe]3rdseyeview'],
    'A Broken Forklift': ['[FORK] A Broken Forklift'],
    'a_random_tumbleweed': ['[ZET] a_random_tumbleweed'],
    'Axo': ['[RDX] axo'],
    'Hidef09': ['[badR] Hidef09', '[badr] Hidef09'],
    'icRS': ['[LATE] icRS'],
    'LILWOOLEY': ['[ZET]LILWOOLEY', '[ZST]LILWOOLEY'],
    'Lynhardt': ['[KBW] Lynhardt'],
    'Odist': ['[WAM]Odist'],
    'PandaMane': ['[FOV]PandaMane', '[FPV]PandaMane'],
    'PoopSheriff': ['[CTR] PoopSheriff', '[CTR]PoopSheriff'],
    'Psycho No. 7': ['[PTSD]Psycho No. 7'],
    'Quickracer10': ['[KURK] Quickracer10','[AJSE] Quickracer10','quickracer10','[ASJE] Quickracer10','[CC] Quickracer10','[WASH] Quickracer10'],
    'Roader': ['[BOB]Roader', '[OR] Roader'],
    'Shadynook': ['[LATE]Shadynook', '[CSC] Shadynook'],
    '[MIB]TheRockingSheep': ['TheRockingSheep'],
    'Stick': ['[ZET]Stick'],
    'Striking Vyper': ['[CTR]Striking Vyper'],
    'XpERt': ['[TBD]XpERt'],
    'Mμ': ['[CTR]Mμ', 'Mu'],
    'Kaiser64': ['[TEA]Kaiser64'],
    'LKat': ['[GGG]Lkat','[GGG]LKat','[MMM]LKat','[WNTR]LKat'],
    'void': ['[ZET]void','[poop]void','[bob]void','[popo]void','Void','//////void','[VOID[//////void','[gorp]//////void','[SWDN]//////void','timeless void','𝒱V𝑜o𝒾i𝒹d𝒱','[CWR]Void'],
    'Achmetha0626': ['[ERR]Achmetha0626'],
    'Ax1ss': ['[FaS] Ax1ss','[TOG] Ax1ss'],
    'BootyMcShooty88': ['[SBOI] BootyMcShooty88'],
    'Chinpokomon': ['[RB] Chinpokomon','[RB]Chinpokomon'],
    'CopperFeather': ['[WHI] CopperFeather'],
    'DBNULL': ['[ZAGA]DBNULL'],
    'DocRee': ['[CLWN]DocRee'],
    'dudeeitsraymond': ['[iDad] dudeeitsraymond','[iDad]dudeeitsraymond'],
    'Exterminate': ['[XTR] Exterminate','[XTR]Exterminate'],
    'Fly8oy': ['FlyBoy'],
    'Gimpel': ['Leviathan (Gimpel)'],
    'GuillaumePN': ['[Qc] GuillaumePN'],
    'incredulouspotato': ['[PINK]incredulouspotato','[TTV]incredulouspotato'],
    'ioi8': ['[TOG][KBR] ioi8','[TOG]ioi8'],
    'it_is_nic': ['[its] it_is_nic'],
    'Jeffrey': ['[BOGO]Jeffrey'],
    'Meowbee': ['[HRT!]Meowbee'],
    'Pheonjx': ['[HUGS]Pheonjx'],
    'Pilaf': ['[PILF] Pilaf'],
    'Sheriff': ['[Poop]Sheriff'],
    'Smullie': ['[KURK] Smullie','[KURK]Smullie'],
    'Lilly Fenn': ['[Fenn]Lilly Fenn','ttv/Lilly the Bun','[bnuy]ttv/Lilly the Bun','Lilly the Bun'],
    'Ulv_RaVn': ['[XTR] [VK] Ulv_RaVn','[XTR] [VK] Ulv_Ravn'],
    'vectortrajector': ['[ZET]vectortrajector'],
    'Victor': ['[GGG]Victor','[MMM]Victor','[EG]Victor'],
    "Zeke Ryu'kai": ["[BoF3] Zeke Ryu'kai"],
    '=XDC=WOLF': ['=XDC=Wolf'],
    'tws20so': ['[DRFT] tws20so', '[IRS] tws20so'],
    'IronDragon111000': ['[CSC]IronDragon111000'],
    'Mokster': ['[CSC]Mokster'],
    'vortex': ['[mib]vortex'],
    'Lexer': ['[BRIT] Lexer'],
    'Murrl': ['[BAP]Murrl', '[Burp]Murrl', '[Toob]Murrl', 'MeroMeroNoMi', '[Mero] Murri'],
    'JakeAdjacent': ['[CD]SadD0ge', '[SWMG]SadD0ge', '[SWMG]JakeAdjacent', 'SadD0ge', '[DNF] Jake', 'Jake', '[SOS] Jake'],
    'Beans': ['[CTR]Beans'],
    'DeeDeeNaNaNa': ['[CSC] DeeDeeNaNaNa', '[CSC]DeeDeeNaNaNa'],
    'Form': ['[fn]Form'],
    'Hellmet': ['[Dark]Hellmet', '[ZOFC]Hellmet'],
    'Shattersmith': ['Jakie', '[CD] Jakie', '[ZET] Jakie', 'shattersmith', 'null/plexus', 'Reverie Shattersmith'],
    'K410K3N': ['[20X]K410K3N', '[20x]K410K3N', '[Gwen]K410K3N', '[CSC]K410K3N'],
    'loganbradley714': ['[GFHL]loganbradley714', '[GLHF]loganbradley714'],
    'lucanakin': ['[DNFF]lucanakin'],
    'MarcSubstitute': ['[DHLU]MarcSubstitute', '[SLOW]MarcSubstitute'],
    'MetalCJ': ['[TTR]MetalCJ'],
    'microways': ['[Quac] microways','[KBW] microways','[KBW]microways'],
    'DragonShadow84290': ['[TTR]DragonShadow84290'],
    'PlusMicron': ['[CSC] PlusMicron'],
    'MMXD18': ['[Toob]MMXD18'],
    'Moody': ['[CTR]Moody', '[MIB]Moody'],
    'RadAbsRad': ['[Meow]RadAbsRad'],
    'Redstony': ['[Stc3]Redstony', '[TILT]Redstony', '[TILT]Redsonty'],
    'Six': ['SixSixSevenSeven', '[BAP]SixSixSevenSeven', '[BAP]Six'],
    'Sterben': ['[BAP]Sterben','[PNCK]Mini P.E.K.K.A','λ','Lλmbda','[FPV]Lλmbda','[PCDJ]Sterben','tatari_lover2008','New Player2msjn','shmoogl','[KURK]shmoogl','hi guys'],
    'stindt': ['[KAAS]stindt', '[Lame]stindt', '[Lame}stindt', '[Same]stindt', '[Slow]stindt', '[Tame]stindt'],
    'Zeus':   ['[NewB]Zeus', '[NewB] Zeus', '[SLOW]Zeus'],
    'Tommygaming': ['[CSC]Tommygaming', '[OOPS]Tommygaming', '[jofk]Tommygaming', 'TommyGaming5132', 'Tommygaming5132', '[TG]Tommygaming5132', '[CSC]Tommygaming5132', '[CSC]Tommygaming6132', '[C3PO]Tommygaming5132', '[CSC]TommyLaptopGaming', 'TommyLaptopGaming', '[DIRT]Tommygaming'],
    'JobW': ['BobW'],
    'kentback': ['[IVD3]kentback'],
    'WotterBytes': ['Wotterbytes'],
    'ping': ['[bad] ping', '[boom] ping', '[no] ping', '[pong]ping'],
    'agix': ['[GYMC] agix', '[CTR]agix', '[AC9K]agix'],
    'hostile': ['[NEWB]hostile'],
    'Emotional*******Pickle': ['cucumis conditus solacii animi', 'gundalf the grey'],
    'An Actual g00se': ['[CSC] An Actual g00se', '[Err] An Actual g00se', '[CSC] BaBa is g00se', '[CSC] CantFindTheg00se'],
    'BOB THE GAMER': ['[BOGO]BOB THE GAMER', '[MEAT]BOB THE GAMER'],
    'ferinine': ['[Err]ferinine', '[Err]ferninine', '[ERR]ferinine'],
    'frenchteost': ['[LEXR]frenchteost', '[ZET]frenchteost'],
    'Ionjig': ['ionjig'],
    'Lamp': ['[CTR]Lamp', '[The]Lamp', '[bam]Lamp'],

    'MackCheesy': ['[CHEZ]MackCheesy', '[ZET]MackCheesy'],
    'magostinho20': ['[F1] magostinho20', '[I290] magostinho20', '[ANW] magostinho20'],
    'MeOne2Three4': ['meone2three4'],
    'Mortishade': ['[CTR]Mortishade', '[bam]Mortishade'],
    'Mr. Hubub': ['[Heyo]Mr. Hubub', '[heyo]Mr. Hubub'],
    'ShyGirlyRaccoon': ['OLR94', '[CSC]OLR94', '[CSC]ShyGirlyRaccoon',
                        '[CSC] ShyGirlyRaccoon', 'SGR'],
    'Ploddip': ['[ZET] Ploddip', '[ZET]Ploddip'],
    'redal': ['[CSC] redal'],
    'SkyVirus': ['[NOOB]SkyVirus'],
    'Socks242': ['[Fly] Socks242'],
    'variableferret': ['[CSC] variableferret'],
    'Weak_Knees': ['[COMY]Weak_Knees','Weak_knees','[Burp]Weak_Knees'],
    'Wheelie': ['[ZET] Wheelie', '[ZET]Wheelie'],
    'Zachafinackus': ['[Sumo]Zachafinackus'],
    'Heart-TGV': ['[TTR]Heart-TGV','[T7]Heart-TGV','[T7]Heart','[TTR]Heart','Heart'],
    'sailingman': ['segelnhoch3'],
    'captancraft2': ['[PINK] captancraft2'],
    '[Frik] DinoDeano': ['DinoDeano'],
    'Aurum': ['[ARL]Aurum', '[GOLD]Aurum', '[ZPKT]Aurum'],
    'cipi': ['dtmittens'],
    'brrryy': ['yyrrrb', 'brrrue', '[ ]brrrue', 'mrrryy'],
    'Mr Croc': ['[ZET] Mr Croc', '[ZET]Mr Croc'],
    'BrickEdwards': ['Brick'],
    'PulchritudinousPlum': ['[PLM1]PulchritudinousPlum'],
    'Hunter': ['[SLOW]Hunter'],
    'Kreeeeee': ['[GGG] Kreeeeee', '[MMM]Kreeeeee'],
    'VroomVroomer': ['[SLOW] VroomVroomer', '[SLOW]VroomVroomer'],
    'Nico': ['[EEN] Nico', '[Dino] Rex'],
    'Valco': ['[BORK] Valco'],
}

# A duplicate key in the hand-edited dict above silently clobbers the earlier
# entry and drops its aliases (happened with 'R0nanC': the [CTR] aliases
# vanished). Python dict literals don't error on duplicates, so re-parse our
# own source and fail loud if any key appears twice.
def _check_canonical_duplicates():
    import ast, os
    src = open(os.path.abspath(__file__), encoding='utf-8').read()
    block = re.search(r'CANONICAL\s*=\s*(\{.+?^\})', src, re.MULTILINE | re.DOTALL)
    keys = [k.value for k in ast.parse(block.group(1), mode='eval').body.keys]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    if dupes:
        raise SystemExit(f"ERROR: duplicate CANONICAL keys {dupes} — "
                         f"merge the entries, the later one clobbers the earlier one's aliases")
_check_canonical_duplicates()

def build_name_map(all_names=()):
    """alias -> canonical from CANONICAL, then auto-extend with any
    [TAG]Name seen in the data whose bare Name is already a canonical."""
    name_map = {}
    for canonical, aliases in CANONICAL.items():
        for alias in aliases:
            name_map[alias] = canonical
    # Auto-extend: detect any new [TAG]Name patterns where Name already exists as canonical
    for n in all_names:
        stripped = strip_tag(n)
        if stripped != n and stripped in all_names and n not in name_map:
            # Check if stripped version is a canonical
            is_canonical = stripped in CANONICAL or any(stripped == c for c in CANONICAL)
            if is_canonical:
                name_map[n] = stripped
    return name_map

# CANONICAL-only map for importers; main() rebuilds it with the data-driven
# auto-extend once the cups are loaded.
NAME_MAP = build_name_map()

def normalize(name, name_map=None):
    return (NAME_MAP if name_map is None else name_map).get(name, name)

def load_all_cups():
    """Load every workbook, sort/dedupe by cup number, apply the COTD 16 fix.
    Returns (all_cups, pure_cups, elo_cups); the three lists share dicts."""
    all_cups = []
    for fn in XLSX_FILES:
        all_cups += parse_file(_p(fn))
    all_cups += parse_file(_p(ROULETTE_XLSX))
    all_cups += parse_troll_cups(_p(TROLL_XLSX))

    # Troll COTD 12 — exhibition / "achievement-only" cup (Hangman by [TOG]ioi8,
    # 2026-05-18). Counts for wins/podiums/attendance and shows in history (frozen
    # rating), but applies NO rating change. See EXHIBITION below.
    _t12 = json.load(open(_p('troll12.json'), encoding='utf-8'))
    all_cups.append({'name': _t12['name'],
                     'players': [(int(pos), nm) for pos, nm in _t12['players']]})

    all_cups.sort(key=lambda c: cup_num(c['name']))

    # Deduplicate (same cup number)
    seen = set()
    deduped = []
    for c in all_cups:
        n = cup_num(c['name'])
        if n not in seen:
            seen.add(n)
            deduped.append(c)
    all_cups = deduped

    pure_cups = [c for c in all_cups if not is_nonstandard(c['name'])]
    print(f"Pure cups: {len(pure_cups)} (excluded {len(all_cups) - len(pure_cups)} non-standard)")
    elo_cups = [c for c in all_cups if c['name'] not in EXHIBITION]

    # Fix COTD 16: both jandje and justMaki DNF'd the final - tied at 2nd, no 1st place
    for c in all_cups:
        if c['name'] == 'COTD 16':
            c['players'] = [(2 if pos == 1 else pos, name) for pos, name in c['players']]
            break

    print(f"Parsed {len(all_cups)} cups")
    for c in all_cups:
        print(f"  {c['name']}: {len(c['players'])} players")
    return all_cups, pure_cups, elo_cups

def apply_aliases(cups, name_map):
    """Normalize names in place and split shared-account ghosts."""
    for cup in cups:
        cup['players'] = [(pos, normalize(name, name_map)) for pos, name in cup['players']]

    # Handle shared-account entries: "account_name (elo=RealPlayer)"
    # Spreadsheet tag format: rtm_lover2007 (elo=Kernkob)
    # RealPlayer gets ELO credit; account_name becomes a ghost (history only, no ELO effect)
    import re as _re
    for cup in cups:
        new_players = []
        ghosts = []
        for pos, name in cup['players']:
            m = _re.match(r'^(.+?)\s*\(elo=(.+?)\)$', name)
            if m:
                ghost_name = m.group(1).strip()
                real_name = normalize(m.group(2).strip(), name_map)
                new_players.append((pos, real_name))
                ghosts.append((pos, ghost_name, real_name))
                print(f"  Ghost split in {cup['name']}: {ghost_name} → ELO:{real_name}, ghost:{ghost_name}")
            else:
                new_players.append((pos, name))
        cup['players'] = new_players
        cup['ghosts'] = ghosts  # stored separately for history-only processing

def report_unresolved(cups):
    """Print remaining tag-variant duplicates and the unique player count."""
    # Check remaining duplicates
    by_stripped = defaultdict(set)
    for cup in cups:
        for _, name in cup['players']:
            by_stripped[strip_tag(name).lower()].add(name)
    remaining = {k: v for k, v in by_stripped.items() if len(v) > 1}
    if remaining:
        print(f"\nWARNING: {len(remaining)} unresolved duplicates:")
        for k, v in sorted(remaining.items()):
            print(f"  {k}: {sorted(v)}")
    else:
        print("\nAll duplicates resolved!")

    # Count unique
    unique = set()
    for cup in cups:
        for _, name in cup['players']:
            unique.add(name)
    print(f"Unique players: {len(unique)}")

# === ELO ===
STARTING = 1500; K_BASE = 32; PROV_CUPS = 10; PROV_MULT = 1.5
DECAY = 0.995; GRACE = 3

def E(ra,rb): return 1.0/(1.0+10.0**((rb-ra)/400.0))

def pct_mult(pos, n):
    pct = pos / n
    if pct <= 0.08: return 3.0
    if pct <= 0.15: return 2.0
    if pct <= 0.25: return 1.3
    if pct <= 0.50: return 0.8
    return 0.5

def compute_player_stats(cups, no_ghosts=False):
    """Per-player stat counters (gp, wins, pods, best, total_pos, avg_cups).
    No ELO involved. Mirrors the stat-tracking that used to live inside
    compute_standard_elo. Standard ELO computation now lives in build_altrank.py.
    """
    gp = defaultdict(int)
    wins = defaultdict(int); pods = defaultdict(lambda:[0,0,0])
    best = defaultdict(lambda:999); total_pos = defaultdict(int); avg_cups = defaultdict(int)
    for cup in cups:
        players = cup['players']; n = len(players)
        if n < 2: continue
        for pos, name in players:
            gp[name] += 1
            is_troll4_dnf = cup['name'] == 'Troll COTD 4' and pos == 3
            if not is_troll4_dnf:
                total_pos[name] += pos
                avg_cups[name] += 1
                if pos < best[name]: best[name] = pos
            if pos == 1: wins[name] += 1; pods[name][0] += 1
            elif pos == 2: pods[name][1] += 1
            elif pos == 3 and not is_troll4_dnf: pods[name][2] += 1
        if not no_ghosts:
            for pos, name, real in cup.get('ghosts', []):
                gp[name] += 1
                if pos < best[name]: best[name] = pos
                total_pos[name] += pos; avg_cups[name] += 1
                if pos == 1: wins[name] += 1; pods[name][0] += 1
                elif pos == 2: pods[name][1] += 1
                elif pos == 3: pods[name][2] += 1
    return {'gp': gp, 'wins': wins, 'pods': pods, 'best': best,
            'total_pos': total_pos, 'avg_cups': avg_cups}

def compute_weighted_elo(cups, pct_fn=None, no_ghosts=False, own_prov=False):
    """own_prov: who gets the provisional x1.5. False (all-time lists and every
    race up to 2026) boosts both sides of a pair while the pair's WINNER is in
    the first PROV_CUPS cups, so a settled player loses x1.5 to a newcomer and
    wins only x1 against one. True (the race from 2027 on) boosts each player's
    own change while that player is provisional, whoever the opponent is.
    The two rules give the same numbers until someone has PROV_CUPS cups.
    """
    if pct_fn is None: pct_fn = pct_mult
    w_ratings = defaultdict(lambda: STARTING)
    w_gp = defaultdict(int); w_history = defaultdict(list)
    for cup in cups:
        players = cup['players']; n = len(players)
        if n < 2: continue
        if cup['name'] in EXHIBITION:
            # Non-rated: record history at the current (unchanged) rating, no delta.
            # Do NOT bump w_gp — it gates the provisional K-factor, so counting an
            # exhibition cup there would shift players' ratings in later real cups.
            # (Displayed cup counts come from compute_player_stats, not w_gp.)
            for pos, name in players:
                w_history[name].append({'cup': cup['name'], 'position': pos,
                                        'rating': round(w_ratings[name], 1), 'lobby_size': n})
            continue
        avg_field = sum(w_ratings[nm] for _, nm in players) / n
        w_cup_deltas = defaultdict(float)
        for i in range(n):
            pi, ni = players[i]; ra = w_ratings[ni]
            for j in range(n):
                if i == j: continue
                pj, nj = players[j]
                e = E(ra, w_ratings[nj])
                s = 1.0 if pi < pj else (0.0 if pi > pj else 0.5)
                win_pos = pi if pi <= pj else pj
                win_name = ni if pi <= pj else nj
                pair_quality = (w_ratings[ni] + w_ratings[nj]) / (2 * avg_field)
                k = K_BASE / (n - 1) * pct_fn(win_pos, n) * pair_quality
                if w_gp[ni if own_prov else win_name] < PROV_CUPS: k *= PROV_MULT
                w_cup_deltas[ni] += k * (s - e)
        for pos, name in players:
            w_ratings[name] += w_cup_deltas[name]
            w_gp[name] += 1
            w_history[name].append({'cup': cup['name'], 'position': pos, 'rating': round(w_ratings[name], 1), 'lobby_size': n})
        # Ghost players: shadow weighted ELO calc (pairwise vs lobby, no effect on others)
        if not no_ghosts:
            for pos, name, real in cup.get('ghosts', []):
                ra = w_ratings[name]
                ghost_delta = 0.0
                for pj, nj in players:
                    e = E(ra, w_ratings[nj])
                    s = 1.0 if pos<pj else (0.0 if pos>pj else 0.5)
                    win_pos = pos if pos <= pj else pj
                    pair_quality = (ra + w_ratings[nj]) / (2 * avg_field)
                    k = K_BASE / (n-1) * pct_fn(win_pos, n) * pair_quality
                    if w_gp[name] < PROV_CUPS: k *= PROV_MULT
                    ghost_delta += k*(s-e)
                w_ratings[name] += ghost_delta
                w_gp[name] += 1
                w_history[name].append({'cup': cup['name'], 'position': pos, 'rating': round(w_ratings[name], 1), 'lobby_size': n})
    return {'ratings': w_ratings, 'gp': w_gp, 'history': w_history}

# === Glicko-2 ===
# Self-contained free-for-all adaptation: pairwise updates within each cup,
# scaled by 1/(N-1) to normalize. Used as the "Skill Ranking" on index.html.

G2_R0 = 1500.0
G2_RD0 = 350.0
G2_VOL0 = 0.06
G2_TAU = 0.5
G2_EPSILON = 0.000001
G2_SCALE = 173.7178
G2_MAX_ITER = 100

def g2_to_mu(r): return (r - 1500) / G2_SCALE
def g2_to_phi(rd): return rd / G2_SCALE
def g2_from_mu(mu): return mu * G2_SCALE + 1500
def g2_from_phi(phi): return phi * G2_SCALE

def g2_g(phi):
    return 1.0 / math.sqrt(1 + 3 * phi**2 / (math.pi**2))

def g2_E(mu, mu_j, phi_j):
    x = -g2_g(phi_j) * (mu - mu_j)
    if x > 700: return 0.0
    if x < -700: return 1.0
    return 1.0 / (1 + math.exp(x))

def g2_new_volatility(sigma, phi, delta, v):
    """Glicko-2 step 5: iterative volatility update (Illinois algorithm)."""
    a = math.log(sigma**2)
    tau2 = G2_TAU**2

    def f(x):
        ex = math.exp(x)
        d2 = delta**2
        p2v = phi**2 + v + ex
        return (ex * (d2 - phi**2 - v - ex)) / (2 * p2v**2) - (x - a) / tau2

    A = a
    if delta**2 > phi**2 + v:
        B = math.log(delta**2 - phi**2 - v)
    else:
        k = 1
        while f(a - k * G2_TAU) < 0 and k < G2_MAX_ITER:
            k += 1
        B = a - k * G2_TAU

    fA = f(A)
    fB = f(B)
    for _ in range(G2_MAX_ITER):
        if abs(B - A) < G2_EPSILON:
            break
        C = A + (A - B) * fA / (fB - fA)
        fC = f(C)
        if fC * fB <= 0:
            A = B; fA = fB
        else:
            fA /= 2
        B = C; fB = fC

    return math.exp(A / 2)

def compute_glicko2(cups):
    state = {}
    gp = defaultdict(int)
    history = defaultdict(list)
    wins = defaultdict(int)
    pods = defaultdict(lambda: [0, 0, 0])
    best = defaultdict(lambda: 999)
    total_pos = defaultdict(int)
    avg_cups = defaultdict(int)
    peak_rating = defaultdict(lambda: -9999)

    for cup in cups:
        players = cup['players']
        n = len(players)
        if n < 2: continue

        if cup['name'] in EXHIBITION:
            # Non-rated: freeze rating + RD, record history, count stats only.
            for pos, name in players:
                if name not in state:
                    state[name] = (G2_R0, G2_RD0, G2_VOL0)
                r = state[name][0]
                gp[name] += 1
                history[name].append({'cup': cup['name'], 'position': pos,
                                      'rating': round(r, 1), 'lobby_size': n})
                if r > peak_rating[name]: peak_rating[name] = r
                total_pos[name] += pos; avg_cups[name] += 1
                if pos < best[name]: best[name] = pos
                if pos == 1: wins[name] += 1; pods[name][0] += 1
                elif pos == 2: pods[name][1] += 1
                elif pos == 3: pods[name][2] += 1
            continue

        # RD growth for inactive players (natural Glicko-2 inactivity)
        for name in state:
            r, rd, vol = state[name]
            phi = g2_to_phi(rd)
            phi_star = math.sqrt(phi**2 + vol**2)
            new_rd = min(g2_from_phi(phi_star), G2_RD0)
            state[name] = (r, new_rd, vol)

        # Initialize new players
        for _, name in players:
            if name not in state:
                state[name] = (G2_R0, G2_RD0, G2_VOL0)

        # Compute updates for each player in the cup
        new_states = {}
        for i in range(n):
            pi, ni = players[i]
            r_i, rd_i, vol_i = state[ni]
            mu_i = g2_to_mu(r_i)
            phi_i = g2_to_phi(rd_i)

            v_sum = 0
            delta_sum = 0
            weight = 1.0 / (n - 1)
            for j in range(n):
                if i == j: continue
                pj, nj = players[j]
                r_j, rd_j, _ = state[nj]
                mu_j = g2_to_mu(r_j)
                phi_j = g2_to_phi(rd_j)

                gj = g2_g(phi_j)
                ej = g2_E(mu_i, mu_j, phi_j)
                v_sum += weight * gj**2 * ej * (1 - ej)

                s = 1.0 if pi < pj else (0.0 if pi > pj else 0.5)
                delta_sum += weight * gj * (s - ej)

            v = 1.0 / v_sum if v_sum > 1e-10 else 1e6
            delta = v * delta_sum

            new_vol = g2_new_volatility(vol_i, phi_i, delta, v)

            phi_star = math.sqrt(phi_i**2 + new_vol**2)
            new_phi = 1.0 / math.sqrt(1 / phi_star**2 + 1 / v)
            new_mu = mu_i + new_phi**2 * delta_sum

            new_r = round(g2_from_mu(new_mu), 1)
            new_rd = g2_from_phi(new_phi)
            new_states[ni] = (new_r, new_rd, new_vol)

        for pos, name in players:
            if name in new_states:
                state[name] = new_states[name]
            r = state[name][0]

            gp[name] += 1
            history[name].append({'cup': cup['name'], 'position': pos,
                                  'rating': round(r, 1), 'lobby_size': n})
            if r > peak_rating[name]:
                peak_rating[name] = r

            is_troll4_dnf = cup['name'] == 'Troll COTD 4' and pos == 3
            if not is_troll4_dnf:
                total_pos[name] += pos
                avg_cups[name] += 1
                if pos < best[name]: best[name] = pos
            if pos == 1: wins[name] += 1; pods[name][0] += 1
            elif pos == 2: pods[name][1] += 1
            elif pos == 3 and not is_troll4_dnf: pods[name][2] += 1

    ratings = {name: round(state[name][0], 1) for name in state}
    uncertainty = {name: round(state[name][1], 1) for name in state}

    return {'ratings': ratings, 'uncertainty': uncertainty,
            'gp': gp, 'history': history, 'wins': wins,
            'pods': pods, 'best': best, 'total_pos': total_pos, 'avg_cups': avg_cups,
            'peak': peak_rating}

def build_site_list(elo_data, stat_data, cups_list, min_cups=5, no_decay=False):
    rat = elo_data['ratings']; hist = elo_data['history']
    gp_d = stat_data['gp']; wins_d = stat_data['wins']; pods_d = stat_data['pods']
    best_d = stat_data['best']; total_pos_d = stat_data['total_pos']; avg_cups_d = stat_data['avg_cups']
    # Compute decay for this cup list
    total_n = len(cups_list)
    last_idx = {}
    for idx, cup in enumerate(cups_list):
        for _, name in cup['players']:
            last_idx[name] = idx
        for entry in cup.get('ghosts', []):
            last_idx[entry[1]] = idx
    def dec(rating, name):
        if no_decay: return round(rating, 1)
        missed = total_n - 1 - last_idx.get(name, 0)
        if missed <= GRACE: return round(rating, 1)
        return round(1500 + (rating - 1500) * (DECAY ** (missed - GRACE)), 1)
    out = []
    for name in rat:
        has_pod = sum(pods_d[name]) > 0
        if gp_d[name] < min_cups and not has_pod: continue
        if opted_out.is_out(name): continue  # asked to be left out of rankings
        raw = round(rat[name], 1)
        act = dec(rat[name], name)
        peak = max(h['rating'] for h in hist[name]) if hist[name] else raw
        avg = round(total_pos_d[name] / avg_cups_d[name], 1) if avg_cups_d[name] > 0 else 0
        h_list = [{'c': cup_num(h['cup']), 'r': h['rating'], 'p': h['position']} for h in hist[name]]
        out.append({
            'name': name, 'rating': raw, 'active': act,
            'cups': gp_d[name], 'wins': wins_d[name],
            'podiums': {'gold': pods_d[name][0], 'silver': pods_d[name][1], 'bronze': pods_d[name][2]},
            'avg_position': avg, 'best_finish': best_d[name] if best_d[name] < 999 else 0,
            'peak_rating': round(peak, 1), 'history': h_list
        })
    out.sort(key=lambda p: p['active'], reverse=True)
    return out[:150]

# --- The current year's race ---
# Bump 'year' and 'first_cup' once a year, before the first cup of January is
# processed. The tab label, the info text, the qualifying rule on the pages,
# the snapshot and Former Years all read these values.
SEASON = {
    'year': 2027,
    'first_cup': 176,   # first regular cup of the year
    'min_cups': 1,      # cups needed to show on the race table (a podium always shows)
}
SEASON_OWN_PROV_FROM = 2027  # races from this year on use own_prov (see compute_weighted_elo)

def season_own_prov(year):
    return year >= SEASON_OWN_PROV_FROM

def season_meta(season_cups):
    """What the pages need to know about the current race (alldata 'season_meta')."""
    return {'year': SEASON['year'], 'first_cup': SEASON['first_cup'],
            'min_cups': SEASON['min_cups'], 'n_cups': len(season_cups)}

# --- alldata.json (all players, compact keys, with history) ---
# Glicko-2 entries include a 'u' (uncertainty / RD) field; weighted/season do not.
def build_all_list(elo_data, stat_data, cups_list, min_cups=3, no_decay=False):
    rat = elo_data['ratings']; hist = elo_data['history']
    unc_d = elo_data.get('uncertainty')
    gp_d = stat_data['gp']
    best_d = stat_data['best']
    total_pos_d = stat_data['total_pos']
    avg_cups_d = stat_data['avg_cups']
    wins_d = stat_data['wins']; pods_d = stat_data['pods']
    total_n = len(cups_list)
    last_idx = {}
    for idx, cup in enumerate(cups_list):
        for _, name in cup['players']:
            last_idx[name] = idx
        for entry in cup.get('ghosts', []):
            last_idx[entry[1]] = idx
    def dec(rating, name):
        if no_decay: return round(rating, 1)
        missed = total_n - 1 - last_idx.get(name, 0)
        if missed <= GRACE: return round(rating, 1)
        return round(1500 + (rating - 1500) * (DECAY ** (missed - GRACE)), 1)
    out = []
    for name in rat:
        has_pod = sum(pods_d[name]) > 0
        if gp_d[name] < min_cups and not has_pod: continue
        raw = round(rat[name], 1)
        act = dec(rat[name], name)
        avg = round(total_pos_d[name] / avg_cups_d[name], 1) if avg_cups_d[name] > 0 else 0
        peak = max(h['rating'] for h in hist[name]) if hist[name] else raw
        h_list = [{'c': cup_num(h['cup']), 'r': h['rating'], 'p': h['position']} for h in hist[name]]
        entry = {'n': name, 'a': act, 'r': raw}
        if unc_d is not None:
            entry['u'] = unc_d.get(name, 0)
        entry.update({
            'c': gp_d[name], 'b': best_d[name] if best_d[name] < 999 else 0,
            'v': avg, 'w': wins_d[name],
            'g': pods_d[name][0], 's': pods_d[name][1], 'z': pods_d[name][2],
            'p': round(peak, 1), 'h': h_list
        })
        if opted_out.is_out(name):
            entry['x'] = 1  # opted out: kept for the maths, hidden by the pages
        out.append(entry)
    out.sort(key=lambda p: p['a'], reverse=True)
    return out

# --- Rising.json ---
RISING_LOOKBACK_6M = 26
RISING_LOOKBACK_3M = 13
RISING_MIN_RATING = 1600
RISING_TOP_N = 50

def build_rising(player_list, lookback_cup):
    results = []
    for p in player_list:
        if p['rating'] < RISING_MIN_RATING:
            continue
        past = [h for h in p['history'] if h['c'] <= lookback_cup]
        if not past:
            continue
        past_r = past[-1]['r']
        pct = round((p['rating'] - past_r) / past_r * 100, 1)
        if pct < 1.0:
            continue
        results.append({
            'name':        p['name'],
            'rating_now':  p['rating'],
            'rating_then': round(past_r, 1),
            'pct':         pct,
        })
    results.sort(key=lambda x: x['pct'], reverse=True)
    return results[:50]

def build_rising_combined(player_list, lookback_6m, lookback_3m):
    """Anyone with >=1% growth in either 6M or 3M gets included.
       Eligible: rating >= 1600 OR in top 50 by rating."""
    top50 = set(p['name'] for p in sorted(player_list, key=lambda x: x['active'], reverse=True)[:RISING_TOP_N])
    entries = {}
    for p in player_list:
        if p['rating'] < RISING_MIN_RATING and p['name'] not in top50:
            continue
        past6 = [h for h in p['history'] if h['c'] <= lookback_6m]
        past3 = [h for h in p['history'] if h['c'] <= lookback_3m]
        if past6:
            r_then6 = past6[-1]['r']
        else:
            # No 6M history — use 1500 starting ELO
            r_then6 = 1500.0
        pct6 = round((p['rating'] - r_then6) / r_then6 * 100, 1)
        r_then = round(r_then6, 1)
        r_then3 = past3[-1]['r'] if past3 else 1500.0
        pct3 = round((p['rating'] - r_then3) / r_then3 * 100, 1)
        if pct6 >= 1.0 or pct3 >= 1.0:
            entries[p['name']] = {
                'name': p['name'], 'rating_now': p['rating'],
                'rating_then': r_then, 'pct': pct6, 'pct_3m': pct3,
            }
    return sorted(entries.values(), key=lambda x: x['pct'], reverse=True)[:50]

# --- Lexer Curse ELO ---
# Remap positions: 4th=best, spiraling outward (4,3,5,2,6,1,7,8,9...)
def curse_remap(pos):
    return {4:1, 3:2, 5:3, 2:4, 6:5, 1:6}.get(pos, pos)

def curse_pct_mult(pos, n):
    """Fixed multipliers by curse position (real pos in parens)."""
    if pos == 1: return 5.0    # real 4th
    if pos <= 3: return 2.5    # real 3rd, 5th
    if pos <= 5: return 1.0    # real 2nd, 6th
    if pos <= 7: return 0.5    # real 1st, 7th
    return 0.3

def main():
    sys.stdout.reconfigure(encoding='utf-8')

    all_cups, pure_cups, elo_cups = load_all_cups()

    # Collect all names for alias detection
    all_names = set()
    for cup in all_cups:
        for _, name in cup['players']:
            all_names.add(name)

    name_map = build_name_map(all_names)
    apply_aliases(all_cups, name_map)
    report_unresolved(all_cups)

    season_cups = [c for c in pure_cups if cup_num(c['name']) >= SEASON['first_cup']]
    print(f"\n{SEASON['year']} season cups: {len(season_cups)} (COTD {SEASON['first_cup']}+)")

    # --- Compute all variants ---
    # Standard ELO computation lives in build_altrank.py now (it's an alt-rank
    # view, not the main page). Here we compute stats once via compute_player_stats
    # and reuse them for weighted/season output columns.
    print("\nComputing player stats (all cups)...")
    stats_full = compute_player_stats(all_cups)
    print("Computing weighted ELO (all cups)...")
    w_full = compute_weighted_elo(all_cups)
    print("Computing Glicko-2 (all cups)...")
    g2_full = compute_glicko2(all_cups)
    print("Computing player stats (pure cups)...")
    stats_pure = compute_player_stats(pure_cups)
    print("Computing weighted ELO (pure cups)...")
    w_pure = compute_weighted_elo(pure_cups)
    print("Computing Glicko-2 (pure cups)...")
    g2_pure = compute_glicko2(pure_cups)
    print(f"Computing {SEASON['year']} season ELO...")
    season_stats = compute_player_stats(season_cups, no_ghosts=True)
    season_w = compute_weighted_elo(season_cups, no_ghosts=True,
                                    own_prov=season_own_prov(SEASON['year']))

    # --- Console output (weighted ratings + counted stats) ---
    ratings = w_full['ratings']; gp = stats_full['gp']; history = w_full['history']
    wins = stats_full['wins']; pods = stats_full['pods']; best = stats_full['best']
    total_pos = stats_full['total_pos']; avg_cups = stats_full['avg_cups']

    lb = sorted([(n,round(ratings[n],1),gp[n],wins[n],pods[n],best[n],total_pos[n],avg_cups[n]) for n in ratings],
        key=lambda x:x[1],reverse=True)

    print("\n"+"="*105)
    print(f"{'#':<5}{'Player':<26}{'Elo':<9}{'Cups':<6}{'W':<4}{'Pod':<11}{'Avg':<7}{'Peak':<9}{'Best'}")
    print("="*105)
    for rank,(name,rating,cp,w,pd,bf,tp,ac) in enumerate(lb,1):
        peak = max(h['rating'] for h in history[name])
        avg = tp/ac if ac > 0 else 0
        print(f"{rank:<5}{name:<26}{rating:<9}{cp:<6}{w:<4}{pd[0]}/{pd[1]}/{pd[2]:<7}{avg:<7.1f}{peak:<9}{bf}")
        if rank >= 40: break

    print(f"\nTotal: {len(lb)} | 5+: {sum(1 for _,_,g,_,_,_,_,_ in lb if g>=5)} | 10+: {sum(1 for _,_,g,_,_,_,_,_ in lb if g>=10)} | 20+: {sum(1 for _,_,g,_,_,_,_,_ in lb if g>=20)}")

    # Save elo_results JSON
    output = {
        'parameters': {'starting_rating':STARTING,'k_base':K_BASE,'provisional_cups':PROV_CUPS,'provisional_multiplier':PROV_MULT,'cups_processed':len(all_cups)},
        # Ghost splits ("account (elo=Real)" in the xlsx) per cup, so downstream
        # scripts (build_cups.py) can handle ghosts without a manual dict.
        'ghosts': {cup['name']: cup['ghosts'] for cup in all_cups if cup.get('ghosts')},
        'leaderboard': [
            {'rank':i+1,'name':name,'rating':rating,'cups':cp,'wins':w,
             'podiums':{'gold':pd[0],'silver':pd[1],'bronze':pd[2]},
             'avg_position':round(tp/ac,1) if ac > 0 else 0,'best_finish':bf,
             'peak_rating':max(h['rating'] for h in history[name]),
             'history':history[name]}
            for i,(name,rating,cp,w,pd,bf,tp,ac) in enumerate(lb)
        ]
    }
    with open(_p('elo_results.json'),'w') as f:
        json.dump(output,f,indent=2)
    print("JSON saved")

    # --- Build site lists (weighted + pure + season; standard list is built
    #     by build_altrank.py and merged into rising.json there) ---
    w_list        = build_site_list(w_full, stats_full, elo_cups)
    w_pure_list   = build_site_list(w_pure, stats_pure, pure_cups)
    season_list   = build_site_list(season_w, season_stats, season_cups, min_cups=1, no_decay=True)

    # 'standard' and 'standard_pure' are written by build_altrank.py (which also
    # adds 'trueskill', 'trueskill_pure', 'cupDates') after this script.
    alldata = {
        'weighted':      build_all_list(w_full,   stats_full, elo_cups, min_cups=1),
        'weighted_pure': build_all_list(w_pure,   stats_pure, pure_cups, min_cups=1),
        'season':        build_all_list(season_w, season_stats, season_cups, min_cups=1, no_decay=True),
        'season_meta':   season_meta(season_cups),
        'glicko2':       build_all_list(g2_full,  g2_full, elo_cups, min_cups=1),
        'glicko2_pure':  build_all_list(g2_pure,  g2_pure, pure_cups, min_cups=1),
    }
    with open(_p('alldata.json'), 'w') as f:
        json.dump(alldata, f, separators=(',', ':'))
    print(f"alldata.json written ({len(alldata['weighted'])} players)")
    # This OVERWRITES alldata.json with only the keys above. build_altrank.py
    # merges standard, trueskill and cupDates back in afterwards, so the file
    # is incomplete until it runs, and anything that reads cupDates breaks.
    print("  ^ partial until build_altrank.py runs: no standard, trueskill or cupDates")

    current_cup_n = cup_num(all_cups[-1]['name'])
    lookback_6m = current_cup_n - RISING_LOOKBACK_6M
    lookback_3m = current_cup_n - RISING_LOOKBACK_3M

    # 'standard' and 'standard_pure' rising keys are appended by build_altrank.py
    # (it owns Standard ELO now).
    rising_out = {
        'current_cup':   current_cup_n,
        'lookback_cup':  lookback_6m,
        'lookback_3m':   lookback_3m,
        'lookback_cups': RISING_LOOKBACK_6M,
        'min_rating':    RISING_MIN_RATING,
        'weighted':      build_rising_combined(w_list, lookback_6m, lookback_3m),
        'weighted_pure': build_rising_combined(w_pure_list, lookback_6m, lookback_3m),
    }
    with open(_p('rising.json'), 'w') as f:
        json.dump(rising_out, f, indent=2)
    print("rising.json written")

    curse_cups = []
    for cup in all_cups:
        cp = [(curse_remap(pos), name) for pos, name in cup['players']]
        cp.sort(key=lambda x: x[0])
        curse_cups.append({'name': cup['name'], 'players': cp})

    # Count real 4th-place finishes from original data
    fourths_count = defaultdict(int)
    for cup in all_cups:
        for pos, name in cup['players']:
            if pos == 4: fourths_count[name] += 1

    print("\nComputing Lexer Curse ELO (weighted, 4th-biased)...")
    curse_result = compute_weighted_elo(curse_cups, pct_fn=curse_pct_mult)

    # Precompute last cup index for decay
    curse_last_idx = {}
    for idx, cup in enumerate(all_cups):
        for _, name in cup['players']:
            curse_last_idx[name] = idx

    curse_list = []
    for name in curse_result['ratings']:
        if curse_result['gp'][name] < 3: continue
        raw = round(curse_result['ratings'][name], 1)
        missed = len(all_cups) - 1 - curse_last_idx.get(name, 0)
        active = round(1500 + (raw - 1500) * (DECAY ** (missed - GRACE)), 1) if missed > GRACE else raw
        h = curse_result['history'][name]
        peak = max(e['rating'] for e in h) if h else raw
        curse_list.append({
            'name': name, 'rating': raw, 'active': active,
            'cups': curse_result['gp'][name],
            'fourths': fourths_count[name],
            'peak_rating': round(peak, 1),
            'history': [{'c': cup_num(e['cup']), 'r': e['rating'], 'p': e['position']} for e in h]
        })
    curse_list.sort(key=lambda p: p['active'], reverse=True)
    curse_list = curse_list[:150]
    with open(_p('lexercurse.json'), 'w') as f:
        json.dump({'l': curse_list}, f, separators=(',', ':'))
    print(f"lexercurse.json written ({len(curse_list)} players)")


if __name__ == '__main__':
    main()
