#!/usr/bin/env python3
"""Copies the public shop data from Firestore into index.html (the "shop-data" block) and the photos into /img.

Only the documents that changed since the last run are downloaded in full (data/state.json remembers the update times),
so a run costs about one small read per product. Nothing private is read: these collections are public on the website anyway.
"""
import base64, hashlib, io, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get('FS_BASE', 'https://firestore.googleapis.com/v1/projects/diamond-fashions/databases/(default)/documents')
# never put into the page: internal notes of Admin and the shop PC
DROP = {'social', 'hiName', 'hiDesc', 'hiSrc', 'pos', 'cost', 'buy', 'purchase', 'supplier'}
SHOP_KEYS = ['upi', 'cod', 'returnDays', 'waNumber', 'display', 'place', 'igUrl', 'fbUrl', 'ytUrl', 'hide', 'hideBnr', 'shopLat', 'shopLng', 'delKm', 'delFee', 'delStepKm', 'delStepFee', 'delMaxKm']
KEEP_DAYS = 14   # an old photo stays this long, for visitors who still have the older page open


def get(url):
    for n in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            err = e
    raise err


def val(v):
    k, x = next(iter(v.items()))
    if k == 'integerValue': return int(x)
    if k == 'nullValue': return None
    if k == 'mapValue': return {a: val(b) for a, b in x.get('fields', {}).items()}
    if k == 'arrayValue': return [val(b) for b in x.get('values', [])]
    if k == 'doubleValue' and float(x) == int(x): return int(x)
    return x


def listing(coll, mask):
    out, tok = [], ''
    while True:
        j = get('%s/%s?pageSize=300&%s%s' % (BASE, coll, '&'.join('mask.fieldPaths=' + m for m in mask), '&pageToken=' + tok if tok else ''))
        out += j.get('documents', [])
        tok = j.get('nextPageToken', '')
        if not tok: return out


def photo(src, folder):
    """data:image… -> a file named after its content; returns the path used on the website"""
    m = re.match(r'data:image/[a-z+.-]+;base64,(.+)$', src or '', re.S)
    if not m: return src if re.match(r'https?://', src or '') else ''
    raw = base64.b64decode(m.group(1)); h = hashlib.sha1(raw).hexdigest()[:16]
    big, small = 'img/%s/%s.jpg' % (folder, h), 'img/%s/%s-s.webp' % (folder, h)
    if not (os.path.exists(os.path.join(ROOT, big)) and os.path.exists(os.path.join(ROOT, small))):
        os.makedirs(os.path.join(ROOT, 'img', folder), exist_ok=True)
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
        if raw[:2] == b'\xff\xd8': open(os.path.join(ROOT, big), 'wb').write(raw)
        else: im.save(os.path.join(ROOT, big), 'JPEG', quality=84, optimize=True)
        s = im.copy(); s.thumbnail((440, 700) if folder == 'p' else (900, 900)); s.save(os.path.join(ROOT, small), 'WEBP', quality=74, method=6)
    return '/' + big


def main():
    path = os.path.join(ROOT, 'index.html'); html = open(path, encoding='utf-8').read()
    m = re.search(r'(<script type="application/json" id="shop-data">)(.*?)(</script>)', html, re.S)
    data = json.loads(m.group(2))
    sp = os.path.join(ROOT, 'data', 'state.json')
    state = json.load(open(sp)) if os.path.exists(sp) else {}
    old = state.get('docs', {}); docs = {}; at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'); changed = 0

    def full(coll, d):
        """the finished document: from the last run when it has not changed, otherwise downloaded"""
        nonlocal changed
        key = coll + '/' + d['name'].rsplit('/', 1)[1]
        o = old.get(key)
        if o and o['t'] == d['updateTime']: docs[key] = o; return o['d']
        changed += 1
        f = {k: val(v) for k, v in get('%s/%s' % (BASE, key)).get('fields', {}).items() if k not in DROP}
        if coll == 'products': f['photos'] = [x for x in (photo(s, 'p') for s in f.get('photos') or []) if x]
        else:
            for k in ('img', 'imgM'):
                if f.get(k): f[k] = photo(f[k], 'b')
        docs[key] = {'t': d['updateTime'], 'd': f}; return f

    prods = [full('products', d) for d in listing('products', ['code'])]
    if not prods: sys.exit('No products came back: nothing is changed')
    cfg = {d['name'].rsplit('/', 1)[1]: full('config', d) for d in listing('config', ['order'])}
    rate = {}
    for d in listing('reviews', ['pid', 'rating']):
        f = {k: val(v) for k, v in d.get('fields', {}).items()}
        if isinstance(f.get('rating'), int) and 1 <= f['rating'] <= 5 and f.get('pid'):
            r = rate.setdefault(f['pid'], [0, 0]); r[0] += 1; r[1] += f['rating']
    shop = dict(data['shop'])
    for k in SHOP_KEYS:
        v = (cfg.get('shop') or {}).get(k)
        if v is not None and (v != '' or k.endswith('Url')): shop[k] = v
    num = lambda x: x.get('order') or 0  # noqa: E731
    pick = lambda pre: sorted((dict(d, id=d.get('id') or i[len(pre):]) for i, d in cfg.items() if i.startswith(pre)), key=num)  # noqa: E731
    new = {'auto': 1, 'shop': shop, 'products': sorted((p for p in prods if not p.get('hidden')), key=num), 'track': {},
           'trates': cfg.get('trates'), 'bundles': pick('bundle_'), 'banners': [b for b in pick('banner_') if b.get('active') is not False],
           'ratings': {k: {'count': n, 'avg': s / n} for k, (n, s) in sorted(rate.items())}}
    before = {k: v for k, v in data.items() if k != 'at'}
    same = json.dumps(before, sort_keys=True) == json.dumps(new, sort_keys=True)
    # once a day the time is renewed even when nothing changed: the page checks it to know that this job is alive
    stale = not data.get('at') or data['at'][:10] != at[:10]
    if same and not stale: print('Nothing new,', len(prods), 'products'); return
    new['at'] = at
    js = json.dumps(new, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    open(path, 'w', encoding='utf-8').write(html[:m.start(2)] + js + html[m.end(2):])
    # photos nobody uses any more
    used = set(re.findall(r'img/[pb]/([0-9a-f]{16})', json.dumps(docs))); gone = state.get('gone', {}); today = at[:10]; keep = {}
    for folder in ('p', 'b'):
        dd = os.path.join(ROOT, 'img', folder)
        for n in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
            h = n[:16]
            if h in used: continue
            since = gone.get(h, today); keep[h] = since
            if (datetime.fromisoformat(today) - datetime.fromisoformat(since)).days >= KEEP_DAYS: os.remove(os.path.join(dd, n)); keep.pop(h, None)
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    json.dump({'docs': docs, 'gone': keep}, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    print(len(new['products']), 'products shown,', len(new['banners']), 'banners,', changed, 'documents downloaded, page', len(js) // 1024, 'KB of data')


main()
