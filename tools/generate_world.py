"""Writes build/gen/world.s + world.h: maps, events, characters and (last) every text used by the game."""
import pickle
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import compile_events
import convert_maps
import gfx
import translation
from common import GEN, db, ident, map_events, map_names, po, sprite_path
from tmx import MOD, ROOT, Map

LOOKS = ['adventurer', 'adventurerblack', 'heroine', 'brownheroine_brown', 'enbyasian', 'penguin']
UI = [0o777, 0o555 | 0o100, 0o632, 0o210, 0o116]      # bgr octal: paper, light grey, blue border, ink, red
EXTRA = '…é♪°ñ™å↑↓▶▼♂♀áàâãçêíóôõúÁÀÂÃÉÊÍÓÔÕÚÇ★×·º'
CHARS = {c: 128 + i for i, c in enumerate(EXTRA)}
CHARS.update({'—': ord('-'), '–': ord('-'), '’': 39, '‘': 39, '“': 34, '”': 34, ' ': 32, '−': ord('-'), '•': 128 + EXTRA.index('·')})
TOKENS = {'name': 1, 'NAME': 1, 'map_name': 4, 'map_desc': 5, 'north': 6, 'south': 7, 'east': 8, 'west': 9, 'today': 11, 'money_formatted': 12, 'money': 12, 'monster_0_name': 13}
ARGS = ['user', 'target', 'name', 'move', 'item', 'status', 'amount', 'extra']
ARG_ALIAS = {'types': 'item', 'gold': 'amount', 'method': 'move', 'hp': 'amount', 'old': 'status', 'new': 'extra', 'tech': 'move', 'stat': 'status', 'npc': 'user', 'xp': 'amount', 'level': 'amount', 'prize': 'amount', 'currency': None, 'technique': 'move', 'monster': 'target',
             'type': 'item', 'evolve': 'extra', 'nr': 'amount', 'all': 'extra', 'count': 'amount', 'max_hp': 'extra', 'condition': 'status'}


def encode(s, comp):
    out = bytearray()
    i = 0
    s = s.replace('\\n', '\n').replace('\r', '').replace('\t', ' ')
    while i < len(s):
        m = re.compile(r'\$\{\{([\w:]+)\}\}').match(s, i)
        if m:
            k = m[1]
            if k == 'currency': out += b'$'
            elif k.startswith(('var:', 'msgid:')): v = comp.var(k.split(':')[1]); out += bytes([3, 1 + v // 200, 1 + v % 200])
            elif k in TOKENS: out.append(TOKENS[k])
            else: raise ValueError('token ' + k)
            i = m.end(); continue
        m = re.compile(r'\{(\w+)\}').match(s, i)
        if m:
            k = ARG_ALIAS.get(m[1], m[1])
            if k is None: out += b'$'
            else: out += bytes([14, 1 + ARGS.index(k)])
            i = m.end(); continue
        c = s[i]
        if c == '\n': out.append(10)
        elif 32 <= ord(c) < 127: out.append(ord(c))
        elif c in CHARS: out.append(CHARS[c])
        else: raise ValueError(f'character {c!r} in {s[:40]!r}')
        i += 1
    return bytes(out) + b'\0'


def pretty(k):
    if ',' in k: return ', '.join(po().get(x) or pretty(x) for x in k.split(','))
    return k.replace('spyder_', '').replace('_', ' ').capitalize() if re.fullmatch(r'[a-z_0-9]{3,}', k) else k


def font():
    f = ImageFont.truetype(str(MOD / 'font/PressStart2P.ttf'), 8)
    r = []
    special = {'♂': ['.....###', '......##', '.....#.#', '.####...', '#....#..', '#....#..', '.####...', '........'], '♀': ['.####...', '#....#..', '#....#..', '.####...', '...#....', '.#####..', '...#....', '........'],
               '▶': ['.#......', '.##.....', '.###....', '.####...', '.###....', '.##.....', '.#......', '........'], '▼': ['........', '#######.', '.#####..', '..###...', '...#....', '........', '........', '........'],
               '★': ['...#....', '...#....', '.#####..', '#######.', '.#####..', '.##.##..', '.#...#..', '........'], '·': ['........', '........', '...##...', '..####..', '..####..', '...##...', '........', '........'],
               '×': ['........', '.#...#..', '..#.#...', '...#....', '..#.#...', '.#...#..', '........', '........'], '♪': ['...##...', '...###..', '...#.#..', '...#....', '.###....', '####....', '.##.....', '........']}
    for c in [chr(i) for i in range(32, 127)] + ['?'] + list(EXTRA):
        im = Image.new('1', (8, 8))
        if c in special: a = np.array([[q == '#' for q in l] for l in special[c]])
        else:
            ImageDraw.Draw(im).text((0, 0), c, 1, f)
            a = np.array(im)
        r.append(np.where(a, 14, 11).astype(np.uint8))
    return r


def frame():
    """9 pieces of the dialog box: paper inside, blue double border, transparent corners."""
    a = np.full((24, 24), 11, np.uint8)
    for i, c in ((0, 14), (1, 13), (2, 12)):
        a[i, i:24 - i] = a[23 - i, i:24 - i] = c
        a[i:24 - i, i] = a[i:24 - i, 23 - i] = c
    for y, x in ((0, 0), (0, 23), (23, 0), (23, 23), (0, 1), (1, 0), (0, 22), (1, 23), (22, 0), (23, 1), (22, 23), (23, 22)): a[y, x] = 0
    for y, x in ((1, 1), (1, 22), (22, 1), (22, 22)): a[y, x] = 14
    for y, x in ((2, 2), (2, 21), (21, 2), (21, 21)): a[y, x] = 13
    return [a[y:y + 8, x:x + 8] for y in (0, 8, 16) for x in (0, 8, 16)]


def local_sprite(n, size=15):
    """Character sheet with its own palette: (w tiles, h tiles, frames, bytes, MD colours)."""
    a = np.array(Image.open(sprite_path(n)).convert('RGBA'))
    c, k = gfx.to_md(a), a[..., 3] > 127
    h = np.bincount(c[k], minlength=512).astype(float)
    pal = gfx.fit(np.sqrt(h), size)
    ix = gfx.index(c, k, pal)
    if ix.shape == (128, 48):
        d = b''.join(gfx.sprite_tiles(ix[r * 32:r * 32 + 32, f * 16:f * 16 + 16]) for r in (3, 0, 1, 2) for f in range(3))    # up, down, left, right
        return 2, 4, 12, d, pal
    H, W = ix.shape
    d = b''.join(gfx.sprite_tiles(ix[y:y + 32, x:x + 32]) for y in range(0, H, 32) for x in range(0, W, 32))
    return W // 8, H // 8, 1, d, pal


def words(pal, n=15): return [gfx.md_word(c) for c in (list(pal) + [0] * n)[:n]]


def main():
    GEN.mkdir(parents=True, exist_ok=True)
    cache = ROOT / 'build/maps.pickle'
    if '--fast' in sys.argv and cache.exists(): maps = pickle.loads(cache.read_bytes())
    else:
        maps = convert_maps.all_maps()
        cache.write_bytes(pickle.dumps(maps))
    C = compile_events.Compiler()
    S = gfx.Asm()
    events = [C.events(n)[1] for n in map_names()]
    src = '\n'.join(f.read_text() for f in sorted((ROOT / 'src').glob('*.[ch]')))
    for s in (p for p in ('build/gen/battle.txt',) if (ROOT / p).exists()):
        for k in (ROOT / s).read_text().split('\n'):
            if k: C.text(k)
    by = {'T_' + re.sub(r'\W', '_', k): k for k in po()}
    for t in sorted(set(re.findall(r'\bT_\w+', src))):
        if t in by: C.text(by[t])
    for v in sorted(set(re.findall(r'\bV_(\w+)', src))): C.var(v)
    for v in sorted(set(re.findall(r'\bSTR_(\w+)', src))): C.strings.id(v)

    sprites = compile_events.Pool(0)
    for n in LOOKS + ['swimmer']: sprites.id(n)
    npc = []
    sheets = compile_events.Pool(0)
    for s in C.npcs:
        t = db('npc')[s]['template']
        npc.append((C.text(s), sprites.id(t['sprite_name']), sheets.id(t['combat_sheet'])))
    for n in LOOKS: sheets.id({'brownheroine_brown': 'heroineblack'}.get(n, n))
    loc = {}
    for i, n in enumerate(sprites):
        player = i < len(LOOKS) + 1
        loc[n] = w, h, f, d, pal = local_sprite(n, 10 if player else 15)
        S.blob(f'spr_{i}', d, GEN / f'spr_{i}.bin')
    S.label('sprite_table')
    for i, n in enumerate(sprites): S.out.append(f'\t.byte {loc[n][0]},{loc[n][1]},{loc[n][2]},0'); S.longs(f'spr_{i}')
    S.label('look_pal')
    for n in LOOKS + ['swimmer']: S.words(words(loc[n][4], 10))

    S.label('look_sheet'); S.words([sheets[{'brownheroine_brown': 'heroineblack'}.get(n, n)] for n in LOOKS])

    blobs = {}
    def blob(kind, data):
        if data not in blobs: blobs[data] = f'm_{kind}_{len(blobs)}'; S.blob(blobs[data], data, GEN / (blobs[data] + '.bin'))
        return blobs[data]
    be = lambda v: np.array(v, np.uint16).astype('>u2').tobytes()
    rec = []
    pals = []
    for i, (m, ev) in enumerate(zip(maps, events)):
        an = [(v, len(d) // 32, t, blob('anim', d)) for v, t, d in m['anims']]
        r = dict(tiles=blob('tiles', m['tiles']), blocks=blob('blocks', be(m['blocks'])), grid=blob('grid', be(m['grid'])), col=blob('col', be(m['col'])))
        S.label(f'map_pal_{i}'); S.words([0], words(m['pals'][0]), [0], words(m['pals'][1]), [0], words(m['npcpal']))
        S.label(f'map_spr_{i}')
        for n in m['npcs']:
            lut = [0] + [int(gfx.DIST[c, m['npcpal']].argmin()) + 1 for c in (loc[n][4] + [0] * 15)[:15]]
            S.words(sprites[n]); S.bytes(lut)
        S.words(0xFFFF)
        S.label(f'map_anim_{i}')
        for v, n, t, b in an: S.words(v, n, t, 0); S.longs(b)
        for j, (nm, box, c, a) in enumerate(ev):
            S.label(f'ev_{i}_{j}'); S.words(c, a)
        S.label(f'map_events_{i}')
        for j, (nm, box, c, a) in enumerate(ev): S.out.append('\t.byte %d,%d,%d,%d' % box); S.longs(f'ev_{i}_{j}', f'ev_{i}_{j}+{2 * len(c)}')
        p = m['props']
        slug = p.get('slug') or m['name']
        side = [C.text(p[k]) if p.get(k) and p[k] != '-' else 0 for k in ('north', 'south', 'east', 'west')]
        desc = C.text(slug + '_description') if slug + '_description' in po() else 0
        fl = (p.get('inside') == 'true') | (p.get('map_type') == 'clinic') << 1 | (p.get('edges') == 'clamped') << 2
        rec.append((m, r, an, ev, fl, C.text(slug), desc, side))
    S.label('maps')
    for i, (m, r, an, ev, fl, nm, desc, side) in enumerate(rec):
        S.out.append(f"\t.byte {m['w']},{m['h']},{fl},{len(an)}")
        S.words(m['ntiles'], len(ev), nm, desc, side)
        S.longs(r['tiles'], r['blocks'], r['grid'], r['col'], f'map_pal_{i}', f'map_spr_{i}', f'map_anim_{i}', f'map_events_{i}')

    S.label('npc_table'); S.words(0, 0, 0)
    for t, s, h in npc: S.words(t, s, h)

    # encounter zones: rate x10, condition (0 always, 1 day, 2 night), levels, monster
    S.label('zone_table'); S.longs(*[f'zone_{i}' for i in range(len(C.zones))])
    for z, i in C.zones.items():
        S.label(f'zone_{i}')
        for e in db('encounter')[z]['monsters']:
            v = (e.get('variables') or [{}])[0]
            cond = 0 if not v else 1 if v == {'key': 'daytime', 'value': 'true'} else 2
            lo, hi = (e['level_range'] * 2)[:2]
            S.words(round(e['encounter_rate'] * 10), cond, lo, hi, C.mon(e['monster']), round(e.get('exp_req_mod') or 1))
        S.words(0)
    S.label('shop_table'); S.longs('0', *[f'shop_{i}' for i in C.shops.values()])
    for z, i in C.shops.items():
        S.label(f'shop_{i}')
        for e in db('economy')[z].get('items') or []:
            v = (e.get('variables') or [{}])[0]
            S.words(C.item(e['slug']), e.get('price', 0), {'true': 1, 'false': 2}.get(v.get('value'), 0) if v.get('key') == 'daytime' else 0)
        S.words(0)
        for e in db('economy')[z].get('monsters') or []: S.words(C.mon(e['slug']), e.get('price', 0), e.get('level', 1))
        S.words(0)

    # interface tiles
    S.label('font_tiles'); S.bytes(b''.join(gfx.pack(t) for t in font()))
    S.label('frame_tiles'); S.bytes(b''.join(gfx.pack(t) for t in frame()))
    uip = [(c >> 6 & 7) << 6 | (c >> 3 & 7) << 3 | c & 7 for c in UI]
    S.label('ui_pal'); S.words([gfx.md_word(c) for c in uip])
    bub = np.array(Image.open(MOD / 'gfx/bubbles/exclamation.png').convert('RGBA'))
    S.label('bubble_tiles'); S.bytes(gfx.sprite_tiles(np.where(bub[..., 3] > 127, gfx.DIST[gfx.to_md(bub)][..., uip].argmin(-1) + 11, 0).astype(np.uint8)))
    g = np.array(Image.open(MOD / 'animations/tileset/grass.png').convert('RGBA'))
    S.label('grass_tiles')
    gi = np.where(g[..., 3] > 127, gfx.to_md(g), -1)
    S.out.append('| two 16x16 frames; colours are matched to every map below'); 
    gc = sorted(set(gi[gi >= 0].tolist()))
    S.bytes(b''.join(gfx.sprite_tiles(np.where(gi[:, x:x + 16] >= 0, np.searchsorted(gc, np.maximum(gi[:, x:x + 16], 0)) + 1, 0).astype(np.uint8)) for x in (0, 16)))
    S.label('grass_lut')
    for m in maps:
        e = [(gfx.DIST[np.ix_(gc, p)].min(1).sum(), k) for k, p in enumerate(m['pals'])]
        k = min(e)[1]
        S.bytes([k] + [int(gfx.DIST[c, m['pals'][k]].argmin()) + 1 for c in gc] + [0] * (15 - len(gc)))

    # texts, always last: everything above may add one
    S.label('value_text')                          # how a variable value is written, and which item or monster it names
    vals = list(C.strings)
    S.words(0, 0, 0)
    for v in vals:
        S.words(C.text(v) if v in po() else C.text(v), C.item(v) if v in db('item') else 0, C.mon(v) if v in db('monster') else 0)
    ids = list(C.texts)
    data, where = bytearray(), {}
    tables = []
    for lang in [None] + translation.LANGUAGES:                          # what has no translation stays in English; equal texts are kept once
        d = translation.load(lang) if lang else {}
        tables.append([])
        for k in ids:
            b = encode(d.get(k) or po().get(k) or pretty(k), C)
            if b not in where: where[b] = len(data); data += b
            tables[-1].append(where[b])
    S.blob('text_data', bytes(data), GEN / 'text.bin')
    for i, T in enumerate(tables): S.label(f'text_table{i}'); S.longs('text_data', *[f'text_data+{o}' for o in T])
    S.label('text_tables'); S.longs(*[f'text_table{i}' for i in range(len(tables))])

    inc = ['#pragma once']
    inc += [f'#define {C.texts[k]} {i + 1}' for i, k in enumerate(ids)]
    inc += [f'#define A_{a} {i}' for i, a in enumerate(compile_events.ACTIONS)]
    inc += [f'#define C_{a} {i}' for i, a in enumerate(compile_events.CONDS)] + ['#define C_NOT 0x8000']
    inc += [f'#define V_{ident(k).lower()} {i}' for k, i in C.vars.items()] + [f'#define N_VARS {len(C.vars) + 1}']
    inc += [f'#define STR_{re.sub(chr(92) + "W", "_", k)} {i}' for k, i in C.strings.items() if re.match('[a-z]', k)]
    inc += [f'#define MAP_{k.upper()} {i}' for k, i in C.maps.items()] + [f'#define N_MAPS {len(C.maps)}']
    inc += [f'#define NPC_{ident(k)} {i}' for k, i in C.npcs.items()] + [f'#define N_NPCS {len(C.npcs) + 1}']
    inc += [f'#define ENV_{ident(k)} {i}' for k, i in C.env.items()] + [f'#define N_LOOKS {len(LOOKS)}', f'#define SPRITE_SWIMMER {len(LOOKS)}']
    inc += [f'#define SONG_{ident(k)} {i}' for k, i in C.music.items()] + [f'#define CH_{n} {CHARS[c]}' for n, c in dict(CURSOR='▶', MORE='▼', MALE='♂', FEMALE='♀', STAR='★', TIMES='×', DOT='·').items()]
    inc += [f'#define N_FONT {95 + 1 + len(EXTRA)}']
    defs = {ln.split()[1]: ln.split()[2] for ln in inc if ln.startswith('#define')}
    head = ROOT / 'build/gen/world.h'
    s = '\n'.join(inc) + '\n'
    if not head.exists() or head.read_text() != s: head.write_text(s)
    (GEN / 'world.inc').write_text('\n'.join(f'\t.equ {k},{v}' for k, v in defs.items()) + '\n')
    S.out.insert(0, f'\t.include "{GEN}/world.inc"\n\t.include "{GEN}/battle.inc"')
    S.write(GEN / 'world.s')
    pickle.dump(dict(sheets=list(sheets), env=list(C.env), pictures=list(C.pictures), music=list(C.music), sounds=list(C.sounds), texts=ids, looks=LOOKS, ui=uip, vars=dict(C.vars), strings=dict(C.strings), npcs=dict(C.npcs)), open(ROOT / 'build/world.pickle', 'wb'))
    print(f'world: {len(maps)} maps, {len(sprites)} characters, {len(ids)} texts ({len(data)} bytes), missing {sorted(C.missing)}; max tiles', max(m['ntiles'] + len(m['anims']) for m in maps))


if __name__ == '__main__': main()
