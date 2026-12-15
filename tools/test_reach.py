"""Without the emulator: from each way in of each map, which doors can never be reached? (people count as obstacles only where they always stand)"""
import pickle
import re
from pathlib import Path

from common import map_events, map_names
from test_walk import passages

R = Path(__file__).resolve().parent.parent
D = [(0, -1), (0, 1), (-1, 0), (1, 0)]
names = map_names(); maps = pickle.loads((R / 'build/maps.pickle').read_bytes())
ways = {n: set() for n in names}
for n in names:
    for nm, box, c, acts, *_ in map_events(n)[1]:
        for a in acts:
            m = re.match(r'(?:transition_)?teleport player,(\w+)\.tmx,(\d+),(\d+)', a)
            if m and m[1] in ways: ways[m[1]].add((int(m[2]), int(m[3])))


def flood(m, s, swim):
    w, h, col = m['w'], m['h'], m['col']
    at = lambda x, y: int(col[y][x]) if hasattr(col[0], '__len__') else int(col[y * w + x])
    seen, q = {s}, [s]
    while q:
        x, y = q.pop(); a = at(x, y)
        for d, (dx, dy) in enumerate(D):
            t = x + dx, y + dy
            if t in seen or not (0 <= t[0] < w and 0 <= t[1] < h): continue
            b = at(*t)
            if a >> (4 + d) & 1 and b >> d & 1 and (swim or not b & 0x2000): seen.add(t); q.append(t)
    return seen


for n, m in zip(names, maps):
    doors = passages(n)
    if not doors: print(n, 'has no way out by walking'); continue
    for s in sorted(ways[n]):
        f = flood(m, s, True)
        if not any((x, y) in f for _, x, y, _ in doors): print(f'{n}: whoever arrives at {s} reaches no door ({len(f)} cells)')
    never = {to for to, x, y, _ in doors} - {to for to, x, y, _ in doors for s in ways[n] if (x, y) in flood(m, s, True)}
    if never: print(f'{n}: doors never reached: {sorted(never)}')
