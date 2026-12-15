"""Reads Tuxemon maps (TMX/TSX plus the YAML side files) from the original project."""
import base64, gzip, re, struct, zlib
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'original/mods/tuxemon'
MAPS = MOD / 'maps'
Yaml = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)


def load_yaml(p):
    return yaml.load(open(p, encoding='utf-8'), Yaml)


class Tileset:
    """One TSX (or embedded) tileset: pixels, animations and per-tile properties."""

    def __init__(self, el, base):
        self.name = el.get('name')
        self.count = int(el.get('tilecount') or 0)
        img = el.find('image')
        self.img = np.array(Image.open((base / img.get('source')).resolve()).convert('RGBA'))
        self.cols = int(el.get('columns') or self.img.shape[1] // 16)
        self.spacing, self.margin = int(el.get('spacing') or 0), int(el.get('margin') or 0)
        self.anim, self.props = {}, {}
        for t in el.findall('tile'):
            i = int(t.get('id'))
            a = t.find('animation')
            if a is not None:
                self.anim[i] = [(int(f.get('tileid')), int(f.get('duration'))) for f in a]
            p = {q.get('name'): q.get('value', q.text) for q in t.findall('properties/property')}
            if p: self.props[i] = p

    def tile(self, i):
        step = 16 + self.spacing
        y, x = self.margin + i // self.cols * step, self.margin + i % self.cols * step
        t = self.img[y:y + 16, x:x + 16]
        if t.shape[:2] != (16, 16): return np.zeros((16, 16, 4), np.uint8)
        return t


@lru_cache(None)
def external(path):
    return Tileset(ET.parse(path).getroot(), path.parent)


class Map:
    def __init__(self, name):
        self.name = name
        self.path = MAPS / (name + '.tmx')
        r = ET.parse(self.path).getroot()
        self.w, self.h = int(r.get('width')), int(r.get('height'))
        self.props = {p.get('name'): p.get('value', p.text) for p in r.findall('properties/property')}
        self.sets = []
        for t in r.findall('tileset'):
            s = t.get('source')
            ts = external((MAPS / s).resolve()) if s else Tileset(t, MAPS)
            self.sets.append((int(t.get('firstgid')), ts))
        self.sets.sort(key=lambda a: a[0])
        self.layers, self.objects = [], []
        for el in r:
            if el.tag == 'layer':
                self.layers.append((el.get('name'), self._data(el.find('data')), el.get('visible') != '0', float(el.get('opacity') or 1)))
            elif el.tag == 'objectgroup':
                for o in el.findall('object'):
                    pts = o.find('polyline') if o.find('polyline') is not None else o.find('polygon')
                    self.objects.append(dict(
                        group=el.get('name'), id=int(o.get('id')), name=o.get('name') or '', type=o.get('type') or o.get('class') or '',
                        x=float(o.get('x')), y=float(o.get('y')), w=float(o.get('width') or 0), h=float(o.get('height') or 0),
                        points=[tuple(map(float, p.split(','))) for p in pts.get('points').split()] if pts is not None else None,
                        props={p.get('name'): p.get('value', p.text) or '' for p in o.findall('properties/property')}))

    def _data(self, d):
        if d.get('encoding') == 'csv':
            a = np.array([int(v) for v in d.text.replace('\n', '').split(',') if v.strip()], np.uint32)
        else:
            raw = base64.b64decode(d.text.strip())
            c = d.get('compression')
            raw = zlib.decompress(raw) if c == 'zlib' else gzip.decompress(raw) if c == 'gzip' else raw
            a = np.frombuffer(raw, '<u4')
        return a.reshape(self.h, self.w)

    def find(self, gid):
        """gid -> (tileset, local id, flip bits) or None."""
        fl, g = gid >> 29, gid & 0x1FFFFFFF
        if not g: return None
        for first, ts in reversed(self.sets):
            if g >= first: return ts, g - first, fl
        return None

    def pixels(self, gid, frame=None):
        f = self.find(int(gid))
        if not f: return None
        ts, i, fl = f
        t = ts.tile(i if frame is None else frame)
        if fl & 1: t = t.transpose(1, 0, 2)
        if fl & 4: t = t[:, ::-1]
        if fl & 2: t = t[::-1]
        return t
