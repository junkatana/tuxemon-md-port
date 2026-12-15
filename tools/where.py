"""Shows where a story robot is and what it can do there.   usage: where.py SEED"""
import shutil
import sys

import test_story as t
from robot import R, Player

f = '/tmp/where.sav' if len(sys.argv) < 3 else sys.argv[2]
shutil.copy(R / f'work/states/story_{sys.argv[1]}.sav', f)
r = Player(); r.e.load(f); r.run(2); r.hurry = r.quick = True
print(r.map, r.pos, 'ui', r.ui, 'locked', r.r16('controls_locked'), r.mon(0)); r.shot('now')
for q in t.things(r, r.map):
    r.lists = 0
    try: ok = t.do(r, r.map, q)
    except Exception as e: ok = repr(e)
    print(q, ok, r.map, r.pos, flush=True); r.e.load(f); r.run(2)
