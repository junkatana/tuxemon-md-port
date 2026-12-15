"""Forces every event of every map: arranges what its conditions ask for, presses A if needed and plays on until the world is free.

Reports events that never start, that freeze the game or that never end.   usage: test_events.py [map ...]"""
import multiprocessing as mp
import os
import re
import sys
import tempfile
from collections import Counter

import common
import story
from common import map_events
from robot import DEFS

TMP = tempfile.mkdtemp()


def doors():
    to = {'spyder_paper_town': (10, 8)}
    for n in story.Player().names:
        for nm, box, c, acts, *_ in map_events(n)[1]:
            for a in acts:
                m = re.match(r'(?:transition_)?teleport player,(\w+)\.tmx,(\d+),(\d+)', a)
                if m: to.setdefault(m[1], (int(m[2]), int(m[3])))
    return to


def strong(r):
    """A monster that wins every battle."""
    a = r.sym['g'] + r.off('party')
    for k in range(6): r.w16(a + r.off('stat') + 2 * k, 900)
    r.w16(a + r.off('hp'), 900); r.e.wr(a + r.off('level'), 60); r.e.wr(a + r.off('status'), 0)
    r.e.wr(r.sym['g'] + r.off('money') + 2, 60)


def place(r, x, y, d=None):
    c = r.sym['chars']
    r.w16(c + 6, x); r.w16(c + 8, y); r.w16(c + 10, x * 16); r.w16(c + 12, y * 16); r.e.wr(c + 3, 0)
    if d is not None: r.e.wr(c + 2, d)


def arrange(r, conds, behav, box, names):
    """Writes the game state the conditions ask for; returns (press A, walk direction)."""
    g, press, face, m = r.sym['g'], False, None, r.maps[r.r16('map_id')]
    w = r.w
    col = lambda x, y: r.e.rd(r.sym['col'] + 2 * (y * m['w'] + x), 2) if 0 <= x < m['w'] and 0 <= y < m['h'] else 0
    val = lambda s: w['strings'].get(s, 0)
    at = next_to = None; moved = False
    for q in conds:
        neg, (k, *a) = q.startswith('not'), q.split()[1:]
        a = a[0].split(',') if a else []
        if k == 'button_pressed': press = True
        elif k == 'char_at': at = box
        elif k == 'char_moved': at = box; moved = True
        elif k == 'char_facing': face = ['up', 'down', 'left', 'right'].index(a[1])
        elif k == 'char_facing_tile': next_to = (box[0], box[1])
        elif k == 'variable_set':
            for v in ([a[0]] if a else []):
                n, _, x = v.partition(':')
                if n in w['vars']: r.w16(g + r.off('vars') + 2 * w['vars'][n], (val('no') if x == 'yes' else 0) if neg else val(x) if x else 1)
        elif k == 'battle_outcome':
            if a[2] in w['npcs']: r.e.wr(g + r.off('outcome') + w['npcs'][a[2]], 0 if neg else {'won': 1, 'lost': 2, 'draw': 3, 'ran': 4}[a[1]])
        elif k == 'battle_outcome_count' and a[2] in w['npcs']: r.e.wr(g + r.off('wins') + w['npcs'][a[2]], 0 if neg else int(a[3]))
        elif k == 'has_item':
            i = 'ITEM_' + re.sub(r'\W', '_', a[1]).upper()
            if i in DEFS: r.e.wr(g + r.off('bag') + DEFS[i], 0 if neg else 3)
        elif k == 'party_size' and ('less' in a[1] and a[2] == '1') != neg: r.w16(g + r.off('party'), 0)
        elif k in ('has_monster', 'party_size', 'check_party_parameter') and not neg:   # a second monster, of the kind asked for
            a0, n = g + r.off('party'), r.off('size')
            for i in range(n): r.e.wr(a0 + n + i, r.e.rd(a0 + i))
            if k == 'has_monster': r.w16(a0 + n, DEFS['MON_' + re.sub(r'\W', '_', a[1]).upper()])
        elif k == 'time_is': r.w16(g + r.off('clock') + 2, 600 if neg else 1300)
        elif k == 'char_sprite' and not neg: pass
    if behav and behav[0].startswith('talk'):
        n = behav[0].split()[1]; press = True
        p = r.npc(n)
        if p is None: return None
        next_to = p
    if next_to:
        for d, (dx, dy) in enumerate(((0, 1), (0, -1), (1, 0), (-1, 0))):
            x, y = next_to[0] + dx, next_to[1] + dy
            if col(x, y) & 15 and not any(r.npc(n) == (x, y) for n in names) and (face is None or face == d): place(r, x, y, d); break
        else:
            for d, (dx, dy) in enumerate(((0, 2), (0, -2), (2, 0), (-2, 0))):
                if col(next_to[0] + dx, next_to[1] + dy) & 15: place(r, next_to[0] + dx, next_to[1] + dy, d); break
    elif at: place(r, box[0], box[1], 1 if face is None else face)
    return press, moved


def wanted(n, nm, conds):
    only = os.environ.get('ONLY')
    return not only or any(only in c for c in conds) or (n, nm) in common.FIXES or 'ossilis' in nm


def one(args):
    n, pos = args
    out, st = [], Counter()
    for d in (0, 1, 2, 3):
        r = story.at('battle')
        r.w16('tp_map', r.names.index(n)); r.w16('tp_x', pos[0]); r.w16('tp_y', pos[1]); r.w16('tp_dir', d); r.w16('tp_on', 1)
        r.run(110)
        if r.map == n: break
    strong(r)
    try: r.settle()
    except Exception as e: out.append(f'{n}: arrival: {e}'); return n, out, st
    if r.map != n: st['left on arrival'] += 1; return n, out + [f'{n}: leaves on arrival to {r.map}'], st
    f = f'{TMP}/{n}.st'; r.e.save(f)
    for i, (nm, box, conds, acts, *b) in enumerate(map_events(n)[1]):
        if not acts or not wanted(n, nm, conds): continue
        r.e.load(f); r.run(1)
        here = [x for x in r.w['npcs'] if r.npc(x)]
        want = [a.split()[1].split(',') for a in acts if a.startswith('create_npc')]
        for c in conds:                                   # somebody that must not be here yet
            if c.startswith('not char_exists'):
                t = c.split()[2]
                for k in range(1, 20):
                    a = r.sym['chars'] + k * r.CH
                    if t in r.w['npcs'] and r.e.rd(a) and r.e.rd(a + 4, 2) == r.w['npcs'][t]: r.e.wr(a, 0)
        s = arrange(r, conds, b[0] if b else [], box, here)
        if s is None: st['character absent'] += 1; continue
        if s[0]: r.e.buttons = {story.sys.modules['robot'].RY}
        if s[1]: r.w16('just_moved', 1)
        ran = False
        bit = 1 << (i & 31)
        for k in range(16):
            r.run(1)
            if r.e.rd(r.sym['running'] + (i >> 5) * 4, 4) & bit or r.r16('tp_on') or r.map != n or r.r16('in_battle_now'): ran = True
            if k == 3: r.e.buttons = set()
        fc = r.r16('frame_count')
        try: r.lists = 0; r.hurry = True; r.settle(4000)
        except Exception as e:
            a, q = r.r16('frame_count'), 0
            r.run(60)
            frozen = r.r16('frame_count') == a
            out.append(f'{n}: {"FROZEN" if frozen else "no end"} in "{nm}" ({e}) {conds} {acts[:4]}'); st['bad'] += 1
            r.e.shot(str(r.out / f'bad_{n}_{i}.png'))
            if frozen:
                r = story.at('battle'); r.e.load(f); r.run(1)
            continue
        if r.map == n and any(r.npc(a[0]) for a in want if a[0] in r.w['npcs']) or acts[0].startswith(('play_music', 'set_env', 'remove_npc')): ran = True
        st['ran' if ran else 'did not start'] += 1
        if not ran and os.environ.get('VERBOSE'): out.append(f'{n}: did not start "{nm}" {box} {conds} {b}')
    return n, out, st


if __name__ == '__main__':
    story.at('battle')
    to = doors(); tot = Counter()
    jobs = [(n, to[n]) for n in (sys.argv[1:] or story.Player().names) if n in to]
    with mp.Pool(max(2, os.cpu_count() - 2)) as p:
        for n, out, st in p.imap_unordered(one, jobs):
            tot += st
            for o in out: print(o, flush=True)
    print(dict(tot))
