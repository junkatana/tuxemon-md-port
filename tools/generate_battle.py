"""Writes build/gen/battle.s + battle.h: monsters, techniques, items, statuses, pictures and animations."""
import hashlib
import pickle
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

import gfx
from common import GEN, db, ident, po
from tmx import MOD, ROOT, load_yaml

LZ = ROOT / 'build/lz'
STATS = ['armour', 'dodge', 'hp', 'melee', 'ranged', 'speed']
RANGES = ['special', 'melee', 'touch', 'ranged', 'reach', 'reliable']
SPEEDS = ['extremely_slow', 'very_slow', 'slow', 'normal', 'fast', 'very_fast', 'extremely_fast']
STAGES = ['basic', 'stage1', 'stage2', 'standalone']
COLD = ['mild', 'sweet', 'soft', 'flakey', 'dry', 'bland']
WARM = ['peppy', 'salty', 'hearty', 'zesty', 'refined', 'savory']          # same order: each one is the opposite of the cold taste above
BATTLE_UI = [0o070, 0o067]                                                  # green and yellow (bgr octal) for the bars
WHO = {'own_monster': 1, 'enemy_monster': 2, 'own_team': 1, 'enemy_team': 2, 'own_trainer': 1, 'enemy_trainer': 2}
jobs = {}


def lz(data):
    """Packs with the LZ4W tool of SGDK (cached by content)."""
    LZ.mkdir(parents=True, exist_ok=True)
    data = bytes(data) + bytes(len(data) & 1)
    h = hashlib.md5(data).hexdigest()[:16]
    p = LZ / (h + '.lz')
    if not p.exists() and h not in jobs:
        (LZ / (h + '.raw')).write_bytes(data)
        jobs[h] = p
    return p


def run_jobs():
    def one(h):
        subprocess.run(['java', '-Xmx64m', '-jar', '/opt/sgdk/bin/lz4w.jar', 'p', str(LZ / (h + '.raw')), str(LZ / (h + '.lz')), '-s'], check=True, capture_output=True)
        (LZ / (h + '.raw')).unlink()
    with ThreadPoolExecutor(8) as ex: list(ex.map(one, jobs))


def rgba(p): return np.array(Image.open(p).convert('RGBA'))


def picture(a, size=15, fixed=()):
    """RGBA -> (entries, palette) with one palette."""
    c, k = gfx.to_md(a), a[..., 3] > 127
    pal = gfx.fit(np.sqrt(np.bincount(c[k], minlength=512).astype(float)), size, fixed) or [0]
    return gfx.index(c, k, pal), pal


def words(p, n=15): return [gfx.md_word(c) for c in (list(p) + [0] * n)[:n]]


def scene(env):
    """The picture of art/scenes, as it is: drawn by tools/draw_scenes.py and editable by hand."""
    f = ROOT / f'art/scenes/{env}.png'
    if not f.exists(): subprocess.run([sys.executable, str(ROOT / 'tools/draw_scenes.py')], check=True)
    a = rgba(f)
    c = gfx.to_md(a); pal = [int(v) for v in np.unique(c)]
    assert a.shape[:2] == (168, 320) and len(pal) <= 15, f'{f.name}: 320x168 and at most 15 colours, it has {len(pal)}'
    ix = gfx.index(c, a[..., 3] >= 0, pal)
    bank = gfx.TileBank()
    m = []
    for y in range(21):
        for x in range(40): n, f = bank.add(ix[y * 8:y * 8 + 8, x * 8:x * 8 + 8]); m.append(16 + n | f << 11)
    assert len(bank.tiles) <= 744, f'{f.name}: {len(bank.tiles)} tiles, the limit is 744'
    return bank, m, pal


def main():
    GEN.mkdir(parents=True, exist_ok=True)
    S = gfx.Asm()
    texts = []
    def T(k):
        k = k or ''
        texts.append(k)
        return 'T_' + re.sub(r'\W', '_', k) if k else 0
    M, K, I, E, ST = db('monster'), db('technique'), db('item'), list(db('element')), db('status')
    mons, techs, items = {s: i + 1 for i, s in enumerate(sorted(M, key=lambda s: M[s]['txmn_id']))}, {s: i + 1 for i, s in enumerate(sorted(K))}, {s: i + 1 for i, s in enumerate(sorted(I))}
    status = {s: i + 1 for i, s in enumerate(ST)}
    ball = load_yaml(ROOT / 'original/mods/capture_devices.yaml')['items']

    # ---- pictures of the monsters
    sheets = {}
    icons = []
    for s in mons:
        a = rgba(MOD / f'gfx/sprites/battle/{s}-sheet.png')
        body = a[:64, :128]
        ix, pal = picture(body)
        sheets[s] = ix, pal
        icons.append(a[64:88, :24])
    ih = np.concatenate([gfx.hist(gfx.to_md(a).reshape(1, -1), a[..., 3].reshape(1, -1) > 127) for a in icons])
    ipal = gfx.fit(np.sqrt(ih / ih.sum(1, keepdims=True)).sum(0), 15)
    S.label('icon_pal'); S.words([0], words(ipal))
    S.label('icon_tiles')
    for a in icons: S.bytes(gfx.sprite_tiles(gfx.index(gfx.to_md(a), a[..., 3] > 127, ipal)))
    files = {}
    for s, (ix, pal) in sheets.items(): files[s] = lz(b''.join(gfx.sprite_tiles(ix[y:y + 32, x:x + 32]) for x in (0, 32, 64, 96) for y in (0, 32)))

    # ---- animations: frames packed one by one, colours left for them are 1..8 of the interface palette
    A = db('animation')
    anims = []
    for t in K.values():
        a = (t.get('visuals') or {}).get('animation')
        if a and a not in anims: anims.append(a)
    frames = {}
    for a in anims:
        d = A[a]
        im = Image.open(MOD / f"animations/{d['file']}/{a}.png").convert('RGBA')
        w, h = d['frame_x'], d['frame_y']
        fr = [im.crop((x, 0, x + w, h)) for x in range(0, im.width - w + 1, w)]
        if max(w, h) > 64: fr = [f.resize((64, max(1, 64 * h // w)) if w >= h else (64 * w // h, 64), Image.LANCZOS) for f in fr]
        out = []
        for f in fr:
            c = Image.new('RGBA', (64, 64)); c.paste(f, ((64 - f.width) // 2, (64 - f.height) // 2)); out.append(np.array(c))
        if len(out) > 10:
            step = len(out) / 10; out = [out[int(i * step)] for i in range(10)]
        al = np.stack(out)
        ix, pal = picture(al, 8)
        frames[a] = ([lz(b''.join(gfx.sprite_tiles(ix[i][y:y + 32, x:x + 32]) for x in (0, 32) for y in (0, 32))) for i in range(len(out))], pal, max(3, min(8, round(float(d.get('duration') or .1) * 60 * len(fr) / len(out)))))

    # ---- scenes, trainers, items
    w = pickle.load(open(ROOT / 'build/world.pickle', 'rb'))
    env = [scene(e) for e in w['env']]
    envlz = [([lz(b.data()[i:i + 6400]) for i in range(0, len(b.tiles) * 32, 6400)], m, p, len(b.tiles)) for b, m, p in env]
    shp = []
    for s in w['sheets']:
        a = rgba(MOD / f'gfx/sprites/player/{s}.png')
        ix, pal = picture(a[:64, 64:128])
        shp.append((lz(b''.join(gfx.sprite_tiles(ix[y:y + 32, x:x + 32]) for x in (0, 32) for y in (0, 32))), pal))
    backs = []
    for s in w['looks']:
        s = {'brownheroine_brown': 'heroineblack'}.get(s, s)
        a = rgba(MOD / f'gfx/sprites/player/{s}.png')
        if a.shape[0] < 128: a = np.vstack([np.zeros((128 - a.shape[0], a.shape[1], 4), np.uint8), a])
        top = int(np.where((a[:, :64, 3] > 127).any(1))[0][0])  # from the top of the head; the legs end behind the text box
        top = min(top, 32)
        ix, pal = picture(a[top:top + 96, 0:64])
        backs.append((lz(b''.join(gfx.sprite_tiles(ix[y:y + 32, x:x + 32]) for x in (0, 32) for y in (0, 32, 64))), pal))
    run_jobs()

    inc = lambda p: S.out.append(f'\t.incbin "{p}"')
    for s, i in mons.items(): S.label(f'mg_{i}'); inc(files[s])
    for a, (fr, pal, t) in frames.items():
        for i, p in enumerate(fr): S.label(f'an_{anims.index(a)}_{i}'); inc(p)
    S.label('anim_table')
    for j, a in enumerate(anims): S.words(len(frames[a][0]), frames[a][2], words(frames[a][1], 8)); S.longs(f'anl_{j}')
    for j, a in enumerate(anims): S.label(f'anl_{j}'); S.longs(*[f'an_{j}_{i}' for i in range(len(frames[a][0]))])
    for j, (ps, m, pal, n) in enumerate(envlz):
        for i, p in enumerate(ps): S.label(f'sc_{j}_{i}'); inc(p)
        S.label(f'sc_{j}'); S.longs(*[f'sc_{j}_{i}' for i in range(len(ps))]); S.label(f'sm_{j}'); S.words(m)
    S.label('scene_table')
    for j, (p, m, pal, n) in enumerate(envlz): S.words(n, words(pal)); S.longs(f'sc_{j}', f'sm_{j}')
    for j, (p, pal) in enumerate(shp): S.label(f'tr_{j}'); inc(p)
    S.label('trainer_table')
    for j, (p, pal) in enumerate(shp): S.words(0, words(pal)); S.longs(f'tr_{j}')
    for j, (p, pal) in enumerate(backs): S.label(f'bk_{j}'); inc(p)
    S.label('back_table')
    for j, (p, pal) in enumerate(backs): S.words(0, words(pal)); S.longs(f'bk_{j}')

    # ---- monsters
    tt = lambda t: [E.index(x) + 1 for x in (t or [])[:2]] + [0] * (2 - len((t or [])[:2]))
    for s, i in mons.items():
        m = M[s]
        S.label(f'mv_{i}')
        for v in sorted(m['moveset'], key=lambda v: v['level_learned']): S.words(v['level_learned'] | {'level': 0, 'fallback': 1, 'evolution': 2}[v.get('learning_method', 'level')] << 8, techs[v['technique']])
        S.words(0xFFFF)
        S.label(f'mp_{i}'); S.words(words(sheets[s][1]))
        S.label(f'me_{i}')
        for e in m.get('evolutions') or []:
            k, a = 0, 0
            v = (e.get('variables') or [None])[0]
            if v: k, a = (1 if v['value'] == 'true' else 2, 0) if v['key'] == 'daytime' else (3, ['spring', 'summer', 'autumn', 'winter'].index(v['value']))
            elif 'tastes' in e: k, a = 4, WARM.index(e['tastes']['warm'])
            elif 'bond' in e: k, a = (6 if e['bond']['comparison'] == 'equals' else 5), e['bond']['value']
            elif 'party_conditions' in e: k, a = 7, mons[list(e['party_conditions']['monster_slugs'])[0]]
            elif 'steps' in e: k, a = 8, int(e['steps'])
            elif 'tech' in e: k, a = 9, techs[e['tech']]
            elif 'element' in e: k, a = 10, E.index(e['element']) + 1
            elif 'gender' in e: k, a = 11, ['male', 'female', 'neuter'].index(e['gender'])
            elif 'inside' in e: k = 12
            elif 'stats' in e: k = {('dodge', 'greater_than'): 13, ('speed', 'greater_than'): 14, ('speed', 'equals'): 15}[e['stats']['stat_type'], e['stats']['comparison']]
            for it in e.get('item') or [None]: S.words(mons[e['monster_slug']], e.get('at_level') or 0, items[it] if it else 0, k, a)      # one line per item
        S.words(0)
    S.label('mon_table')
    for s, i in [(None, 0)] + list(mons.items()):
        m = M[s or 'rockitten']
        i = i or 1
        g = m.get('gender_weights') or {}
        male = 255 if 'neuter' in g else round(100 * g.get('male', 0))
        sh = db('shape')[m['shape']]['attributes']
        tax = 'threat' in (m.get('tags') or [])
        S.words(T(s or 'rockitten'), T(f'{s}_description' if f'{s}_description' in po() else ''), T('cat_' + m['species'] if 'cat_' + m['species'] in po() else m['species'] if m['species'] in po() else ''))
        S.out.append('\t.byte ' + ','.join(str(int(x)) for x in [*tt(m['types']), STAGES.index(m['stage']), round(m['catch_rate']), round(m['lower_catch_resistance'] * 100), round(m['upper_catch_resistance'] * 100), male, tax, *[sh[x] for x in STATS]]))
        S.words(round(m['height']), round(m['weight'] * 10))
        S.longs(f'mv_{i}', f'me_{i}', f'mg_{i}', f'mp_{i}')

    # ---- techniques
    OPS = 'end damage give splash healing switch multiattack statchange disappear prop_healing remove foresight cooldown_modifier move_type prop_damage sacrifice photogenesis life_share life_swap reverse money transfer plague scope'.split()
    def who(s): return sum({WHO[x] for x in s.split(':')})
    for s, i in techs.items():
        t = K[s]; b = []
        for e in t.get('effects') or []:
            n, a = e['type'], [str(x) for x in e.get('parameters') or []]
            if n not in OPS: continue
            q = [0, 0, 0]
            if n == 'give': q = [status[a[0]], who(a[1]), 0]
            elif n in ('splash', 'multiattack', 'foresight'): q[0] = int(a[0])
            elif n == 'healing': q[0] = who(a[0]) if a else 0              # 0 = the targets of the technique
            elif n == 'switch': q = [who(a[0]), 0 if a[1] == 'random' else E.index(a[1]) + 1, 0]
            elif n == 'statchange':
                st = t['stat_modifiers']
                for k, v in list(st.items())[:-1]: b += [OPS.index(n), who(a[0]), STATS.index(k), v['step'] + 8]
                k, v = list(st.items())[-1]; q = [who(a[0]), STATS.index(k), v['step'] + 8]
            elif n == 'disappear': q[0] = 0; b += []; q[1], q[2] = techs[a[0]] >> 8, techs[a[0]] & 255
            elif n in ('prop_healing', 'prop_damage'): q = [who(a[0]), round(float(a[1]) * 100), 0]
            elif n == 'remove': q = [{'all': 0, 'positive': 1, 'negative': 2}[a[0]], who(a[1]), 0]
            elif n == 'cooldown_modifier': q = [who(a[0]), int(a[1]), 0 if a[2] == 'sort' else 1 + RANGES.index(a[2])]
            elif n == 'move_type': q[0] = who(a[0])
            elif n == 'sacrifice': q[0] = round(float(a[0]) * 100)
            elif n == 'photogenesis': q = [int(x) for x in a]
            elif n == 'life_share': q[0] = int(a[0] == 'user_to_target')
            elif n == 'reverse': q[0] = who(a[0])
            elif n == 'transfer': q = [status[a[0]], int(a[1] == 'user_to_target'), 0]
            b += [OPS.index(n), *q]
        S.label(f'te_{i}'); S.bytes(b + [0, 0])
    S.label('tech_table')
    sounds = []
    for s, i in [(None, 0)] + list(techs.items()):
        t = K[s or 'skip']; i = i or techs['skip']
        sfx = (t.get('sound') or {}).get('sfx') or 'sfx_kick'
        if sfx not in sounds: sounds.append(sfx)
        a = (t.get('visuals') or {}).get('animation')
        tg = t.get('target') or {}
        ready = any(c['type'] == 'status' and c['operator'] == 'is' for c in t.get('conditions') or [])
        free = any(c['type'] == 'status' and c['operator'] == 'not' for c in t.get('conditions') or [])
        S.words(T(s or 'skip'), T(f'{s}_description' if f'{s}_description' in po() else ''), T(t.get('use_tech') or 'combat_used_x'), T(t['use_success']) if t.get('use_success') else 0, T(t.get('use_failure') or 'combat_miss'))
        S.out.append('\t.byte ' + ','.join(str(int(x) & 255) for x in [
            *tt(t.get('types')), RANGES.index(t.get('range') or 'special'), round(float(t.get('power') or 0) * 20), round(float(t.get('accuracy') or 0) * 100), round(float(t.get('potency') or 0) * 100),
            t.get('recharge') or 0, round(float(t.get('healing_power') or 0) * 10), SPEEDS.index(t.get('speed') or 'normal'), int(t.get('sort') == 'damage'),
            sum({WHO[k] for k, v in tg.items() if v}), anims.index(a) + 1 if a else 0, sounds.index(sfx), int(t.get('category') == 'reserved') | ready << 1 | free << 2]))
        S.longs(f'te_{i}')

    # ---- statuses, elements
    S.label('status_table'); S.words(0, 0, 0); S.out.append('\t.byte 0,0,0,0,0,0,0,0,0,0')
    tr = {None: 0, 'replaced': 1, 'removed': 2}
    for s in status:
        d = ST[s]; m = d.get('stat_modifiers') or {}
        gain = d.get('gain_cond') or d.get('use_success')
        S.words(T(s), T(gain) if gain else 0, T(d['use_success']) if d.get('use_success') else 0)
        S.out.append('\t.byte ' + ','.join(map(str, [{'positive': 1, 'negative': 2}.get(d.get('category'), 0), tr[d.get('on_positive_status')], tr[d.get('on_negative_status')], int(bool((d.get('behaviors') or {}).get('persists_after_combat'))),
                                                   *[int(float((m.get(x) or {}).get('value', 1)) * 2) for x in STATS]])))
    S.label('element_names'); S.words(0, [T(e) for e in E])
    S.label('element_chart'); S.bytes([2] * 14)
    for e in E:
        r = {x['against']: x['multiplier'] for x in db('element')[e]['types']}
        S.bytes([2] + [int(r.get(x, 1) * 2) for x in E])
    S.label('stat_names'); S.words([T(x) for x in STATS])
    S.label('taste_names'); S.words([T('taste_' + x) for x in COLD + WARM])
    tv = lambda x: [(STATS.index(v) if v in STATS else 9) for v in ((db('taste')[x].get('modifiers') or [{}])[0].get('values') or ['none'])][:1]
    S.label('taste_stat'); S.bytes([tv(x)[0] for x in COLD + WARM])

    # ---- items
    FX = 'none heal revive restore capture statchange gain_xp evolve switch_type bond food learn_mm learn_tm give_tp repel teleport remove surf fishing'.split()
    iw = []
    for s in items:
        p = MOD / I[s]['sprite']
        a = rgba(p) if p.exists() else np.zeros((24, 24, 4), np.uint8)
        c = np.zeros((24, 24, 4), np.uint8); h, v = min(24, a.shape[0]), min(24, a.shape[1]); c[:h, :v] = a[:h, :v]
        iw.append(picture(c))
    S.label('item_tiles')
    for ix, pal in iw: S.bytes(gfx.sprite_tiles(ix))
    S.label('item_pal')
    for ix, pal in iw: S.words(words(pal))
    S.label('item_table')
    for s, i in [(None, 0)] + list(items.items()):
        d = I[s or 'potion']; ef = d.get('effects') or []; bh = d.get('behaviors') or {}
        n = ef[0]['type'] if ef else 'none'; a = [str(x) for x in (ef[0].get('parameters') or [])] if ef else []
        fx, x, y = 'none', 0, 0
        if n == 'heal': fx, x = ('heal', int(a[0]) & 0xFFFF) if a[1] == 'fixed' else ('heal', 0x4000 | round(float(a[0]) * 100))
        elif n == 'restore': fx, x = ('revive', 50) if len(ef) > 1 else ('restore', 0)
        elif n in ('capture', 'capture_combined', 'park'):
            fx = 'capture'; c = ball.get(s) or {}
            x = round(100 * (c.get('specific_capdev_modifier') or 1))
            y = (E.index(list(c['specific_element_modifiers'])[0]) + 1 if 'specific_element_modifiers' in c else 20 + ['male', 'female', 'neuter'].index(list(c['specific_gender_modifiers'])[0]) if 'specific_gender_modifiers' in c
                 else 30 if 'random_bounds' in c else 31 if s == 'tuxeball_diurnal' else 32 if s == 'tuxeball_nocturnal' else 33 if s == 'tuxeball_crusher' else 34 if s == 'tuxeball_hardened' else 35 if s == 'tuxeball_omni' else 36 if s == 'tuxeball_xero' else 37 if s == 'tuxeball_candy'
                 else 40 + WARM.index(s[9:]) if s and s[9:] in WARM else 0)
        elif n == 'statchange':
            k, v = list((d.get('stat_modifiers') or {'armour': {}}).items())[0]; fx, x, y = 'statchange', STATS.index(k), v.get('step', 2)
        elif n == 'gain_xp': fx, x = 'gain_xp', int(a[0])
        elif n == 'evolve': fx = 'evolve'
        elif n == 'switch_type': fx, x = 'switch_type', E.index(a[0]) + 1 if a[0] in E else 0
        elif n == 'bond': fx, x = 'bond', int(a[0]) & 0xFFFF
        elif n == 'food_preference': fx, x, y = 'food', WARM.index(a[0]), COLD.index(a[1])
        elif n == 'learn_mm': fx, x = 'learn_mm', E.index(a[0]) + 1
        elif n == 'learn_tm': fx, x = 'learn_tm', techs[a[0]]
        elif n == 'give_tp': fx, x, y = 'give_tp', STATS.index(a[0]), int(a[1])
        elif n == 'repellent': fx, x = 'repel', int(a[0])
        elif n == 'teleport_item': fx = 'teleport'
        elif n == 'remove_entity': fx = 'remove'
        elif n == 'fishing': fx = 'fishing'
        u = d.get('usable_in') or []
        group = 0 if d['category'] == 'potion' or d['sort'] == 'potion' else 1 if d['category'] == 'capture' else 2 if d['category'] == 'technique' else 4 if bh.get('consumable') is False else 3
        S.words(T(s or 'potion'), T(f'{s}_description' if f'{s}_description' in po() else ''), FX.index(fx), x, y, min(65535, round(d.get('cost') or 0)))
        S.out.append('\t.byte ' + ','.join(map(str, [int('WorldState' in u) | int('MainCombatMenuState' in u) << 1 | int(bh.get('consumable') is not False) << 2 | int(bh.get('visible') is not False) << 3 | int(bool(bh.get('resellable'))) << 4, group])))

    H = ['#pragma once', f'#define N_MONS {len(mons)}', f'#define N_ITEMS {len(items)}', f'#define N_TECHS {len(techs)}', f'#define N_STATUS {len(status)}', f'#define N_ELEMENTS {len(E)}']
    H += [f'#define MON_{ident(s)} {i}' for s, i in mons.items()] + [f'#define ITEM_{ident(s)} {i}' for s, i in items.items()] + [f'#define TECH_{ident(s)} {i}' for s, i in techs.items()]
    H += [f'#define ST_{ident(s)} {i}' for s, i in status.items()] + [f'#define EL_{ident(s)} {i + 1}' for i, s in enumerate(E)]
    H += [f'#define FX_{s.upper()} {i}' for i, s in enumerate(FX)] + [f'#define OP_{s.upper()} {i}' for i, s in enumerate(OPS)]
    defs = [l.split()[1:] for l in H if l.startswith('#define')]
    H.append('''
typedef struct { u16 name, desc, species; u8 type[2], stage, catch_rate, lower, upper, male, threat, shape[6]; u16 height, weight; const u16 *moves, *evos; const u8 *gfx; const u16 *pal; } MonDef;
typedef struct { u16 name, desc, use, good, bad; u8 type[2], range, power, accuracy, potency, recharge, healing, speed, damage, target, anim, sfx, flags; const u8 *fx; } TechDef;
typedef struct { u16 name, desc, fx, a, b, cost; u8 flags, group; } ItemDef;
typedef struct { u16 name, gain, tick; u8 kind, on_pos, on_neg, stays, stat[6]; } StatusDef;
typedef struct { u16 frames, ticks, pal[8]; const u8 *const *data; } AnimDef;
typedef struct { u16 n, pal[15]; const u8 *const *tiles; const u16 *map; } SceneDef;
typedef struct { u16 zero, pal[15]; const u8 *tiles; } PicDef;
extern const MonDef mon_table[]; extern const TechDef tech_table[]; extern const ItemDef item_table[]; extern const StatusDef status_table[];
extern const AnimDef anim_table[]; extern const SceneDef scene_table[]; extern const PicDef trainer_table[], back_table[];
extern const u16 element_names[], stat_names[], taste_names[], icon_pal[16], item_pal[][15]; extern const u8 element_chart[][14], taste_stat[12];
extern const u32 icon_tiles[][72], item_tiles[][72];
#define IF_WORLD 1
#define IF_BATTLE 2
#define IF_USED_UP 4
#define IF_VISIBLE 8
#define IF_SELL 16
#define RANGE_RELIABLE 5''')
    (GEN / 'battle.inc').write_text('\n'.join(f'\t.equ {k},{v}' for k, v in defs) + '\n')
    s = '\n'.join(H) + '\n'
    p = GEN / 'battle.h'
    if not p.exists() or p.read_text() != s: p.write_text(s)
    (GEN / 'battle.txt').write_text('\n'.join(dict.fromkeys(t for t in texts if t)) + '\n')
    (GEN / 'sounds.txt').write_text('\n'.join(sounds) + '\n')
    S.out.insert(0, f'\t.include "{GEN}/world.inc"\n\t.include "{GEN}/battle.inc"')
    S.write(GEN / 'battle.s')
    sz = lambda ps: sum(p.stat().st_size for p in ps) // 1024
    print(f'battle: {len(mons)} monsters {sz(files.values())} KB, {len(anims)} animations {sz([p for f in frames.values() for p in f[0]])} KB, scenes {sz([p for e in envlz for p in e[0]])} KB {[e[3] for e in envlz]}, trainers {len(shp)} {sz([p for p, _ in shp + backs])} KB, {len(sounds)} sounds')


if __name__ == '__main__': main()
