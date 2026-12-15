"""Shared helpers: campaign map list, databases and translations."""
import re
from functools import lru_cache

from tmx import MAPS, MOD, ROOT, load_yaml

GEN = ROOT / 'build/gen'
START = 'spyder_bedroom'
SKIP = {'spyder_test_map'}


@lru_cache(None)
def map_names():
    """Campaign maps reachable from the first one, in a stable order."""
    seen, todo = [], [START]
    while todo:
        n = todo.pop(0)
        if n in seen or n in SKIP or not (MAPS / (n + '.tmx')).exists(): continue
        seen.append(n)
        s = (MAPS / (n + '.tmx')).read_text()
        y = MAPS / (n + '.yaml')
        if y.exists(): s += y.read_text()
        if 'load_yaml spyder_cathedral' in s: s += (MAPS / 'spyder_cathedral.yaml').read_text()
        todo += re.findall(r'(\w+)\.tmx', s)
    return [START] + sorted(set(seen) - {START})


@lru_cache(None)
def db(kind):
    r = {}
    for f in sorted((MOD / 'db' / kind).glob('*.yaml')):
        x = load_yaml(f)
        for e in x if isinstance(x, list) else [x]:
            if e: r[e['slug']] = e
    return r


@lru_cache(None)
def po(lang='en_US'):
    s = (MOD / f'l18n/{lang}/LC_MESSAGES/base.po').read_text(encoding='utf8')
    d = {}
    for m in re.finditer(r'(?m)^msgid ((?:".*"\n)+)msgstr ((?:".*"\n?)+)', s):
        k, v = [''.join(re.findall(r'"(.*)"', x)) for x in m.groups()]
        if k: d[k] = v.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
    if lang == 'en_US':
        from extra_texts import EN
        d.update(EN)
    return d


def ident(s): return re.sub(r'\W', '_', s).upper()


def sprite_path(name):
    for d in ('sprites', 'sprites_obj'):
        p = MOD / d / (name + '.png')
        if p.exists(): return p


# Mistakes of the original maps that lock the player in an endless conversation: (map, event) -> new conditions, actions
FIXES = {
    ('spyder_dryadsgrove', 'Return Ruff Yes'): lambda c, a: (c, a + ['set_variable returnruff:null']),
    ('spyder_candy_hospital3', 'Stop! 2'): lambda c, a: ([q for q in c if 'screendown' not in q] + ['not variable_set screendown:yes'],
                                                         a[:2] + ['set_variable screendown:yes', next(q for q in a if q.startswith('pathfind'))]),
}


@lru_cache(None)
def map_events(name):
    """The events of a map, with the mistakes of the original corrected."""
    m, events = read_events(name)
    out = []
    for nm, box, c, a, b in events:
        a = [q.replace('trigger_fossilator:', 'trigger_fossilisator:') for q in a]
        if (name, nm) in FIXES: c, a = FIXES[name, nm](c, a)
        out.append((nm, box, c, a, b))
    return m, out


def read_events(name):
    """All events of a map: (name, box, conditions, actions, behaviours), from the TMX and its YAML files."""
    from tmx import Map
    m = Map(name)
    key = lambda k: int(re.search(r'\d+', k).group())
    out = []
    for o in m.objects:
        if o['type'] not in ('event', 'init'): continue
        p = o['props']
        g = lambda pre: [v for k, v in sorted(((k, v) for k, v in p.items() if re.fullmatch(pre + r'\d+', k)), key=lambda a: key(a[0]))]
        box = (int(o['x'] // 16), int(o['y'] // 16), max(1, round(o['w'] / 16)), max(1, round(o['h'] / 16)))
        out.append((o['name'], box, g('cond'), g('act'), g('behav')))
    files = [MAPS / (name + '.yaml')]
    while files:
        f = files.pop(0)
        if not f.exists(): continue
        for n, e in (load_yaml(f).get('events') or {}).items():
            if any(n == q[0] for q in out) and f.stem == 'spyder_cathedral': continue
            acts = list(e.get('actions') or [])
            for a in acts:
                if a.startswith('load_yaml'): files.append(MAPS / (a.split()[1] + '.yaml'))
            out.append((n, (int(e.get('x', 0)), int(e.get('y', 0)), int(e.get('width', 1)), int(e.get('height', 1))),
                        list(e.get('conditions') or []), [a for a in acts if not a.startswith('load_yaml')], list(e.get('behav') or [])))
    return m, [e for e in out if e[3]]
