"""poe2-price core: platform-independent price lookup for Path of Exile 2 items.

- Clients download one prices.json that a GitHub Actions workflow publishes (see scripts/fetch_prices.py).
  They never call poe.ninja directly, as poe.ninja asks desktop apps to proxy through their own backend.
- PriceDB keeps a local copy and refreshes it when it is older than REFRESH_HOURS.
- lookup(text, data) turns the text the game puts on the clipboard (Ctrl+C on an item)
  into (title, [(line, bold, italic), ...]).

Standard library only.
"""
import json, os, sys, threading, time, urllib.request

__version__ = '1.0.0'

# owner/repo of the GitHub repository that publishes prices.json.
# Windows builds get this from the release workflow (_build_info.py); for Linux, set it here once
# or use the POE2_PRICE_REPO environment variable.
DEFAULT_REPO = 'darkbaronish/Poe2-Fast-Price'
try:
    from _build_info import REPO as _BUILD_REPO   # written by .github/workflows/release.yml
except ImportError:
    _BUILD_REPO = None
REPO = os.environ.get('POE2_PRICE_REPO') or _BUILD_REPO or DEFAULT_REPO

DATA_URL = os.environ.get('POE2_PRICE_DATA_URL') or \
    f'https://github.com/{REPO}/releases/download/data/prices.json'
USER_AGENT = f'poe2-price/{__version__} (+https://github.com/{REPO})'
REFRESH_HOURS = 24


def download(path, url=DATA_URL):
    """Download prices.json to path (atomically). Returns the parsed data."""
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    data = json.loads(raw)
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(raw)
    os.replace(tmp, path)
    return data


class PriceDB:
    """Local copy of prices.json, refreshed when older than max_age seconds (by download time)."""

    def __init__(self, path, max_age=REFRESH_HOURS * 3600, url=DATA_URL):
        self.path = path
        self.max_age = max_age
        self.url = url
        self.data = None
        self.loaded_at = 0
        self.error = None
        self.lock = threading.Lock()

    def get(self):
        with self.lock:
            now = time.time()
            if self.data and now - self.loaded_at < self.max_age:
                return self.data
            try:
                mtime = os.path.getmtime(self.path)
            except OSError:
                mtime = 0
            if now - mtime > self.max_age:
                try:
                    download(self.path, self.url)
                    self.error = None
                except Exception as e:          # keep using the old copy if there is one
                    self.error = str(e)
                    print('price download failed:', e, file=sys.stderr)
            try:
                with open(self.path, encoding='utf-8') as f:
                    self.data = json.load(f)
                self.loaded_at = now
            except Exception:
                pass
            return self.data


def parse(text):
    """Item text from Ctrl+C → (item_class, rarity, name, base, corrupted), or None."""
    lines = [l.strip() for l in text.replace('\r', '').split('\n')]
    if not lines or not lines[0].startswith('Item Class:'):
        return None
    cls = lines[0].split(':', 1)[1].strip()
    rarity = ''
    i = 1
    if i < len(lines) and lines[i].startswith('Rarity:'):
        rarity = lines[i].split(':', 1)[1].strip()
        i += 1
    head = []
    while i < len(lines) and not lines[i].startswith('--------'):
        if lines[i]:
            head.append(lines[i])
        i += 1
    corrupted = any(l == 'Corrupted' for l in lines)
    name = head[0] if head else ''
    base = head[1] if len(head) > 1 else ''
    return cls, rarity, name, base, corrupted


def fmt_price(p, d):
    r = d.get('exalted_per_div')
    if p >= 1 or not r:
        return f'{p:.2f} div'
    return f'{p:.2f} div (~{p * r:.0f} ex)'


def lookup(text, d):
    """(title, [(text, bold, italic)]) for an item, or None when the clipboard is not a PoE2 item
    or the item has no price on poe.ninja by design (rare/magic/normal gear)."""
    it = parse(text)
    if not it:
        return None
    cls, rarity, name, base, corrupted = it
    if not d:
        return name or cls, [('price data unavailable (could not download prices.json)', False, True)]
    if rarity == 'Unique':
        if name in d['uniques']:
            vs = d['uniques'][name]

            def line(v, bold):
                tag = ' (corrupted)' if v.get('corrupted') else ''
                ls = f", {v['listings']} listed" if v.get('listings') is not None else ''
                return (f"{v['base']}{tag}: {fmt_price(v['price'], d)}{ls}", bold, False)
            # the item's own base first (bold), other versions (Runeforged / Runemastered / plain) below
            own = [v for v in vs if v['base'] == base]
            other = sorted((v for v in vs if v['base'] != base), key=lambda v: -v['price'])
            out = [line(v, True) for v in own]
            if not own:
                out.append((f'{base or name}: not on poe.ninja', False, True))
            if corrupted and own and not any(v.get('corrupted') for v in own):
                out.append(('item is corrupted; price is for the uncorrupted version', False, True))
            if other:
                out.append(('other versions:', False, True))
                out += [line(v, False) for v in other]
            return name, out
        # unidentified unique: the first line is the base type; list the uniques on that base
        cands = [(n, v) for n, vs in d['uniques'].items() for v in vs if v['base'] == name]
        if cands:
            cands.sort(key=lambda c: -c[1]['price'])
            return f'Unidentified {name}', [(f"{n}: {fmt_price(v['price'], d)}", False, False)
                                            for n, v in cands[:6]]
        return name, [('not on poe.ninja', False, True)]
    if name in d['exchange']:
        return name, [(fmt_price(d['exchange'][name], d), True, False)]
    # priced by base type and rarity (Precursor Tablets): rare → base on line 2, magic → base inside the name
    bases = d.get('bases', {})
    b = base if rarity == 'Rare' and base in bases else next((k for k in bases if k == name or k in name), None)
    if b:
        vs = bases[b]
        return b, [(f"{var}: {fmt_price(vs[var]['price'], d)}", var == rarity, False)
                   for var in ('Normal', 'Magic', 'Rare') if var in vs]
    if rarity in ('Rare', 'Magic', 'Normal'):
        return None
    return name or cls, [('not on poe.ninja', False, True)]


def to_html(lines):
    out = []
    for t, b, i in lines:
        t = t.replace('&', '&amp;').replace('<', '&lt;')
        if b:
            t = f'<b>{t}</b>'
        if i:
            t = f'<i>{t}</i>'
        out.append(t)
    return '<br>'.join(out)


def to_plain(lines):
    return ' / '.join(t for t, _, _ in lines)
