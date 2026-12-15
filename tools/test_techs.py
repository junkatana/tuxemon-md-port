"""Every technique of the game, used by both sides of a battle: looks for freezes, endless turns and broken numbers."""
import multiprocessing as mp
import sys

import story
from robot import DEFS

T = {v: k[5:] for k, v in DEFS.items() if k.startswith('TECH_') and v}


def strong(r):
    for b in ('g', 'foe'):
        a = r.sym[b] + (r.off('party') if b == 'g' else 0)
        for k in range(6): r.w16(a + r.off('stat') + 2 * k, 100 if k != 2 else 900)
        r.w16(a + r.off('hp'), 700); r.e.wr(a + r.off('status'), 0)


def moves(r, t):
    for b in ('g', 'foe'):
        a = r.sym[b] + (r.off('party') if b == 'g' else 0) + r.off('moves')
        for k in range(4): r.w16(a + 2 * k, t if not k else 0)


def some(ts):
    out = []
    r = story.at('rival'); r.run(5); f = f'{r.out}/states/techs_{ts[0]}.sav'; r.e.save(f)
    for t in ts:
        r.e.load(f); r.run(1 + t); strong(r); moves(r, t)
        hp = []
        for turn in range(3):
            n = 0
            while r.ui == 3 and n < 40: r.step(); r.run(4); n += 1
            n = 0
            while r.ui != 3 and r.r16('in_battle_now') and n < 1500:
                if r.ui == 1: r.press('B')
                r.step(); r.run(3); n += 1
            if n >= 1500:
                a = r.r16('frame_count'); r.run(30)
                out.append((t, T[t], 'FROZEN' if r.r16('frame_count') == a else 'endless', r.ui)); r.shot(f'bad_tech_{t}'); break
            if not r.r16('in_battle_now'): hp.append('over'); break
            a, b = r.mon(0), r.mon(0, 'foe'); hp.append((a['hp'], b['hp']))
            if a['hp'] > 900 or b['hp'] > 900: out.append((t, T[t], 'hp', a['hp'], b['hp']))
        out.append((t, T[t], 'ok', hp))
    return out


if __name__ == '__main__':
    story.at('rival')
    ts = [int(x) for x in sys.argv[1:]] or sorted(T)
    n = 12
    bad = 0
    with mp.Pool(4) as p:
        for o in p.imap_unordered(some, [ts[i:i + n] for i in range(0, len(ts), n)]):
            for x in o:
                if x[2] != 'ok': bad += 1
                print(*x, flush=True)
    print(len(ts), 'techniques,', bad, 'problems')
