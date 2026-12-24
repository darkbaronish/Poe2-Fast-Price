#!/usr/bin/env python3
"""Build prices.json from poe.ninja (run by .github/workflows/data.yml, a few times a day).

This is the only place that talks to poe.ninja: one request per category per run, with a descriptive
User-Agent, as poe.ninja's API guidelines ask (https://poe.ninja/docs/api). Clients download the result.

  python scripts/fetch_prices.py prices.json [--league "League Name"]
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request

API = 'https://poe.ninja/poe2/api'
# every PoE 2 category listed in poe.ninja's API docs
UNIQUE_TYPES = ['UniqueWeapons', 'UniqueArmours', 'UniqueAccessories', 'UniqueFlasks', 'UniqueCharms',
                'UniqueJewels', 'UniqueSanctumRelics', 'UniqueTablets']
STASH_OTHER_TYPES = ['PrecursorTablets']          # priced per base type and rarity ("variant")
EXCHANGE_TYPES = ['Currency', 'Fragments', 'Abyss', 'UncutGems', 'LineageSupportGems', 'Essences', 'SoulCores',
                  'Idols', 'Runes', 'Ritual', 'Expedition', 'Delirium', 'Breach', 'Verisium', 'Forgemarks']

REPO = os.environ.get('GITHUB_REPOSITORY', 'darkbaronish/Poe2-Fast-Price')
USER_AGENT = f'poe2-price-data/1.0 (+https://github.com/{REPO})'


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def default_league():
    for l in get(f'{API}/data/index-state')['economyLeagues']:
        if l['indexed'] and not l['hardcore'] and 'SSF' not in l['name']:
            return l['name']
    raise SystemExit('no indexed softcore league found')


def build(league):
    q = urllib.parse.quote(league)
    uniques = {}      # name -> [{base, price, listings, corrupted}]
    for t in UNIQUE_TYPES:
        for x in get(f'{API}/economy/stash/current/item/overview?league={q}&type={t}')['lines']:
            uniques.setdefault(x['name'], []).append({'base': x['baseType'], 'price': x['primaryValue'],
                                                      'listings': x.get('listingCount'),
                                                      'corrupted': x.get('corrupted', False)})
    bases = {}        # base type -> {rarity: {price, listings}}
    for t in STASH_OTHER_TYPES:
        for x in get(f'{API}/economy/stash/current/item/overview?league={q}&type={t}')['lines']:
            bases.setdefault(x['baseType'], {})[x.get('variant') or 'Normal'] = {
                'price': x['primaryValue'], 'listings': x.get('listingCount')}
    exchange = {}     # name -> price
    ex_rate = None
    for t in EXCHANGE_TYPES:
        d = get(f'{API}/economy/exchange/current/overview?league={q}&type={t}')
        p = {l['id']: l['primaryValue'] for l in d['lines']}
        for i in d['items']:
            if i['id'] in p:
                exchange[i['name']] = p[i['id']]
        ex_rate = ex_rate or d.get('core', {}).get('rates', {}).get('exalted')
    return {'league': league, 'time': time.time(), 'source': 'https://poe.ninja', 'unit': 'divine',
            'exalted_per_div': ex_rate, 'uniques': uniques, 'exchange': exchange, 'bases': bases}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--league')
    a = ap.parse_args()
    data = build(a.league or default_league())
    if len(data['uniques']) < 50 or len(data['exchange']) < 50:   # don't publish a broken file
        sys.exit(f"suspiciously small result: {len(data['uniques'])} uniques, {len(data['exchange'])} exchange")
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
    print(f"{data['league']}: {len(data['uniques'])} uniques, {len(data['exchange'])} exchange items, "
          f"{len(data['bases'])} base types")


if __name__ == '__main__':
    main()
