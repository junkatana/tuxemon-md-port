"""Mega Drive colours, palette fitting and tile packing (no dithering)."""
import numpy as np

LV = np.array([0, 52, 87, 116, 144, 172, 206, 255])     # measured brightness of the 8 VDP levels


def to_md(rgb):
    """RGB8 array -> MD colour index 0..511 (r | g<<3 | b<<6), nearest level per channel."""
    q = np.abs(rgb[..., :3, None].astype(np.int32) - (np.arange(8) * 255 / 7).round().astype(np.int32)).argmin(-1)
    return q[..., 0] | q[..., 1] << 3 | q[..., 2] << 6


def md_rgb(i):
    i = np.asarray(i)
    v = (np.arange(8) * 255 / 7).round().astype(np.uint8)
    return np.stack([v[i & 7], v[i >> 3 & 7], v[i >> 6 & 7]], -1)


def md_word(i):
    i = int(i)
    return (i & 7) << 1 | (i >> 3 & 7) << 5 | (i >> 6 & 7) << 9


def lab(rgb):
    c = np.asarray(rgb, float) / 255
    c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / [.9505, 1, 1.089]
    f = np.where(xyz > .008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


LAB = lab(md_rgb(np.arange(512)))
DIST = ((LAB[:, None] - LAB[None]) ** 2).sum(-1)
DIST = np.minimum(DIST, 2500)


def fit(weights, n, fixed=()):
    """Best n colours (from the 512) for a colour histogram: greedy choice, then swaps."""
    cols = np.flatnonzero(weights)
    w = weights[cols].astype(float)
    if len(cols) + len(fixed) <= n or not len(cols):
        r = list(fixed) + [c for c in cols if c not in fixed]
        return r[:n]
    cand = cols
    D = DIST[np.ix_(cols, cand)] * w[:, None]
    chosen = []
    best = np.full(len(cols), 1e9) * w
    for f in fixed: best = np.minimum(best, DIST[cols, f] * w)
    free = n - len(fixed)
    for _ in range(free):
        j = np.minimum(D, best[:, None]).sum(0).argmin()
        chosen.append(j)
        best = np.minimum(best, D[:, j])
    base = np.min([DIST[cols, f] * w for f in fixed], 0) if fixed else np.full(len(cols), 1e12)
    for _ in range(4):
        ch = False
        for k in range(free):
            rest = base.copy()
            for q, j in enumerate(chosen):
                if q != k: rest = np.minimum(rest, D[:, j])
            s = np.minimum(D, rest[:, None]).sum(0)
            j = s.argmin()
            if s[j] < s[chosen[k]] - 1e-6: chosen[k] = j; ch = True
        if not ch: break
    return list(fixed) + [int(cand[j]) for j in chosen]


def hist(blocks, mask):
    """blocks: N x P MD colours, mask: opaque pixels -> N x 512 histogram."""
    h = np.zeros((len(blocks), 512), np.float32)
    n = np.repeat(np.arange(len(blocks)), blocks.shape[1]).reshape(blocks.shape)
    np.add.at(h, (n[mask], blocks[mask]), 1)
    return h


def fit_groups(h, k, size=15, fixed=None, seeds=4, rounds=14, fixedassign=None):
    """Splits blocks (histograms h) among k palettes. Returns (palettes, assignment, error)."""
    fixed = fixed or [()] * k
    sq = np.sqrt(h)          # square root: small details count more than large flat areas
    best = None
    for s in range(seeds if k > 1 else 1):
        rng = np.random.default_rng(s)
        mean = (h @ LAB) / np.maximum(h.sum(1, keepdims=True), 1)
        c = mean[rng.choice(len(h), k, replace=len(h) < k)]
        a = ((mean[:, None] - c[None]) ** 2).sum(-1).argmin(1)
        last = None
        for _ in range(rounds):
            pals = [fit(sq[a == p].sum(0) if (a == p).any() else sq.sum(0), size, fixed[p]) for p in range(k)]
            cost = np.stack([h @ DIST[:, p].min(1) if len(p) else np.full(len(h), 1e9) for p in pals], 1)
            a = cost.argmin(1)
            e = cost.min(1).sum()
            if last is not None and e >= last - 1e-3: break
            last = e
        if best is None or e < best[2]: best = (pals, a, e)
    return best


def index(block, mask, pal):
    """Pixels (MD colours) -> palette entries 1..15, 0 = transparent."""
    lut = DIST[:, pal].argmin(1) + 1
    return np.where(mask, lut[block], 0).astype(np.uint8)


def pack(t):
    """8x8 entries -> 32 bytes."""
    return (t[..., 0::2] << 4 | t[..., 1::2]).astype(np.uint8).tobytes()


def sprite_tiles(a):
    """Image (H x W entries) -> bytes in sprite order (columns first)."""
    h, w = a.shape
    return b''.join(pack(a[y:y + 8, x:x + 8]) for x in range(0, w, 8) for y in range(0, h, 8))


def flips(t):
    return t, t[:, ::-1], t[::-1], t[::-1, ::-1]


class TileBank:
    """Unique 8x8 tiles with horizontal/vertical flips."""

    def __init__(self):
        self.tiles, self.map = [], {}

    def add(self, t):
        """Returns (index, flip bits: 1 = H, 2 = V)."""
        k = t.tobytes()
        if k in self.map: return self.map[k]
        i = len(self.tiles)
        self.tiles.append(t)
        for f, q in reversed(list(enumerate(flips(t)))): self.map[q.tobytes()] = (i, f)
        return self.map[k]

    def data(self): return b''.join(pack(t) for t in self.tiles)


class Asm:
    """Collects labelled data and writes one assembler file plus binaries."""

    def __init__(self): self.out, self.bins = ['\t.section .rodata_bin,"a"'], []

    def label(self, n): self.out += ['\t.align 2', f'\t.globl {n}', f'{n}:']

    def words(self, *v):
        v = [x for q in v for x in (q if isinstance(q, (list, tuple, np.ndarray)) else [q])]
        for i in range(0, len(v), 24): self.out.append('\t.word ' + ','.join(str(x if isinstance(x, str) else int(x) & 0xFFFF) for x in v[i:i + 24]))

    def longs(self, *v):
        v = [x for q in v for x in (q if isinstance(q, (list, tuple)) else [q])]
        for i in range(0, len(v), 12): self.out.append('\t.long ' + ','.join(str(x) for x in v[i:i + 12]))

    def bytes(self, b, align=True):
        b = bytes(b)
        for i in range(0, len(b), 32): self.out.append('\t.byte ' + ','.join(map(str, b[i:i + 32])))
        if align and len(b) & 1: self.out.append('\t.byte 0')

    def blob(self, n, data, path):
        path.write_bytes(data + bytes(len(data) & 1))
        self.label(n)
        self.out.append(f'\t.incbin "{path}"')

    def write(self, path): path.write_text('\n'.join(self.out) + '\n')
