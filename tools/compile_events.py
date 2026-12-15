"""Compiles the events of every campaign map to a compact word code run by src/events.c."""
import re

from common import db, ident, map_events, map_names, po

DIR = {'up': 0, 'down': 1, 'left': 2, 'right': 3}
CMP = {'less_than': 0, 'less_or_equal': 1, 'equals': 2, 'not_equals': 3, 'greater_or_equal': 4, 'greater_than': 5}
MONKEY = {'spyder_test_map'}
ACTIONS = '''END DIALOG CHOICE FACE FACE_TO ADD_MONSTER ADD_MONSTER_VAR CREATE_NPC SETVAR TELEPORT BATTLE ENCOUNTER GRASS LOCK UNLOCK PATHFIND PATH_TO REMOVE_NPC
ADD_ITEM ADD_ITEM_VAR ENVIRONMENT WAIT STOP MUSIC SOUND HEAL CURE MON_ATTR WANDER SHOP ECONOMY TRACKER WILD FADE LAYER SET_FAINT FAINT PLAGUE QUARANTINE ADD_TECH
PICK_MONSTER PARTY_IDS MONEY MONEY_VAR TRADE MISSION AUTOSAVE TEMPLATE SEEN REMOVE_COLLISION JOURNAL BUBBLE CAMERA BACKDROP REMOVE_MONSTER RADIO
TILE_ANIM RANDOM_VAR RANDOM_INT PC CHOOSE_MONSTER DAYCARE DOJO NEGATE VAR_OP RENAME_MONSTER RENAME_PLAYER TASTE COPY_VAR INFO PARTY_STATUS
BILL_VAR MOVE POSITION RUN FACE_PLAYER'''.split()
CONDS = '''END AT MOVED FACING_TILE BUTTON TALK FACING EXISTS VAR OUTCOME OUTCOME_COUNT DEFEATED HEALED ITEM NAME SPRITE ENVIRONMENT MUSIC TRACKER PARTY_SIZE
NIGHT DAYTIME HAS_MONSTER MONEY MONEY_VAR BILL STAGE INFECTED COOLDOWN BOXED CAUGHT'''.split()
COST = {c: i for i, c in enumerate(CONDS)}


class Unknown(Exception): pass


class Pool(dict):
    """Name -> number, in order of first use."""

    def __init__(self, first=0, seed=()):
        super().__init__()
        self.first = first
        for s in seed: self.id(s)

    def id(self, k):
        if k not in self: self[k] = len(self) + self.first
        return self[k]


class Compiler:
    def __init__(self):
        self.maps = {n: i for i, n in enumerate(map_names())}
        self.vars = Pool(1)
        self.strings = Pool(1, ['yes', 'no', 'null', 'none', 'no_choice', 'no_options', 'on', 'off', 'enabled'])
        self.texts = {}                         # msgid -> constant
        self.npcs = Pool(1)
        self.trackers, self.env, self.music, self.sounds = Pool(), Pool(0, ['grass', 'night_grass', 'ocean', 'night_ocean', 'interior']), Pool(1), Pool(1)
        self.zones, self.shops, self.pictures = Pool(), Pool(1), Pool(1)
        self.sprites = Pool(1)
        self.missing, self.unknown = set(), set()

    # ---- constants -------------------------------------------------------------------------------------------------
    def text(self, k):
        if k not in po(): self.missing.add(k)
        self.texts.setdefault(k, 'T_' + re.sub(r'\W', '_', k))
        return self.texts[k]

    def npc(self, s):
        if s == 'player': return 0
        if s not in db('npc'): raise Unknown(s)
        return self.npcs.id(s)

    def mon(self, s): assert s in db('monster'), s; return 'MON_' + ident(s)
    def item(self, s): assert s in db('item'), s; return 'ITEM_' + ident(s)
    def tech(self, s): assert s in db('technique'), s; return 'TECH_' + ident(s)
    def var(self, s): return self.vars.id(s)

    def value(self, v):
        v = v.strip()
        if re.fullmatch(r'-?\d+(\.0+)?', v): return 0x4000 | int(float(v)) + 0x2000
        if re.fullmatch(r'0\.\d+', v): return 0x4000 | round(float(v) * 100) + 0x2000          # fractions are kept as hundredths
        return self.strings.id(v)

    def map(self, s): return self.maps[s.replace('.tmx', '')]
    def ticks(self, s): return round(float(s or 0) * 60)

    # ---- actions ---------------------------------------------------------------------------------------------------
    def action(self, s):
        n, _, rest = s.strip().partition(' ')
        a = [x.strip() for x in rest.split(',')] if rest.strip() else []
        g = lambda i, d='': a[i] if i < len(a) and a[i] != '' else d
        num = lambda x, scale=1: round(float(x) * scale) & 0xFFFF
        if n == 'translated_dialog': return ['DIALOG', self.text(a[0]), 1 if 'top' in g(2) else 0]
        if n == 'char_talk':
            p = db('npc')[a[0]]['speech']['profile'].get('default') or {}
            k = p.get(a[1])
            return ['DIALOG', self.text(k), 0] if k else []
        if n in ('translated_dialog_choice', 'choice_monster'):
            o = a[0].split(':')
            r = ['CHOICE' if n[0] == 't' else 'CHOOSE_MONSTER', self.var(a[1]), len(o)]
            for x in o: r += [self.text(x) if n[0] == 't' else self.mon(x), self.value(x)]
            return r
        if n == 'char_face': return ['FACE', self.npc(a[0]), DIR[a[1]]] if a[1] in DIR else ['FACE_TO', self.npc(a[0]), self.npc(a[1])]
        if n == 'add_monster' and a[0] not in db('monster'):
            return ['ADD_MONSTER_VAR', self.var(a[0]), int(a[1]), self.npc(g(2, 'player')), num(g(3, '1')), num(g(4, '1'))]
        if n == 'add_monster': return ['ADD_MONSTER', self.mon(a[0]), int(a[1]), self.npc(g(2, 'player')), num(g(3, '1')), num(g(4, '1'))]
        if n == 'create_npc': return ['CREATE_NPC', self.npc(a[0]), int(a[1]), int(a[2])]
        if n == 'set_variable': return [x for q in a for x in ['SETVAR', self.var(q.split(':')[0]), self.value(q.split(':', 1)[1])]]
        if n == 'clear_variable': return [x for q in a for x in ['SETVAR', self.var(q), 0]]
        if n == 'copy_variable': return ['COPY_VAR', self.var(a[0]), self.var(a[1])]
        if n == 'transition_teleport': return ['TELEPORT', self.map(a[1]), int(a[2]), int(a[3])] if a[1].replace('.tmx', '') in self.maps else []
        if n in ('start_battle', 'start_double_battle'): return ['BATTLE', self.npc(a[1] if a[0] == 'player' else a[0]), int('double' in n)]
        if n == 'random_encounter': return ['ENCOUNTER', self.zones.id(a[0]), num(g(1, '0'), 100)]
        if n == 'play_map_animation': return ['GRASS']
        if n == 'lock_controls': return ['LOCK']
        if n == 'unlock_controls': return ['UNLOCK']
        if n == 'pathfind': return ['PATHFIND', self.npc(a[0]), int(a[1]), int(a[2])]
        if n == 'pathfind_to_char': return ['PATH_TO', self.npc(a[0]), self.npc(a[1]), DIR[a[2]] if g(2) else 4, int(g(3, '1'))]
        if n == 'remove_npc': return ['REMOVE_NPC', self.npc(a[0])]
        if n == 'add_item':
            q = int(g(1, '1')) & 0xFFFF
            if g(2, 'player') != 'player': return []
            return ['ADD_ITEM', self.item(a[0]), q] if a[0] in db('item') else ['ADD_ITEM_VAR', self.var(a[0]), q]
        if n == 'set_environment': return ['ENVIRONMENT', self.env.id(a[0])]
        if n == 'wait': return ['WAIT', self.ticks(a[0])]
        if n == 'char_stop': return ['STOP', self.npc(a[0])]
        if n == 'play_music': return ['MUSIC', self.music.id(a[0])]
        if n == 'play_sound': return ['SOUND', self.sounds.id(a[0])]
        if n in ('set_monster_health', 'set_monster_status'): return ['HEAL' if 'health' in n else 'CURE', self.var(a[0]) if g(0) else 0]
        if n == 'set_monster_attribute':
            k = ['gender', 'name', 'acquisition'].index(a[1])
            return ['MON_ATTR', self.var(a[0]), k, {'male': 0, 'female': 1, 'neuter': 2}[a[2]] if k == 0 else self.text(a[2]) if k == 1 else 0] if k < 2 else []
        if n == 'char_wander':
            b = [int(g(i, '255')) for i in range(2, 6)]
            if b[2] == 255: b = [255] * 4
            return ['WANDER', self.npc(a[0]), num(g(1, '1'), 60), b[0] << 8 | b[1], b[2] << 8 | b[3]]
        if n == 'open_shop': return ['SHOP', self.npc(a[0]), ['both_item', 'buy_item', 'buy_monster'].index(a[1])]
        if n == 'set_economy': return ['ECONOMY', self.npc(a[0]), self.shops.id(a[1])]
        if n == 'add_tracker': return ['TRACKER', self.trackers.id(a[1])]
        if n == 'wild_encounter': return ['WILD', self.mon(a[0]), int(a[1]), num(g(2, '1')), self.env.id(g(4)) + 1 if g(4) else 0]
        if n == 'screen_transition': return ['FADE', self.ticks(a[0])]
        if n == 'set_layer': return ['LAYER', {'': 0, '102:51:0:128': 1, '0:0:0:255': 2, 'gfx/ui/overlay/torchlight.png': 3}[rest.strip()]]
        if n == 'set_teleport_faint': return ['SET_FAINT', self.map(a[1]), int(a[2]), int(a[3])]
        if n == 'teleport_faint': return ['FAINT']
        if n == 'char_plague': return ['PLAGUE', self.npc(g(2, 'player')), {'': 0, 'infected': 1, 'inoculated': 2}[g(1)]]
        if n == 'quarantine': return ['QUARANTINE', int(a[2] == 'out'), int(g(3, '99'))]
        if n == 'add_tech': return ['ADD_TECH', self.var(a[0]), self.tech(a[1])]
        if n == 'get_player_monster':
            f = {'': 0, 'slug': 1, 'evolution_stage': 2, 'element': 3}[g(1)]
            return ['PICK_MONSTER', self.var(a[0]), f, self.mon(a[2]) if f == 1 else {'basic': 0, 'stage1': 1, 'stage2': 2, 'standalone': 3}[a[2]] if f == 2 else list(db('element')).index(a[2]) if f else 0]
        if n == 'get_party_monster': return ['PARTY_IDS', self.npc(g(0, 'player'))]
        if n == 'modify_money': return ['MONEY', int(a[1]) & 0xFFFF] if g(1) else ['MONEY_VAR', self.var(a[2])]
        if n == 'modify_bill': return ['BILL_VAR', self.var(a[3]), int(a[3] == 'cathedral_interest')]
        if n == 'trading': return ['TRADE', self.var(a[0]), self.mon(a[1])]
        if n == 'set_mission': return ['MISSION']
        if n == 'autosave': return ['AUTOSAVE']
        if n == 'set_template': return ['TEMPLATE', {'default': 0, 'swimmer': 1, 'invisible': 2}[a[1]]]
        if n == 'set_tuxepedia': return ['SEEN', self.mon(a[1]), int(g(2) == 'caught')]
        if n == 'remove_collision': return ['REMOVE_COLLISION', ['screen', 'drokoro', 'volcoli'].index(a[0])]
        if n == 'open_journal': return ['JOURNAL', self.mon(a[0])]
        if n == 'set_bubble': return ['BUBBLE', self.npc(a[0]), int(g(1) == 'exclamation')]
        if n == 'camera_position': return ['CAMERA', int(a[0]), int(a[1])] if a else ['CAMERA', 0xFFFF, 0]
        if n == 'change_bg': return ['BACKDROP', 1, self.pictures.id(a[1])] if g(1) else ['BACKDROP', 1 if g(0) else 0, 0]
        if n == 'change_bg_monster': return ['BACKDROP', 2, self.mon(a[1])]
        if n == 'change_bg_char': return ['BACKDROP', 3, self.npc(a[1])]
        if n == 'remove_monster': return ['REMOVE_MONSTER', self.var(a[0])]
        if n == 'tune_radio': return ['RADIO']
        if n == 'play_tile_animation': return ['TILE_ANIM', int(a[0]), int(a[1])]
        if n == 'set_random_variable':
            o = [(x.split('=') + ['1'])[:2] for x in a[1].split(':')]
            return ['RANDOM_VAR', self.var(a[0]), len(o)] + [y for v, w in o for y in (self.value(v), int(w))]
        if n == 'random_integer': return ['RANDOM_INT', self.var(a[0]), int(a[1]), int(a[2])]
        if n == 'access_pc': return ['PC']
        if n == 'daycare': return ['DAYCARE']
        if n == 'dojo_method': return ['DOJO', self.var(a[0]), int(a[1] == 'technique')]
        if n == 'format_variable': return ['NEGATE', self.var(a[0])] if a[1][0] == '-' else []
        if n == 'variable_math':
            if a[0].endswith('_full') and a[1] == '*': return []                              # already kept as hundredths
            f = lambda x: (1, int(x) & 0xFFFF) if re.fullmatch(r'-?\d+', x) else (0, self.var(x))
            return ['VAR_OP', self.var(a[0]), '+-*/'.index(a[1]), *f(a[2]), self.var(g(3, a[0]))]
        if n == 'rename_monster': return ['RENAME_MONSTER', self.var(a[0])]
        if n == 'rename_player': return ['RENAME_PLAYER']
        if n == 'change_taste': return ['TASTE', self.var(a[0]), int(a[1] == 'warm')]
        if n == 'info': return ['INFO', self.var(a[0]), self.var('info_' + a[1])]
        if n == 'set_party_status': return ['PARTY_STATUS']
        if n == 'char_move': return ['MOVE', self.npc(a[0]), DIR[a[1]]]
        if n == 'char_position': return ['POSITION', self.npc(a[0]), int(a[1]), int(a[2])]
        if n == 'char_run': return ['RUN', self.npc(a[0])]
        raise ValueError('action ' + s)

    # ---- conditions ------------------------------------------------------------------------------------------------
    def cond(self, s):
        neg, n, *r = s.strip().split(None, 2)
        a = [x.strip() for x in r[0].split(',')] if r else []
        g = lambda i, d='': a[i] if i < len(a) else d
        e = self._cond(n, a, g)
        if e is None: return None
        return (neg == 'not', e)

    def _cond(self, n, a, g):
        if n == 'char_at': return ['AT']
        if n == 'char_moved': return ['MOVED']
        if n == 'char_facing_tile': return ['FACING_TILE']
        if n == 'char_facing': return ['FACING', DIR[a[1]]]
        if n == 'button_pressed': return ['BUTTON']
        if n == 'char_exists': return ['EXISTS', self.npc(a[0])]
        if n == 'variable_set':
            k, _, v = a[0].partition(':')
            return ['VAR', self.var(k), self.value(v) if v else 0]
        if n == 'battle_outcome': return ['OUTCOME', self.npc(a[2]), {'won': 1, 'lost': 2, 'draw': 3, 'ran': 4}[a[1]]]
        if n == 'battle_outcome_count': return ['OUTCOME_COUNT', self.npc(a[2]), int(a[3])]
        if n == 'char_defeated': return ['DEFEATED']
        if n == 'char_healed': return ['HEALED']
        if n == 'has_item': return ['ITEM', self.item(a[1])]
        if n == 'check_char_parameter': return ['MOVED'] if a[1] == 'moving' else ['NAME']
        if n == 'char_sprite': return ['SPRITE', {'swimmer': 1, 'invisible': 2}[a[1]]]
        if n == 'environment_is': return ['ENVIRONMENT', self.env.id(a[0])]
        if n == 'music_playing': return ['MUSIC', self.music.id(a[0])]
        if n == 'tracker': return ['TRACKER', self.trackers.id(a[1])]
        if n == 'party_size': return ['PARTY_SIZE', CMP[a[1]], int(a[2])]
        if n == 'time_is': return ['NIGHT'] if a[0] == 'stage_of_day' else ['DAYTIME']
        if n == 'has_monster': return ['HAS_MONSTER', self.mon(a[1])]
        if n == 'money_is': return ['MONEY', CMP[a[1]], int(a[2])] if a[2].isdigit() else ['MONEY_VAR', CMP[a[1]], self.var(a[2])]
        if n == 'bill_is': return ['BILL']
        if n == 'check_party_parameter': return ['STAGE', {'stage1': 1, 'stage2': 2}[a[2]]]
        if n == 'party_infected': return ['INFECTED', {'all': 0, 'none': 1, 'some': 2}[a[2]]]
        if n == 'cooldown_days': return ['COOLDOWN', int(a[0])]
        if n == 'has_kennel': return ['BOXED', CMP[a[2]], int(a[3])]
        if n == 'has_tuxepedia': return ['CAUGHT', self.mon(a[1])]
        if n == 'current_state': return None
        raise ValueError('condition ' + n)

    def events(self, name):
        m, ev = map_events(name)
        out = []
        for nm, box, cs, acts, beh in ev:
            try:
                c = [q for q in map(self.cond, cs) if q]
                a = []
                for b in beh:
                    t = self.npc(b.split()[1])
                    c.append((False, ['TALK', t]))
                    a += ['A_FACE_PLAYER', t]
                for x in acts:
                    try: w = self.action(x)
                    except Unknown as u: self.unknown.add((name, x)); continue        # the original only logs these
                    a += ['A_' + w[0], *w[1:]] if w and w[0] != 'SETVAR' else [('A_' + y if y == 'SETVAR' else y) for y in w]
            except Exception as e: raise RuntimeError(f'{name}: {nm}: {e!r}') from e
            c.sort(key=lambda q: COST[q[1][0]])
            cw = [y for neg, q in c for y in [('C_NOT+' if neg else '') + 'C_' + q[0], *q[1:]]]
            out.append((nm, box, cw + ['C_END'], a + ['A_END']))
        return m, out


if __name__ == '__main__':
    c = Compiler()
    n = w = 0
    for k in map_names():
        m, e = c.events(k)
        n += len(e); w += sum(len(x[2]) + len(x[3]) for x in e)
        if k in ('spyder_bedroom',): [print(x) for x in e]
    print(n, 'events', w * 2, 'bytes; variables', len(c.vars), 'strings', len(c.strings), 'texts', len(c.texts), 'npcs', len(c.npcs), 'zones', len(c.zones), 'shops', dict(c.shops), 'missing', c.missing, c.unknown)
    print(dict(c.env), dict(c.music), dict(c.pictures), len(c.trackers))
