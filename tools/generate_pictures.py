"""Writes build/gen/pictures.s: the title screen (with the animation of the original opening) and the pictures shown by the story."""
import os
import pickle

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import gfx
from common import GEN
from generate_battle import lz, run_jobs
from tmx import MOD, ROOT


def logo(im):
    """The name of the game, in big letters with an outline, over the sky of the opening scene."""
    f = ImageFont.truetype(str(MOD / 'font/PressStart2P.ttf'), 8)
    m = Image.new('1', (58, 10)); ImageDraw.Draw(m).text((1, 1), 'TUXEMON', 1, f)
    m = np.kron(np.array(m), np.ones((3, 3), bool))
    H, W = m.shape
    o = np.zeros((H + 12, W + 12), bool); s = o.copy(); t = np.zeros_like(o); t[4:4 + H, 6:6 + W] = m
    for y in range(-3, 4):
        for x in range(-3, 4):
            if y * y + x * x <= 10: o |= np.roll(t, (y, x), (0, 1))
    s = np.roll(o, 3, 0) | o
    a = np.array(im)
    y0, x0 = 22, (320 - o.shape[1]) // 2
    r = a[y0:y0 + o.shape[0], x0:x0 + o.shape[1]]
    r[s] = (0, 0, 73); r[o] = (36, 36, 109)
    ramp = [(255, 255, 182), (255, 255, 73), (255, 219, 0), (255, 182, 0), (255, 146, 0), (255, 109, 0)]
    for y in range(o.shape[0]):
        r[y][t[y]] = ramp[min(5, max(0, (y - 7) * 6 // 22))]
    return Image.fromarray(a)


UI_PAL = (3822, 2730, 3172, 1056, 556)                  # the colours of the text box (ui_pal, palette 3 entries 11-15)
ANIM_STEP = int(os.environ.get('TITLE_STEP', 1))       # 1: the 120 frames of the original; 2: every other frame


def title(k=0):
    im = Image.open(MOD / 'animations/intro/intro.png').convert('RGB')
    a = Image.new('RGB', (320, 144))
    for x in (-224, 32, 288): a.paste(im.crop((k * 256, 0, k * 256 + 256, 144)), (x, 0))      # the scene repeats sideways
    return logo(a)


def title_anim(S):
    """The opening scene moves as in the original (a sheet of 120 frames, 0.2 s each).
    Cells that never change are an ordinary picture. Each cell that changes gets its own tile in VRAM (a slot) and keeps
    one palette; every frame lists, as a bit mask over the slots, which ones get a new tile, and which tiles (from a bank in ROM).
    Returns the picture of the first frame, with the slots left empty."""
    frames = list(range(0, 120, ANIM_STEP))
    cells = lambda q: q.reshape(18, 8, 40, 8).transpose(0, 2, 1, 3).reshape(720, 64)
    # Colours are chosen by how the console shows them (gfx.LV, brighter in the middle than a straight scale), and the
    # picture also uses palette 3: its last 5 colours are those of the text box (ui_pal), the first 10 are free here.
    lv = gfx.LV.astype(float)
    shown = lv[np.stack([np.arange(512) & 7, np.arange(512) >> 3 & 7, np.arange(512) >> 6 & 7], -1)]
    to_lv = lambda rgb: (lambda q: q[..., 0] | q[..., 1] << 3 | q[..., 2] << 6)(np.abs(rgb[..., :3, None].astype(float) - lv).argmin(-1))
    saved = gfx.LAB, gfx.DIST
    gfx.LAB = gfx.lab(shown); gfx.DIST = np.minimum(((gfx.LAB[:, None] - gfx.LAB[None]) ** 2).sum(-1), 2500)
    ui = [(w >> 1 & 7) | (w >> 5 & 7) << 3 | (w >> 9 & 7) << 6 for w in UI_PAL]
    C = [cells(to_lv(np.array(title(k)))) for k in frames]
    op = np.ones((720, 64), bool)
    pals, asg, _ = gfx.fit_groups(sum(gfx.hist(c, op) for c in C), 4, fixed=[(), (), (), ui], seeds=12)
    pals[3] = pals[3][5:] + pals[3][:5]
    T = [[gfx.index(c[i], op[i], pals[asg[i]]).reshape(8, 8) for i in range(720)] for c in C]
    gfx.LAB, gfx.DIST = saved
    pv = np.stack([np.array(pals[asg[i]])[T[0][i].ravel() - 1] for i in range(720)])
    Image.fromarray(shown[pv].reshape(18, 40, 8, 8, 3).transpose(0, 2, 1, 3, 4).reshape(144, 320, 3).astype(np.uint8)).save(GEN / 'title_preview.png')
    dyn = [i for i in range(720) if any(not np.array_equal(T[f][i], T[0][i]) for f in range(len(C)))]
    bank, m = gfx.TileBank(), []
    for i in range(720):
        if i in dyn: m.append(0); continue
        t = T[0][i]
        if not t.any(): m.append(0); continue
        n, f = bank.add(t); m.append(16 + n | f << 11 | int(asg[i]) << 13)
    tiles, ref = [], {}
    def tile(t):
        k = t.tobytes()
        if k not in ref: ref[k] = len(tiles); tiles.append(gfx.pack(t))
        return ref[k]
    words = lambda f, sel: [tile(T[f][dyn[j]]) for j in sel]
    blocks = [words(0, range(len(dyn)))]                 # the first frame, whole
    for k in list(range(1, len(C))) + [0]:              # then what changes from the frame before (the last one goes back to the first)
        p = (k - 1) % len(C); sel = [j for j in range(len(dyn)) if not np.array_equal(T[k][dyn[j]], T[p][dyn[j]])]
        mask = [0] * ((len(dyn) + 15) // 16)
        for j in sel: mask[j >> 4] |= 1 << (j & 15)
        blocks.append(mask + words(k, sel))
    f = GEN / 'title_anim.bin'; f.write_bytes(b''.join(tiles))
    S.out += ['\t.balign 32', '\t.globl anim_tiles', 'anim_tiles:', f'\t.incbin "{f}"']
    S.label('anim_pal'); S.words(*[gfx.md_word(c) for c in pals[3][:10]])
    S.label('anim_info'); S.words(len(C), len(dyn), len(bank.tiles), 12 * ANIM_STEP)
    S.label('anim_cell'); S.words(*[i | int(asg[i]) << 13 for i in dyn])
    for b, w in enumerate(blocks): S.label(f'anim_b{b}'); S.words(*w)
    S.label('anim_block'); S.longs(*[f'anim_b{b}' for b in range(len(blocks))])
    print(f'title animation: {len(C)} frames, {len(dyn)} moving cells, {len(tiles)} tiles ({len(tiles) * 32 // 1024} KB), '
          f'lists {sum(len(b) for b in blocks) * 2 // 1024} KB, most changes in a frame {max(len(b) - len(blocks[1]) + len(blocks[1]) - (len(dyn) + 15) // 16 for b in blocks[1:])}')
    return bank.tiles, m, 40, 18, pals


def plain():
    im = Image.new('RGB', (320, 168))
    d = ImageDraw.Draw(im)
    for i, c in enumerate([(73, 146, 219), (109, 182, 255), (146, 219, 255), (182, 219, 255), (219, 255, 255)]): d.rectangle((0, i * 24, 320, 168), fill=c)
    d.ellipse((88, 98, 231, 130), fill=(73, 146, 109)); d.ellipse((92, 98, 227, 126), fill=(146, 219, 109))
    return im


def convert(im, k, clear=False):
    a = np.array(im.convert('RGBA'))
    h, w = a.shape[0] // 8, a.shape[1] // 8
    c, op = gfx.to_md(a), a[..., 3] > 127
    cells = lambda q: q.reshape(h, 8, w, 8).transpose(0, 2, 1, 3).reshape(h * w, 64)
    cc, oo = cells(c), cells(op)
    pals, asg, _ = gfx.fit_groups(gfx.hist(cc, oo), k)
    bank, m = gfx.TileBank(), []
    for i in range(h * w):
        t = gfx.index(cc[i], oo[i], pals[asg[i]]).reshape(8, 8)
        if not t.any(): m.append(0); continue
        n, f = bank.add(t)
        m.append(16 + n | f << 11 | int(asg[i]) << 13)
    return bank.tiles, m, w, h, pals


def main():
    story = pickle.load(open(ROOT / 'build/world.pickle', 'rb'))['pictures']
    S = gfx.Asm()
    out = [(title_anim(S), 0, 0)]
    for p in story: out.append((convert(Image.open(MOD / f'gfx/ui/background/{p}.png'), 1), 0xFFFF, gfx.md_word(gfx.to_md(np.array([[[182, 219, 255, 255]]], np.uint8))[0, 0])))
    while len(out) < 4: out.append(out[-1])
    out.append((convert(plain(), 1), 0, 0))
    jobs = [[lz(b''.join(gfx.pack(t) for t in r[0][i:i + 200])) for i in range(0, len(r[0]), 200)] for r, _, _ in out]
    run_jobs()
    for i, (fs, (r, _, _)) in enumerate(zip(jobs, out)):
        for j, f in enumerate(fs): S.label(f'pi_{i}_{j}'); S.out.append(f'\t.incbin "{f}"')
        S.label(f'pil_{i}'); S.longs(*[f'pi_{i}_{j}' for j in range(len(fs))])
        S.label(f'pim_{i}'); S.words(r[1])
    S.label('picture_table')
    for i, ((tiles, m, w, h, pals), top, back) in enumerate(out):
        p = [gfx.md_word(c) for q in (pals + [[]] * 3)[:3] for c in (list(q) + [0] * 15)[:15]]
        S.words(len(tiles), w, h, top, back, p); S.longs(f'pil_{i}', f'pim_{i}')
    S.write(GEN / 'pictures.s')
    print('pictures:', [len(r[0]) for r, _, _ in out], 'tiles')


if __name__ == '__main__': main()
