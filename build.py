#!/usr/bin/env python3
"""Builds Tuxemon for the Mega Drive (SGDK 2.11, C).

usage: build.py [--data [--maps]] [--sound] [NAME ...]   rebuild the data even if it is already in build/; NAME becomes -DNAME
"""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parent
B, SG = R / 'build', Path('/opt/sgdk')
T = str(Path.home() / '.retrostudio/toolkit/marsdev/mars/m68k-elf/bin/m68k-elf-')
DEFS = ['-D' + a for a in sys.argv[1:] if not a.startswith('-')]
INC = ['-I' + str(B / 'gen'), '-I' + str(R / 'src'), '-I' + str(SG / 'inc'), '-I' + str(SG / 'res')]
FL = ['-m68000', '-ffreestanding', '-fno-builtin', '-ffunction-sections', '-fdata-sections', '-fomit-frame-pointer', '-O2', '-fno-lto',
      '-DSGDK_GCC', *DEFS, *INC]


def run(*c):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True, cwd=B if B.exists() else R)
    if r.returncode: raise SystemExit(' '.join(map(str, c[:1])) + '\n' + (r.stdout + r.stderr)[:9000])
    if r.stderr.strip() and 'warning' in r.stderr: print(r.stderr[:3000])
    return r.stdout


B.mkdir(exist_ok=True)
G = B / 'gen'
G.mkdir(exist_ok=True)
if '--data' in sys.argv or not (G / 'pictures.s').exists():
    for t in ('world', 'battle', 'world', 'pictures'):           # the texts of the battles only exist after the battle data
        print(run('python3', R / f'tools/generate_{t}.py', *(['--fast'] if t == 'world' and '--maps' not in sys.argv else [])))
if (R / 'tools/generate_sound.py').exists() and ('--sound' in sys.argv or not (G / 'sound_data.s').exists()): print(run('python3', R / 'tools/generate_sound.py'))

run(T + 'gcc', *FL, '-c', R / 'src/rom_header.c', '-o', B / 'rom_header.o')
run(T + 'objcopy', '-O', 'binary', '-j', '.rodata.rom_header', B / 'rom_header.o', B / 'rom_header.bin')
(B / 'out').mkdir(exist_ok=True)
(B / 'out/rom_header.bin').write_bytes((B / 'rom_header.bin').read_bytes())
run(T + 'gcc', '-x', 'assembler-with-cpp', '-Wa,--register-prefix-optional,--bitwise-or', *FL, '-I' + str(B / 'out'),
     '-c', SG / 'src/boot/sega.s', '-o', B / 'sega.o')

sources = [f for f in sorted((R / 'src').glob('*.c')) if f.stem != 'rom_header'] + sorted(G.glob('*.s'))


def compile_(f):
    o = B / (f.stem + '.o')
    if f.suffix == '.s':
        o = B / (f.stem + '_data.o')
        if not o.exists() or o.stat().st_mtime < max(p.stat().st_mtime for p in (f, G / 'world.inc')): run(T + 'as', '-m68000', f, '-o', o)
    else: run(T + 'gcc', *FL, '-std=gnu11', '-Wall', '-c', f, '-o', o)
    return o


def attempt(f):
    try: return compile_(f)
    except SystemExit as e: return str(e)


with ThreadPoolExecutor(8) as ex: objs = list(ex.map(attempt, sources))
bad = [o for o in objs if isinstance(o, str)]
if bad: raise SystemExit('\n'.join(bad))
snd = [o for o in objs if o.stem == 'sound' ] + [o for o in objs if o.stem.startswith('sound_')]
elf = B / 'tuxemon.elf'
run(T + 'gcc', '-m68000', '-fno-lto', '-fno-use-linker-plugin', '-n', '-T', SG / 'md.ld', '-nostdlib', B / 'sega.o', *snd, *[o for o in objs if o not in snd],
     SG / 'lib/libmd.a', SG / 'lib/libgcc.a', '-o', elf, '-Wl,--gc-sections,--build-id=none,-Map=' + str(B / 'tuxemon.map'))
rom = R / 'tuxemon.bin'
run(T + 'objcopy', '-O', 'binary', elf, rom)
d = bytearray(rom.read_bytes())
d += bytes(-len(d) % 131072)
d[0x1A4:0x1A8] = (len(d) - 1).to_bytes(4, 'big')
d[0x18E:0x190] = (sum(d[0x200::2]) * 256 + sum(d[0x201::2]) & 0xFFFF).to_bytes(2, 'big')
rom.write_bytes(d)
print(run(T + 'size', elf), rom.stat().st_size // 1024, 'KB')
