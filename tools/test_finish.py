"""Plays the last part of the story in order, from a game kept by test_story.py that has seen Candy Town.   usage: test_finish.py SEED
Inside the maps everything is done on foot; only the long ways between the stages are skipped."""
import sys

import story
from common import map_events
from robot import DEFS
from test_events import doors
from test_menus import bag, warp
from test_story import do, game_back, game_keep, gates, ready

S = 'spyder_'


def event(m, name): return next(i for i, e in enumerate(map_events(S + m)[1]) if e[0] == name)


def main(seed):
    d = doors(); r = story.at('battle'); bad = 0         # the doors first: one emulator at a time
    f = story.R / f'work/states/story_{seed}.game'
    game_back(r, f); r.hurry = r.quick = True; ready(r)

    def at(m, *xy): warp(r, S + m, *(xy or d[S + m])); ready(r); r.settle()
    def act(*t, answers=()):
        r.lists = 0; r.answers['next'] = list(answers); ready(r)
        ok = do(r, r.map, t); r.answers['next'] = []; return ok
    def look(m, name, *a): return act('look', event(m, name), answers=a)
    def go(to):
        for g in gates(r.map):
            if g[0][0] == S + to and act('pass', g[0][0], g[0][1:]) and r.map == S + to: return True
        return False
    def check(name, ok):
        nonlocal bad
        bad += not ok; r.shot('finish_' + name.split()[0]); print('PASS' if ok else 'FAIL', name, '-', r.map, r.pos, flush=True)

    at('greenwash', 6, 30); act('talk', S + 'greenwash_looten')
    check('antidote: Looten is beaten and gives the aardant', bag(r, 'ITEM_AARDANT') > 0)
    at('candy_hospital1'); look('candy_hospital1', 'Elevator1a', 1, 0, 0)
    check('wrong_code keeps the first floor', r.map == S + 'candy_hospital1')
    look('candy_hospital1', 'Elevator1a', 1, 4, 3)
    check('elevator: blue and 10 open the second floor', r.map == S + 'candy_hospital2')
    check('third_floor', go('candy_hospital3'))
    act('step', event('candy_hospital3', 'Stop! 2'))
    look('candy_hospital3', 'The cure!')
    check('cure', r.var('hospitalcure') == 'yes')
    act('step', event('candy_hospital3', 'Billie confronts'))
    check('billie_hospital', r.var('hospitalbillie') == 'yes')
    at('candy_town', 25, 24)
    for k in r.w['npcs']:
        if 'mom' in k and r.npc(k): act('talk', k)
    check('surfboard', bag(r, 'ITEM_SURFBOARD') > 0)
    for _ in range(8):                                 # the robot enters the water anywhere, also in the wrong pond
        at('paper_town', 4, 13); act('swim', 0)
        if go('routec'): break
    check('sea: route C by swimming', r.map == S + 'routec')
    check('dragon_cave', go('dragonscave'))
    for k in ('tomas', 'daenny', 'cailin', 'lessa', 'griffin', 'benden'): act('talk', S + 'dragonscave_' + k)
    look('dragonscave', 'Get Drokoro')
    check('drokoro', r.var('dragonscavedrokoro') == 'yes')
    check('cotton_tunnel', go('cotton_tunnel'))
    check('dryads_grove', go('dryadsgrove'))
    check('tunnel_again', go('cotton_tunnel'))
    check('cotton_town', go('cotton_town'))
    check('omnichannel', go('omnichannel1'))
    check('omni2', go('omnichannel2'))
    look('omnichannel2', 'PC'); check('wall_pc', r.var('omnichannel-ready-wall') == 'yes')
    look('omnichannel2', 'Pass2'); check('wall2', r.var('omnichannel2wall') == 'yes')
    go('omnichannel1'); look('omnichannel1', 'Pass2'); check('wall1', r.var('omnichannel1wall') == 'yes')
    act('talk', S + 'omnichannel_danita')
    check('spyder_pass', bag(r, 'ITEM_SPYDER_PASS') > 0)
    check('omni2_again', go('omnichannel2'))
    check('omni3', go('omnichannel3')); check('omni4', go('omnichannel4')); check('radio_tower', go('radiotower'))
    act('step', event('radiotower', 'Stop!'))
    check('beaverbrook is beaten', bool(r.e.rd(r.sym['g'] + r.off('outcome') + r.w['npcs'][S + 'omnichannel_beaverbrook'])) and r.var('kernelquest') == 'yes')
    ev = [i for i, e in enumerate(map_events(S + 'radiotower')[1]) if e[0] == 'Stop!'][1]
    act('step', ev)
    check('announcement on the radio', r.var('omnichannelradioannounce') == 'yes')
    check('back_down', go('omnichannel4'))
    for k in (3, 2, 1): check(f'down_{k}', go(f'omnichannel{k}'))
    check('cotton_again', go('cotton_town'))
    at('healing_center'); r.run(60)
    check('worried_people', act('talk', S + 'cottoncenter_ada') and r.var('bumpintomom') == 'yes')
    go('cotton_town'); r.settle()
    check('mother_and_hacker', r.var('kernelquestbegin') == 'yes' or act('step', event('cotton_town', 'Kernel Quest')) and r.var('kernelquestbegin') == 'yes')
    at('routee', 13, 1)
    for _ in range(8):
        if go('routeb'): break
        act('swim', 0)
    check('route_b', r.map == S + 'routeb')
    for _ in range(8):
        if go('datacenter'): break
        act('swim', 0)
    check('data_center', r.map == S + 'datacenter')
    for _ in range(3):                                 # every right answer opens a screen
        for pc, k in (('PC9', 1), ('PC10', 0), ('PC7', 1), ('PC8', 0), ('PC4', 0), ('PC5', 0), ('PC6', 0)): look('datacenter', pc, k)
    check('questions: ' + ' '.join(f"{v}={r.var(v)}" for v in ('heaviest', 'binary193', 'tallest', 'smallest', 'lightest', 'binary144', 'binary77')), all(r.var(f'datascreen{k}') == 'yes' for k in range(1, 8)))
    look('datacenter', 'PC2')
    check('kernel', r.var('kernelquest') == 'done')
    check('billie_at_the_end', r.var('datacenterbillie') == 'yes')
    act('talk', S + 'box_goldpass')
    check('gold_pass', bag(r, 'ITEM_GOLD_PASS') > 0)
    game_keep(r, story.R / 'work/states/finished.game')
    print(bad, 'problems'); sys.exit(bool(bad))


if __name__ == '__main__': main(sys.argv[1])
