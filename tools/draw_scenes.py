"""Draws the battle scenes in art/scenes (320x168, at most 15 colours, all of them Mega Drive colours) from the pictures of the game.

Nothing is resized: the sides and the ground are completed with pieces of the same picture, joined where they differ least.
The .png files are the source of the game and may be edited by hand; only the missing ones are drawn (--force NAME draws one again)."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from common import MOD, ROOT

OUT = ROOT / 'art/scenes'
W, H = 320, 168
V = [0, 36, 73, 109, 146, 182, 219, 255]


def seam(c):
    """Cheapest way down a table of costs: one column for every row."""
    t = c.astype(float).copy()
    for y in range(1, len(t)):
        p = np.pad(t[y - 1], 1, constant_values=1e18)
        t[y] += np.minimum(np.minimum(p[:-2], p[1:-1]), p[2:])
    x = [int(t[-1].argmin())]
    for y in range(len(t) - 2, -1, -1):
        a = max(0, x[-1] - 1); x.append(a + int(t[y, a:x[-1] + 2].argmin()))
    return x[::-1], t[-1].min()


def widen(a, w, ov=40):
    """Adds columns on the right, taken from the part of the picture that continues it best."""
    need = w - a.shape[1]
    best = None
    m = a[:, ::-1]
    for src in (a, m):
        for s in range(0, a.shape[1] - need - ov + 1, 2):
            if src is a and s > a.shape[1] - need - ov - 24 or src is not a and s < 90: continue       # neither the same place nor its mirror
            c = ((a[:, -ov:].astype(int) - src[:, s:s + ov]) ** 2).sum(-1)
            x, v = seam(c)
            if best is None or v < best[0]: best = v, x, src[:, s:s + ov + need]
    _, x, p = best
    r = np.concatenate([a, p[:, ov:]], 1)
    for y in range(len(a)): r[y, a.shape[1] - ov + x[y]:a.shape[1]] = p[y, x[y]:ov]
    return r


def deepen(a, h, g0, ov=14):
    """Adds rows of ground at the bottom, from the rows g0.. of the picture."""
    rng = np.random.default_rng(3)
    while len(a) < h:
        g = a[g0:g0 + 108 - g0]
        best = None
        for k in range(24):
            src = np.roll(g[:, ::-1] if k & 1 else g, int(rng.integers(40, 280)), 1)
            # the join of the rolled picture must not show: it is hidden by the same kind of seam
            n = len(src)
            if n <= ov: raise ValueError('little ground')
            c = ((a[-ov:].astype(int) - src[:ov]) ** 2).sum(-1).T
            x, v = seam(c)
            j = ((src[:, 1:].astype(int) - src[:, :-1]) ** 2).sum(-1).sum(0).max()
            if best is None or v + j < best[0]: best = v + j, x, src
        _, x, p = best
        r = np.concatenate([a, p[ov:]], 0)
        for i in range(a.shape[1]): r[len(a) - ov + x[i]:len(a), i] = p[x[i]:ov, i]
        a = r
    return a[:h]


def paint(a, colours):
    """colours: {colour in the picture: its colour on the console, as three digits 0..7}"""
    k = np.array(list(colours)); v = np.array([[V[int(c)] for c in s] for s in colours.values()], np.uint8)
    return v[((a[:, :, None].astype(int) - k) ** 2 * [3, 4, 2]).sum(-1).argmin(-1)]


def tidy(a, least=3):
    """Removes specks: groups of fewer than `least` equal pixels take the commonest colour around them."""
    from scipy import ndimage
    k = a.astype(int) @ [65536, 256, 1]
    for _ in range(2):
        for c in np.unique(k):
            l, n = ndimage.label(k == c, np.ones((3, 3)))
            size = np.bincount(l.ravel())
            for i in np.flatnonzero(size < least):
                ys, xs = np.where(l == i)
                y0, y1, x0, x1 = max(0, ys.min() - 1), ys.max() + 2, max(0, xs.min() - 1), xs.max() + 2
                b = k[y0:y1, x0:x1]; b = b[l[y0:y1, x0:x1] != i]
                if len(b): u, m = np.unique(b, return_counts=True); k[ys, xs] = u[m.argmax()]
    return np.stack([k >> 16, k >> 8 & 255, k & 255], -1).astype(np.uint8)


def load(n): return np.array(Image.open(MOD / f'gfx/ui/combat/{n}_background.png').convert('RGB'))


# picture, first row of plain ground, colours of the picture, island, colours of the island
GRASS = [(101, 197, 9), (74, 190, 12), (58, 178, 22), (33, 162, 25), (64, 129, 49), (61, 151, 37), (57, 92, 41), (84, 109, 56), (116, 126, 63), (179, 165, 107), (204, 194, 88), (161, 157, 89)]
NIGHT = [(24, 83, 82), (19, 77, 81), (15, 65, 76), (10, 47, 64), (13, 30, 45), (90, 118, 91), (69, 80, 74), (56, 67, 63), (24, 31, 36), (15, 21, 30), (7, 12, 23)]
CAVE = [(163, 85, 48), (142, 80, 47), (126, 75, 46), (225, 214, 189), (201, 189, 179), (198, 163, 149), (175, 134, 118), (149, 125, 113), (135, 89, 79), (127, 50, 42), (90, 46, 38), (39, 15, 13)]
ARID = [(254, 228, 127), (252, 206, 94), (251, 197, 81), (239, 169, 60), (224, 143, 47), (221, 188, 90), (196, 205, 142), (202, 216, 172), (197, 236, 216), (192, 244, 250), (220, 247, 254), (245, 252, 253)]
SEA = [(143, 184, 234), (178, 212, 255), (214, 232, 255), (232, 242, 255), (146, 192, 239), (107, 162, 229), (94, 126, 181)]
I_GRASS = [(94, 175, 12), (83, 155, 11), (68, 126, 10), (116, 113, 5), (87, 85, 4)]
I_NIGHT = [(25, 84, 83), (19, 78, 82), (15, 65, 76), (68, 78, 74), (49, 57, 56)]
I_CAVE = [(116, 78, 5), (138, 92, 6), (156, 104, 7), (96, 64, 4), (80, 53, 3)]
I_SAND = [(246, 187, 79), (233, 177, 75), (229, 161, 70), (160, 159, 90), (107, 107, 60)]
I_SEA = [(93, 143, 203), (113, 156, 209), (140, 112, 99), (119, 80, 102)]
I_COBBLE = [(169, 177, 149), (149, 160, 131), (132, 146, 119), (86, 103, 94), (42, 67, 70)]
SCENES = {
    'grass': ('grass', 78, GRASS, '350 350 250 140 131 241 121 231 332 543 652 442', 'grass', I_GRASS, '250 240 130 330 220'),
    'night_grass': ('night_grass', 78, NIGHT, '133 133 122 012 011 343 232 222 111 001 001', 'night_grass', I_NIGHT, '243 133 122 232 111'),
    'ocean': ('ocean', 74, SEA, '457 567 677 777 457 346 335', 'water', I_SEA, '245 356 433 322'),
    'night_ocean': ('ocean', 74, SEA, '124 135 246 457 135 024 013', 'water', I_SEA, '235 246 323 212'),
    'cave': ('cave', 62, CAVE, '421 421 321 665 554 544 433 333 322 311 211 100', 'cave', I_CAVE, '321 431 531 211 211'),
    'sand': ('arid', 80, ARID, '763 752 752 641 531 652 564 565 566 577 677 777', 'sand', I_SAND, '652 641 531 442 221'),
    'night_sand': ('arid', 80, ARID, '335 324 324 213 213 324 113 113 224 114 225 336', 'sand', I_SAND, '446 436 324 223 112'),
    'interior': (None, 0, [], '', 'cobble', I_COBBLE, '554 443 333 222 111'),
}


TUFTS = [('#...#', '.#.#.', '.###.'), ('..#..#.', '#.##.#.', '.####..'), ('#..#...#.', '.#.##.#..', '.######..', '..####...'), ('.#.', '##.')]
RIPPLES = [('..######....', '##......####'), ('.....########.....', '#####........#####'), ('####.', '...##'), ('.######..........', '#......#######...', '..............###')]
STONES = [('.##.', '####', '.@@@'), ('##', '@@'), ('.###..', '######', '@@@@@.')]
# what lies on the ground: shapes, how many, first row, colours of # and @
GROUND = {'grass': (TUFTS, 64, 80, '250 140'), 'night_grass': (TUFTS, 64, 80, '122 012'), 'sand': (RIPPLES, 26, 92, '752 641'), 'night_sand': (RIPPLES, 26, 92, '324 213'),
          'cave': (RIPPLES + STONES, 26, 52, '321 211')}


def scatter(a, name):
    """Small details on the plain ground, never touching each other."""
    shapes, n, y0, c = GROUND[name]
    c = dict(zip('#@', ([V[int(k)] for k in x] for x in c.split())))
    plain = a[H - 60:].reshape(-1, 3); u, m = np.unique(plain, axis=0, return_counts=True); base = u[m.argmax()]
    rng = np.random.default_rng(11)
    for _ in range(4000):
        if not n: break
        g = shapes[rng.integers(len(shapes))]
        h, w = len(g), len(g[0])
        x, y = int(rng.integers(2, W - w - 2)), int(rng.integers(y0, H - h))
        if (a[max(0, y - 3):y + h + 3, max(0, x - 7):x + w + 7] != base).any(): continue
        for j, row in enumerate(g):
            for i, k in enumerate(row):
                if k != '.': a[y + j, x + i] = c[k]
        n -= 1


def room():
    """A plain room: panelled wall and a floor of tiles seen in perspective."""
    c = lambda s: [V[int(x)] for x in s]
    a = np.zeros((H, W, 3), np.uint8)
    a[:60] = c('666')
    a[:6] = c('455'); a[6:8] = c('344'); a[8:9] = c('777')
    for x in range(0, W, 64): a[9:52, x + 31] = c('566'); a[9:52, x + 32] = c('777')
    a[40:42] = c('455'); a[42:52] = c('566'); a[42:43] = c('777')
    for x in range(0, W, 64): a[42:52, x + 31] = c('455')
    a[52:53] = c('777'); a[53:59] = c('455'); a[59:60] = c('233')
    a[60:] = c('665')
    z = 0
    while 60 + z < H: a[60 + int(z)] = c('554'); z = z * 1.32 + 3                  # joints of the floor, wider towards the front
    for k in range(-14, 15):
        for y in range(60, H):
            x = 160 + round(k * (16 + (y - 60) * .42) + (8 + (y - 60) * .21))
            if 0 <= x < W: a[y, x] = c('554')
    a[60:62] = c('443')
    return a


def draw(name):
    pic, g0, src, dst, isl, isrc, idst = SCENES[name]
    if pic:
        a = load(pic)
        a = paint(a, dict(zip(src, dst.split())))
        if pic != 'ocean': a = tidy(a)
        a = deepen(widen(a, W), H, g0)
        if pic != 'ocean': a = tidy(a); scatter(a, name)
    else: a = room()
    i = np.array(Image.open(MOD / f'gfx/ui/island_sheet/{isl}_island_sheet.png').convert('RGBA'))[:, :96]
    p = paint(i[..., :3], dict(zip(isrc, idst.split())))
    for x, y in ((200, 55), (30, 114)):
        h = min(57, H - y); k = i[:h, :, 3] > 127
        a[y:y + h, x:x + 96][k] = p[:h][k]
    n = len(np.unique(a.reshape(-1, 3), axis=0))
    assert n <= 15, (name, n)
    OUT.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a).save(OUT / f'{name}.png')
    print(name, n, 'colours')


if __name__ == '__main__':
    force = sys.argv[sys.argv.index('--force') + 1:] if '--force' in sys.argv else []
    for n in SCENES:
        if n in force or 'all' in force or not (OUT / f'{n}.png').exists(): draw(n)
