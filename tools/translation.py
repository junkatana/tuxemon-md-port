"""The translations (translation/LANGUAGE/*.txt, lines 'key = text', \\n is a new line).

usage: translation.py            checks them: keys, tokens, letters and widths
       translation.py --missing  lists what has no translation yet"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = ['pt_BR']
TOKEN = re.compile(r'\$\{\{[\w:]+\}\}|\{\w+\}')


def load(lang):
    d = {}
    for f in sorted((ROOT / 'translation' / lang).glob('*.txt')):
        for n, l in enumerate(f.read_text(encoding='utf8').split('\n'), 1):
            if not l.strip() or l.startswith('# '): continue
            k, s, v = l.partition(' = ')
            if not s: raise SystemExit(f'{f.name}:{n}: no " = " in {l[:60]!r}')
            if k in d: raise SystemExit(f'{f.name}:{n}: {k} twice')
            d[k] = v.replace('\\n', '\n')
    for k in [k for k in d if not k.startswith('tm_')]:                    # the manuals carry the name of their technique
        d.setdefault('tm_' + k, 'TM: ' + d[k])
    return d


def main():
    import pickle
    sys.path.insert(0, str(ROOT / 'tools'))
    from common import db, po
    from generate_world import CHARS, pretty
    ids = pickle.load(open(ROOT / 'build/world.pickle', 'rb'))['texts']; en = po(); bad = 0
    tec, items = set(db('technique')), set(db('item'))
    for lang in LANGUAGES:
        d = load(lang); missing = []
        for k in ids:
            s = en.get(k) or pretty(k)
            if k not in d:
                if not (k in db('monster') or re.fullmatch(r'[\W\d]*', s) or (len(s) < 25 and re.sub(r'\W', '', s).lower() in re.sub(r'\W|_', '', k).lower())): missing.append(k)
                continue
            t = d[k]; e = []
            norm = lambda x: sorted(re.sub('NAME', 'name', q) for q in TOKEN.findall(x))
            if norm(s) != norm(t): e.append(f'tokens {norm(s)} -> {norm(t)}')
            w = {c for c in t if c != '\n' and not 32 <= ord(c) < 127 and c not in CHARS}
            if w: e.append(f'letters {w}')
            if len(t) > 1150: e.append(f'{len(t)} letters')
            if len(t) > 290 and k.endswith('_description'): e.append(f'{len(t)} letters in a description')
            if k in tec and len(t) > 17 or k in items and len(t) > 22: e.append(f'too wide {t!r}')
            if len(s) > 40 and not .6 < len(t) / len(s) < 1.7: e.append(f'length {len(s)} -> {len(t)}')
            if e: bad += 1; print(lang, k, *e, sep=' | ')
        print(f'{lang}: {len(ids)} texts, {len(d)} translated, {len(missing)} missing, {bad} with problems')
        if '--missing' in sys.argv:
            for k in missing: print(k, '=', (en.get(k) or pretty(k)).replace('\n', '\\n'))


if __name__ == '__main__': main()
