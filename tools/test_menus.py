"""Saving and continuing, PC, shop, capture, level up, learning, evolution, daycare, repellent and recall items."""
import sys

import story
import test_events
from robot import DEFS

R = story.Player
out = []


def check(name, ok, info=''): out.append(ok); print('PASS' if ok else 'FAIL', name, info, flush=True)


def warp(r, m, x, y, d=0):
    r.w16('tp_map', r.names.index(m)); r.w16('tp_x', x); r.w16('tp_y', y); r.w16('tp_dir', d); r.w16('tp_on', 1); r.run(110); r.settle()


def party(r): return [r.mon(i)['id'] for i in range(6) if r.mon(i)['id']]
def money(r): return r.e.rd(r.sym['g'] + r.off('money'), 4)
def set_money(r, v): a = r.sym['g'] + r.off('money'); r.w16(a, v >> 16); r.w16(a, v & 65535, 2)
def bag(r, i, v=None):
    a = r.sym['g'] + r.off('bag') + DEFS[i]
    if v is not None: r.e.wr(a, v)
    return r.e.rd(a)
def text(r): return bool(r.e.rd(r.sym['dlg'] + 14, 2) or r.e.rd(r.sym['dlg'] + 16, 2))
def wait(r, u, n=600):
    for _ in range(n):
        if r.ui == u: return True
        if text(r) and u != 8: r.press('A', 2, 4)
        r.run(1)
    return False
def clone(r, kind=None):
    a, n = r.sym['g'] + r.off('party'), r.off('size')
    for i in range(n): r.e.wr(a + n + i, r.e.rd(a + i))
    r.w16(a + n + 2, 77)
    if kind: r.w16(a + n, DEFS['MON_' + kind])
def pick(r, k):
    """Line k of the list that is open."""
    assert wait(r, 1), 'no list'
    r.run(6)
    for _ in range(k): r.press('D')
    r.press('A', after=20)


def choose_item(r, i):
    """Moves the cursor of the open bag to an item."""
    for _ in range(5):
        n = r.r16('n_list'); l = [r.r16('list', 2 * k) for k in range(n)]
        if DEFS[i] in l: break
        r.press('R', after=12)
    else: raise AssertionError('not in the bag: ' + i)
    cur = next(a for k, a in r.sym.items() if k.startswith('group.')) - 2          # 'cur' comes just before 'group' in memory
    for _ in range(len(l)):
        if r.r16(cur) == l.index(DEFS[i]): break
        r.press('D', after=12)


def saving():
    r = story.at('battle'); set_money(r, 4321)
    r.press('S', after=30); pick(r, 4); r.shot('m_save'); r.settle()
    pos, m, p = r.pos, r.map, r.mon(0)
    for broken in (False, True):
        if broken:                                        # a battery that lost part of the first copy
            mem = r.e.core.retro_get_memory_data; import ctypes as C
            mem.restype = C.c_void_p
            b = (C.c_ubyte * 65536).from_address(mem(0))
            keep = bytes(b[:40])
            for i in range(4, 40): b[i] = 0x55
        r.e.core.retro_reset(); r.run(150); r.press('S', after=40); r.shot(f'm_continue{broken:d}'); r.press('A', after=150); r.settle()
        check('continue' + (' from the second copy' if broken else ''), (r.pos, r.map, r.mon(0), money(r)) == (pos, m, p, 4321), f'{r.map} {r.pos} {money(r)}')


def computer():
    r = story.at('battle'); clone(r, 'RHINCUS')
    warp(r, 'spyder_bedroom', 3, 2, 0); r.face('U'); r.press('A', after=40)
    before = party(r)
    pick(r, 1); wait(r, 5); r.run(10); r.press('D'); r.press('A', after=30)
    if r.ui == 1: r.press('A', after=30)
    n = r.r16('g', r.off('n_box')); a = party(r)
    wait(r, 1); r.shot('m_pc')
    for _ in range(4): r.press('U')
    r.press('A', after=30); r.shot('m_box'); r.press('A', after=40); wait(r, 1)
    check('PC deposit and withdraw', n == 1 and len(a) == len(before) - 1 and party(r) == before and r.r16('g', r.off('n_box')) == 0, f'{before} {a} {party(r)}')
    r.press('B', after=40); r.settle()
    r.shot('m_back')


def shop():
    r = story.at('battle'); set_money(r, 5000)
    warp(r, 'spyder_cotton_scoop', 3, 7, 2)
    r.go(3, 6); r.face('L'); r.press('A', after=40)
    pick(r, 0); assert wait(r, 7); r.run(10); r.shot('m_shop')
    old = {i: bag(r, i) for i in DEFS if i.startswith('ITEM_')}
    r.press('D', after=20); r.press('A', after=10); r.press('U'); r.press('U'); r.shot('m_many'); r.press('A', after=20)
    got = {i: bag(r, i) - v for i, v in old.items() if bag(r, i) != v}; m = money(r)
    check('buy three', list(got.values()) == [3] and m < 5000, f'{got} {m}')
    wait(r, 7); r.press('B', after=20); pick(r, 1); wait(r, 6); r.run(10); r.shot('m_sell')
    name = next(iter(got))
    choose_item(r, name); r.shot('m_sell'); r.press('A', after=12); r.press('A', after=20); r.shot('m_sold')
    check('sell', money(r) > m, f'{money(r)}')
    for _ in range(8):
        if not r.ui: break
        r.press('B', after=30)
    r.settle(); check('leave the shop', r.map == 'spyder_cotton_scoop' and not r.ui)


def meet(r):
    warp(r, 'spyder_route1', 24, 13, 1)
    for k in range(400):
        r.walk('LR'[k // 4 & 1])
        if r.r16('in_battle_now'): break
        if text(r): r.settle()
    assert wait(r, 3, 1500), 'no wild monster'
    r.run(10)


def capture():
    r = story.at('battle'); bag(r, 'ITEM_TUXEBALL', 40); bag(r, 'ITEM_POTION', 2); n = len(party(r))
    meet(r); r.shot('m_wild')
    for t in range(30):
        if not wait(r, 3, 2500): break
        r.run(4); r.press('U', after=4); r.press('L', after=4); r.press('R', after=6); r.press('A', after=30)   # bag
        assert wait(r, 6); r.run(6)
        if not t: r.shot('m_battle_bag')
        choose_item(r, 'ITEM_TUXEBALL'); r.press('A', after=90); r.shot('m_ball')
        while r.r16('in_battle_now') and r.ui != 3:
            if r.ui in (5, 6): r.press('B', after=20)
            elif r.ui or text(r): r.press('A', 2, 4)
            r.run(2)
        if not r.r16('in_battle_now'): break
    r.settle()
    check('capture', len(party(r)) == n + 1, f'{party(r)} with {40 - bag(r, "ITEM_TUXEBALL")} balls')
    r.press('S', after=30); pick(r, 0); wait(r, 5); r.run(10); r.shot('m_party')


def evolution():
    import re
    s = (story.R / 'src/monster.c').read_text()
    r = story.at('battle'); p = r.mon(0)
    import json, yaml  # noqa
    from common import db
    names = {v: k[4:].lower() for k, v in DEFS.items() if k.startswith('MON_')}
    slug = names[p['id']]
    ev = db('monster')[slug].get('evolutions') or []
    lv = next((e['at_level'] for e in ev if e.get('at_level')), 0)
    print('  ', slug, ev)
    a = r.sym['g'] + r.off('party')
    n = lv - 1
    r.e.wr(a + r.off('level'), n)
    for k in range(6): r.w16(a + r.off('stat') + 2 * k, 400)
    r.w16(a + r.off('hp'), 400)
    e = next(int(m[1]) if m else 1 for m in [re.search(r'exp_for.*?\*\s*(\d+)', s)])
    v = lv ** 3 - 1                                       # almost there
    r.w16(a + r.off('exp'), v >> 16); r.w16(a + r.off('exp'), v & 65535, 2)
    meet(r)
    ids, shots = set(), 0
    for _ in range(4000):
        if r.ui == 1 and not shots: r.shot('m_learn'); shots = 1
        done = r.step(); r.run(4)
        if r.mon(0)['id'] != p['id'] and shots < 2: r.shot('m_evolve'); shots = 2
        if done and not r.r16('in_battle_now'): break
    r.settle()
    q = r.mon(0); check('level up and evolution', q['level'] >= lv and q['id'] != p['id'], f'{slug} -> {names[q["id"]]} {q}')
    r.shot('m_evolved')


def daycare():
    door = test_events.doors()['spyder_paper_daycare']    # (one emulator at a time)
    r = story.at('battle'); clone(r, 'RHINCUS')
    for v in ('seentimber', 'introducedaycare'): r.w16(r.sym['g'] + r.off('vars') + 2 * r.w['vars'][v], r.w['strings']['yes'])
    warp(r, 'spyder_paper_daycare', *door, 0)
    p = party(r); n = 'spyder_grannypiper'
    r.go(*r.npc(n), near=True); r.press('A', after=20)
    while r.ui != 1: r.step(); r.run(4)
    r.run(20); r.shot('m_daycare')
    while True:                                           # the questions before the daycare itself
        r.press('A', after=40)
        if r.ui == 5 or party(r) != p: break
        if text(r): r.press('A', 2, 4)
    r.press('D'); r.press('A', after=30)
    if r.ui == 1: r.press('A', after=30)
    check('daycare keeps', len(party(r)) == len(p) - 1, party(r))
    wait(r, 1); r.press('D'); r.press('A', after=30); r.press('A', after=30)
    for _ in range(12):
        if len(party(r)) == len(p): break
        if r.ui == 1 or text(r): r.press('A', after=20)
        r.run(10)
    check('daycare returns', party(r) == p, party(r))


def items():
    r = story.at('battle'); bag(r, 'ITEM_REPELLENT', 1); bag(r, 'ITEM_POTION', 1)
    for i in DEFS:
        if i.startswith('ITEM_') and i not in ('ITEM_REPELLENT', 'ITEM_POTION'): bag(r, i, 0)
    a = r.sym['g'] + r.off('party'); r.w16(a + r.off('hp'), 5)
    for k in range(2):
        r.press('S', after=30); wait(r, 1); r.press('U' if k else 'D', after=5) if not k else None; r.press('A', after=30); wait(r, 6); r.run(8)
        for g in range(5):
            r.press('A', after=12)
            if r.ui != 6: break
            r.press('R', after=12)
        if not k: r.shot('m_use')
        for _ in range(10): 
            if r.ui or text(r): r.press('A', after=20)
            if not r.ui and not text(r): break
            if bag(r, 'ITEM_POTION') + bag(r, 'ITEM_REPELLENT') == 1 - k: break
        for _ in range(10):
            if text(r): r.press('A', after=10)
            elif r.ui: r.press('B', after=20)
        r.settle()
    check('potion and repellent', bag(r, 'ITEM_POTION') == 0 and bag(r, 'ITEM_REPELLENT') == 0 and r.mon(0)['hp'] > 5, f"{bag(r, 'ITEM_POTION')} {bag(r, 'ITEM_REPELLENT')} hp {r.mon(0)['hp']}")


if __name__ == '__main__':
    import traceback
    for f in (saving, computer, shop, capture, evolution, daycare, items):
        if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]: continue
        try: f()
        except Exception: traceback.print_exc(); check(f.__name__, False, 'stopped')
    print(sum(out), 'of', len(out))
