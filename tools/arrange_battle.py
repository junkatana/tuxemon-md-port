"""Rearranges the battle song (JRPG_battle by Yubatake, CC BY 3.0) for the Mega Drive by hand, with the same notes as the MIDI file.

The automatic conversion played the harmony voice on a picked bass two octaves too high and the melody on a thin FM guitar, with no
real bass. Here: the chromatic ostinato is the riff of two distorted guitars (root and fifth) with a distorted bass an octave below,
the melody is a lead guitar with vibrato (patches of the MD Tracker collection), the harmony voice goes to soft brass, drums are FluidR3 samples on the DAC (as in the other songs) and the hi-hat on the PSG.

    python3 tools/arrange_battle.py      writes art/music/JRPG_battle.dmf (the old one is kept in work/music_backup)
Needs the song library of ~/Músicas/Deflemask (trilha.py, dmp.py, metalzao08.py)."""
import sys
from pathlib import Path

import mido

H = Path.home() / 'Músicas/Deflemask'
for p in ('Lobos de Aço (bateria da Lone Wolves)/fontes', 'Estilo Daytona/fontes', 'Metal de Batalha/fontes'): sys.path.insert(0, str(H / p))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import trilha  # noqa: E402
from daytona import trilha_psg  # noqa: E402
from dmp import dmp_to_raw  # noqa: E402
from metalzao08 import boost  # noqa: E402
from trilha import PSG, Song  # noqa: E402

R = Path(__file__).resolve().parent.parent
MID = R / 'original/mods/tuxemon/music/JRPGCollection/midi/JRPG_battle.mid'
OUT = R / 'art/music/JRPG_battle.dmf'
G = Path.home() / 'Apps/DefleMask_Linux/instruments/GENESIS/MD Tracker FM'
BASS, GL, GR, HARM, LEAD, DAC, ECHO, NOISE = 0, 1, 2, 3, 4, 5, 6, 9
BAR = 48                                               # 12 rows per beat (triplets), 150 BPM: 60 Hz, speed 2
V = dict(guitar=102, fifth=96, bass=100, lead=114, harm=94, echo=4, hat=8)
DRUMS = .85                                            # the DAC has no volume: the samples themselves are made softer


def samples(k):
    """Kick, snare and crash recorded from FluidR3 GM (MIT), as the other songs of the game, multiplied by k."""
    import struct
    from mid2dmf import percussao
    out = [bytes([3])]
    for i, n in enumerate((36, 38, 49)):
        pcm = percussao(n, 0, k); name = f'perc {n}'.encode()
        out.append(struct.pack('<I', len(pcm)) + bytes([len(name)]) + name + bytes.fromhex('03053210') + pcm.astype('<i2').tobytes())
    return b''.join(out)


def raw_vol(v): return 127 - (127 - v) * 2            # score volume that Song.put turns into chip volume v


def notes(track):
    now, on, out = 0, {}, []
    for x in track:
        now += x.time
        if x.type == 'note_on' and x.velocity: on[x.note] = now
        elif x.type in ('note_on', 'note_off') and x.note in on:
            s = on.pop(x.note); out.append((s * 12 // 960, max(1, (now - s) * 12 // 960), x.note - 12, x.note))
    return sorted(out)


def play(s, c, inst, ev, vol, vib=0, cut=None, shift=0):
    """Places notes; vibrato on the long ones; 'cut' rows of sound at most (palm mute)."""
    for i, (t, d, p, _) in enumerate(ev):
        s.put(c, t, p + shift, inst, vol)
        if vib and d >= 12: s.fx(c, t + 4, 0x04, vib)
        elif vib: s.fx(c, t, 0x04, 0)
        nxt = ev[i + 1][0] if i + 1 < len(ev) else s.end
        stop = t + min(d, cut or d)
        if stop < nxt and stop < s.end: s.off(c, stop)


def main():
    m = mido.MidiFile(MID); assert m.ticks_per_beat == 960
    lead, mid, harm, perc = (notes(m.tracks[i]) for i in (1, 2, 3, 4))
    bars = 58
    s = Song('Battle', 60, (2, 2), bars, bar_rows=BAR, pat_rows=96)
    s.m['author'] = b'Yubatake (JRPG Collection, CC BY 3.0); arrangement: Junkatana'
    for x in (s.m, s.base): x['samples_raw'] = samples(DRUMS)
    trilha.DRUM.clear(); trilha.DRUM.update(k=0, s=1, c=2)
    idx = {}
    def add(key, raw, off):
        idx[key] = len(s.m['insts']); trilha.OFF[idx[key]] = off
        for x in (s.m, s.base): x['insts'].append(dict(raw=raw))
    add('guitar', boost(dmp_to_raw(G / 'Violões e guitarras/Guitarra overdrive double.dmp'), 12), -12)
    add('bass', boost(dmp_to_raw(G / 'Baixos/Baixo overdrive.dmp'), 12), -12)
    add('lead', dmp_to_raw(G / 'Violões e guitarras/Guitarra distorcida.dmp'), 0)
    add('brass', dmp_to_raw(G / 'Metais/Naipe de metais.dmp'), 0)
    add('hat', trilha_psg('Hi-hat (noise)', [9, 6, 3, 1, 0]), 0)
    # the riff: guitars on the ostinato and its fifth, the bass an octave below, all muted a little
    play(s, GL, idx['guitar'], mid, raw_vol(V['guitar']), cut=3)
    play(s, GR, idx['guitar'], mid, raw_vol(V['fifth']), cut=3, shift=7)
    play(s, BASS, idx['bass'], mid, raw_vol(V['bass']), cut=4, shift=-12)
    # melody and harmony
    play(s, LEAD, idx['lead'], lead, V['lead'], vib=0x45)
    play(s, HARM, idx['brass'], harm, V['harm'], vib=0x33)
    for t, d, p, _ in lead:                             # a quiet echo of the melody
        if t + 3 < s.end: s.put(ECHO, t + 3, p, PSG, V['echo']); s.off(ECHO, min(s.end - 1, t + 3 + d))
    # drums: 55 kick, 57 snare; crash where a part begins; hi-hat on the eighth notes
    hits = {}
    for t, d, p, n in perc: hits[t] = 'k' if n == 55 else 's'
    for b in (0, 22, 48): hits[b * BAR] = 'c'
    for b in range(bars):
        pat = ''.join(hits.get(b * BAR + r, '.') for r in range(BAR))
        s.drums(b * BAR, pat)
        for r in range(0, BAR, 6):
            s.raw(NOISE, b * BAR + r, trilha.midi('D5'), idx['hat'], V['hat'] + (3 if r % 12 == 0 else 0))
    s.fx(NOISE, 0, 0x20, 0x01); s.fx(GR, 0, 0xE5, 0x86)
    for c in (BASS, GL, GR):                            # longer note cut than the library's staccato
        for p in s.m['pats'][c]:
            for r in p: r[3] = [(0xEC, 3) if f == (0xEC, 2) else f for f in r[3]]
    secs = s.finish(OUT, loop_row=0, pans={BASS: 0x11, GL: 0x10, GR: 0x01, HARM: 0x11, LEAD: 0x11})
    print(f'{OUT.name}: {bars} bars, {secs:.1f} s, lost effects: {s.dropped}')


if __name__ == '__main__': main()
