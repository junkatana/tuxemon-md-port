"""Visits every map: checks for crashes, lost frames and characters without video memory; saves one picture of each in work/maps."""
import re
import sys

import story
from common import map_events

r = story.at('battle')
out = r.out / 'maps'; out.mkdir(exist_ok=True)
to = {r.map: (10, 8)}
for n in r.names:
    for nm, box, c, acts, *_ in map_events(n)[1]:
        for a in acts:
            m = re.match(r'(?:transition_)?teleport player,(\w+)\.tmx,(\d+),(\d+)', a)
            if m: to.setdefault(m[1], (int(m[2]), int(m[3])))
only = sys.argv[1:]
for i, n in enumerate(r.names):
    if n not in to or (only and n not in only): 
        if n not in to: print('no way in:', n)
        continue
    for d in (0, 1, 2, 3):
        st = story.at('battle')
        st.w16('tp_map', i); st.w16('tp_x', to[n][0]); st.w16('tp_y', to[n][1]); st.w16('tp_dir', d); st.w16('tp_on', 1)
        st.run(110)
        if st.map == n: break
    a = st.r16('frame_count'); e = st.e.frame
    st.run(240)
    lost = 240 - (st.r16('frame_count') - a & 0xFFFF)
    ch = [k for k in range(20) if st.e.rd(st.sym['chars'] + k * st.CH)]
    bad = [k for k in ch if not st.e.rd(st.sym['chars'] + k * st.CH + 14, 2)]
    ok = st.map == n
    st.e.shot(str(out / f'{n}.png'))
    if lost > 4 or bad or not ok: print(f'{n}: lost {lost} of 240 frames, {len(ch)} characters, {len(bad)} without tiles, {"" if ok else "map is " + st.map}')
print('done', len(to))
