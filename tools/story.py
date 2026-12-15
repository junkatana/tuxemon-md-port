"""Plays the campaign with the robot, chapter by chapter; each chapter leaves a state in work/states for this exact ROM."""
import hashlib
import sys

from robot import R, Player

CHAPTERS = []


def chapter(f): CHAPTERS.append(f); return f


@chapter
def home(r):
    r.start(2); r.answers['next'] = [1]
    r.settle()
    r.go(7, 2); r.settle()
    r.talk_to('spyder_papertown_mom')
    r.leave(4, 6, 'D')


@chapter
def first(r):
    r.go(25, 13); r.settle()


@chapter
def rival(r):
    r.go(22, 9, True); r.press('A', after=20)
    while r.ui != 3: r.step(); r.run(4)


@chapter
def battle(r):
    while r.r16('in_battle_now'): r.step(); r.run(4)
    r.settle()


def at(name, fresh=False):
    """The robot standing at the end of a chapter."""
    h = hashlib.md5((R / 'tuxemon.bin').read_bytes()).hexdigest()[:8]
    d = R / 'work/states'; d.mkdir(parents=True, exist_ok=True)
    for p in d.glob('*.st'):
        if not p.name.startswith(h): p.unlink()
    r = Player()
    i = [f.__name__ for f in CHAPTERS].index(name)
    k = i
    while k >= 0 and (fresh or not (d / f'{h}_{CHAPTERS[k].__name__}.st').exists()): k -= 1
    if k >= 0: r.e.load(str(d / f'{h}_{CHAPTERS[k].__name__}.st')); r.run(1)
    for f in CHAPTERS[k + 1:i + 1]: f(r); r.e.save(str(d / f'{h}_{f.__name__}.st'))
    return r


if __name__ == '__main__': r = at(sys.argv[1]); print(r.map, r.pos, r.mon(0))
