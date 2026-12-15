"""Drives the game in the emulator for the tests: presses buttons, reads the game's memory through the symbol table."""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mdtest import RA, RB, RDOWN, RLEFT, RRIGHT, RSTART, RUP, RY, Emu  # noqa

KEY = dict(U=RUP, D=RDOWN, L=RLEFT, R=RRIGHT, S=RSTART, A=RY, B=RB, C=RA)
if 'blastem' in os.environ.get('MDCORE', ''): KEY.update(A=RB, B=RA, C=11)          # that core numbers them differently

R = Path(__file__).resolve().parent.parent
NM = Path.home() / '.retrostudio/toolkit/marsdev/mars/m68k-elf/bin/m68k-elf-nm'
DEFS = {}
for f in ('world.h', 'battle.h'):
    for m in re.finditer(r'#define (\w+) (\d+)$', (R / 'build/gen' / f).read_text(), re.M): DEFS[m[1]] = int(m[2])


class Robot:
    def __init__(self, rom=R / 'tuxemon.bin', out=R / 'work'):
        self.e = Emu(str(rom)); self.out = Path(out); self.shots = []
        self.sym = {}
        for l in subprocess.run([str(NM), str(R / 'build/tuxemon.elf')], capture_output=True, text=True).stdout.split('\n'):
            p = l.split()
            if len(p) == 3: self.sym[p[2]] = int(p[0], 16) & 0xFFFFFF

    def run(self, n=1): self.e.run(n)

    def press(self, b, hold=3, after=10):
        self.e.buttons = {KEY[c] for c in b}; self.e.run(hold); self.e.buttons = set(); self.e.run(after)

    def hold(self, b, n): self.e.buttons = {KEY[c] for c in b}; self.e.run(n); self.e.buttons = set()

    def r16(self, name, off=0):
        a = self.sym[name] + off if isinstance(name, str) else name + off
        return self.e.rd(a, 2)

    def w16(self, name, v, off=0):
        a = self.sym[name] + off if isinstance(name, str) else name + off
        self.e.wr(a, v >> 8 & 255); self.e.wr(a + 1, v & 255)

    def shot(self, name): self.e.shot(str(self.out / f'{name}.png'))
    def keep(self): self.shots.append(self.e.rgb().copy())

    def sheet(self, name, cols=3):
        import numpy as np
        from PIL import Image
        s = self.shots
        w, h = 320, 224
        o = Image.new('RGB', (w * cols, h * -(-len(s) // cols)))
        for i, a in enumerate(s): o.paste(Image.fromarray(np.asarray(a)).crop((0, 0, w, h)), (i % cols * w, i // cols * h))
        o.save(self.out / f'{name}.png'); self.shots = []


class Player(Robot):
    """Walks, talks and fights like a person would."""
    CH = 86

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        sys.path.insert(0, str(R / 'tools'))
        import pickle
        from common import map_names
        self.names = map_names()
        self.maps = pickle.loads((R / 'build/maps.pickle').read_bytes())
        self.w = pickle.load(open(R / 'build/world.pickle', 'rb'))
        self.answers = {}; self.lists = 0; self.hurry = self.quick = False
        self.log = []
        self.talk = None

    # ---- state
    @property
    def map(self): return self.names[self.r16('map_id')]
    @property
    def ui(self): return self.r16('ui_state')
    @property
    def pos(self): return self.s16('chars', 6), self.s16('chars', 8)
    def s16(self, *a): v = self.r16(*a); return v - 65536 if v > 32767 else v
    def var(self, n): v = self.r16('g', self.off('vars') + 2 * self.w['vars'][n]); s = list(self.w['strings']); return None if not v else s[v - 1] if v < 0x4000 else (v & 0x3FFF) - 0x2000 if v < 0x8000 else f'monster {v & 0x7FFF}'
    def npc(self, n):
        i = self.w['npcs'][n]
        for k in range(1, 20):
            a = self.sym['chars'] + k * self.CH
            if self.e.rd(a) and self.e.rd(a + 4, 2) == i: return self.s16(a + 6), self.s16(a + 8)

    def off(self, field):
        if not hasattr(self, '_off'):
            src = '#include "game.h"\n#undef offsetof\n#define offsetof(a,b) __builtin_offsetof(a,b)\n' + '\n'.join(f'const unsigned short o_{f}=offsetof(Game,{f});' for f in 'look env vars bag party money outcome clock song n_box box wins trackers seen swimming'.split()) + '\n'.join(f'const unsigned short m_{f}=offsetof(Mon,{f});' for f in 'hp level stat moves exp status'.split()) + 'const unsigned short m_size=sizeof(Mon);const unsigned short o_end=sizeof(Game);'
            t = R / 'build/off.c'; t.write_text(src)
            cc = str(NM).replace('-nm', '-gcc')
            o = subprocess.run([cc, '-m68000', '-ffreestanding', '-DSGDK_GCC', '-I' + str(R / 'build/gen'), '-I' + str(R / 'src'), '-I/opt/sgdk/inc', '-I/opt/sgdk/res', '-S', '-o', '-', str(t)], capture_output=True, text=True, check=True).stdout
            self._off = {m[1]: int(m[2]) for m in re.finditer(r'(\w+):\s+\.word\s+(\d+)', o)}
        return self._off.get('o_' + field, self._off.get('m_' + field))

    def mon(self, i, base='g'):
        a = self.sym[base] + (self.off('party') if base == 'g' else 0) + i * self.off('size')
        return dict(id=self.e.rd(a, 2), hp=self.e.rd(a + self.off('hp'), 2), level=self.e.rd(a + self.off('level')), moves=[self.e.rd(a + self.off('moves') + 2 * k, 2) for k in range(4)], max=self.e.rd(a + self.off('stat') + 4, 2))

    def dead(self): return self.e.rd(self.sym['frame_count'], 2)

    # ---- dealing with whatever is on the screen; returns True when the world is free
    def step(self):
        u = self.ui
        if u == 1:
            a = self.answers.get('next', [])
            k = a.pop(0) if a else 0
            for _ in range(k): self.press('D')
            self.lists += 1
            if self.lists > 4 and self.hurry: self.press('U')    # the last line usually leaves the menu
            self.press('A'); return False
        if u == 2: self.press('S'); return False
        if u == 3:                                # battle: fight
            if self.quick:
                for k in range(6):
                    if self.mon(k, 'foe')['hp'] > 1: self.w16(self.sym['foe'] + k * self.off('size') + self.off('hp'), 1)
            self.press('U', after=3); self.press('L', after=3); self.press('A'); return False
        if u == 4:
            import random
            for b in random.choice(['UL', 'UR', 'DL', 'DR']): self.press(b, after=4)
            self.press('A'); return False
        if u == 5: self.press('D'); self.press('A'); return False
        if u in (6, 7): self.press('B'); return False
        if u == 8: self.press('A'); return False
        if self.e.rd(self.sym['dlg'] + 14, 2) or self.e.rd(self.sym['dlg'] + 16, 2) : self.press('A', 2, 4); return False
        return True

    def settle(self, limit=6000):
        """Plays on until nothing happens by itself."""
        free = calm = 0
        start = self.e.frame
        while free < 12:
            if self.step() and not self.r16('controls_locked') and not self.r16('tp_on') and not self.e.rd(self.sym['chars'] + 3): calm += 1; free = free + 1 if not self.busy() or calm > 250 else 0
            else: free = calm = 0
            self.run(2)
            if self.e.frame - start > limit * 2: raise RuntimeError(f'stuck in {self.map} at {self.pos} ui {self.ui}')

    def busy(self): return any(self.e.rd(self.sym['ctx'] + k * 12 + self.ctx_on, 1) for k in range(16)) or bool(self.e.rd(self.sym['chars'] + 3)) or bool(self.r16('tp_on'))
    ctx_on = 11

    def path(self, goal, near):
        """Steps to a cell (or beside it). A swimmer stays in the water when that is possible."""
        return (self._path(goal, near, True) if self.r16('g', self.off('swimming')) else None) or self._path(goal, near, False)

    def _path(self, goal, near, wet):
        m = self.maps[self.r16('map_id')]; w, h = m['w'], m['h']
        col = [self.e.rd(self.sym['col'] + 2 * i, 2) for i in range(w * h)]
        D = [(0, -1, 'U'), (0, 1, 'D'), (-1, 0, 'L'), (1, 0, 'R')]
        block = set()
        for k in range(1, 20):
            a = self.sym['chars'] + k * self.CH
            if self.e.rd(a): block.add((self.s16(a + 6), self.s16(a + 8)))
        from collections import deque
        s = self.pos; prev = {s: None}; q = deque([s]); swim = self.r16('g', self.off('swimming'))
        warps = getattr(self, 'avoid', set())
        while q:
            c = q.popleft()
            if c == goal or (near and abs(c[0] - goal[0]) + abs(c[1] - goal[1]) == 1):
                if near and c != goal:
                    pass
                r = []
                while prev[c]: p, d = prev[c]; r.append((d, c)); c = p
                return r[::-1]
            for d, (dx, dy, n) in enumerate(D):
                t = c[0] + dx, c[1] + dy
                if t in prev or not (0 <= t[0] < w and 0 <= t[1] < h) or t in block or (t in warps and t != goal): continue
                a, b = col[c[1] * w + c[0]], col[t[1] * w + t[0]]
                if not a >> (4 + d) & 1 or not b >> d & 1 or (b & 0x2000 and not swim) or (wet and not b & 0x2000 and t != goal): continue
                prev[t] = (c, n); q.append(t)
        return None

    def go(self, x, y, near=False, tries=400):
        m = self.map
        from common import map_events
        self.avoid = {(b[0] + i, b[1] + j) for nm, b, c, a, *_ in map_events(m)[1] if any('teleport' in q for q in a) and any('char_at' in q for q in c) for i in range(b[2]) for j in range(b[3])}
        for _ in range(tries):
            self.settle()
            if self.map != m: return True
            if self.pos == (x, y) and not near: return True
            p = self.path((x, y), near)
            if p is None:
                self.run(30); continue
            if not p: break
            self.walk(p[0][0])
        else: raise RuntimeError(f'cannot reach {x},{y} in {m} from {self.pos}')
        dx, dy = x - self.pos[0], y - self.pos[1]
        d = 'U' if dy < 0 else 'D' if dy > 0 else 'L' if dx < 0 else 'R'
        self.face(d)
        return True

    def walk(self, d):
        s = self.pos
        self.e.buttons = {KEY[d], KEY['B']}
        for _ in range(40):
            self.run(1)
            if self.pos != s: break
        self.e.buttons = set()
        for _ in range(40):
            if not self.e.rd(self.sym['chars'] + 3): break
            self.run(1)
        self.run(2)

    def face(self, d):
        for _ in range(5):
            if self.e.rd(self.sym['chars'] + 2) == 'UDLR'.index(d): return
            self.press(d, 2, 4)

    def use(self, x, y): self.go(x, y, True); self.press('A'); self.settle()
    def talk_to(self, n):
        for _ in range(30):
            self.go(*self.npc(n), near=True)
            p, q = self.npc(n), self.pos
            if abs(p[0] - q[0]) + abs(p[1] - q[1]) == 1: self.press('A'); self.settle(); return
    def leave(self, x, y, d):
        """Steps on a passage, pressing d at the end when the passage asks for it."""
        m = self.map
        self.go(x, y)
        for _ in range(60):
            if self.map != m: break
            self.hold(d, 4); self.run(6)
            if self.map == m and not self.r16('tp_on') and (self.ui or self.e.rd(self.sym['dlg'] + 14, 2)): self.settle()
        assert self.map != m, f'passage {x},{y} of {m} did not open'
        self.settle()

    def start(self, look=0, language=int(os.environ.get('LANGUAGE_', 0))):
        """A new game on an empty cartridge: language (LANGUAGE_=1 plays in Portuguese), title, new game, appearance."""
        self.run(120)
        for _ in range(language): self.press('D', after=10)
        self.press('A', after=120); self.press('S', after=30); self.press('A', after=70)
        for _ in range(look): self.press('R', after=30)
        self.press('A', after=160)
