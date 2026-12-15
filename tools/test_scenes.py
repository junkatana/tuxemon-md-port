"""Pictures of a battle in every scene (work/scenes.png)."""
import pickle

from PIL import Image

import story
from robot import R

env = pickle.load(open(R / 'build/world.pickle', 'rb'))['env']
r = story.at('first'); f = str(R / 'work/states/scenes.sav'); r.e.save(f)
sheet = Image.new('RGB', (320 * 2, 224 * ((len(env) + 1) // 2)))
for k, n in enumerate(env):
    r.e.load(f); r.run(1)
    r.go(22, 9, True); r.press('A', after=20)
    while not r.r16('in_battle_now'): r.w16('g', k, r.off('env')); r.step(); r.run(2)
    for _ in range(12): r.run(60); r.press('A', after=10)
    r.run(60); r.shot(f'scene_{n}')
    sheet.paste(Image.open(R / f'work/scene_{n}.png').convert('RGB').resize((320, 224)), (k % 2 * 320, k // 2 * 224))
sheet.save(R / 'work/scenes.png')
