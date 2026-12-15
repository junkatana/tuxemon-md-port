"""Pictures of every appearance of the player: the choice, the world and the beginning of a battle (work/looks.png)."""
from PIL import Image

import story
from robot import DEFS, R

r = story.at('first'); f = str(R / 'work/states/looks.sav'); r.e.save(f); n = 6
sheet = Image.new('RGB', (320 * 3, 224 * 2))
for k in range(n):
    r.e.load(f); r.run(1)
    r.w16('g', k, r.off('look')); r.go(22, 9, True); r.press('A', after=20)
    while not r.r16('in_battle_now'): r.step(); r.run(2)
    r.run(120); r.shot(f'look{k}')                        # both trainers have arrived, nobody has spoken to the end
    sheet.paste(Image.open(R / f'work/look{k}.png').convert('RGB').resize((320, 224)), (k % 3 * 320, k // 3 * 224))
sheet.save(R / 'work/looks.png')
