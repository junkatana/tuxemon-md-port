#!/usr/bin/env python3
"""Music (art/music/*.dmf -> XGM2) and effects (original files -> PCM) into build/gen/sound_data.s.

The songs ALWAYS come from the .dmf files of art/music: edit them in DefleMask or Furnace and build with --sound.
A .dmf that already exists is never made again; to redo one from the MIDI file, delete it."""
import hashlib
import os
import pickle
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mido
import numpy as np
import yaml
from scipy.signal import resample_poly

from common import GEN, db
from tmx import MOD, ROOT

ART, TMP = ROOT / 'art/music', ROOT / 'build/mus'
FURNACE = Path(os.environ.get('FURNACE', ROOT.parent / 'Dragon Quest 3/work/furnace/build/furnace'))
C1, C2 = MOD / 'music/JRPGCollection/midi', MOD / 'music/JRPGCollection2/midi'
# songs of the game and where they come from. The ones marked * only exist as recordings in the original: another song of the same
# collection (JRPG Collection, by Yubatake) takes their place.
SONGS = {
    'music_cathedral_theme': C1 / 'JRPG_royalCourt.mid', 'music_town_theme': C1 / 'JRPG_town.mid', 'music_mystic_island': C2 / 'JRPG_mysticIsle.mid', 'music_omnichannel': C2 / 'JRPG_docks.mid',
    'music_home': C2 / 'JRPG_inn.mid',                         # * All of Us
    'music_the_wild_places': C1 / 'JRPG_fields.mid',           # * Peasant Kingdom
    'music_city_park': C2 / 'JRPG_shop.mid',                   # * back34
    'music_dojo_theme': C1 / 'JRPG_temple.mid',                # * Taking Poison
    'music_07_town': C2 / 'JRPG_tavern.mid',                   # * Town
    'music_jester_theme': C2 / 'JRPG_battleBoss.mid',            # * Jester Theme
    'music_10_empire': C2 / 'JRPG_machineRoom.mid',            # * The Empire
    'lunar_joyride.mp3': C1 / 'JRPG_labyrinth.mid',            # * Lunar Joyride
    'music_18_nighttide_waltz': C1 / 'JRPG_princess.mid',      # * Nighttide Waltz
    'battle': C1 / 'JRPG_battle.mid', 'victory': C2 / 'JRPG_winBattleBoss.mid', 'defeat': C1 / 'JRPG_gameOver.mid', 'title': C1 / 'JRPG_mainTheme.mid',
}
# General MIDI instruments for (lead, middle, bass, others) and whether the lead is doubled an octave above on the PSG
BAND = {'royalCourt': (68, 6, 48, 46, 1), 'town': (73, 24, 33, 48, 1), 'mysticIsle': (73, 89, 39, 91, 0), 'docks': (61, 25, 33, 48, 1), 'inn': (11, 4, 32, 48, 0), 'fields': (60, 48, 43, 73, 1), 'shop': (66, 4, 33, 48, 0),
        'temple': (75, 92, 43, 48, 0), 'tavern': (21, 24, 73, 48, 0), 'battleBoss': (81, 62, 38, 48, 1), 'machineRoom': (81, 87, 38, 48, 0), 'labyrinth': (80, 5, 39, 48, 0), 'princess': (73, 46, 11, 48, 0),
        'battle': (30, 62, 34, 48, 1), 'winBattleBoss': (56, 61, 34, 48, 1), 'gameOver': (68, 48, 43, 48, 0), 'mainTheme': (56, 61, 43, 48, 1)}
ONCE = {'victory', 'defeat'}
SFX = {'MOVE': 'interface/menu-select.ogg', 'OK': 'interface/confirm.ogg', 'BACK': 'interface/NenadSimic_Click.ogg', 'BUMP': 'technique/kick.ogg', 'COIN': 'coinecho', 'HIT': 'technique/kick.ogg', 'FAINT': 'combat/falling_Macro.ogg',
       'LEVEL': 'ding.wav', 'CATCH': 'technique/shiney.ogg', 'BALL': 'technique/shpring.ogg', 'HEAL': 'technique/shiney.ogg', 'STAIRS': 'technique/sand.ogg', 'JUMP': 'technique/bounce.ogg', 'FLEE': 'technique/squeak.ogg', 'STATUS': 'technique/bubble.ogg'}


def orchestrate(mid, slug):
    """The MIDI files were written for an 8-bit synthesizer: gives every track an instrument and turns the noise track into a drum kit."""
    m = mido.MidiFile(mid); T = m.ticks_per_beat
    lead, middle, bass, other, double = BAND[slug.replace('JRPG_', '')]
    out = mido.MidiFile(ticks_per_beat=T); ch = iter([0, 1, 2, 3, 4, 5, 6, 7, 8])
    first = True
    for t in m.tracks:
        ab, now = [], 0
        for x in t: now += x.time; ab.append((now, x))
        notes = [x for _, x in ab if x.type == 'note_on' and x.velocity]
        tr = mido.MidiTrack()
        keep = [(a, x) for a, x in ab if x.is_meta]
        n = t.name.strip().lower()
        if notes and ('noise' in n or 'percussion' in n):
            for a, x in ab:
                if x.type not in ('note_on', 'note_off'): continue
                beat = round(a / T * 4) % 16
                if 'ring' in n: k = 51
                elif 'gong' in n: k = 49
                elif 'kick' in n or 'pink' in n: k = 36
                elif 'snare' in n: k = 38
                else: k = 36 if beat in (0, 8, 10) else 38 if beat in (4, 12) else 42
                if x.type == 'note_on' and x.velocity: keep += [(a, mido.Message('note_on', channel=9, note=k, velocity=min(127, x.velocity if k != 42 else x.velocity * 3 // 4))), (a + T // 8, mido.Message('note_off', channel=9, note=k))]
        elif notes:
            p = bass if 'bass' in n else lead if 'lead' in n or 'top_sq' in n or 'theme' in n else middle if 'middle' in n or 'chords' in n or 'stringed' in n or 'top_tri' in n else other
            if slug == 'JRPG_tavern' and 'lead' in n: p = bass
            elif slug == 'JRPG_tavern': p = lead if '1' in n else middle
            c = next(ch); keep.append((0, mido.Message('program_change', channel=c, program=p)))
            keep += [(a, x.copy(channel=c)) for a, x in ab if not x.is_meta and x.type not in ('program_change', 'sysex')]
            if double and first and p == lead:
                c = next(ch); keep.append((0, mido.Message('program_change', channel=c, program=80)))
                keep += [(a, x.copy(channel=c, note=x.note + 12, **({'velocity': x.velocity // 2} if x.type == 'note_on' else {}))) for a, x in ab if x.type in ('note_on', 'note_off') and x.note < 96]
            if p == lead: first = False
        keep.sort(key=lambda q: (q[0], not q[1].is_meta, q[1].type != 'program_change', q[1].type != 'note_off'))
        a0 = 0
        for a, x in keep:
            if x.type != 'end_of_track': tr.append(x.copy(time=a - a0)); a0 = a
        out.tracks.append(tr)
    p = TMP / f'{slug}.mid'; out.save(p)
    return p


def song(name, mid):
    slug = mid.stem
    dmf, vgm, xgc, sel = ART / f'{slug}.dmf', TMP / f'{slug}.vgm', TMP / f'{slug}.xgc', TMP / f'{slug}.md5'
    if not dmf.exists():
        print(subprocess.run(['python3', ROOT / 'tools/mid2dmf.py', orchestrate(mid, slug), dmf, *([] if name in ONCE else ['--loop']), slug.replace('JRPG_', '')], check=True, capture_output=True, text=True).stdout.strip())
    h = hashlib.md5(dmf.read_bytes()).hexdigest()
    if not (xgc.exists() and sel.exists() and sel.read_text() == h):
        xgc.unlink(missing_ok=True)
        subprocess.run([FURNACE, '-loglevel', 'error', '-loops', '0', '-vgmout', vgm, dmf], capture_output=True)
        subprocess.run(['java', '-Djava.awt.headless=true', '-jar', '/opt/sgdk/bin/xgm2tool.jar', vgm, xgc, '-s'], capture_output=True)
        if not xgc.exists(): raise SystemExit(f'song {slug}: conversion failed')
        sel.write_text(h)
    return xgc


def effect(f, rate, longest):
    """Original sound -> signed 8-bit PCM, silence trimmed, normalised."""
    key = hashlib.md5(f'{f}{rate}{longest}'.encode()).hexdigest()[:12]
    p = TMP / f'{key}.pcm'
    if not p.exists():
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-ac', '1', '-ar', '53200', '-f', 's16le', '-'], capture_output=True, check=True).stdout
        x = resample_poly(np.frombuffer(raw, '<i2').astype(float), rate, 53200) if rate != 53200 else np.frombuffer(raw, '<i2')
        loud = np.nonzero(np.abs(x) > 400)[0]
        if len(loud): x = x[loud[0]:loud[-1] + 1]
        x = x[:int(rate * longest)]
        x = x * 118 / max(1, np.abs(x).max())
        k = min(len(x) // 4 or 1, rate // 12); x[-k:] *= np.linspace(1, 0, k)
        y = np.clip(np.round(x), -127, 127).astype(np.int8)
        p.write_bytes(y.tobytes() + bytes(-len(y) % 256))
    return p


def main():
    ART.mkdir(parents=True, exist_ok=True); TMP.mkdir(parents=True, exist_ok=True)
    names = {e['slug']: e['file'] for f in (MOD / 'db/sounds').glob('*.yaml') for d in [yaml.safe_load(f.read_text())] for e in (d if isinstance(d, list) else [d])}
    find = lambda s: MOD / 'sounds' / names.get(s, s)
    order = list(pickle.load(open(ROOT / 'build/world.pickle', 'rb'))['music'])
    play = order + ['battle', 'victory', 'defeat', 'title']
    with ThreadPoolExecutor(6) as ex: xg = list(ex.map(lambda n: song(n, SONGS[n]), play))
    out, size = ['\t.section .rodata_bin,"a"'], [0, 0]
    tab, seen = [], {}

    def put(p):
        if p not in seen: seen[p] = f'pcm_{len(seen)}'; out.extend(['\t.balign 256', f'{seen[p]}:', f'\t.incbin "{p}"']); size[0] += p.stat().st_size
        return seen[p]
    for s in SFX.values(): p = effect(find(s), 13300, .9); tab.append((put(p), p.stat().st_size, 0))
    for s in (GEN / 'sounds.txt').read_text().split(): p = effect(find(s), 13300, 1.1); tab.append((put(p), p.stat().st_size, 0))
    M = db('monster'); calls, cry = {}, [0]
    for m in sorted(M, key=lambda s: M[s]['txmn_id']):
        c = (M[m].get('sounds') or {}).get('combat_call', {}).get('sfx')
        if c and find(c).exists():
            if c not in calls: p = effect(find(c), 6650, .9); calls[c] = len(tab); tab.append((put(p), p.stat().st_size, 1))
            cry.append(calls[c])
        else: cry.append(0)
    songs = {}
    for p in xg:
        if p not in songs: songs[p] = f'song_{len(songs)}'; out.extend(['\t.balign 256', f'{songs[p]}:', f'\t.incbin "{p}"']); size[1] += p.stat().st_size
    out += ['\t.balign 4', '\t.globl sfx_table', 'sfx_table:'] + [f'\t.long {a},{n},{h}' for a, n, h in tab]
    out += ['\t.globl song_table', 'song_table:'] + [f'\t.long {songs[p]}' for p in xg]
    out += ['\t.globl cry_table', 'cry_table:', '\t.word ' + ','.join(map(str, cry))]
    (GEN / 'sound_data.s').write_text('\n'.join(out) + '\n')
    h = f'#define N_SFX {len(tab)}\n#define SFX_TECH {len(SFX)}\n#define N_SONGS {len(play)}\n' + ''.join(f'#define TUNE_{n.upper()} {len(order) + 1 + i}\n' for i, n in enumerate(play[len(order):]))
    h += ''.join(f'#define ONCE_{n.upper()} 1\n' for n in ONCE)
    (GEN / 'sound_data.h').write_text(h)
    print(f'sound: {len(tab)} effects ({len(calls)} voices) {size[0] // 1024} KB, {len(songs)} songs {size[1] // 1024} KB')


if __name__ == '__main__': main()
