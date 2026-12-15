"""Converts the campaign maps: 8x8 tiles, 16x16 blocks, palettes, collisions, tile animations and character palettes."""
import math
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

import gfx
from common import GEN, db, map_events, map_names, sprite_path
from tmx import Map

# Tall grass (where wild monsters appear): in the original each clump is a square tile whose light leaves get lost in the
# palette, so it reads as a dark block. Each clump gets lit tips, softer sides, rounded corners and a shadow (grass_variant).
TALL_GRASS = ('core_outdoor', 1246)
D, M, L, SH = (56, 80, 0), (56, 136, 48), (128, 192, 96), (24, 160, 104)      # its colours: outline, leaves, light leaves, shadow
HL = (146, 206, 87)                                                             # brighter yellow-green light leaves, kept in the palette
PINE = (136, 200, 104)                                                          # light green of the round pines, close to HL
ROUND_PINES = {1319, 1320}                                                      # core_outdoor tiles: with these on the map the tips use
                                                                                # PINE, or the pines lose their own light green
def grass_variant(t, hl):
    """t: the 16x16 tall grass tile (RGBA), hl: the colour of its light leaves. Returns the clump with lit tips on top,
    a mid green outline at the sides, rounded corners and a soft shadow on the ground below."""
    o = t.copy()
    op = o[..., 3] > 127
    rgb = lambda y, x: tuple(int(v) for v in t[y, x, :3])
    def put(y, x, c, a=255): o[y, x, :3] = c; o[y, x, 3] = a
    for y in range(16):
        for x in range(16):
            if op[y, x] and rgb(y, x) == L: put(y, x, hl)
    edge = lambda y, x: op[y, x] and any(not (0 <= y + dy < 16 and 0 <= x + dx < 16) or not op[y + dy, x + dx]
                                         for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    ys, xs = np.nonzero(op)
    top, bot, lf, rt = ys.min(), ys.max(), xs.min(), xs.max()
    for y in range(16):
        for x in range(16):
            if not edge(y, x): continue
            if y <= top + 1: put(y, x, hl if (x + y) % 2 == 0 else M)          # lit tips
            elif y >= bot: put(y, x, SH)                                        # the foot fades into a shadow
            elif rgb(y, x) == D: put(y, x, M)                                   # softer sides
    for y, x in ((top, lf), (top, rt), (bot, lf), (bot, rt), (top, lf + 1), (top, rt - 1)):
        if op[y, x]: o[y, x, 3] = 0                                             # rounded corners
    for x in range(16):
        if op[bot, x] and x % 3 and bot + 1 < 16: put(bot + 1, x, SH)          # shadow on the ground
    return o

TILE0 = 16               # first video tile used by maps
DIRS = ['up', 'down', 'left', 'right']
OPP = [1, 0, 3, 2]


def mask(s): return sum(1 << DIRS.index(d.strip()) for d in (s or '').split(',') if d.strip() in DIRS)


def collisions(m):
    """One word per cell: bits 0-3 may enter moving U/D/L/R, 4-7 may leave, 8-11 forced direction, 12 ledge, 13 water, 14 removable."""
    col = np.full((m.h, m.w), 0xFF, np.uint16)
    props = {}
    water = set()
    for n, d, vis, op in m.layers:
        if not vis: continue
        for y, x in zip(*np.nonzero(d)):
            f = m.find(int(d[y, x]))
            p = f and f[0].props.get(f[1])
            if not p: continue
            if any(k in p for k in ('enter_from', 'exit_from', 'endure', 'key')): props[x, y] = p
            if 'surfable' in p and float(p['surfable']) == 0: water.add((x, y))
    for (x, y), p in props.items():
        ent = mask(p.get('enter_from'))
        ent = sum(1 << OPP[i] for i in range(4) if ent >> i & 1)
        end, ex = mask(p.get('endure')), mask(p.get('exit_from'))
        if ex and not p.get('enter_from'): ent = sum(1 << OPP[i] for i in range(4) if not ex >> i & 1)     # conveyor belts: any side but the way out
        col[y, x] = ent | (ex | end or 15) << 4 | end << 8 | (p.get('hop') == 'true') << 12
    for x, y in water:
        if (x, y) not in props: col[y, x] = 1 << 13 | 0xFF
    cut = []
    for o in m.objects:
        if not o['type'].lower().startswith('collision'): continue
        if o['points'] is None:
            x0, y0 = int(o['x'] // 16), int(o['y'] // 16)
            x1, y1 = math.ceil((o['x'] + o['w']) / 16), math.ceil((o['y'] + o['h']) / 16)
            key = o['props'].get('key') not in (None, '')
            p = o['props']
            ent = mask(p.get('enter_from'))
            ent = sum(1 << OPP[i] for i in range(4) if ent >> i & 1)
            for y in range(max(0, y0), min(m.h, y1)):
                for x in range(max(0, x0), min(m.w, x1)):
                    col[y, x] = ent | (mask(p.get('exit_from')) or 15) << 4 | (1 << 14 if key else 0)
        else:
            pts = [(round((o['x'] + a) / 16), round((o['y'] + b) / 16)) for a, b in o['points']]
            for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
                if ya == yb: cut += [((x, ya - 1), 1) for x in range(min(xa, xb), max(xa, xb))] + [((x, ya), 0) for x in range(min(xa, xb), max(xa, xb))]
                elif xa == xb: cut += [((xa - 1, y), 3) for y in range(min(ya, yb), max(ya, yb))] + [((xa, y), 2) for y in range(min(ya, yb), max(ya, yb))]
    for (x, y), d in cut:
        if 0 <= x < m.w and 0 <= y < m.h: col[y, x] &= ~(1 << (4 + d)) & 0xFFFF
    return col


def cell_frames(m, stack):
    """Draws one 16x16 block from its stack of gids; returns (list of frames, ticks per frame)."""
    grass = stack[-1] if stack and isinstance(stack[-1], tuple) else None
    if grass: stack = stack[:-1]
    ans = []
    for g in stack:
        f = m.find(g)
        if f and f[1] in f[0].anim: ans.append(f[0].anim[f[1]])
    n = 1
    for a in ans: n = min(8, math.lcm(n, len(a)))
    ticks = max(4, round(ans[0][0][1] * 60 / 1000)) if ans else 0
    out = []
    for i in range(n):
        t = np.zeros((16, 16, 4), np.uint8)
        for g in stack:
            f = m.find(g)
            if not f: continue
            a = f[0].anim.get(f[1])
            p = m.pixels(g, a[i % len(a)][0] if a else None)
            k = p[..., 3] > 127
            t[k] = p[k]
            t[k, 3] = 255
        if grass:
            ts = next(ts for _, ts in m.sets if ts.name == TALL_GRASS[0])
            v = grass_variant(ts.tile(TALL_GRASS[1]), grass[1])
            k = v[..., 3] > 127
            t[k] = v[k]
        out.append(t)
    if all((o == out[0]).all() for o in out): return out[:1], 0
    return out, ticks


def is_grass(m, g):
    f = m.find(g)
    return bool(f) and f[0].name == TALL_GRASS[0] and f[1] == TALL_GRASS[1]


def sprite_hist(n):
    a = np.array(Image.open(sprite_path(n)).convert('RGBA'))
    h = gfx.hist(gfx.to_md(a).reshape(1, -1), a[..., 3].reshape(1, -1) > 127)
    return h / max(1, h.sum())


def convert(name):
    m, events = map_events(name)
    above = [n.lower().startswith('above') for n, *_ in m.layers]
    stacks, cells = {}, [[None] * 2 for _ in range(m.w * m.h)]
    grass = np.array([[any(vis and not a and is_grass(m, int(d[y, x])) for (n, d, vis, op), a in zip(m.layers, above)) for x in range(m.w)] for y in range(m.h)])
    pines = any((f := m.find(int(g))) and f[0].name == TALL_GRASS[0] and f[1] in ROUND_PINES
                for _, d, vis, _ in m.layers if vis for g in np.unique(d) if g)
    hl = PINE if pines else HL
    for y in range(m.h):
        for x in range(m.w):
            for k in (0, 1):
                s = tuple(int(d[y, x]) for (n, d, vis, op), a in zip(m.layers, above) if a == bool(k) and vis and d[y, x])
                if k == 0:                          # drop what is hidden behind an opaque tile
                    for i in range(len(s) - 1, 0, -1):
                        p = m.pixels(s[i])
                        if p is not None and (p[..., 3] > 127).all() and m.find(s[i])[1] not in m.find(s[i])[0].anim: s = s[i:]; break
                if k == 0 and grass[y, x]:
                    s = tuple(g for g in s if not is_grass(m, g)) + (('grass', hl),)
                cells[y * m.w + x][k] = s
                if s not in stacks: stacks[s] = cell_frames(m, s)
    quads = []                                      # every 8x8 piece: frames of MD colours + mask
    where = {}
    for s, (fr, ticks) in stacks.items():
        for q in range(4):
            sl = np.s_[(q >> 1) * 8:(q >> 1) * 8 + 8, (q & 1) * 8:(q & 1) * 8 + 8]
            c = [gfx.to_md(f[sl]) for f in fr]
            k = [f[sl][..., 3] > 127 for f in fr]
            if all((a == c[0]).all() and (b == k[0]).all() for a, b in zip(c, k)): c, k = c[:1], k[:1]
            where[s, q] = len(quads)
            quads.append((c, k, ticks if len(c) > 1 else 0))
    H = np.stack([sum(gfx.hist(c.reshape(1, -1), k.reshape(1, -1))[0] for c, k in zip(cc, kk)) for cc, kk, _ in quads])
    used = H.sum(1) > 0
    uh = np.unique(H[used], axis=0)
    fixed = None
    if grass.any():                                 # the light leaves of the tall grass keep their green in the first palette
        fixed = [(int(gfx.to_md(np.array([[hl]], np.uint8))[0, 0]),), ()]
    pals, _, _ = gfx.fit_groups(uh, 2, seeds=6, fixed=fixed)
    pals = [p + [p[0]] * (15 - len(p)) if p else [0] * 15 for p in pals]
    cost = np.stack([H @ gfx.DIST[:, p].min(1) for p in pals], 1)
    pal = cost.argmin(1)
    err = float((cost.min(1) / np.maximum(H.sum(1), 1))[used].mean())
    bank, anims, entry = gfx.TileBank(), {}, []
    anim_entries = []
    bank.add(np.zeros((8, 8), np.uint8))
    for i, (c, k, t) in enumerate(quads):
        ix = [gfx.index(a, b, pals[pal[i]]) for a, b in zip(c, k)]
        if all((a == ix[0]).all() for a in ix): ix = ix[:1]
        if len(ix) == 1:
            n, f = bank.add(ix[0])
            entry.append((n, f, pal[i]))
        else:
            key = (t, b''.join(gfx.pack(a) for a in ix))
            if key not in anims: anims[key] = len(anims)
            entry.append((-1 - anims[key], 0, pal[i]))
    ns = len(bank.tiles)
    blocks, bmap, grid = [], {}, []
    for c in cells:
        e = []
        for k in (0, 1):
            for q in range(4):
                n, f, p = entry[where[c[k], q]]
                if n < 0: n = ns - 1 - n
                e.append(0 if n == 0 else (TILE0 + n) | f << 11 | int(p) << 13 | k << 15)
        e = tuple(e)
        if e not in bmap: bmap[e] = len(blocks); blocks.append(e)
        grid.append(bmap[e])
    npcs = sorted({db('npc')[s]['template']['sprite_name'] for e in events for a in e[3] for s in re.findall(r'^create_npc (\w+)', a)})
    npcpal = [0] * 15
    if npcs:
        S = {n: sprite_hist(n) for n in npcs}
        own = [n for n in npcs if n not in ('drokoro', 'volcoli')] or npcs
        npcpal = gfx.fit(np.sqrt(np.concatenate([S[n] for n in own])).sum(0), 15)
        npcpal += [npcpal[0]] * (15 - len(npcpal))
    an = sorted(((i, k[0], k[1]) for k, i in anims.items()))
    return dict(name=name, w=m.w, h=m.h, props=m.props, tiles=bank.data(), ntiles=ns, pals=pals, blocks=blocks, grid=grid, col=collisions(m).ravel().tolist(),
                anims=[(TILE0 + ns + i, t, d) for i, t, d in an], npcs=npcs, npcpal=npcpal, err=err)


def all_maps():
    with ProcessPoolExecutor(4) as ex: return list(ex.map(convert, map_names()))


def preview(r, path):
    """Draws a converted map from its Mega Drive data (to check the conversion)."""
    im = np.zeros((r['h'] * 16, r['w'] * 16, 3), np.uint8)
    T = np.frombuffer(r['tiles'], np.uint8).reshape(-1, 8, 4)
    T = np.stack([T >> 4, T & 15], -1).reshape(-1, 8, 8)
    A = {v: np.frombuffer(d[:32], np.uint8).reshape(8, 4) for v, t, d in r['anims']}
    for i, g in enumerate(r['grid']):
        y, x = divmod(i, r['w'])
        for j, e in enumerate(r['blocks'][g]):
            if not e: continue
            n = e & 2047
            t = np.stack([A[n] >> 4, A[n] & 15], -1).reshape(8, 8) if n in A else T[n - TILE0]
            if e >> 11 & 1: t = t[:, ::-1]
            if e >> 12 & 1: t = t[::-1]
            q = j & 3
            o = im[y * 16 + (q >> 1) * 8:, x * 16 + (q & 1) * 8:][:8, :8]
            c = gfx.md_rgb(np.array([0] + r['pals'][e >> 13 & 1]))[t]
            o[t > 0] = c[t > 0]
    Image.fromarray(im).save(path)


if __name__ == '__main__':
    for n in sys.argv[1:]:
        r = convert(n)
        preview(r, f'work/md_{n}.png')
        print(n, r['ntiles'], 'anim', len(r['anims']), 'blocks', len(r['blocks']), 'err', round(r['err'], 1), r['npcs'])
