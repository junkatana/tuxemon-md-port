"""Plays one continuous game: always does the thing it has done least (talk, examine, step somewhere, change map) and watches the story move.

usage: test_story.py SECONDS [SEED] [--continue]      the game is kept in work/states/story_SEED.sav"""
import hashlib
import pickle
import random
import sys
import time
from collections import Counter

import story
from common import map_events
from robot import DEFS
from test_events import doors, strong
from test_menus import bag, choose_item, pick, wait, warp
from test_walk import cross, passages, reach


def progress(r):
    g = r.sym['g']; n = len(r.w['vars']); m = len(r.w['npcs'])
    noise = {r.w['vars'].get(k) for k in ('party_lost_hp', 'add_monster')}              # they change all the time
    a, o = g + r.off('vars'), g + r.off('outcome')
    return frozenset([('v', i, r.e.rd(a + 2 * i, 2)) for i in range(n) if i not in noise and r.e.rd(a + 2 * i, 2)] + [('o', i) for i in range(m) if r.e.rd(o + i)])


def gates(m):
    """Passages of a map; cells side by side that lead to the same place are one."""
    out = []
    for p in passages(m):
        for g in out:
            if any(p[0] == q[0] and p[3] == q[3] and abs(p[1] - q[1]) + abs(p[2] - q[2]) < 3 for q in g): g.append(p); break
        else: out.append([p])
    return out


def things(r, m):
    """Everything that can be done here."""
    out = [('talk', k) for k in r.w['npcs'] if r.npc(k)]
    for i, (nm, box, c, acts, *b) in enumerate(map_events(m)[1]):
        if any('random_encounter' in a for a in acts): continue
        if any('char_facing_tile' in q for q in c): out.append(('look', i))
        elif any('char_at' in q for q in c) and not any('teleport player' in a and 'set_tele' not in a for a in acts): out.append(('step', i))
    if r.npc('spyder_boulder') and bag(r, 'ITEM_SLEDGEHAMMER'): out.append(('hammer', 0))
    if bag(r, 'ITEM_SURFBOARD') and not r.r16('g', r.off('swimming')): out.append(('swim', 0))
    for g in gates(m): out.append(('pass', g[0][0], g[0][1:]))
    return out


def do(r, m, t):
    """True when it was possible."""
    r.avoid = {(a, b) for _, a, b, _ in passages(m)}
    if t[0] == 'talk':
        p = r.npc(t[1])
        if not p or r.path(p, True) is None: return False
        r.talk_to(t[1]); return True
    if t[0] == 'hammer':
        p = r.npc('spyder_boulder')
        if r.path(p, True) is None: return False
        r.go(*p, near=True); r.press('S', after=30); pick(r, 1); wait(r, 6); r.run(10)
        choose_item(r, 'ITEM_SLEDGEHAMMER'); r.press('A', after=20); r.press('A', after=40); r.settle()
        print('    hammer:', 'the boulder is gone' if not r.npc('spyder_boulder') else 'FAILED', flush=True); r.shot('hammer')
        return True
    if t[0] == 'swim':
        w = r.maps[r.r16('map_id')]['w']; h = r.maps[r.r16('map_id')]['h']
        c = [(x, y) for y in range(h) for x in range(w) if r.e.rd(r.sym['col'] + 2 * (y * w + x), 2) & 0x2000]
        random.shuffle(c)
        for x, y in c[:60]:
            if r.path((x, y), True) is None: continue
            r.go(x, y, near=True); r.press('A', after=20); r.answers['next'] = [0]; r.settle()
            if r.r16('g', r.off('swimming')): print('    swimming in', m, flush=True); return True
        return False
    if t[0] in ('look', 'step'):
        x, y, w, h = map_events(m)[1][t[1]][1]
        cells = [(x + i, y + j) for i in range(w) for j in range(h)]
        if t[0] == 'step': cells = [c for c in cells if r.path(c, False) is not None]
        else: cells = [c for c in cells if r.path(c, True) is not None]
        if not cells: return False
        x, y = cells[len(cells) // 2]
        if t[0] == 'look': r.use(x, y)
        else: r.go(x, y); r.settle()
        return True
    for p in next(g for g in gates(m) if (g[0][0], g[0][1:]) == t[1:])[:8]:
        if reach(r, m, p[1], p[2]) is not None and cross(r, p): return True
    return False


def ready(r):
    """Strong, and without techniques that knock out their own user."""
    strong(r); a = r.sym['g'] + r.off('party') + r.off('moves')
    for k in range(4): r.w16(a + 2 * k, DEFS['TECH_RAM'])


def game_keep(r, f):
    """The game itself (not the emulator), so that it can go on in another build."""
    a = r.sym['g']; n = r.off('end')
    f.write_bytes(pickle.dumps((r.map, r.pos, bytes(r.e.rd(a + i) for i in range(n)))))


def game_back(r, f):
    m, (x, y), b = pickle.loads(f.read_bytes())
    a = r.sym['g']
    for i, v in enumerate(b): r.e.wr(a + i, v)
    warp(r, m, x, y, 1)


def frontier(maps, tries):
    """Distance of every known map to the nearest unopened door; doors that were tried count as further away."""
    d = {m: 99 for m in maps}
    out = {m: {p[0] for p in passages(m)} for m in maps}
    for m in maps:
        for t in out[m]:
            if not maps.get(t) and t != 'spyder_test_map': d[m] = min(d[m], 1 + 2 * tries[m, t])
    for _ in range(60):
        for m in maps:
            for t in out[m]:
                if t in d: d[m] = min(d[m], d[t] + 1)
    return d


def main(limit, seed, more):
    t0 = time.time(); random.seed(seed)
    f = story.R / f'work/states/story_{seed}.sav'; k = f.with_suffix('.pickle')
    doors_of = doors()
    if more: r = story.at('battle'); game_back(r, f.with_suffix('.game')); used, maps, best = pickle.loads(k.read_bytes()); best = best or set()
    else: r = story.at('battle'); used, maps, best = Counter(), Counter([r.map]), 0
    r.hurry = r.quick = True; last = set(progress(r)) | (best or set()); bad = 0; n = 0
    tries = Counter(); way = frontier({m: 1 for m in maps if maps[m]}, tries); visits = Counter()
    stay = next((x[5:] for x in sys.argv if x.startswith('--at=')), None)          # begins at this map and insists on it
    if stay: warp(r, stay, *doors_of[stay]); visits[stay] = -10 ** 4 * 12
    while time.time() - t0 < limit:
        m = r.map; n += 1; ready(r); r.lists = 0
        r.answers['next'] = [random.choice((0, 0, 0, 1, 1, 2)) for _ in range(4)]
        l = things(r, m)
        def worth(t):
            u = used[m, t]
            return u + (maps[t[1]] / 10 if t[0] == 'pass' else 0.5 if t[0] == 'step' else 0) + random.random() / 2
        l.sort(key=worth)
        visits[m] += 1
        if stay and m == stay: l.sort(key=lambda t: (t[0] == 'pass', worth(t)) if n < 60 else (0, worth(t)))
        if stay and n > 80: visits[stay] = max(visits[stay], 0); stay = None
        if visits[m] % 12 > 8:                             # enough of this place: towards an unopened door
            go = [t for t in l if t[0] == 'pass']
            go.sort(key=lambda t: (way.get(t[1], 1 + 2 * tries[m, t[1]] - 1) + random.random() * 3))
            l = go + [t for t in l if t[0] != 'pass']
            if go and go[0][1] not in way: tries[m, go[0][1]] += 1
        r.e.save(str(f))
        for t in l:
            used[m, t] += 1
            try:
                if do(r, m, t): break
            except Exception as e:
                bad += 1; print(f'  PROBLEM {m} {t}: {e!r} now in {r.map} {r.pos} party {[(r.mon(i)["id"], r.mon(i)["hp"]) for i in range(6)]}', flush=True); r.shot(f'story_bad_{seed}_{bad}')
                r.e.load(str(f)); r.run(1); used[m, t] += 5
                break
        else:
            print('  nothing to do in', m, r.pos, flush=True); r.shot(f'story_bad_{seed}_none'); break
        if r.map != m:
            if not maps[r.map]: print(f'{int(time.time() - t0)} s: {r.map}', flush=True)
            visits[r.map] = 8 if maps[r.map] > 2 else 0
            maps[r.map] += 1; way = frontier({q: 1 for q in maps if maps[q]}, tries); game_keep(r, f.with_suffix('.game')); k.write_bytes(pickle.dumps((used, maps, last)))
        p = progress(r)
        new = p - last
        if len(new) > 0:
            names = {v: k for k, v in r.w['vars'].items()}; who = list(r.w['npcs'])
            news = [names.get(x[1], x[1]) if x[0] == 'v' else 'beat ' + next((w for w in who if r.w['npcs'][w] == x[1]), '?') for x in new]
            print('   ', m, t[0], map_events(m)[1][t[1]][0] if t[0] in ('look', 'step') else t[1], '->', ', '.join(map(str, news))[:160], flush=True)
            for q in list(used): used[q] *= 0.6                # the world may have changed: try again
        last |= p
    game_keep(r, f.with_suffix('.game')); k.write_bytes(pickle.dumps((used, maps, last)))
    print(f'{n} actions, {len(maps)} maps, {len(last)} facts, {bad} problems; at {r.map} {r.pos}')


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    main(int(a[0]) if a else 600, int(a[1]) if len(a) > 1 else 1, '--continue' in sys.argv)
