"""Explores the world on foot from the first town: every passage that can be reached is used, every character is spoken to."""
import re
import sys
import time
from collections import deque

import story
from common import map_events
from test_events import strong

FACE = dict(up='U', down='D', left='L', right='R')


def passages(m):
    out = []
    for nm, box, c, acts, *_ in map_events(m)[1]:
        to = next((re.match(r'(?:transition_)?teleport player,(\w+)\.tmx', a) for a in acts if 'teleport player' in a and 'set_teleport' not in a), None)
        if not to or not any('char_at' in q for q in c): continue
        face = next((q.split(',')[1] for q in c if q.startswith('is char_facing ')), None)
        for i in range(box[2]):
            for j in range(box[3]): out.append((to[1], box[0] + i, box[1] + j, FACE.get(face)))
    return out


def reach(r, m, x, y):
    r.avoid = {(a, b) for _, a, b, _ in passages(m)}
    return r.path((x, y), False)


def cross(r, p):
    """Goes through one passage; True when the map changed."""
    m = r.map; to, x, y, d = p
    if reach(r, m, x, y) is None: return False
    for _ in range(3):
        strong(r)
        try: r.go(x, y, tries=150)
        except RuntimeError: return False
        if r.map != m: return True
        if d:
            for _ in range(8):
                r.hold(d, 4); r.run(8)
                if r.map != m or r.r16('tp_on'): break
                if r.ui or r.e.rd(r.sym['dlg'] + 14, 2): r.settle()
        r.run(60); r.settle()
        if r.map != m: return True
    return False


def main(limit):
    t0 = time.time()
    r = story.at('battle'); r.hurry = True
    d = story.R / 'work/states'; seen = {r.map}; links = {}
    f = str(d / 'walk_0.st'); strong(r); r.e.save(f)
    q = deque([(r.map, f)]); n = 0; talked = 0
    while q and time.time() - t0 < limit:
        m, f = q.popleft()
        r.e.load(f); r.run(2); r.lists = 0
        for who in [k for k in r.w['npcs'] if r.npc(k)]:       # conversations, trainers included
            if r.map != m: break
            if not r.npc(who): continue
            r.avoid = {(a, b) for _, a, b, _ in passages(m)}
            if not r.path(r.npc(who), True): continue
            strong(r); r.lists = 0
            try: r.talk_to(who); talked += 1
            except (RuntimeError, TypeError, AssertionError) as e: print(f'  {m}: talking to {who}: {e}', flush=True); r.shot(f'walk_{m}'); r.e.load(f); r.run(2)
        if r.map != m: r.e.load(f); r.run(2)
        g = str(d / f'walk_{m}.st'); r.e.save(g)
        tried = set(); opened = []
        for p in passages(m):
            if p[0] in tried: continue
            r.e.load(g); r.run(2); r.lists = 0
            try: ok = cross(r, p)
            except Exception as e: print(f'  {m} -> {p[0]}: {e}', flush=True); r.shot(f'walk_{m}_{p[0]}'); ok = False
            if not ok: continue
            tried.add(p[0]); opened.append(r.map)
            if r.map not in seen:
                seen.add(r.map); n += 1; h = str(d / f'walk_{n}.st'); r.e.save(h); q.append((r.map, h))
        shut = sorted({p[0] for p in passages(m)} - tried)
        print(f'{m}: goes to {sorted(set(opened))}' + (f', not yet to {shut}' if shut else ''), flush=True)
    print(len(seen), 'maps on foot,', talked, 'conversations,', len(q), 'still to explore')


if __name__ == '__main__': main(int(sys.argv[1]) if len(sys.argv) > 1 else 1500)
