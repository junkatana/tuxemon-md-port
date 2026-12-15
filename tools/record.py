"""Records a gameplay video: the robot plays the beginning of the campaign, fights wild monsters and visits places of the
end of the story. Writes work/video/raw.mp4 (picture and sound, 60 fps) and work/video/marks.json (what happens when).

usage: python3 tools/record.py LANGUAGE [MAP...]     LANGUAGE 0 English, 1 Portuguese; a wild battle in each MAP at the end"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gfx  # noqa: E402
import story  # noqa: E402
from robot import Player  # noqa: E402
from test_menus import warp  # noqa: E402
from test_story import game_back  # noqa: E402

OUT = story.R / 'work/video'


class Recorder:
    def __init__(self, r):
        self.r, self.marks, self.n = r, [], 0
        h, w = 224, 320
        OUT.mkdir(parents=True, exist_ok=True)
        self.p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', '60',
                                   '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv444p', str(OUT / 'video.mkv')],
                                  stdin=subprocess.PIPE)
        e = r.e; run = e.run; e.audio.clear()
        shown = np.zeros(256, np.uint8)          # the test emulator's colour levels -> those of the console (and BlastEm), gfx.LV
        for levels in ((0, 32, 65, 98, 139, 172, 205, 238), (0, 32, 68, 101, 137, 170, 206, 238)):
            for i, c in enumerate(levels): shown[c] = gfx.LV[i]
        def rec(k=1):
            for _ in range(k):
                run(1); a = shown[e.rgb()]
                if a.shape != (224, 320, 3): b = np.zeros((224, 320, 3), np.uint8); b[:a.shape[0], :a.shape[1]] = a[:224, :320]; a = b
                self.p.stdin.write(a.tobytes()); self.n += 1
        e.run = rec

    def mark(self, what): self.marks.append((self.n, what)); print(f'{self.n / 60:6.1f} s  {what}', flush=True)

    def close(self):
        self.p.stdin.close(); self.p.wait()
        self.r.e.write_wav(OUT / 'sound.wav')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', OUT / 'video.mkv', '-i', OUT / 'sound.wav', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                        OUT / 'raw.mkv'], check=True)
        (OUT / 'marks.json').write_text(json.dumps(self.marks))


def pace(r, v):
    """Battles at a pace a viewer can follow, and a mark when one starts or ends."""
    step = r.step; v.fights = 0; v.fighting = False
    def slow():
        now = bool(r.r16('in_battle_now'))
        if now != v.fighting:
            v.fighting = now; v.mark('battle' if now else 'battle over')
            if not now: v.fights += 1; heal(r)
        if now: r.run(22)
        return step()
    r.step = slow


def doors(r):
    """Where the player arrives in each map (as test_events.doors, without a second emulator)."""
    import re
    from common import map_events
    to = {'spyder_paper_town': (10, 8)}
    for n in r.names:
        for nm, box, c, acts, *_ in map_events(n)[1]:
            for a in acts:
                m = re.match(r'(?:transition_)?teleport player,(\w+)\.tmx,(\d+),(\d+)', a)
                if m: to.setdefault(m[1], (int(m[2]), int(m[3])))
    return to


def heal(r):
    a = r.sym['g'] + r.off('party')
    for i in range(6):
        b = a + i * r.off('size')
        if r.e.rd(b, 2): r.w16(b + r.off('hp'), r.e.rd(b + r.off('stat') + 4, 2)); r.e.wr(b + r.off('status'), 0)


def sturdy(r):
    """The first monster hits harder and takes less, without changing its level or its health."""
    a = r.sym['g'] + r.off('party')
    for k in (0, 1, 3, 4, 5): r.w16(a + r.off('stat') + 2 * k, max(r.e.rd(a + r.off('stat') + 2 * k, 2), 120))
    heal(r)


def wild(r, v, m, fights=1, tries=600):
    """Walks in the tall grass of map m until a wild monster appears, and fights it."""
    from common import map_events
    if r.map != m: warp(r, m, *doors(r)[m])
    v.mark(f'grass {m}')
    cells = [(x + i, y + j) for n, (x, y, w, h), c, acts, *_ in map_events(m)[1] if any('random_encounter' in q for q in acts)
             for i in range(w) for j in range(h)]
    cells = [c for c in cells if r.path(c, False) is not None]
    if not cells: v.mark(f'no grass to reach in {m}'); return False
    import random
    random.seed(len(m)); goal = v.fights + fights
    for _ in range(tries):
        c = random.choice(cells)
        try: r.go(*c, tries=60)
        except RuntimeError: continue
        r.settle()
        if v.fights >= goal: return True
    return False


def main(language):
    r = Player(); r.e.run(1); v = Recorder(r)
    v.mark('title')
    r.run(120)                                  # language, then the moving title for a while, then a new game
    for _ in range(language): r.press('D', after=10)
    r.press('A', after=600); r.press('S', after=40); r.press('A', after=70)
    for _ in range(2): r.press('R', after=30)
    r.press('A', after=160); r.answers['next'] = [1]; r.settle()
    v.mark('home'); r.go(7, 2); r.settle(); r.talk_to('spyder_papertown_mom'); r.leave(4, 6, 'D')
    v.mark('town'); story.first(r)
    pace(r, v)
    v.mark('rival'); r.go(22, 9, True); r.press('A', after=20)
    while not r.r16('in_battle_now'): r.step(); r.run(4)
    sturdy(r); r.settle()
    sturdy(r); wild(r, v, 'spyder_route1')
    game_back(r, story.R / 'work/states/finished.game'); v.mark(f'late game {r.map}')
    try:
        for m in sys.argv[2:]: sturdy(r); wild(r, v, m)
    finally: v.close()


if __name__ == '__main__': main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
