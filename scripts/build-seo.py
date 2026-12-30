#!/usr/bin/env python3
"""Makes the pages that Google can find, from the shop data already inside index.html:
/item/<code>/ for each product with a photo and a price, /women/ /men/ … for a category with at least two of them,
/saree/, /tailoring/, plus sitemap.xml and robots.txt. Runs right after export-site-data.py; writes only what changed."""
import html, json, os, re, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://diamondfashions.in'
E = lambda s: html.escape(str(s), quote=True)  # noqa: E731
CATS = {'women': ('Women’s wear', 'महिलाओं के कपड़े', 'sarees, suits and ladies wear'), 'men': ('Men’s wear', 'पुरुषों के कपड़े', 'gents wear and suit fabric'),
        'boys': ('Boys’ wear', 'लड़कों के कपड़े', 'clothes for boys'), 'girls': ('Girls’ wear', 'लड़कियों के कपड़े', 'clothes for girls'),
        'kids': ('Kids & baby wear', 'बच्चों के कपड़े', 'clothes for babies and small children'), 'footwear': ('Footwear', 'जूते-चप्पल', 'sandals, slippers and shoes'),
        'jewellery': ('Artificial jewellery', 'आर्टिफिशियल ज्वेलरी', 'necklace sets, earrings and bangles'), 'beauty': ('Beauty & makeup', 'ब्यूटी', 'makeup and skin care'),
        'cookware': ('Kitchen items', 'बर्तन', 'cookers, pans and utensils'), 'stationery': ('Stationery', 'स्टेशनरी', 'notebooks, pens and school bags')}
# lines the owner has not confirmed yet are left out of these pages
UNSURE = re.compile(r'verif|not yet confirmed|to be confirmed|should be confirmed|only if confirmed|subject to actual', re.I)
CSS = '''*{box-sizing:border-box}body{margin:0;background:#FBF8F2;color:#0B1626;font:17px/1.6 Hind,system-ui,sans-serif}a{color:#6E5419}
header{background:#0B1626;padding:12px 16px}header a{display:flex;align-items:center;gap:12px;color:#F2EEE6;text-decoration:none;max-width:1000px;margin:0 auto;font-weight:600;letter-spacing:.12em}header img{width:40px;height:40px;border-radius:9px}header small{display:block;color:#CDAA5C;letter-spacing:0;font-size:14px;font-weight:400}
main{max-width:1000px;margin:0 auto;padding:14px 16px 40px}nav.bc{font-size:14px;color:#545B69;margin-bottom:12px}h1{font-size:27px;line-height:1.25;margin:0 0 6px}h2{font-size:20px;margin:30px 0 10px}.hi{color:#545B69;margin:0 0 12px}
.p{display:grid;gap:22px}@media(min-width:760px){.p{grid-template-columns:1fr 1fr}}.big{width:100%;height:auto;border-radius:16px;background:#F3EAD6;display:block}.th{display:flex;gap:8px;overflow-x:auto;margin-top:8px}.th img{width:84px;height:105px;object-fit:cover;border-radius:10px;flex:none}
.pr{font-size:30px;font-weight:700}.pr s{font-size:18px;color:#545B69;font-weight:400;margin-left:8px}.pr i{font-style:normal;font-size:15px;color:#1C6E45;margin-left:8px}
.b{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}.b a{flex:1 1 180px;text-align:center;min-height:50px;line-height:50px;border-radius:12px;font-weight:700;text-decoration:none;background:#CDAA5C;color:#0B1626}.b a.w{background:#1C6E45;color:#fff}
dl{display:grid;grid-template-columns:auto 1fr;gap:4px 16px;margin:0}dt{color:#545B69}dd{margin:0}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:18px 12px}.g a{color:inherit;text-decoration:none;line-height:1.35}.g img{width:100%;height:auto;aspect-ratio:4/5;object-fit:cover;border-radius:14px;display:block;margin-bottom:6px;background:#F3EAD6}.g b{display:block}
footer{background:#060D18;color:#C9C4B8;padding:24px 16px;font-size:15px}footer div{max-width:1000px;margin:0 auto}footer a{color:#E7C77A}'''


def clean(s):
    out = []
    for ln in str(s or '').split('\n'):
        if UNSURE.search(ln):
            ln = ' '.join(x for x in re.split(r'(?<=[.!?])\s+', ln) if not UNSURE.search(x)) if len(ln) > 160 else ''
        ln = re.sub(r'\s*as shown in (the )?photo', '', ln, flags=re.I).strip()
        if re.match(r'^[^:]{2,20}:\s*$', ln) or re.match(r'^(product details|package contents)\W*$', ln, re.I): continue
        if ln: out.append(ln)
    return out


def rs(n):
    s = str(int(n)); h, t = s[:-3], s[-3:]
    return '₹' + (re.sub(r'(?<=\d)(?=(\d\d)+$)', ',', h) + ',' if h else '') + t


def short(name):
    n = re.split(r'\s+[|–]\s+|\s+with\s+', name)[0].strip()
    return n if len(n) <= 48 else n[:48].rsplit(' ', 1)[0]


def cut(s, n):
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= n else s[:n].rsplit(' ', 1)[0].rstrip(',.;–- ') + '…'


def main():
    d = json.loads(re.search(r'id="shop-data">(.*?)</script>', open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read(), re.S).group(1))
    S = d['shop']; wa = S['waNumber']; tel = S['display']; files = {}; urls = [('/', None, [])]
    good = [p for p in d['products'] if p.get('photos') and p.get('price')]
    path = lambda p: '/item/%s/' % p['code'].lower()  # noqa: E731
    small = lambda s: s.replace('.jpg', '-s.webp') if s.startswith('/img/') else s  # noqa: E731
    full = lambda s: SITE + s if s.startswith('/') else s  # noqa: E731
    from urllib.parse import quote

    def page(url, title, desc, crumbs, body, ld, img, date=None, imgs=()):
        ld = ld + [{'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + u} for i, (n, u) in enumerate(crumbs)]}]
        bc = ' › '.join('<a href="%s">%s</a>' % (u, E(n)) if i < len(crumbs) - 1 else E(n) for i, (n, u) in enumerate(crumbs))
        files[url.strip('/') + '/index.html'] = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>%s</title>
<meta name="description" content="%s"><link rel="canonical" href="%s"><meta name="theme-color" content="#0B1626"><link rel="icon" type="image/png" href="/apple-touch-icon.png">
<meta property="og:site_name" content="Diamond Fashions"><meta property="og:type" content="website"><meta property="og:title" content="%s"><meta property="og:description" content="%s"><meta property="og:url" content="%s"><meta property="og:image" content="%s"><meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Hind:wght@400;600;700&amp;display=swap"><style>%s</style>
<script type="application/ld+json">%s</script></head><body>
<header><a href="/"><img src="/icon-192.png" alt="" width="40" height="40"><span>DIAMOND FASHIONS<small lang="hi">डायमंड फैशन्स, पुरंदरपुर</small></span></a></header>
<main><nav class="bc">%s</nav>%s</main>
<footer><div><b>Diamond Fashions</b>, Purandarpur, Uttar Pradesh 273162<br>Call / WhatsApp: <a href="tel:+%s">%s</a> · <a href="https://www.google.com/maps/search/?api=1&amp;query=%s,%s">Directions</a><br>%s</div></footer></body></html>
''' % (E(title), E(desc), SITE + url, E(title), E(desc), SITE + url, E(full(img)), CSS, json.dumps({'@context': 'https://schema.org', '@graph': ld}, ensure_ascii=False).replace('<', '\\u003c'), bc, body, wa, E(tel), S['shopLat'], S['shopLng'], '%%LINKS%%')
        urls.append((url, date, [full(x) for x in imgs]))

    def grid(ps): return '<div class="g">' + ''.join('<a href="%s"><img src="%s" alt="%s" loading="lazy" width="440" height="550"><b>%s</b>%s%s</a>' % (path(p), E(small(p['photos'][0])), E(p['name']), E(short(p['name'])), rs(p['price']), ' / metre' if p.get('unit') == 'm' else '') for p in ps) + '</div>'

    def ask(t): return 'https://wa.me/%s?text=%s' % (wa, quote(t))

    pays = 'Home delivery within %s km, Cash on Delivery or UPI, %s-day returns.' % (S.get('delMaxKm', 10), S.get('returnDays', 3))
    # ---- categories
    lists, made = [], {}
    for k, (en, hi, what) in CATS.items():
        ps = [p for p in good if p['cat'] == k][::-1]
        if len(ps) >= 2: lists.append(('/%s/' % k, en, hi, what, ps, k)); made[k] = '/%s/' % k
    sar = [p for p in good if p['cat'] == 'women' and p.get('art') == 'saree'][::-1]
    if len(sar) >= 2: lists.append(('/saree/', 'Sarees', 'साड़ी', 'sarees for weddings, festivals and daily wear', sar, None))
    for u, en, hi, what, ps, k in lists:
        low = min(p['price'] for p in ps if p.get('unit') != 'm') if any(p.get('unit') != 'm' for p in ps) else None
        more = sorted({p['name'] for p in d['products'] if k and p['cat'] == k and p not in good})
        body = '<h1>%s in Purandarpur</h1><p class="hi" lang="hi">पुरंदरपुर में %s: डायमंड फैशन्स</p><p>Diamond Fashions is a clothes shop in Purandarpur, Uttar Pradesh. See our %s%s. %s</p>%s' % (E(en), E(hi), E(what), ', from ' + rs(low) if low else '', E(pays), grid(ps))
        if more: body += '<h2>Also at our shop</h2><p>%s. Ask us for photos and prices.</p>' % E(', '.join(more))
        body += '<div class="b"><a href="/">See everything</a><a class="w" href="%s">Ask on WhatsApp</a></div>' % E(ask('Hello Diamond Fashions! I would like to see your %s.' % en.lower()))
        page(u, '%s in Purandarpur%s | Diamond Fashions' % (en, ' from ' + rs(low) if low else ''), cut('%s at Diamond Fashions, Purandarpur, UP%s. %s' % (en, ': from ' + rs(low) if low else '', pays), 158), [('Home', '/'), (en, u)], body,
             [{'@type': 'CollectionPage', 'name': en + ' in Purandarpur', 'url': SITE + u, 'mainEntity': {'@type': 'ItemList', 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + path(p)} for i, p in enumerate(ps)]}}],
             ps[0]['photos'][0], max((p.get('updated') or '')[:10] for p in ps) or None)
    # ---- tailoring
    svc = [('Suit stitching', 'सूट सिलाई'), ('Blouse stitching', 'ब्लाउज़ सिलाई'), ('Fall-pico', 'फॉल-पीको'), ('Shirt stitching', 'शर्ट सिलाई'), ('Pant stitching', 'पैंट सिलाई'), ('Kurta pajama', 'कुर्ता-पायजामा'), ('Fitting and alteration', 'फिटिंग व ऑल्टरेशन')]
    if 'silai' not in (S.get('hide') or []) and 'tailor' not in (S.get('hide') or []):
        fab = [p for p in good if p.get('unit') == 'm']
        page('/tailoring/', 'Ladies and Gents Tailor in Purandarpur | Diamond Fashions', 'Tailoring centre in Purandarpur, UP: suit, blouse, shirt, pant and kurta pajama stitching, fall-pico, fitting and alteration. Book online or on WhatsApp.', [('Home', '/'), ('Tailoring', '/tailoring/')],
             '<h1>Ladies and gents tailor in Purandarpur</h1><p class="hi" lang="hi">पुरंदरपुर में लेडीज़ और जेंट्स सिलाई सेंटर</p><p>Diamond Fashions has its own tailoring centre in Purandarpur. Bring your cloth, or choose fabric by the metre at the shop.</p><h2>What we stitch</h2><ul>%s</ul><div class="b"><a href="/#tailor">Book your stitching</a><a class="w" href="%s">Ask on WhatsApp</a></div>%s' % (
                 ''.join('<li>%s <span lang="hi">(%s)</span></li>' % x for x in svc), E(ask('Hello Diamond Fashions! I want to get clothes stitched.')), '<h2>Fabric by the metre</h2>' + grid(fab) if fab else ''),
             [{'@type': 'Service', 'serviceType': 'Tailoring', 'name': 'Ladies and gents tailoring', 'areaServed': 'Purandarpur, Uttar Pradesh', 'provider': {'@type': 'ClothingStore', 'name': 'Diamond Fashions', 'url': SITE + '/'}}], '/og-image.jpg')
    # ---- products
    for p in good:
        u = path(p); n = p['name']; m = p.get('unit') == 'm'; st = p.get('stock') or {}; nums = [x for x in st.values() if isinstance(x, (int, float))]
        have = p.get('inStock') is not False and not (nums and len(nums) == len(st) and sum(nums) <= 0) and not (m and (p.get('stockM') or 0) <= 0)
        text = clean(p.get('desc')) ; text += [x for x in clean(p.get('longDesc')) if x not in text]
        facts = []; paras = []
        for x in text + clean(p.get('details')):
            mm = re.match(r'^[-•*]?\s*([^:.]{2,24}):\s+(.{2,120})$', x)
            if mm and mm[1].isupper(): paras.append(mm[1].capitalize() + ': ' + mm[2])
            elif mm:
                if mm[1].lower() not in [f[0].lower() for f in facts]: facts.append((mm[1], mm[2]))
            else: paras.append(re.sub(r'^[-•*]\s*', '', x))
        if p.get('sizes'): facts.append(('Sizes', p['sizes']))
        facts.append(('Item number', p['code']))
        off = round((1 - p['price'] / p['mrp']) * 100) if p.get('mrp') and p['mrp'] > p['price'] else 0
        cat = CATS.get(p['cat'], ('Products', '', '')); crumbs = [('Home', '/')] + ([(cat[0], made[p['cat']])] if p['cat'] in made else []) + [(short(n), u)]
        price = rs(p['price']) + (' / metre' if m else '')
        rel = [x for x in good if x is not p and x['cat'] == p['cat']][:4] or [x for x in good if x is not p][:4]
        body = '<div class="p"><div><img class="big" src="%s" alt="%s" fetchpriority="high">%s</div><div><h1>%s</h1><div class="pr">%s%s%s</div><p>%s</p><div class="b"><a href="/#p-%s">%s</a><a class="w" href="%s">Ask on WhatsApp</a></div><dl>%s</dl></div></div>%s<h2>More from the shop</h2>%s' % (
            E(p['photos'][0]), E(n), '<div class="th">%s</div>' % ''.join('<a href="%s"><img src="%s" alt="%s, photo %d" loading="lazy" width="84" height="105"></a>' % (E(x), E(small(x)), E(short(n)), i + 2) for i, x in enumerate(p['photos'][1:12])) if len(p['photos']) > 1 else '',
            E(n), price, '<s>%s</s>' % rs(p['mrp']) if off else '', '<i>%d%% off</i>' % off if off else '', 'In stock at Diamond Fashions, Purandarpur. ' + E(pays) if have else 'Out of stock now. Ask us when it comes again.',
            E(p['code']), 'Order online' if have else 'Open in the shop', E(ask('Hello Diamond Fashions! I want to know about %s (%s): %s' % (short(n), p['code'], SITE + u))), ''.join('<dt>%s</dt><dd>%s</dd>' % (E(a), E(b)) for a, b in facts),
            '<h2>About this item</h2>' + ''.join('<p>%s</p>' % E(x) for x in paras) if paras else '', grid(rel))
        offer = {'@type': 'Offer', 'url': SITE + u, 'price': p['price'], 'priceCurrency': 'INR', 'availability': 'https://schema.org/' + ('InStock' if have else 'OutOfStock'), 'itemCondition': 'https://schema.org/NewCondition', 'seller': {'@type': 'ClothingStore', 'name': 'Diamond Fashions'}}
        if m: offer['priceSpecification'] = {'@type': 'UnitPriceSpecification', 'price': p['price'], 'priceCurrency': 'INR', 'referenceQuantity': {'@type': 'QuantitativeValue', 'value': 1, 'unitCode': 'MTR'}}
        page(u, '%s – %s | Diamond Fashions' % (short(n), price), cut('%s, %s%s. %s %s' % (short(n), price, ' (%d%% off)' % off if off else '', 'Diamond Fashions, Purandarpur.', paras[0] if paras else pays), 158), crumbs, body,
             [{'@type': 'Product', 'name': n, 'sku': p['code'], 'image': [full(x) for x in p['photos'][:6]], 'description': cut(' '.join(paras) or n, 900), 'offers': offer}], p['photos'][0], (p.get('updated') or '')[:10] or None, p['photos'][:6])
    links = [('/', 'Shop')] + [(u, en) for u, en, *_ in lists] + ([('/tailoring/', 'Tailoring')] if 'tailoring/index.html' in files else [])
    li = ' · '.join('<a href="%s">%s</a>' % (u, E(t)) for u, t in links)
    files = {k: v.replace('%%LINKS%%', li) for k, v in files.items()}
    files['sitemap.xml'] = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n' + ''.join(
        '<url><loc>%s</loc>%s%s</url>\n' % (SITE + u, '<lastmod>%s</lastmod>' % dt if dt else '', ''.join('<image:image><image:loc>%s</image:loc></image:image>' % E(x) for x in im)) for u, dt, im in urls) + '</urlset>\n'
    files['robots.txt'] = 'User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' % SITE
    # ---- write, and remove pages of products that are gone
    rec = os.path.join(ROOT, 'data', 'pages.json'); old = json.load(open(rec)) if os.path.exists(rec) else []; n = 0
    for f in set(old) - set(files): shutil.rmtree(os.path.dirname(os.path.join(ROOT, f)), ignore_errors=True); n += 1
    os.makedirs(os.path.dirname(rec), exist_ok=True)
    files['data/pages.json'] = json.dumps(sorted(k for k in files if k.endswith('/index.html')), indent=0) + '\n'
    files['data/links.json'] = json.dumps(links, ensure_ascii=False) + '\n'
    for f, t in files.items():
        q = os.path.join(ROOT, f)
        if os.path.exists(q) and open(q, encoding='utf-8').read() == t: continue
        os.makedirs(os.path.dirname(q), exist_ok=True); open(q, 'w', encoding='utf-8').write(t); n += 1
    # the list of links in the shop page itself
    ip = os.path.join(ROOT, 'index.html'); h = open(ip, encoding='utf-8').read()
    js = json.dumps({'cats': links[1:], 'items': sorted(p['code'] for p in good)}, ensure_ascii=False).replace('<', '\\u003c')
    ns = ''.join('<li><a href="%s">%s</a></li>' % (path(p), E(p['name'])) for p in good)
    h2 = re.sub(r'(<script type="application/json" id="seo-links">).*?(</script>)', lambda m: m[1] + js + m[2], h, flags=re.S)
    h2 = re.sub(r'(<noscript id="seo-ns">).*?(</noscript>)', lambda m: m[1] + '<h1>Diamond Fashions: clothes shop and tailoring in Purandarpur</h1><p>%s</p><ul>%s</ul>' % (li, ns) + m[2], h2, flags=re.S)
    if h2 != h: open(ip, 'w', encoding='utf-8').write(h2); n += 1
    print(len(urls), 'pages for Google,', n, 'files written')


main()
