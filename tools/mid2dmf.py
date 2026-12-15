#!/usr/bin/env python3
"""MIDI -> DefleMask module (.dmf v24, Genesis), editable in DefleMask and Furnace.

Reduces the 16 MIDI channels to the Mega Drive's: FM1-5 and PSG1-3 (melody and harmony), FM6 = DAC (kick, snare, toms,
cymbals, recorded from FluidR3) and PSG noise (hi-hat). Patches: Wohlstand's XG bank (tools/data/xg.wopn, MIT).
Grid: 12 rows per beat (24 below 120 bpm).   usage: mid2dmf.py input.mid output.dmf [--loop] ["Name"]
"""
import math, struct, subprocess, sys, tempfile, wave, zlib
from pathlib import Path
import mido
import numpy as np

AQUI = Path(__file__).resolve().parent
RPB, PATLEN, REF = 12, 96, 1
SF2 = '/usr/share/sounds/sf2/FluidR3_GM.sf2'
DT = {0: 3, 1: 4, 2: 5, 3: 6, 4: 3, 5: 2, 6: 1, 7: 0}


def banco():
    d = (AQUI / 'data/xg.wopn').read_bytes()
    m, p = struct.unpack('>HH', d[13:17]); o = 18 + 34 * (m + p); res = []
    for i in range(128):
        r = d[o + 69 * i:o + 69 * i + 69]
        ops = [r[37 + 7 * k:44 + 7 * k] for k in range(4)]
        res.append(dict(nome=r[:32].split(b'\0')[0].decode('latin1').strip('* '), desl=struct.unpack('>h', r[32:34])[0],
                        alg=r[35] & 7, fb=r[35] >> 3 & 7, ops=ops))
    return res


GM = banco()
# families that sound good on the PSG (short attack or pad); the rest prefers FM
PSG_BOM = set(range(8, 16)) | {45, 46} | set(range(24, 28)) | set(range(80, 104))
CURTO = set(range(0, 16)) | {45, 46, 47} | set(range(24, 40)) | {104, 105, 106, 107, 108, 112, 113, 114, 115, 116, 117, 118}


def le(arq):
    """notes (fractional start/end row) and controller curves per channel"""
    mid = mido.MidiFile(arq); T = mid.ticks_per_beat
    ev = []
    for tr in mid.tracks:
        t = 0
        for x in tr:
            t += x.time; ev.append((t, len(ev), x))
    ev.sort(key=lambda e: e[:2])
    tempo0 = next((x.tempo for _, _, x in ev if x.type == 'set_tempo'), 500000)
    est = [dict(prog=0, vol=100, exp=127, pan=64, pb=0.0, faixa=2.0, rpn=(127, 127), mod=0) for _ in range(16)]
    notas, abertas, curva = [], {}, [[] for _ in range(17)]
    tempo, tu, su = tempo0, 0, 0.0
    L = lambda: (su + (t - tu) * tempo / 1e6 / T) * 1e6 / tempo0 * RPB
    fim = 0
    for t, _, x in ev:
        ln = L()
        if x.type == 'set_tempo': su += (t - tu) * tempo / 1e6 / T; tu = t; tempo = x.tempo; continue
        if not hasattr(x, 'channel'): continue
        c = x.channel; e = est[c]
        if x.type == 'program_change': e['prog'] = x.program
        elif x.type == 'control_change':
            k, v = x.control, x.value
            if k == 7: e['vol'] = v
            elif k == 11: e['exp'] = v
            elif k == 10: e['pan'] = v
            elif k == 1: e['mod'] = v
            elif k == 101: e['rpn'] = (v, e['rpn'][1])
            elif k == 100: e['rpn'] = (e['rpn'][0], v)
            elif k == 6 and e['rpn'] == (0, 0): e['faixa'] = float(v)
            if k in (7, 11): curva[c].append((ln, e['vol'] * e['exp'] / 16129, e['pb']))
        elif x.type == 'pitchwheel':
            e['pb'] = x.pitch / 8192 * e['faixa']; curva[c].append((ln, e['vol'] * e['exp'] / 16129, e['pb']))
        elif x.type == 'note_on' and x.velocity:
            if (c, x.note) in abertas: abertas.pop((c, x.note))['b'] = ln
            n = dict(a=ln, b=None, c=c, prog=e['prog'], n=x.note, vel=x.velocity / 127, g=e['vol'] * e['exp'] / 16129, pan=e['pan'], pb=e['pb'], mod=e['mod'])
            abertas[c, x.note] = n; notas.append(n); fim = max(fim, ln)
        elif x.type in ('note_off', 'note_on') and (c, x.note) in abertas:
            abertas.pop((c, x.note))['b'] = ln; fim = max(fim, ln)
    for n in notas:              # orchestral kit: 41..53 are tuned timpani
        if n['c'] == 9 and n['prog'] == 48 and 41 <= n['n'] <= 53: n.update(c=16, prog=47)
        if n['b'] is None: n['b'] = fim
        n['b'] = max(n['b'], n['a'] + 1)
    if any(n['c'] in (15, 16) and n['prog'] == 47 for n in notas): curva[16] = []
    return notas, curva, 60e6 / tempo0, fim


def alinha(notas, curva):
    """many songs start half a row off: without this, rounding pushes one note back and the next one forward"""
    a = np.array([n['a'] for n in notas]); erro = lambda d: np.abs((a - d) - np.round(a - d)).mean()
    d = min(np.arange(-.5, .5, .01), key=lambda d: (round(erro(d), 3), abs(d)))
    for n in notas: n['a'] = max(0, n['a'] - d); n['b'] = max(n['b'] - d, n['a'] + 1)
    for k, cv in enumerate(curva): curva[k] = [(max(0, q[0] - d), *q[1:]) for q in cv]
    return d


db = lambda x: 20 * math.log10(max(x, 1e-4))


def distribui(notas):
    """note -> channel 0..7 (FM1-5, PSG1-3), with voice stealing by importance"""
    mel = [n for n in notas if n['c'] != 9]
    partes = {}
    for n in mel:
        n['forca'] = 1.5 * db(n['vel'] * n['g']); partes.setdefault(n['c'], []).append(n)
    # same sound at the same time (doubled voices): keep the loudest
    mel.sort(key=lambda n: (round(n['a']), -n['forca']))
    ult, vivos = {}, []
    for n in mel:
        ja = [m for m in ult.get(n['n'], []) if m['b'] > n['a'] + 1]
        # unison double or short echo of the same pitch
        if any(m['c'] != n['c'] and abs(m['a'] - n['a']) < 5 and m['forca'] >= n['forca'] - 6 for m in ja): continue
        ult[n['n']] = ja + [n]; vivos.append(n)
    media = {c: (np.mean([n['n'] for n in ns]), np.mean([n['forca'] for n in ns])) for c, ns in partes.items()}
    baixo = min((c for c in media if media[c][0] < 52 and partes[c][0]['prog'] not in (47, 117, 118) and len(partes[c]) > 12), key=lambda c: media[c][0] - .5 * media[c][1], default=None)
    # importance: loudness, plus the top of each chord, the bass, and long notes
    inst = {}
    for n in vivos: inst.setdefault((n['c'], round(n['a'])), []).append(n)
    for g in inst.values():
        g.sort(key=lambda n: -n['n'])
        for k, n in enumerate(g):
            n['imp'] = n['forca'] - 7 * k + (4 if len(g) == 1 else 0) + min(3, (n['b'] - n['a']) / 8)
            if n['c'] == baixo: n['imp'] += 12 if k == len(g) - 1 else -6
            if 30 <= n['prog'] <= 31 or 56 <= n['prog'] <= 87: n['imp'] += 4
            if n['prog'] in (118, 119): n['imp'] += 2
    # on each row, bass and melody choose first
    vivos.sort(key=lambda n: (round(n['a']), -n['imp']))
    ocup, dono, canais, fora = [None] * 8, [None] * 8, [[] for _ in range(8)], 0
    for n in vivos:
        fm_so = n['n'] < 48 or n['prog'] in (47, 117, 118, 119)
        psg1 = n['prog'] in PSG_BOM and n['n'] >= 55 and n['c'] != baixo
        cand = [c for c in range(5 if fm_so else 8)]
        livre = [c for c in cand if ocup[c] is None or ocup[c]['b'] <= n['a'] + .6]
        if livre:
            c = min(livre, key=lambda c: (dono[c] != n['c'], (c < 5) == psg1, c))
        else:
            c = min(cand, key=lambda c: ocup[c]['imp'] - (0 if c < 5 else 2))
            if ocup[c]['imp'] + 2 >= n['imp'] and ocup[c]['a'] > n['a'] - 6: fora += 1; continue
            if ocup[c]['imp'] >= n['imp'] + 8: fora += 1; continue
            ocup[c]['b'] = n['a']
        canais[c].append(n); ocup[c] = n; dono[c] = n['c']
    return canais, len(mel), fora


# ---- drums: GM note -> (PCM class) or noise
def classe(n, kit=0):
    if n in (35, 36): return 36
    if n in (38, 40): return 38
    if n in (37, 39): return 39 if n == 39 else 37
    if n in (41, 43, 45): return 43
    if n in (47, 48, 50): return 48
    if n in (49, 52, 55, 57): return 49
    if n == 59 and kit == 48: return 49
    if n in (42, 44, 54, 69, 70, 82): return 'f'
    if n in (46, 51, 53, 59, 80, 81): return 'a'
    if n in (60, 61, 62, 63, 64, 65, 66): return 62
    if n in (75, 76, 77, 67, 68, 56): return 76
    return 'f'


DUR = {36: .25, 38: .3, 37: .12, 39: .2, 43: .45, 48: .35, 49: .9, 62: .25, 76: .15}
_perc = {}


def percussao(n, kit, forca):
    """FluidR3 drum sample at 16 kHz, 16 bits"""
    if (n, kit) in _perc: return (_perc[n, kit] * forca).astype('<i2')
    with tempfile.TemporaryDirectory() as d:
        m = mido.MidiFile(); t = mido.MidiTrack(); m.tracks.append(t)
        t += [mido.Message('program_change', channel=9, program=kit), mido.Message('note_on', channel=9, note=n, velocity=120), mido.Message('note_off', channel=9, note=n, time=1900)]
        m.save(d + '/a.mid')
        subprocess.run(['fluidsynth', '-ni', '-R', '0', '-C', '0', '-g', '1', '-r', '16000', '-F', d + '/a.wav', SF2, d + '/a.mid'], check=True, capture_output=True)
        w = wave.open(d + '/a.wav'); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).mean(1)
    x = x[np.argmax(np.abs(x) > 200):][:int(16000 * DUR[n])]
    x = x * np.minimum(1, np.linspace(6, 0, len(x))) if n != 49 else x * np.linspace(1, 0, len(x))
    g = {36: 1, 38: .85, 49: .6, 43: .9, 48: .8}.get(n, .6)
    _perc[n, kit] = x / np.abs(x).max() * 30000 * g
    return (_perc[n, kit] * forca).astype('<i2')


def ins_fm(p):
    i = GM[p]; nome = i['nome'].encode('ascii', 'replace')[:60]
    b = bytes([len(nome)]) + nome + bytes([1, i['alg'], i['fb'], 0, 0])
    for o in i['ops']:
        b += bytes([o[3] >> 7, o[2] & 31, o[3] & 31, o[0] & 15, o[5] & 15, o[5] >> 4, o[1] & 127, 0, o[2] >> 6, DT[o[0] >> 4 & 7], o[4] & 31, o[6] & 15])
    return b


def ins_psg(nome, vals):
    nome = nome.encode()
    return bytes([len(nome)]) + nome + bytes([0, len(vals)]) + b''.join(struct.pack('<i', v) for v in vals) + bytes([255, 0, 0, 0, 0])


def converte(ent, sai, laco, titulo):
    notas, curva, bpm, fim = le(ent); alinha(notas, curva)
    canais, total, fora = distribui(notas)
    TPL = 2 if bpm >= 110 else 3; RPB = 12
    if bpm < 120:          # slow song: 12 rows per beat cannot hold 32nd notes (1.5 rows); double the grid
        RPB = 24; TPL = 1 if bpm >= 110 else 2; fim *= 2
        for n in notas: n['a'] *= 2; n['b'] *= 2
        curva = [[(q[0] * 2, *q[1:]) for q in cv] for cv in curva]
    hz = round(bpm * RPB * TPL / 60)
    nl = int(math.ceil(fim)) if laco else int(math.ceil(fim)) + RPB * 2
    nl = round(nl / (RPB / 2)) * RPB // 2 if laco else nl
    nl = max(nl, 12)
    npat = (nl + PATLEN - 1) // PATLEN; NR = npat * PATLEN
    EFX = [3] * 5 + [2] + [2] * 4
    cel = [[dict(n=None, v=None, i=None, fx=[]) for _ in range(NR)] for _ in range(10)]
    insts, idx = [], {}

    def inst(k, faz):
        if k not in idx: idx[k] = len(insts); insts.append(faz())
        return idx[k]

    for c in range(8):
        cn = c if c < 5 else c + 1          # .dmf channel 5 is FM6 (drums); the PSG channels are 6 to 8
        seq = sorted(canais[c], key=lambda n: n['a']); ult = dict(i=None, v=None, p=None, f=0x80, porta=False)
        for k, n in enumerate(seq):
            r = round(n['a'])
            if r >= nl: continue
            prox = round(seq[k + 1]['a']) if k + 1 < len(seq) else nl
            if prox <= r: continue
            fimn = min(max(r + 1, round(n['b'])), prox, nl)
            ce = cel[cn][r]
            base = round(n['pb']) if abs(n['pb']) > .9 else 0
            nota = n['n'] + (GM[n['prog']]['desl'] if c < 5 else 0)
            if c >= 5:
                while nota < 45: nota += 12
                while nota > 107: nota -= 12
            while c < 5 and nota > 107: nota -= 12
            while nota < 12: nota += 12
            toca = lambda b: max(1 if c < 5 else 45, min(107, nota + b))
            ce['n'] = toca(base)
            if ult['porta']: ce['fx'].append((3, 0)); ult['porta'] = False
            if c < 5: ii = inst(('f', n['prog']), lambda: ins_fm(n['prog']))
            elif n['prog'] in CURTO: ii = inst('pc', lambda: ins_psg('PSG short', [15, 14, 13, 12, 11, 11, 10, 10, 9, 9, 8, 8, 7, 7, 6, 6, 5, 5, 4, 4, 3]))
            elif n['prog'] in range(40, 56): ii = inst('ps', lambda: ins_psg('PSG strings', [9, 11, 12, 13, 14]))
            else: ii = inst('pl', lambda: ins_psg('PSG long', [15, 14, 13, 13, 12]))
            if ult['i'] != ii: ce['i'] = ult['i'] = ii

            def volume(g):
                a = -1.35 * db(n['vel'] * g) + REF          # REF: overall volume
                if c < 5:
                    i = GM[n['prog']]; car = {4: (2, 3), 5: (1, 2, 3), 6: (1, 2, 3), 7: (0, 1, 2, 3)}.get(i['alg'], (3,))
                    tl = min(i['ops'][q][1] & 127 for q in car); alvo = min(120, max(tl, 5) + max(0, a) / .75)
                    return max(0, min(127, round(127 * (127 - alvo) / (127 - tl))))
                return max(2, min(15, round(13.5 - max(0, a) / 2)))
            v = volume(n['g'])
            if ult['v'] != v: ce['v'] = ult['v'] = v
            if c < 5:
                p = 0x10 if n['pan'] < 36 else 0x01 if n['pan'] > 92 else 0x11
                if ult['p'] != p: ce['fx'].append((8, p)); ult['p'] = p
            # volume and pitch curves during the note
            cv = curva[n['c']]
            f0 = max(0, min(255, round(0x80 + (n['pb'] - base) * 127)))
            if abs(f0 - ult['f']) > 5 or (f0 == 0x80 and ult['f'] != f0): ce['fx'].append((0xE5, f0)); ult['f'] = f0
            lo = n.setdefault('_i', next((j for j, q in enumerate(cv) if q[0] >= n['a']), len(cv)))
            porl = {}
            for q in cv[lo:]:
                if q[0] >= fimn: break
                porl[int(q[0])] = q
            for rr, q in sorted(porl.items()):
                if rr <= r or rr >= fimn: continue
                nv = volume(q[1])
                if abs(nv - ult['v']) >= (5 if c < 5 else 1): cel[cn][rr]['v'] = ult['v'] = nv
                if abs(q[2] - base) > 1:           # went past one semitone: change the note without a new attack (instant portamento)
                    base = round(q[2]); cel[cn][rr]['n'] = toca(base); cel[cn][rr]['fx'].append((3, 0xFF)); ult['porta'] = True
                nf = max(0, min(255, round(0x80 + (q[2] - base) * 127)))
                if abs(nf - ult['f']) > 10 or (nf != ult['f'] and abs(q[2] - round(q[2])) < .02): cel[cn][rr]['fx'].append((0xE5, nf)); ult['f'] = nf
            if fimn < prox and fimn < nl: cel[cn][fimn]['n'] = 'off'
        if laco and seq and cel[cn][0]['n'] is None: cel[cn][0]['n'] = 'off'
    # drums
    amostras, qual = [], {}
    bat = {}
    for n in notas:
        if n['c'] == 9 and round(n['a']) < nl: bat.setdefault(round(n['a']), []).append(n)
    peso = {36: 5, 38: 6, 49: 4, 43: 3, 48: 3, 39: 2, 37: 2, 62: 1, 76: 1}
    topo = max((n['vel'] * n['g'] for v in bat.values() for n in v), default=1); banco_at = 0
    for r, ns in sorted(bat.items()):
        pcm = [(classe(n['n'], n['prog']), n) for n in ns if not isinstance(classe(n['n'], n['prog']), str)]
        if pcm:
            k, n = max(pcm, key=lambda p: peso[p[0]] + 4 * p[1]['vel'] * p[1]['g'] / topo)
            q = n['vel'] * n['g'] / topo; niv = 0 if q > .62 else 1 if q > .33 else 2       # three loudness levels
            ch = (k, 48 if n['prog'] == 48 else 0, niv)
            if ch not in qual: qual[ch] = len(amostras); amostras.append((f'perc {k} {"loud medium soft".split()[niv]}', percussao(k, ch[1], (1, .6, .34)[niv])))
            cel[5][r]['n'] = 48 + qual[ch] % 12
            if banco_at != qual[ch] // 12: banco_at = qual[ch] // 12; cel[5][r]['fx'].append((0xEB, banco_at))
            pcm = [p[0] for p in pcm]
        ru = [(classe(n['n'], n['prog']), n) for n in ns if isinstance(classe(n['n'], n['prog']), str)]
        if 49 in pcm and pcm and max(pcm, key=lambda p: peso[p]) != 49: ru.append(('a', ns[0]))
        if ru:
            t, n = max(ru, key=lambda q: q[1]['vel'])
            a = -db(n['vel'] * n['g']); v = max(4, min(12, round(12 - a / 2)))
            ii = inst('h' + t, lambda: ins_psg('open hi-hat' if t == 'a' else 'hi-hat', [13, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0] if t == 'a' else [12, 8, 4, 1, 0]))
            cel[9][r].update(n=50, i=ii, v=v)      # high pitch (N/512)
    cel[5][0]['fx'].append((0x17, 1)); cel[9][0]['fx'].append((0x20, 1))
    if laco: cel[0][nl - 1]['fx'] = cel[0][nl - 1]['fx'][:2] + [(0x0B, 0)]
    else: cel[0][nl - 1]['fx'] = cel[0][nl - 1]['fx'][:2] + [(0xFF, 0)]

    out = bytearray(b'.DelekDefleMask.' + bytes([24, 2]))
    for s in (titulo, 'Yubatake (Mega Drive arrangement)'):
        s = s.encode('ascii', 'replace'); out += bytes([len(s)]) + s
    h = str(hz).encode()[:3]
    out += bytes([RPB // 3, RPB, 0, TPL, TPL, 1, 1]) + h + bytes(3 - len(h)) + struct.pack('<I', PATLEN) + bytes([npat])
    for c in range(10): out += bytes(range(npat))
    out += bytes([len(insts)]) + b''.join(insts) + bytes([0])
    for c in range(10):
        out.append(EFX[c])
        for q in cel[c]:
            if q['n'] is None: out += struct.pack('<hh', 0, 0)
            elif q['n'] == 'off': out += struct.pack('<hh', 100, 0)
            else:
                s, o = q['n'] % 12, q['n'] // 12 - 1 - (2 if 6 <= c <= 8 else 0)      # on the PSG the .dmf counts two octaves higher
                out += struct.pack('<hh', 12, o - 1) if s == 0 else struct.pack('<hh', s, o)
            out += struct.pack('<h', -1 if q['v'] is None else q['v'])
            fx = q['fx'][:EFX[c]] + [(-1, -1)] * EFX[c]
            for k in range(EFX[c]): out += struct.pack('<hh', *fx[k])
            out += struct.pack('<h', -1 if q['i'] is None else q['i'])
    out.append(len(amostras))
    for nome, y in amostras:
        nome = nome.encode(); out += struct.pack('<I', len(y)) + bytes([len(nome)]) + nome + bytes([3, 5, 50, 16]) + y.tobytes()
    Path(sai).write_bytes(zlib.compress(bytes(out), 9))
    print(f'{Path(sai).name}: {nl} rows at {hz} Hz = {nl * TPL / hz:.1f} s, {total} notes, {sum(map(len, canais))} played, {len(insts)} instruments, {len(amostras)} samples')


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    converte(a[0], a[1], '--loop' in sys.argv, a[2] if len(a) > 2 else Path(a[0]).stem)
