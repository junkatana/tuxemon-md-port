"""Headless ROM tests on Genesis Plus GX (libretro).

usage: python3 tools/mdtest.py ROM [--frames N] [--input FILE] [--shots DIR] [--every K]
                                [--wav FILE] [--load ST] [--save ST] [--sms]

The input script uses the same format as smsrun: "<frames> <buttons>", with
U D L R, 1 (= MD B / SMS button 1), 2 (= MD C / button 2), S (Start), A.
"""
import argparse
import ctypes as C
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image

import os
# libretro core: Genesis Plus GX (default) or BlastEm (MDCORE=blastem), more faithful to VDP timing
_UP = Path(__file__).resolve().parents[2]      # MDCORE also accepts the full path of a libretro core
_CORES = {'gpgx': str(_UP / 'work/gpgx/genesis_plus_gx_libretro.so'),
          'blastem': str(_UP / 'Dragon Quest 3/work/blastem-src/libblastem.so')}
CORE = Path(_CORES.get(os.environ.get('MDCORE', 'gpgx'), os.environ.get('MDCORE', '')))
SWAP = 1 if 'gpgx' in str(CORE) or 'genesis' in str(CORE) else int(os.environ.get('MDSWAP', '1'))
# RetroPad ids
RB, RY, RSELECT, RSTART, RUP, RDOWN, RLEFT, RRIGHT, RA, RX = range(10)


class GameInfo(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]


class Variable(C.Structure):
    _fields_ = [('key', C.c_char_p), ('value', C.c_char_p)]


class Emu:
    def __init__(self, rom, options=None):
        self.core = C.CDLL(str(CORE))
        self.buttons = set()
        self.picture = None
        self.fmt = 2
        self.audio = []
        self.cbs = []
        self.sysdir = str(CORE.parent).encode()
        opts = {b'genesis_plus_gx_ym2413': b'enabled', b'genesis_plus_gx_bram': b'per bios'}
        opts.update(options or {})
        self.opts = opts
        self.defaults = {}
        self._keep = []

        def env(cmd, data):
            if cmd == 9:
                C.cast(data, C.POINTER(C.c_char_p))[0] = self.sysdir
                return True
            if cmd == 10:                      # SET_PIXEL_FORMAT: 1 = XRGB8888, 2 = RGB565
                self.fmt = C.cast(data, C.POINTER(C.c_int))[0]
                return True
            if cmd == (47 | 0x10000):          # GET_AUDIO_VIDEO_ENABLE: video and audio
                C.cast(data, C.POINTER(C.c_int))[0] = 3
                return True
            if cmd == 16:                      # SET_VARIABLES: store the default values
                arr = C.cast(data, C.POINTER(Variable))
                i = 0
                while arr[i].key:
                    desc = arr[i].value.decode(errors='replace')
                    default = desc.split(';', 1)[1].strip().split('|')[0] if ';' in desc else ''
                    self.defaults[arr[i].key] = default.encode()
                    i += 1
                return True
            if cmd == 15:
                v = C.cast(data, C.POINTER(Variable))[0]
                val = self.opts.get(v.key, self.defaults.get(v.key))
                if val is None:
                    return False
                self._keep.append(C.c_char_p(val))
                C.cast(data, C.POINTER(Variable))[0].value = val
                return True
            return False

        def video(data, w, h, pitch):
            if data:
                raw = C.string_at(data, pitch * h)
                if self.fmt == 1:
                    q = np.frombuffer(raw, np.uint32).reshape(h, pitch // 4)[:, :w]
                else:
                    q = np.frombuffer(raw, np.uint16).reshape(h, pitch // 2)[:, :w]
                self.picture = q.copy()

        def audio_batch(data, n):
            self.audio.append(np.ctypeslib.as_array(data, shape=(n * 2,)).copy())
            return n

        def input_state(port, device, index, button):
            return 1 if port == 0 and device == 1 and button in self.buttons else 0

        def bind(name, sig, fn):
            cb = sig(fn)
            self.cbs.append(cb)
            getattr(self.core, name)(cb)

        bind('retro_set_environment', C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p), env)
        bind('retro_set_video_refresh', C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t), video)
        bind('retro_set_audio_sample_batch', C.CFUNCTYPE(C.c_size_t, C.POINTER(C.c_int16), C.c_size_t), audio_batch)
        bind('retro_set_audio_sample', C.CFUNCTYPE(None, C.c_int16, C.c_int16), lambda l, r: None)
        bind('retro_set_input_poll', C.CFUNCTYPE(None), lambda: None)
        bind('retro_set_input_state', C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint), input_state)
        self.core.retro_init()
        self.rom = C.create_string_buffer(Path(rom).read_bytes())
        info = GameInfo(str(rom).encode(), C.cast(self.rom, C.c_void_p), len(self.rom) - 1, None)
        self.core.retro_load_game.argtypes = [C.POINTER(GameInfo)]
        self.core.retro_load_game.restype = C.c_bool
        assert self.core.retro_load_game(C.byref(info))
        av = (C.c_double * 16)()
        self.core.retro_get_system_av_info(av)
        self.rate = C.c_double.from_buffer(av, 32).value
        self.core.retro_set_controller_port_device(0, 1)
        self.core.retro_get_memory_data.restype = C.POINTER(C.c_uint8)
        self.core.retro_get_memory_size.restype = C.c_size_t
        self.ram = self.core.retro_get_memory_data(2)
        self.ram_size = self.core.retro_get_memory_size(2)
        self.core.retro_serialize_size.restype = C.c_size_t
        self.core.retro_serialize.argtypes = [C.c_void_p, C.c_size_t]
        self.core.retro_unserialize.argtypes = [C.c_void_p, C.c_size_t]
        self.frame = 0

    def run(self, n=1):
        for _ in range(n):
            self.core.retro_run()
            self.frame += 1

    def rd(self, addr, size=1):
        """Reads 68000 RAM (the core stores it with byte pairs swapped)."""
        a = addr & 0xFFFF
        return int.from_bytes(bytes(self.ram[(a + i) ^ SWAP] for i in range(size)), 'big')

    def wr(self, addr, val):
        """Writes a byte to 68000 RAM."""
        a = addr & 0xFFFF
        self.ram[a ^ SWAP] = val

    def rgb(self):
        """Current frame as an 8-bit RGB array (height x width x 3)."""
        q = self.picture.astype(np.uint32)
        if self.fmt == 1:
            return np.stack([(q >> 16) & 255, (q >> 8) & 255, q & 255], -1).astype(np.uint8)
        return np.stack([((q >> 11) & 31) * 255 // 31, ((q >> 5) & 63) * 255 // 63, (q & 31) * 255 // 31], -1).astype(np.uint8)

    def shot(self, path):
        Image.fromarray(self.rgb()).save(path)

    def save(self, path):
        n = self.core.retro_serialize_size()
        buf = C.create_string_buffer(n)
        assert self.core.retro_serialize(buf, n)
        Path(path).write_bytes(buf.raw)

    def load(self, path):
        raw = Path(path).read_bytes()
        buf = C.create_string_buffer(raw)
        assert self.core.retro_unserialize(buf, len(raw))

    def write_wav(self, path, rate=None):
        rate = int(rate or self.rate)
        a = np.concatenate(self.audio) if self.audio else np.zeros(2, np.int16)
        with wave.open(str(path), 'wb') as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(a.astype('<i2').tobytes())


KEYS = {'U': RUP, 'D': RDOWN, 'L': RLEFT, 'R': RRIGHT, '1': RB, '2': RA, 'S': RSTART, 'A': RY}


def script(path):
    if not path:
        return
    for line in open(path):
        line = line.split('#')[0].split()
        if not line:
            continue
        n = int(line[0])
        b = line[1] if len(line) > 1 else '-'
        yield n, {KEYS[c] for c in b if c in KEYS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('rom')
    ap.add_argument('--frames', type=int, default=600)
    ap.add_argument('--input')
    ap.add_argument('--shots')
    ap.add_argument('--every', type=int, default=60)
    ap.add_argument('--wav')
    ap.add_argument('--load')
    ap.add_argument('--save')
    a = ap.parse_args()
    e = Emu(a.rom)
    if a.load:
        e.load(a.load)
    if a.shots:
        Path(a.shots).mkdir(parents=True, exist_ok=True)
    steps = list(script(a.input))
    plan = []
    for n, b in steps:
        plan += [b] * n
    for f in range(a.frames):
        e.buttons = plan[f] if f < len(plan) else set()
        e.run()
        if a.shots and (f + 1) % a.every == 0:
            e.shot(Path(a.shots) / f'md{f + 1:06d}.png')
        if e.rd(0xFF00, 2) in (0xDEAD,) or e.rd(0xFF00, 4) in (0xB0, 0xAD, 0xEE):
            print(f'ERROR at frame {f + 1}: {e.rd(0xFF00, 4):08X} {e.rd(0xFF04, 4):08X} {e.rd(0xFF08, 4):08X}')
            if a.shots:
                e.shot(Path(a.shots) / f'error{f + 1:06d}.png')
            break
    if a.wav:
        e.write_wav(a.wav)
    if a.save:
        e.save(a.save)
    print('frames:', e.frame)


if __name__ == '__main__':
    main()
