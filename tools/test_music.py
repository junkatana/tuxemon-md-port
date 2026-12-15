"""Plays every song in the emulator and compares its notes (chroma) with a FluidSynth rendering of the MIDI file."""
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

import generate_sound as G
from robot import R, Robot



def chroma(x, rate):
    n = rate // 4; k = len(x) // n; f = np.fft.rfftfreq(n * 2, 1 / rate); m = np.zeros((k, 12))
    ok = (f > 60) & (f < 2500); pc = np.round(12 * np.log2(np.maximum(f, 1) / 440)).astype(int) % 12
    for i in range(k - 1):
        s = np.abs(np.fft.rfft(x[i * n:i * n + 2 * n] * np.hanning(2 * n)))
        for p in range(12): m[i, p] = s[ok & (pc == p)].sum()
    m -= m.mean(1, keepdims=True); return m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)


def main():
    import pickle
    names = list(pickle.load(open(R / 'build/world.pickle', 'rb'))['music']) + ['battle', 'victory', 'defeat', 'title']
    for i, n in enumerate(names):
        slug = G.SONGS[n].stem
        r = Robot(); r.run(100)
        # the title screen keeps running: ask for the song through the variable read by the main loop
        r.w16('test_song', i + 1); r.run(30); r.e.audio.clear(); r.run(60 * 24); r.e.write_wav(str(T / 'a.wav'))
        w = wave.open(str(T / 'a.wav')); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).mean(1); rate = w.getframerate()
        subprocess.run(['fluidsynth', '-ni', '-R', '0', '-C', '0', '-g', '.6', '-r', str(rate), '-F', str(T / 'b.wav'), G_SF, str(G.TMP / f'{slug}.mid')], capture_output=True)
        w = wave.open(str(T / 'b.wav')); y = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).mean(1)[:len(x)]
        a, b = chroma(x, rate), chroma(y, rate)
        best = max((float((a[max(0, d):len(a)][:min(len(a) - max(0, d), len(b) - max(0, -d))] * b[max(0, -d):][:min(len(a) - max(0, d), len(b) - max(0, -d))]).sum(1).mean()), d) for d in range(-8, 9))
        print(f'{n:28s} {slug:20s} match {best[0]:.2f} (shift {best[1]})  rms {np.sqrt((x**2).mean()):.0f}  peak {np.abs(x).max():.0f}')


T = Path(tempfile.mkdtemp())
G_SF = '/usr/share/sounds/sf2/FluidR3_GM.sf2'
if __name__ == '__main__': main()
