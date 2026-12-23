#!/usr/bin/env python3
"""Builds the static pages of the site from data/catalog.json, data/services.json and the shared parts of index.html.

    python3 tools/build-pages.py          (run from anywhere; writes into the repository)

Writes:   shop.html                    -> /shop                the shop entry: two tiles, Hairstyling and Outfit
          shop/hairstyling.html        -> /shop/hairstyling    the products, filters, cart, memberships
          shop/outfit.html             -> /shop/outfit         the clothing collection, each piece opens /prodotti/<slug>
          servizi.html                 -> /servizi
          ordine.html                  -> /ordine
          privacy.html, condizioni.html -> /privacy, /condizioni     legal pages, text in data/legal/<name>.<lang>.html
          prodotti/<slug>.html         -> /prodotti/<slug>     one page per product
          servizi/<slug>.html          -> /servizi/<slug>      one page per service
          en/index.html, en/shop.html, en/services.html, en/order.html, en/privacy.html, en/terms.html,
                                       en/products/<slug>.html, en/services/<slug>.html
                                       -> the same pages in English under /en/
          js/en.js                     -> the Italian->English dictionary the scripts use on the English pages
          sitemap.xml, llms.txt        -> every page with its twin, and a plain-text summary for AI answer engines
Updates:  the service-group teaser on the home page (between <!--gen:svc-groups--> markers)

English: data/en.json maps each Italian phrase to its English version, data/catalog.en.json and data/services.en.json hold the
translated product and service copy. Run with --check to build everything in memory and fail if an English page still has Italian
in it, or a script asks for a phrase the dictionary does not have.

The header, footer, cart drawer, checkout and booking sheet are copied from the <!--shared:...--> blocks of index.html, and the
inline pre-paint script is copied byte for byte (the CSP allows exactly one hash). No dependencies, no build step on Netlify:
the generated files are committed. Edit the data files or index.html, run this, commit the result.
"""
import hashlib
import html as H
import json
import os
import re
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n

SITE = 'https://dartabarberstudio.it'   # absolute URLs (canonical, hreflang, og, JSON-LD, sitemap); www redirects here
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
esc = lambda s: H.escape(str(s), quote=True)


def read(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f:
        return f.read()


def write(p, s):
    full = os.path.join(ROOT, p)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as f:
        f.write(s)


LANG = 'it'


def eur(c):
    if LANG == 'en':
        return f"€{c // 100}" if c % 100 == 0 else f"€{c / 100:.2f}"
    return f"{c // 100}€" if c % 100 == 0 else f"{c / 100:.2f}".replace('.', ',') + '€'


MAP = json.loads(read('data/en.json'))


def tr(s, **kw):
    """A phrase made in Python (it has numbers or prices in it): Italian as written, or its English version."""
    out = MAP.get(s, s) if LANG == 'en' else s
    for k, v in kw.items():
        out = out.replace('{' + k + '}', str(v))
    return out


CAT_IT = json.loads(read('data/catalog.json'))
SVC_IT = json.loads(read('data/services.json'))
CAT_EN = json.loads(read('data/catalog.en.json'))
SVC_EN = json.loads(read('data/services.en.json'))
STAMP_RE = re.compile(r'((?:src|href)="/(?:js|css)/[^"?]+)(?:\?v=[0-9a-f]+)?"')      # an asset URL, with or without its ?v= stamp
INDEX = STAMP_RE.sub(lambda m: m.group(1) + '"', read('index.html'))
CAT = SVC = PRODUCTS = CLOTHES = BYID = CATLABEL = SERVICES = None


def merged(base, over):
    """base with the translated fields of `over` laid on top (dicts merge, everything else is replaced)."""
    if isinstance(base, dict) and isinstance(over, dict):
        return {k: merged(base[k], over[k]) if k in over else base[k] for k in base}
    return over


def set_lang(lang):
    """Points the generator at the Italian data or the English data (the Italian files with the translated fields laid on top)."""
    global LANG, CAT, SVC, PRODUCTS, CLOTHES, BYID, CATLABEL, SERVICES
    LANG = lang
    CAT, SVC = CAT_IT, SVC_IT
    if lang == 'en':
        CAT = dict(CAT_IT, coupons=merged(CAT_IT['coupons'], CAT_EN['coupons']),
                   cats=[dict(c, label=CAT_EN['cats'][c['id']]) for c in CAT_IT['cats']],
                   products=[merged(p, CAT_EN['products'][p['id']]) for p in CAT_IT['products']])
        SVC = dict(SVC_IT, note=SVC_EN['note'],
                   services=[merged(x, SVC_EN['services'][x['slug']]) for x in SVC_IT['services']])
    PRODUCTS = [p for p in CAT['products'] if p['cat'] != 'outfit']   # hair and beard
    CLOTHES = [p for p in CAT['products'] if p['cat'] == 'outfit']    # the collection: sizes are its variants, all at one price
    BYID = {p['id']: p for p in CAT['products']}
    CATLABEL = {c['id']: c['label'] for c in CAT['cats']}
    SERVICES = SVC['services']


set_lang('it')
TRANSPARENT = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw=='


def shared(name):
    m = re.search(r'<!--shared:%s-->(.*?)<!--/shared:%s-->' % (name, name), INDEX, re.S)
    if not m:
        raise SystemExit('missing shared block: ' + name)
    return m.group(1)


INLINE = re.search(r'<script>/\* set layout flags.*?</script>', INDEX, re.S).group(0)
icon = lambda i: f'<svg class="i" aria-hidden="true"><use href="#{i}"/></svg>'


# ---------------------------------------------------------------- data helpers
def default_variant(p):
    return (p['variants'][1] if len(p['variants']) > 1 else p['variants'][0]) if p.get('variants') else None


def price_text(p):
    if len({v['price'] for v in p.get('variants', [])}) > 1:
        return tr('da {price}', price=eur(p['variants'][0]['price']))
    return tr('{price} /mese', price=eur(p['price'])) if p.get('recurring') else eur(p['price'])


def unit_price(p):
    v = default_variant(p)
    return v['price'] if v else p['price']


def kit_saving(p):
    return sum(BYID[i]['price'] for i in p['items']) - p['price'] if p.get('items') else 0


def related_products(p):
    if p['cat'] == 'outfit':                                  # with a top the two trousers, with trousers three tops; then the rest
        trousers = lambda x: x['id'].startswith('pantalone')
        return sorted((x for x in CLOTHES if x['id'] != p['id']), key=lambda x: trousers(x) == trousers(p))[:3]
    others = [x for x in PRODUCTS if x['id'] != p['id']]
    return ([x for x in others if x['cat'] != p['cat']] + [x for x in others if x['cat'] == p['cat']])[:3]


def thumb(p, w='a'):
    return f"/img/p/{p['slug']}-{w}.webp"   # the dark photographic poster: og:image and JSON-LD only


def cut(p, small=False, v=None):
    """The product cut out on transparency (img/cut/<slug>.webp, 1000 px tall; -m 560 px): what the light pages show."""
    if p['cat'] == 'outfit':
        return f"/img/capi/{p['slug']}{'-m' if small else ''}.webp"
    look = f"-{v['id']}" if p.get('digital') and v else ''    # gift card: one picture per amount, without an amount the three together
    return f"/img/cut/{p['slug']}{look}{'-m' if small else ''}.webp"


def mini(p):
    return (f'<a class="mini" href="/prodotti/{p["slug"]}"><img src="{cut(p, True)}" alt="" width="96" height="96" loading="lazy" decoding="async">'
            f'<span><b>{esc(p["name"])}</b><small>{esc(price_text(p))}</small></span></a>')


# ---------------------------------------------------------------- page shell
LEFT = []   # Italian text found on English pages without a translation (reported by --check)


def switch_link(alt):
    """The language link of the header: on an Italian page it leads to the English twin, and the other way round."""
    if LANG == 'it':
        return f'<a class="lang-sw" id="langSw" href="{alt}" hreflang="en" lang="en" aria-label="Read this site in English">EN</a>'
    return f'<a class="lang-sw" id="langSw" href="{alt}" hreflang="it" lang="it" aria-label="Leggi il sito in italiano">IT</a>'


def set_switch(html, alt):
    out, n = re.subn(r'<a class="lang-sw"[^>]*>.*?</a>', lambda m: switch_link(alt), html, count=1, flags=re.S)
    if n != 1:
        raise SystemExit('the header has no language link (<a class="lang-sw">)')
    return out


def alternates(urls):
    return (f'<link rel="alternate" hreflang="it" href="{SITE}{urls["it"]}">\n'
            f'<link rel="alternate" hreflang="en" href="{SITE}{urls["en"]}">\n'
            f'<link rel="alternate" hreflang="x-default" href="{SITE}{urls["it"]}">')


def finish(html, urls):
    """Last step of every page: on the English ones, translate it, point its links at /en/, load the dictionary."""
    if LANG == 'en':
        html, left = i18n.translate_html(html, MAP)
        LEFT.extend(left)
        html = i18n.localize_links(html)
        html = html.replace('<html lang="it">', '<html lang="en">', 1)
        html = html.replace('<script defer src="/js/vendor/anime.umd.min.js"></script>',
                            '<script defer src="/js/en.js"></script>\n<script defer src="/js/vendor/anime.umd.min.js"></script>', 1)
        html = html.replace('<link rel="preload" as="fetch" href="/data/catalog.json" crossorigin="anonymous">',
                            '<link rel="preload" as="fetch" href="/data/catalog.json" crossorigin="anonymous">\n'
                            '<link rel="preload" as="fetch" href="/data/catalog.en.json" crossorigin="anonymous">', 1)
    own = SITE + urls[LANG]
    html = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{own}">', html, count=1)
    html = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{own}">', html, count=1)
    html = re.sub(r'<meta property="og:locale" content="[^"]*">', f'<meta property="og:locale" content="{"en_GB" if LANG == "en" else "it_IT"}">', html, count=1)
    return set_switch(html, urls['en' if LANG == 'it' else 'it'])


U = lambda h: i18n.localize_href(h) if LANG == 'en' else h


def page(title, desc, body_class, main, scripts, urls, og=None, jsonld=None, preload_catalog=True, head_extra='', trail=None, index=True):
    robots = '' if index else '<meta name="robots" content="noindex">\n'   # only the order page stays out of search results
    blocks = ([jsonld] if isinstance(jsonld, dict) else list(jsonld or [])) + ([trail_ld(trail, urls)] if trail else [])
    ld = ''.join('\n<script type="application/ld+json">' + json.dumps(b, ensure_ascii=False).replace('</', '<\\/') + '</script>' for b in blocks)
    og_img = f'\n<meta property="og:image" content="{ABS(og)}">' if og else ''
    pre = '\n<link rel="preload" as="fetch" href="/data/catalog.json" crossorigin="anonymous">' if preload_catalog else ''
    js = '\n'.join(f'<script defer src="/js/{s}"></script>' for s in ['vendor/anime.umd.min.js'] + scripts)
    html = f'''<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{robots}<meta name="theme-color" content="#0b0b0a">
<link rel="canonical" href="{SITE}{urls[LANG]}">
{alternates(urls)}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Darta Barber Studio">
<meta property="og:locale" content="it_IT">
<meta property="og:url" content="{SITE}{urls[LANG]}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">{og_img}
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" as="font" type="font/woff2" href="/fonts/BarlowCondensed-800.woff2" crossorigin>
<link rel="preload" as="font" type="font/woff2" href="/fonts/Barlow-400.woff2" crossorigin>{head_extra}{pre}
{INLINE}
<link rel="stylesheet" href="/css/styles.css">
<link rel="stylesheet" href="/css/shop.css">
<link rel="stylesheet" href="/css/pages.css">{ld}
</head>
<body class="page-inner {body_class}">

{shared('sprite')}
{shared('header')}

{main}

{shared('footer')}

{shared('tail')}
{shared('dialogs')}

{js}
</body>
</html>
'''
    return finish(html, urls)


def crumbs(*items):
    out = ['<a href="/">Home</a>']
    for i, it in enumerate(items):
        out.append('<span aria-hidden="true">/</span>')
        out.append(f'<a href="{it[1]}">{esc(it[0])}</a>' if it[1] else f'<span aria-current="page">{esc(it[0])}</span>')
    return '<nav class="crumbs" aria-label="Percorso">' + ''.join(out) + '</nav>'


ABS = lambda path: path if path.startswith('http') else SITE + path   # og:image and JSON-LD need absolute URLs


def trail_ld(items, urls):
    """The breadcrumb of the page as schema.org BreadcrumbList (the same items as crumbs(); the last one is this page).
    JSON-LD sits in a <script>, which translate_html skips, so the names are translated here."""
    names = [('Home', '/')] + list(items)
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': tr(n), 'item': SITE + (U(h) if h else urls[LANG])} for i, (n, h) in enumerate(names)]}


# ---------------------------------------------------------------- shop
def glow(p):
    """The product's stage colour as 'r,g,b' (catalog look.glow): lights the shop card and the product stage."""
    return ','.join(str(c) for c in (p.get('look') or {}).get('glow') or (108, 192, 184))


def shop_order():
    """Best sellers first (catalog "best": true), then the catalog order."""
    return sorted(PRODUCTS, key=lambda p: not p.get('best'))


def card(p, i):
    quick = not p.get('variants')
    badge = f'<span class="pcard-badge">{esc(tr("Risparmi {amount}", amount=eur(kit_saving(p))))}</span>' if kit_saving(p) > 0 else ''
    if p.get('best'):
        badge += f'<span class="pcard-badge pcard-best">{esc(tr("Best seller"))}</span>'
    label = tr('{name}, {price}. Apri la pagina del prodotto', name=p['name'], price=price_text(p))
    add_aria = esc(tr('Aggiungi {name} al carrello', name=p['name']))
    choose_aria = esc(tr("Scegli l'importo: {name}", name=p['name']))
    if quick:
        buy = f'<button class="pcard-add" type="button" data-add="{p["id"]}" aria-label="{add_aria}">{icon("s-plus")}<span>{esc(tr("Aggiungi"))}</span></button>'
    else:
        buy = f'<a class="pcard-add" href="/prodotti/{p["slug"]}" aria-label="{choose_aria}">{icon("s-arrow")}<span>{esc(tr("Aggiungi"))}</span></a>'
    feature = ' feature' if p.get('items') else ''
    return f'''<article class="pcard rv shot{feature}" data-id="{p["id"]}" data-cat="{p["cat"]}" style="--i:{i % 3};--glow:{glow(p)}">
  <a class="pcard-media" href="/prodotti/{p["slug"]}" aria-label="{esc(label)}">
    <span class="pcard-no">/{p["no"]}</span>
    <span class="pcard-cat">{esc(CATLABEL.get(p["cat"], p["cat"]))}</span>
    <img class="pcard-img a ready" src="{cut(p, True)}" srcset="{cut(p, True)} 1x, {cut(p)} 2x" alt="" {'fetchpriority="high" ' if i < 2 else ''}loading="{'eager' if i < 3 else 'lazy'}" decoding="async">
    {badge}
  </a>
  <div class="pcard-body">
    <div><h2 class="pcard-name"><a href="/prodotti/{p["slug"]}">{esc(p["name"])}</a></h2><p class="pcard-tag">{esc(p["tag"])} · {esc(p["size"])}</p></div>
    <div class="pcard-buy"><span class="pcard-price num">{esc(price_text(p))}</span>{buy}</div>
  </div>
</article>'''


PERKS = (f'<ul class="perks"><li>{icon("s-store")}Ritiro gratis in salone</li><li>{icon("s-truck")}Spedizione gratis da 40&euro;</li></ul>')
SHOP_SCRIPTS = ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'main.js']   # every shop page has the cart and the checkout


def other_shop(href, label):
    return f'<div class="cta-row shop-other"><a class="btn btn-g" href="{href}">{esc(label)}{icon("s-arrow")}</a></div>'


def shop_tiles(level):
    """The three doors of the shop (the same tiles as the home page). The ids keep old /shop#hairstyle and /shop#outfit links on target."""
    return f'''<div class="shops-row">
        <a class="shop-tile rv" id="hairstyle" href="/shop/hairstyling"><img src="/img/shop/hairstyling-m.webp" srcset="/img/shop/hairstyling-m.webp 800w, /img/shop/hairstyling.webp 1400w" sizes="(min-width:900px) 46vw, 92vw" alt="I prodotti Darta sullo scaffale del salone" width="1400" height="1045" decoding="async"><span class="shop-tile-t"><{level}>Hairstyling</{level}><span>I prodotti di Thomas per capelli e barba.</span><span class="shop-tile-go">Entra nello shop{icon("s-arrow")}</span></span></a>
        <a class="shop-tile rv" id="outfit" style="--i:1" href="/shop/outfit"><img src="/img/capi/gruppo-m.webp" srcset="/img/capi/gruppo-m.webp 900w, /img/capi/gruppo.webp 1600w" sizes="(min-width:900px) 46vw, 92vw" alt="I quattro modelli Darta visti dall'alto con i capi della collezione" width="1600" height="1200" decoding="async"><span class="shop-tile-t"><{level}>Outfit</{level}><span>La collezione Darta: t-shirt, maglie, overshirt e pantaloni.</span><span class="shop-tile-go">Entra nello shop{icon("s-arrow")}</span></span></a>
        <a class="shop-tile shop-tile-gift rv" id="gift" href="/prodotti/gift-card"><img src="/img/cut/gift-card-m.webp" srcset="/img/cut/gift-card-m.webp 560w, /img/cut/gift-card.webp 1000w" sizes="(min-width:900px) 560px, 92vw" alt="Le tre gift card Darta, da 20, 50 e 100€" width="1000" height="1000" decoding="async"><span class="shop-tile-t"><{level}>Gift card</{level}><span>Un taglio, la barba o un prodotto: sceglie chi la riceve.</span><span class="shop-tile-go">Scegli l'importo{icon("s-arrow")}</span></span></a>
      </div>'''


def shop_page():
    """/shop: the entry, two tiles. Kept so every old link, bookmark and the cart's return path still lands somewhere useful."""
    main = f'''<main id="top">
  <section class="sec shop shop-top" aria-labelledby="shopTitle">
    <div class="wrap">
      {crumbs(('Shop', None))}
      <p class="eyebrow rv">Shop online</p>
      <h1 class="d h2" id="shopTitle" style="margin-top:1rem"><span class="ln"><span class="rv">Lo shop</span></span><span class="ln"><span class="rv" style="--i:1"><em>Darta.</em></span></span></h1>
      <p class="lead rv shop-intro">I prodotti per capelli e barba che Thomas usa in salone, e i capi della collezione Darta.</p>
      {shop_tiles('h2')}
    </div>
  </section>
</main>'''
    return page('Shop | Darta Barber Studio, Pescara',
                "Lo shop di Darta Barber Studio: i prodotti per capelli e barba che Thomas usa in salone, con ritiro gratis o spedizione in Italia, e la collezione di abbigliamento Darta.",
                'page-shop page-shop-home', main, SHOP_SCRIPTS, {'it': '/shop', 'en': '/en/shop'},
                og='/img/shop/hairstyling.webp', preload_catalog=False, trail=[('Shop', None)])


def hairstyling_page():
    filters = ''.join(f'<button class="fbtn" type="button" data-cat="{c["id"]}" aria-pressed="{"true" if c["id"] == "tutti" else "false"}">{esc(c["label"])}</button>' for c in CAT['cats'])
    cards = '\n'.join(card(p, i) for i, p in enumerate(shop_order()))
    main = f'''<main id="top">
  <section class="sec shop shop-top" aria-labelledby="shopTitle">
    <div class="wrap">
      {crumbs(('Shop', '/shop'), ('Hairstyling', None))}
      <div class="shop-head">
        <div>
          <p class="eyebrow rv">Hairstyling</p>
          <h1 class="d h2" id="shopTitle" style="margin-top:1rem"><span class="ln"><span class="rv">Il banco</span></span><span class="ln"><span class="rv" style="--i:1">di <em>Thomas.</em></span></span></h1>
        </div>
        <div class="shop-side">
          <p class="lead rv">Quello che usa sulla poltrona, da portare a casa. Ritiro gratis in salone oppure spedizione in tutta Italia.</p>
          {PERKS}
          <p class="note rv" style="margin-top:1rem">Resi: i prodotti aperti non si possono rendere.</p>
        </div>
      </div>
      <div class="shop-banner rv"><img src="/img/shop/hairstyling-m.webp" srcset="/img/shop/hairstyling-m.webp 800w, /img/shop/hairstyling.webp 1400w" sizes="(min-width:1320px) 1200px, 92vw" alt="I prodotti Darta sullo scaffale del salone" width="1400" height="1045" loading="lazy" decoding="async"></div>
      <div class="shop-bar">
        <div class="filters" id="filters" role="group" aria-label="Filtra per categoria">{filters}</div>
        <p class="count num" id="shopCount" aria-live="polite">{esc(tr("{n} prodotti", n=len(PRODUCTS)))}</p>
      </div>
      <div class="shelf" id="shelf">
{cards}
      </div>
      {other_shop('/shop/outfit', 'Guarda la collezione Outfit')}
    </div>
  </section>
  {plans_html()}
</main>'''
    ld = {'@context': 'https://schema.org', '@type': 'ItemList', 'name': tr('Prodotti per capelli e barba'), 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'url': SITE + U(f'/prodotti/{p["slug"]}'), 'name': p['name']} for i, p in enumerate(shop_order())]}
    return page('Prodotti per capelli e barba | Shop Darta Barber Studio',
                "Lo shop di Darta Barber Studio: pomata per capelli, polvere volumizzante, olio da barba, lacca ecologica, crema ricci e curl control. Ritiro gratis in salone o spedizione in Italia.",
                'page-shop', main, SHOP_SCRIPTS[:-1] + ['shop.js', 'main.js'], {'it': '/shop/hairstyling', 'en': '/en/shop/hairstyling'},
                og=thumb(PRODUCTS[0]), jsonld=ld, trail=[('Shop', '/shop'), ('Hairstyling', None)],
                head_extra=f'\n<link rel="preload" as="image" href="{cut(PRODUCTS[0], True)}" fetchpriority="high">')


def has_worn(p):
    """True when the piece has photos on the model (img/p/<slug>-a and -b)."""
    return os.path.exists(os.path.join(ROOT, f'img/p/{p["slug"]}-b.webp'))


def capo(p):
    """A card of the collection: the piece front and back, the whole card opens its page."""
    def pic(name, a, extra=''):
        return (f'<img{extra} src="/img/capi/{name}.webp" srcset="/img/capi/{name}-m.webp 360w, /img/capi/{name}.webp 640w" '
                f'sizes="(min-width:1100px) 22vw, 46vw" width="640" height="853" loading="lazy" decoding="async" alt="{a}">')
    back = pic(p['slug'] + '-back', '', ' class="look-back" aria-hidden="true"')
    best = f'<span class="pcard-badge pcard-best">{esc(tr("Best seller"))}</span>' if p.get('best') else ''
    if not p['variants']:
        best = f'<span class="pcard-badge capo-out">{esc(tr("Esaurito"))}</span>'
    return (f'<li class="capo look"><a href="/prodotti/{p["slug"]}"><span class="look-pic">{pic(p["slug"], "")}{back}{best}</span>'
            f'<span class="capo-name">{esc(p["name"])}</span><span class="capo-buy"><span class="pcard-price num">{esc(price_text(p))}</span>'
            f'<span class="capo-go">{"Vedi addosso" if has_worn(p) else "Vedi il capo"}{icon("s-arrow")}</span></span></a></li>')


def outfit_page():
    items = '\n          '.join(capo(p) for p in CLOTHES)
    main = f'''<main id="top">
  <section class="sec shop shop-top" aria-labelledby="shopTitle">
    <div class="wrap">
      {crumbs(('Shop', '/shop'), ('Outfit', None))}
      <div class="shop-head">
        <div>
          <p class="eyebrow rv">La collezione</p>
          <h1 class="d h2" id="shopTitle" style="margin-top:1rem"><span class="ln"><span class="rv">Outfit</span></span><span class="ln"><span class="rv" style="--i:1"><em>Darta.</em></span></span></h1>
        </div>
        <div class="shop-side">
          <p class="lead rv">Apri un capo per vederlo addosso al modello, scegli la taglia e mettilo nel carrello.</p>
          <p class="note rv" style="margin-top:1rem">I capi di abbigliamento si rendono solo se non indossati, senza macchie e con l'etichetta.</p>
        </div>
      </div>
      <img class="outfit-hero" src="/img/capi/gruppo.webp" srcset="/img/capi/gruppo-m.webp 900w, /img/capi/gruppo.webp 1600w" sizes="(min-width:1100px) 1200px, 92vw" width="1600" height="1200" fetchpriority="high" decoding="async" alt="I quattro modelli Darta visti dall'alto con i capi della collezione">
      <ul class="capi" aria-label="I capi della collezione">
          {items}
      </ul>
      {other_shop('/shop/hairstyling', 'Vai ai prodotti per capelli e barba')}
    </div>
  </section>
</main>'''
    return page('Outfit, la collezione di abbigliamento | Darta Barber Studio',
                "La collezione di abbigliamento Darta Barber Studio: coach jacket, t-shirt, long sleeve, cardigan, overshirt e pantaloni, da 10 euro. Guardali addosso al modello e scegli la taglia.",
                'page-shop page-outfit', main, SHOP_SCRIPTS, {'it': '/shop/outfit', 'en': '/en/shop/outfit'},
                og='/img/capi/gruppo.webp', trail=[('Shop', '/shop'), ('Outfit', None)])


# ---------------------------------------------------------------- product pages
WHATSAPP = '393939031656'   # the studio's mobile, the same number as the tel: link in the footer


def ingredients(p):
    """The Ingredients panel: the key ingredients printed on the front label (catalog `key`), then the full INCI list once the
    salon sends it (catalog `inci`, as printed on the pack). Until then: a WhatsApp link with the request already written.
    Never invent an INCI list: it is a legal label and people with allergies rely on it."""
    key = ''.join(f'<li>{esc(k)}</li>' for k in p.get('key', []))
    key = f'<p class="inci-h">In evidenza</p><ul class="inci-key">{key}</ul>' if key else ''
    if p.get('inci'):
        body = f'<p class="inci">{esc(p["inci"])}</p>'
    else:
        msg = tr('Ciao Darta, mi mandate la lista ingredienti (INCI) di {name} {size}?', name=p['name'], size=p['size'])
        body = ('<p>La lista completa degli ingredienti (INCI) è stampata sulla confezione. Te la mandiamo prima dell\'acquisto: basta un messaggio.</p>'
                f'<a class="btn btn-g inci-ask" href="https://wa.me/{WHATSAPP}?text={quote(msg)}" target="_blank" rel="noopener">Chiedi gli ingredienti su WhatsApp</a>')
    return (f'<details class="acc" id="ppInci"><summary>Ingredienti</summary>{key}{body}'
            f'<p class="inci-alt">Allergie o pelle sensibile? Chiamaci prima di ordinare: <a href="tel:+{WHATSAPP}">+39 393 903 1656</a></p></details>')


def product_ld(p):
    """schema.org Product with its offer, shipping and returns (a gift card is a code: no shipping)."""
    unit = unit_price(p)
    ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': p['name'], 'description': p['desc'], 'sku': p['id'],
          'image': [ABS(cut(p)), ABS(thumb(p))], 'category': CATLABEL.get(p['cat'], p['cat']),
          'brand': {'@type': 'Brand', 'name': 'Darta Barber Studio'},
          'offers': {'@type': 'Offer', 'priceCurrency': 'EUR', 'price': f'{unit / 100:.2f}', 'availability': 'https://schema.org/' + ('OutOfStock' if p.get('variants') == [] else 'InStock'),
                     'url': SITE + U(f'/prodotti/{p["slug"]}'), 'seller': {'@id': SALON_ID},
                     # shipping and returns as written in data/legal/condizioni: 3 EUR in Italy, free from 40 EUR, 14-day returns at the buyer's cost
                     'shippingDetails': {'@type': 'OfferShippingDetails',
                                         'shippingRate': {'@type': 'MonetaryAmount', 'value': '0.00' if unit >= 4000 else '3.00', 'currency': 'EUR'},
                                         'shippingDestination': {'@type': 'DefinedRegion', 'addressCountry': 'IT'}},
                     'hasMerchantReturnPolicy': {'@type': 'MerchantReturnPolicy', 'applicableCountry': 'IT',
                                                 'returnPolicyCategory': 'https://schema.org/MerchantReturnFiniteReturnWindow', 'merchantReturnDays': 14,
                                                 'returnMethod': ['https://schema.org/ReturnByMail', 'https://schema.org/ReturnInStore'],
                                                 'returnFees': 'https://schema.org/ReturnFeesCustomerResponsibility', 'merchantReturnLink': SITE + U('/condizioni')}}}
    if p.get('digital'):
        del ld['offers']['shippingDetails'], ld['offers']['hasMerchantReturnPolicy']
    return ld


DELIVERY = '<details class="acc"><summary>Consegna e ritiro</summary><p>Ritiro gratuito in salone, Via Gobetti 184, dal marted&igrave; al sabato dalle 10 alle 19. Spedizione in tutta Italia a 3&euro;, gratis sopra i 40&euro;. Di solito il pacco arriva in 2-4 giorni lavorativi.</p></details>'


GIFT_INFO = '<details class="acc"><summary>Consegna e validit&agrave;</summary><p>Nessuna spedizione: il codice compare appena paghi, su una pagina che puoi salvare. Vale 12 mesi dall\'acquisto, in salone, Via Gobetti 184, Pescara.</p></details>'


def capo_page(p):
    """A piece of the collection: worn by the model front and back (img/p/<slug>-a, -b), then the piece alone, the size, add to cart.
    A piece without worn photos (no -b file) opens on the piece alone."""
    slug, name = p['slug'], p['name']
    worn = has_worn(p)
    views = ([(f'/img/p/{slug}-a', 900, 1200, 'Addosso, davanti'), (f'/img/p/{slug}-b', 900, 1200, 'Addosso, dietro')] if worn else [])
    views += [(f'/img/capi/{slug}', 640, 853, 'Il capo, davanti'), (f'/img/capi/{slug}-back', 640, 853, 'Il capo, dietro')]
    pics = ''.join(
        f'<img class="capo-view{" on" if i == 0 else ""}"{" id=ppFallback" if i == 0 else ""} src="{u}.webp" srcset="{u}-m.webp {480 if w == 900 else 360}w, {u}.webp {w}w" '
        f'sizes="(min-width:900px) 44vw, 92vw" width="{w}" height="{h}" alt="{esc(name)}: {esc(tr(label))}" {"fetchpriority=high" if i == 0 else "loading=lazy"} decoding="async">'
        for i, (u, w, h, label) in enumerate(views))
    thumbs = ''.join(
        f'<button type="button" data-view="{i}" aria-pressed="{"true" if i == 0 else "false"}" aria-label="{esc(tr(label))}"><img src="{u}-m.webp" alt="" width="72" height="96" decoding="async"></button>'
        for i, (u, _, _, label) in enumerate(views))
    best = f'<span class="pcard-badge pdp-badge pcard-best pdp-best">{esc(tr("Best seller"))}</span>' if p.get('best') and p['variants'] else ''
    order = ['S', 'M', 'L', 'XL', 'XXL', '44', '46', '48', '50', '52']
    out = p.get('soldOut', [])
    sizes = ''.join(
        f'<label><input type="radio" name="pv" value="{x.lower()}"{" disabled" if x in out else ""}><span>{x}' + (f'<span class="sr-only"> {esc(tr("esaurita"))}</span>' if x in out else '') + '</span></label>'
        for x in sorted([v['label'] for v in p['variants']] + out, key=order.index))
    add_label = f'{esc(tr("Aggiungi"))} <span class="opt">{esc(tr("al carrello"))}</span> · {eur(p["price"])}' if p['variants'] else esc(tr('Esaurito'))
    ask = quote(tr('Ciao Darta, ho un dubbio sulla taglia: {name}', name=name))
    more = ''.join(mini(x) for x in related_products(p))
    main = f'''<main id="top" class="pp" data-slug="{slug}">
  <div class="wrap">
    {crumbs(('Shop', '/shop'), ('Outfit', '/shop/outfit'), (name, None))}
    <div class="pp-grid">
      <div class="capo-gallery">
        <div class="capo-stage" id="ppStage">
          {pics}
          <button type="button" class="capo-turn" id="ppTurn">{icon("s-turn")}{"Gira il modello" if worn else "Gira il capo"}</button>
        </div>
        <div class="capo-thumbs" id="ppViews" role="group" aria-label="Foto del capo">{thumbs}</div>
      </div>
      <div class="pp-info">
        {best}
        <h1 class="d pdp-h capo-h" id="ppTitle">{esc(name)}</h1>
        <p class="pdp-tag">{esc(p["tag"])}</p>
        <p class="pdp-price num" id="ppPrice">{esc(price_text(p))}</p>
        <p class="pdp-desc">{esc(p["desc"])}</p>
        <fieldset class="fld capo-sizes" id="ppVars" aria-describedby="ppSizeErr"><legend>Taglia</legend><div class="chips">{sizes}</div><p class="err" id="ppSizeErr" role="alert"></p></fieldset>
        <div class="buy">
          <div class="qty lg" role="group" aria-label="Quantit&agrave;">
            <button type="button" id="ppMinus" aria-label="Meno" disabled>{icon("s-minus")}</button>
            <output class="num" id="ppQ" aria-live="polite">1</output>
            <button type="button" id="ppPlus" aria-label="Pi&ugrave;">{icon("s-plus")}</button>
          </div>
          <button class="btn btn-p add" id="ppAdd" type="button"{"" if p["variants"] else " disabled"}>{icon("s-bag")}<span id="ppAddTxt" aria-live="polite">{add_label}</span></button>
        </div>
        <details class="acc" open><summary>Dubbi sulla taglia?</summary><p>Scrivici altezza e taglia che porti di solito, ti diciamo quale prendere. <a href="https://wa.me/{WHATSAPP}?text={ask}" target="_blank" rel="noopener">Chiedi su WhatsApp</a></p></details>
        {DELIVERY}
        <details class="acc"><summary>Resi</summary><p>Hai 14 giorni per il reso. I capi di abbigliamento si rendono solo se non indossati, senza macchie e con l'etichetta.</p></details>
      </div>
    </div>
    <section class="pp-more" aria-labelledby="ppMoreTitle"><h2 class="h3" id="ppMoreTitle">Abbinalo con</h2><div class="more">{more}</div></section>
  </div>
</main>'''
    return page(f'{name} | Outfit Darta Barber Studio', f'{name}: {p["desc"]}'[:300], 'page-product page-capo', main,
                ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'product.js', 'main.js'],
                {'it': f'/prodotti/{slug}', 'en': f'/en/products/{slug}'}, og=thumb(p), jsonld=product_ld(p),
                trail=[('Shop', '/shop'), ('Outfit', '/shop/outfit'), (name, None)])


def product_page(p):
    v = default_variant(p)
    use_film = f'/img/use/{p["slug"]}.mp4'   # the product doing its own routine (img/use/<slug>.mp4, see img/README.md): js/product.js plays it on request
    use_attr = f' data-use="{use_film}"' if os.path.exists(os.path.join(ROOT, use_film.lstrip('/'))) else ''
    badge = f'<span class="pcard-badge pdp-badge">{esc(tr("Risparmi {amount}", amount=eur(kit_saving(p))))}</span>' if kit_saving(p) > 0 else ''
    if p.get('best'):
        badge += f'<span class="pcard-badge pdp-badge pcard-best pdp-best">{esc(tr("Best seller"))}</span>'
    variants = ''
    if p.get('variants'):
        chips = ''.join(f'<label><input type="radio" name="pv" value="{x["id"]}" data-price="{x["price"]}"{" checked" if x is v else ""}><span>{esc(x["label"])}</span></label>' for x in p['variants'])
        variants = f'<fieldset class="fld" id="ppVars"><legend>Importo</legend><div class="chips">{chips}</div></fieldset>'
    specs = ''.join(f'<div class="spec"><dt>{esc(k)}</dt><dd><span class="pips" role="img" aria-label="{esc(tr("{n} su 5", n=n))}">' + ''.join(f'<i class="{"on" if j < n else ""}"></i>' for j in range(5)) + '</span></dd></div>' for k, n in p.get('specs', []))
    use = ''.join(f'<li>{esc(t)}</li>' for t in p.get('use', []))
    contains = ''
    if p.get('items'):
        contains = '<div class="pp-contains"><h2 class="h3">Nel kit</h2><div class="more">' + ''.join(mini(BYID[i]) for i in p['items']) + '</div></div>'
    more = ''.join(mini(x) for x in related_products(p))
    unit = unit_price(p)
    add_label = f'{esc(tr("Aggiungi"))} <span class="opt">{esc(tr("al carrello"))}</span> · {eur(unit)}'
    price = tr('{price} /mese', price=eur(unit)) if p.get('recurring') else eur(unit)
    main = f'''<main id="top" class="pp" data-slug="{p["slug"]}">
  <div class="wrap">
    {crumbs(('Shop', '/shop'), ('Hairstyling', '/shop/hairstyling'), (p['name'], None))}
    <div class="pp-grid">
      <div class="pdp-stage pp-stage" id="ppStage" style="--glow:{glow(p)}"{use_attr}>
        <span class="pdp-no">/{p["no"]} · {esc(CATLABEL.get(p["cat"], p["cat"]))}</span>
        <img class="pdp-fallback pdp-cut" id="ppFallback" src="{cut(p, v=v)}" alt="{esc(p["name"])}" fetchpriority="high">
      </div>
      <div class="pp-info">
        {badge}
        <h1 class="d pdp-h" id="ppTitle">{esc(p["name"])}</h1>
        <p class="pdp-tag">{esc(p["tag"])} · {esc(p["size"])}</p>
        <p class="pdp-price num" id="ppPrice">{esc(price)}</p>
        {variants}
        <p class="pdp-desc">{esc(p["desc"])}</p>
        {f'<dl class="specs">{specs}</dl>' if specs else ""}
        <div class="buy">
          <div class="qty lg" role="group" aria-label="Quantit&agrave;">
            <button type="button" id="ppMinus" aria-label="Meno" disabled>{icon("s-minus")}</button>
            <output class="num" id="ppQ" aria-live="polite">1</output>
            <button type="button" id="ppPlus" aria-label="Pi&ugrave;">{icon("s-plus")}</button>
          </div>
          <button class="btn btn-p add" id="ppAdd" type="button">{icon("s-bag")}<span id="ppAddTxt" aria-live="polite">{add_label}</span></button>
        </div>
        <details class="acc" open><summary>Come si usa</summary><ol>{use}</ol></details>
        {GIFT_INFO if p.get("digital") else ingredients(p) + DELIVERY}
        {contains}
      </div>
    </div>
    <section class="pp-more" aria-labelledby="ppMoreTitle"><h2 class="h3" id="ppMoreTitle">Abbinalo con</h2><div class="more">{more}</div></section>
  </div>
</main>'''
    ld = product_ld(p)
    return page(f'{p["name"]} | Shop Darta Barber Studio', f'{p["name"]}: {p["short"]} {p["desc"]}'[:300], 'page-product', main,
                ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'product.js', 'main.js'],
                {'it': f'/prodotti/{p["slug"]}', 'en': f'/en/products/{p["slug"]}'}, og=thumb(p), jsonld=ld,
                trail=[('Shop', '/shop'), ('Hairstyling', '/shop/hairstyling'), (p['name'], None)],
                head_extra=f'\n<link rel="preload" as="image" href="{cut(p, v=v)}" fetchpriority="high">')


# ---------------------------------------------------------------- order confirmation (Stripe sends the customer back here)
def order_page():
    main = f'''<main id="top">
  <section class="sec ord" aria-labelledby="ordTitle">
    <div class="wrap">
      {crumbs(('Ordine', None))}
      <div class="done-in" id="ordBox" aria-live="polite">
        <p class="eyebrow">/ Il tuo ordine</p>
        <h1 class="d h2sm" id="ordTitle">Controllo il pagamento&hellip;</h1>
        <p class="mono num" id="ordNo" hidden></p>
        <p id="ordTxt"></p>
        <div class="gifts" id="ordGifts" hidden></div>
        <ul class="done-list" id="ordList"></ul>
        <div class="cta-row">
          <a class="btn btn-p" id="ordRetry" href="/shop/hairstyling#carrello" hidden>Torna al carrello</a>
          <a class="btn btn-p" href="/shop/hairstyling">Torna allo shop</a>
          <a class="btn btn-g" id="ordWa" href="https://wa.me/393939031656" target="_blank" rel="noopener noreferrer">Scrivi al salone su WhatsApp</a>
        </div>
      </div>
    </div>
  </section>
</main>'''
    return page('Il tuo ordine | Darta Barber Studio', 'Conferma del tuo ordine su Darta Barber Studio.', 'page-order', main,
                ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'order.js', 'main.js'], {'it': '/ordine', 'en': '/en/order'}, preload_catalog=False, index=False)


# ---------------------------------------------------------------- legal pages (text lives in data/legal/, one file per language)
LEGAL = {
    'privacy': {'it': ('/privacy', 'Informativa privacy', 'Come Darta Barber Studio tratta i dati di chi compra sul sito, si abbona o usa la Darta Card.'),
                'en': ('/en/privacy', 'Privacy policy', 'How Darta Barber Studio handles the data of people who buy, subscribe or use the Darta Card on this site.')},
    'condizioni': {'it': ('/condizioni', 'Condizioni di vendita', 'Prezzi, ritiro e spedizione, recesso, garanzia e abbonamenti dello shop Darta Barber Studio.'),
                   'en': ('/en/terms', 'Terms of sale', 'Prices, pickup and delivery, withdrawal, guarantee and memberships of the Darta Barber Studio shop.')},
}


def legal_page(name):
    """/privacy or /condizioni (and the /en/ twin). The body is written per language, so the English page is not translated phrase by phrase."""
    url, title, desc = LEGAL[name][LANG]
    body = read(f'data/legal/{name}.{LANG}.html')
    main = f'''<main id="top" class="legal-page">
  <div class="wrap">
    {crumbs((title, None))}
    <article class="legal" lang="{LANG}">
      <h1 class="d pdp-h">{esc(title)}</h1>
      {body}
    </article>
  </div>
</main>'''
    urls = {'it': LEGAL[name]['it'][0], 'en': LEGAL[name]['en'][0]}
    return page(f'{title} | Darta Barber Studio', desc, 'page-legal', main,
                ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'main.js'], urls, preload_catalog=False)


# ---------------------------------------------------------------- services
def svc_price(s):
    if s.get('price') is None:
        return tr('Prezzo in arrivo')
    return tr('da {price}', price=eur(s['price'])) if s.get('from') else eur(s['price'])


def svc_row(s, tag='a'):
    return (f'<a class="row" href="/servizi/{s["slug"]}"><span class="n">{esc(s["name"])}</span><span class="t">{esc(s["time"])}</span>'
            f'<span class="p num{" soon" if s.get("price") is None else ""}">{esc(svc_price(s))}</span></a>')


def services_page():
    groups = '<div class="grp rv">' + ''.join(svc_row(s) for s in SERVICES) + '</div>\n'
    main = f'''<main id="top" class="svc-page">
  <section class="sec" aria-labelledby="svcPageTitle">
    <div class="wrap">
      {crumbs(('Servizi', None))}
      <div class="menu">
        <div class="menu-head">
          <h1 class="d h2" id="svcPageTitle"><span class="ln"><span class="rv">Il listino</span></span></h1>
          <p class="lead rv">Scegli il servizio e il barber direttamente dall'app. Conferma in pochi secondi. Ogni servizio ha la sua pagina con i dettagli.</p>
          <p class="note">{esc(SVC["note"])}</p>
        </div>
        <div>
{groups}          <button type="button" class="btn btn-p" data-book>{icon("i-cal")}Prenota</button>
        </div>
      </div>
      <section class="faq" aria-labelledby="faqTitle">
        <h2 class="h3" id="faqTitle">Domande frequenti</h2>
        {''.join(f'<details class="acc"><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q, a in faq())}
      </section>
    </div>
  </section>
</main>'''
    ld = {'@context': 'https://schema.org', '@type': 'ItemList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'url': SITE + U(f'/servizi/{s["slug"]}'), 'name': s['name']} for i, s in enumerate(SERVICES)]}
    faq_ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq()]}
    priced = ', '.join(f'{x["name"]} {svc_price(x)}' for x in SERVICES if x.get('price') is not None)
    return page(tr('Barbiere a Pescara: servizi e prezzi | Darta Barber Studio'),
                tr("Il listino di Darta Barber Studio, barbiere in Via Gobetti 184 a Pescara: {list}. Aperto dal martedì al sabato, 10-19. Prenota dall'app.", list=priced),
                'page-services', main, ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'main.js'], {'it': '/servizi', 'en': '/en/services'},
                jsonld=[ld, faq_ld], preload_catalog=False, trail=[('Servizi', None)], og='/img/fade-hd.webp')


def faq():
    """The listino's FAQ, from facts the home page and the data already state. Visible on the page and repeated as FAQPage markup."""
    prices = ', '.join(f'{x["name"]} {svc_price(x)} ({x["time"]})' for x in SERVICES if x.get('price') is not None)
    rest = ' '.join(tr('{name}: su consulenza.', name=x['name']) for x in SERVICES if x.get('price') is None)
    return [(tr('Dove si trova Darta Barber Studio?'), tr("In Via Piero Gobetti 184, 65129 Pescara. L'ingresso è accessibile.")),
            (tr('Che orari fa?'), tr('Dal martedì al sabato, dalle 10 alle 19. Domenica e lunedì è chiuso.')),
            (tr('Quanto costa un taglio?'), f'{prices}. {rest}'.strip()),
            (tr('Come si prenota?'), tr("Dal pulsante Prenota: con l'app Darta per iPhone e Android, oppure chiamando il 393 903 1656. La prenotazione è consigliata.")),
            (tr('Si può pagare con la carta?'), tr('Sì, con carta e contactless.')),
            (tr('Dove compro i prodotti che usa Thomas?'), tr('Nello shop online: ritiro gratis in salone oppure spedizione in tutta Italia.'))]


def service_page(s):
    steps = ''.join(f'<li>{esc(t)}</li>' for t in s['steps'])
    pairs = [BYID[i] for i in s['pairs'] if i in BYID]
    pairs_html = ''
    if pairs:
        pairs_html = ('<section class="pp-more" aria-labelledby="svcPairs"><h2 class="h3" id="svcPairs">Per tenerlo a casa</h2><div class="more">'
                      + ''.join(mini(x) for x in pairs) + '</div></section>')
    others = [x for x in SERVICES if x['slug'] != s['slug']]
    others_html = '<section class="svc-more" aria-labelledby="svcOthers"><h2 class="h3" id="svcOthers">Altri servizi</h2><div class="menu-list">' + ''.join(svc_row(x) for x in others) + '</div></section>'
    main = f'''<main id="top" class="svc-page">
  <div class="wrap">
    {crumbs(('Servizi', '/servizi'), (s['name'], None))}
    <article class="svc-hero">
      <p class="eyebrow">Servizi</p>
      <h1 class="d pdp-h svc-h">{esc(s["name"])}</h1>
      <p class="svc-tag">{esc(s["tag"])}</p>
      <ul class="svc-meta"><li><span>Durata</span><b>{esc(s["time"])}</b></li><li><span>Prezzo</span><b class="num">{esc(svc_price(s))}</b></li></ul>
      <p class="lead">{esc(s["desc"])}</p>
      <div class="cta-row"><button type="button" class="btn btn-p" data-book data-service="{esc(s.get("app", s["name"]))}">{icon("i-cal")}Prenota questo servizio</button><a class="btn btn-g" href="/servizi">Tutti i servizi</a></div>
    </article>
    <section class="svc-steps" aria-labelledby="svcSteps"><h2 class="h3" id="svcSteps">Come si svolge</h2><ol>{steps}</ol></section>
    {pairs_html}
    {others_html}
    <p class="note shop-note">{esc(SVC["note"])}</p>
  </div>
</main>'''
    ld = {'@context': 'https://schema.org', '@type': 'Service', 'name': s['name'], 'description': s['desc'],
          'url': SITE + U(f'/servizi/{s["slug"]}'), 'areaServed': AREA,
          'provider': {'@type': 'HairSalon', '@id': SALON_ID, 'name': 'Darta Barber Studio', 'address': ADDRESS}}
    if s.get('price') is not None:
        ld['offers'] = {'@type': 'Offer', 'priceCurrency': 'EUR', 'price': f'{s["price"] / 100:.2f}'}
    return page(f'{s["seo"]} | Darta Barber Studio', f'{s["seo"]}: {s["time"]}, {svc_price(s)}. {s["desc"]}'[:300], 'page-service', main,
                ['core.js', 'store.js', 'pay.js', 'cart.js', 'motion.js', 'main.js'], {'it': f'/servizi/{s["slug"]}', 'en': f'/en/services/{s["slug"]}'},
                jsonld=ld, preload_catalog=False, trail=[('Servizi', '/servizi'), (s['name'], None)], og='/img/fade-hd.webp')


# ---------------------------------------------------------------- the salon (structured data, sitemap, llms.txt)
# Facts as the home page states them (#orari, #team, #storia, the booking sheet). Change them there and here together.
SALON_ID = SITE + '/#salon'
ADDRESS = {'@type': 'PostalAddress', 'streetAddress': 'Via Piero Gobetti 184', 'postalCode': '65129', 'addressLocality': 'Pescara',
           'addressRegion': 'PE', 'addressCountry': 'IT'}
AREA = {'@type': 'City', 'name': 'Pescara'}
PHONE = '+39 393 903 1656'
DAYS_OPEN = ['Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']   # 10:00-19:00; closed Sunday and Monday
SOCIAL = ['https://www.instagram.com/darta_barberstudio/', 'https://www.tiktok.com/@darta.barber']
BOOKING = {'ios': 'https://apps.apple.com/it/app/darta-barber-studio-app/id6755042985',
           'android': 'https://play.google.com/store/apps/details?id=dartabarberstudioapp.digitalevolutionitalia.it'}
MAPS = 'https://www.google.com/maps/dir/?api=1&destination=Via+Piero+Gobetti+184+65129+Pescara'
HOME_DESC = "Il barber studio di Thomas D'Attanasio a Pescara. Skin fade, barba e stile in Via Gobetti 184, i prodotti Darta nello shop online. Prenota dall'app."
DEMO = False   # the site is a demo: descriptions to confirm, no real payments. False at go-live (llms.txt stops saying so)


def salon_ld():
    """The home page's JSON-LD: the salon (HairSalon) and the website. No geo coordinates and no rating: not on the site."""
    offers = [{'@type': 'Offer', 'itemOffered': {'@type': 'Service', 'name': x['name'], 'url': SITE + U('/servizi/' + x['slug'])},
               **({'price': f'{x["price"] / 100:.2f}', 'priceCurrency': 'EUR'} if x.get('price') is not None else {})} for x in SERVICES]
    salon = {'@context': 'https://schema.org', '@type': 'HairSalon', '@id': SALON_ID, 'name': 'Darta Barber Studio', 'url': SITE + U('/'),
             'description': tr(HOME_DESC), 'image': [SITE + '/img/salon.webp', SITE + '/img/sign-hd.webp'], 'logo': SITE + '/img/logo.png',
             'telephone': PHONE, 'address': ADDRESS, 'areaServed': AREA, 'hasMap': MAPS, 'currenciesAccepted': 'EUR', 'paymentAccepted': tr('Carta, contactless'),
             'openingHoursSpecification': [{'@type': 'OpeningHoursSpecification', 'dayOfWeek': DAYS_OPEN, 'opens': '10:00', 'closes': '19:00'}],
             'amenityFeature': [{'@type': 'LocationFeatureSpecification', 'name': tr('Ingresso accessibile'), 'value': True}],
             'founder': {'@type': 'Person', 'name': "Thomas D'Attanasio"}, 'foundingDate': '2025-11-08', 'sameAs': SOCIAL,
             'hasOfferCatalog': {'@type': 'OfferCatalog', 'name': tr('Servizi'), 'itemListElement': offers}}
    site = {'@context': 'https://schema.org', '@type': 'WebSite', '@id': SITE + '/#website', 'url': SITE + U('/'), 'name': 'Darta Barber Studio',
            'inLanguage': 'en' if LANG == 'en' else 'it', 'publisher': {'@id': SALON_ID}}
    return ''.join('<script type="application/ld+json">' + json.dumps(b, ensure_ascii=False).replace('</', '<\\/') + '</script>' for b in (salon, site))


LD_RE = r'<!--gen:ld-->.*?<!--/gen:ld-->'


def page_pairs():
    """(Italian URL, English URL) of every page worth finding in a search engine (the order page is not)."""
    return ([('/', '/en/'), ('/shop', '/en/shop'), ('/shop/hairstyling', '/en/shop/hairstyling'), ('/shop/outfit', '/en/shop/outfit'),
             ('/servizi', '/en/services')]
            + [(f'/prodotti/{p["slug"]}', f'/en/products/{p["slug"]}') for p in CAT_IT['products']]
            + [(f'/servizi/{x["slug"]}', f'/en/services/{x["slug"]}') for x in SVC_IT['services']])


def sitemap():
    rows = []
    for it, en in page_pairs():
        alt = ''.join(f'\n    <xhtml:link rel="alternate" hreflang="{h}" href="{SITE}{u}"/>' for h, u in (('it', it), ('en', en), ('x-default', it)))
        rows += [f'  <url>\n    <loc>{SITE}{u}</loc>{alt}\n  </url>' for u in (it, en)]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!-- GENERATED by tools/build-pages.py: do not edit -->\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
            + '\n'.join(rows) + '\n</urlset>\n')


def llms_txt():
    """/llms.txt: what the salon and the shop are, in plain text, for AI answer engines. English, from the English data."""
    set_lang('en')
    shop = SITE + '/en/shop/hairstyling'
    svc = '\n'.join(f'- {x["name"]}: ' + (f'{svc_price(x)}, {x["time"]}.' if x.get('price') is not None else f'{x["time"]}, price not published yet.')
                     + f' {SITE}/en/services/{x["slug"]}' for x in SERVICES)
    prods = '\n'.join(f'- {p["name"]} ({p["size"]}): {eur(unit_price(p))}. {p["short"]} {SITE}/en/products/{p["slug"]}' for p in PRODUCTS)
    clothes = '\n'.join(f'- {p["name"]} ({"sizes " + ", ".join(v["label"] for v in p["variants"]) if p["variants"] else "sold out"}): {price_text(p)}. {p["short"]} {SITE}/en/products/{p["slug"]}' for p in CLOTHES)
    demo = ('\nThis website is still a demo. Product descriptions are still to be confirmed with the salon, and no real payments are taken.\n'
            if DEMO else '')
    out = f'''# Darta Barber Studio

> Barber studio of Thomas D'Attanasio at Via Piero Gobetti 184, 65129 Pescara, Italy, open since 8 November 2025. Haircuts, beards and bleaching, booked through the Darta app. The online shop sells the hair and beard products used in the studio and the Darta clothing collection.
{demo}
The site is in Italian ({SITE}/) with an English version ({SITE}/en/).

## Salon

- Address: Via Piero Gobetti 184, 65129 Pescara, Italy. Directions: {MAPS}
- Phone and WhatsApp: {PHONE}
- Hours: Tuesday to Saturday, 10:00 to 19:00. Closed Sunday and Monday.
- Step-free entrance. Card and contactless payments. Booking recommended.
- Team: Thomas D'Attanasio (founder and barber), Mattia and Rrapi (barbers).
- Book: the Darta app (iPhone: {BOOKING['ios']}, Android: {BOOKING['android']}), or by phone.
- Instagram: {SOCIAL[0]}
- TikTok: {SOCIAL[1]}

## Services

Prices and durations as in the Darta booking app.

{svc}

## Shop: Hairstyling

{shop}

{prods}

Free pickup at the studio, Tuesday to Saturday, 10:00 to 19:00. Shipping across Italy costs {eur(CAT['shipping']['flat'])} and is free from {eur(CAT['shipping']['freeFrom'])}. Opened products can't be returned.

## Shop: Outfit

{SITE}/en/shop/outfit

The Darta clothing collection, shown on a model front and back:

{clothes}

Clothing can be returned only if unworn, unstained and with its tags.
'''
    set_lang('it')
    return out


# ---------------------------------------------------------------- home page
def groups_html():
    """The services teaser of the home page, kept in sync with the data."""
    items = ''.join(f'<li><a href="{U("/servizi/" + x["slug"])}"><b>{esc(x["name"])}</b><span>{esc(svc_price(x))}</span></a></li>' for x in SERVICES)
    return f'<!--gen:svc-groups--><ul class="svc-groups rv">{items}</ul><!--/gen:svc-groups-->'


GROUPS_RE = r'<!--gen:svc-groups-->.*?<!--/gen:svc-groups-->'


def plans_html():
    """The two monthly memberships (home and shop), from the plans in data/catalog.json: shown, not on sale yet
    (no data-plan buttons, so js/pay.js wires nothing)."""
    cards = ''
    for i, p in enumerate(CAT_IT['plans']):
        tier = p['name'].replace('Darta ', '')
        crown = '<svg class="i" aria-hidden="true"><use href="#i-crown"/></svg>' if p['id'] == 'premium' else ''
        perks = ''.join(f'<li><svg class="i" aria-hidden="true"><use href="#s-check"/></svg>{esc(x)}</li>' for x in p['perks'])
        cards += f'''<article class="plan plan-{p["id"]} rv" style="--i:{i}">
          <div class="plan-top"><h3 class="h3">{crown}{esc(tier)}</h3><span class="plan-soon">{esc(tr("In arrivo"))}</span></div>
          <p class="plan-price"><b class="num">{esc(eur(p["price"]))}</b><span>/{esc(tr("mese"))}</span></p>
          <ul class="plan-perks">{perks}</ul>
        </article>'''
    return f'''<!--gen:plans--><section class="sec plans" id="abbonamenti" aria-labelledby="plansTitle">
    <div class="wrap plans-grid">
      <div>
        <p class="eyebrow rv">Abbonamento mensile</p>
        <h2 class="d h2" id="plansTitle" style="margin-top:1rem"><span class="ln"><span class="rv">In</span></span><span class="ln"><span class="rv" style="--i:1"><em>arrivo.</em></span></span></h2>
        <p class="lead rv">L'abbonamento mensile di Darta arriva presto.</p>
      </div>
      <div class="plans-row">
        {cards}
      </div>
    </div>
  </section><!--/gen:plans-->'''


PLANS_RE = r'<!--gen:plans-->.*?<!--/gen:plans-->'
def home_page():
    """index.html (Italian, hand written) or its English twin, translated from it."""
    html = re.sub(GROUPS_RE, lambda m: groups_html(), INDEX, flags=re.S)
    html = re.sub(PLANS_RE, lambda m: plans_html(), html, flags=re.S)
    html = re.sub(LD_RE, lambda m: f'<!--gen:ld-->{salon_ld()}<!--/gen:ld-->', html, flags=re.S)
    return html if LANG == 'it' else finish(html, {'it': '/', 'en': '/en/'})


# ---------------------------------------------------------------- the dictionary for the scripts
def js_sources():
    d = os.path.join(ROOT, 'js')
    return {f: read('js/' + f) for f in sorted(os.listdir(d)) if f.endswith('.js') and f != 'en.js'}


CALL = re.compile(r"""\b(?:tr|D\.t)\(\s*(['"])((?:\\.|(?!\1).)*)\1""")


def unquote(lit):
    return lit.replace("\\'", "'").replace('\\"', '"').replace('\\\\', '\\')


def js_keys():
    """(phrases the scripts ask for with tr('...'), phrases of the dictionary that a script mentions as a plain string)."""
    called, mentioned = set(), set()
    for src in js_sources().values():
        called.update(unquote(m.group(2)) for m in CALL.finditer(src))
        for k in MAP:
            if '<' not in k and any(q + k + q in src for q in ("'", '"')):
                mentioned.add(k)
    return called, mentioned


def en_js():
    called, mentioned = js_keys()
    missing = sorted(k for k in called if k not in MAP)
    if missing:
        LEFT.extend('script asks for a phrase missing from data/en.json: ' + k for k in missing)
    keys = sorted(called | mentioned)
    body = json.dumps({k: MAP[k] for k in keys if k in MAP}, ensure_ascii=False, indent=0, separators=(',', ':')).replace('</', '<\\/')
    return ('/* Italian -> English phrases for the English pages. GENERATED by tools/build-pages.py from data/en.json: do not edit. */\n'
            'window.DARTA_EN=' + body + ';\n')


# ---------------------------------------------------------------- everything
def build_all():
    """{path: content} of every generated file, Italian pages first, then the English ones."""
    out = {}
    set_lang('it')
    out['index.html'] = home_page()
    out['shop.html'] = shop_page()
    out['shop/hairstyling.html'] = hairstyling_page()
    out['shop/outfit.html'] = outfit_page()
    out['servizi.html'] = services_page()
    out['ordine.html'] = order_page()
    out['privacy.html'] = legal_page('privacy')
    out['condizioni.html'] = legal_page('condizioni')
    for p in PRODUCTS:
        out[f'prodotti/{p["slug"]}.html'] = product_page(p)
    for p in CLOTHES:
        out[f'prodotti/{p["slug"]}.html'] = capo_page(p)
    for x in SERVICES:
        out[f'servizi/{x["slug"]}.html'] = service_page(x)
    set_lang('en')
    out['en/index.html'] = home_page()
    out['en/shop.html'] = shop_page()
    out['en/shop/hairstyling.html'] = hairstyling_page()
    out['en/shop/outfit.html'] = outfit_page()
    out['en/services.html'] = services_page()
    out['en/order.html'] = order_page()
    out['en/privacy.html'] = legal_page('privacy')
    out['en/terms.html'] = legal_page('condizioni')
    for p in PRODUCTS:
        out[f'en/products/{p["slug"]}.html'] = product_page(p)
    for p in CLOTHES:
        out[f'en/products/{p["slug"]}.html'] = capo_page(p)
    for x in SERVICES:
        out[f'en/services/{x["slug"]}.html'] = service_page(x)
    out['js/en.js'] = en_js()
    out['llms.txt'] = llms_txt()
    set_lang('it')
    out['sitemap.xml'] = sitemap()
    return out


def report_left():
    uniq = sorted(set(LEFT))
    for t in uniq:
        print('  untranslated:', t[:140])
    return len(uniq)


def main():
    global INDEX
    check = '--check' in sys.argv
    out = build_all()
    if check:
        n = report_left()
        if n:
            raise SystemExit(f'{n} Italian phrase(s) left on the English pages (add them to data/en.json)')
        print('ok: the English pages have no untranslated Italian,', len(out), 'files would be written')
        return
    n = report_left()
    stamp = {}                                                   # /js/x.js -> /js/x.js?v=<hash of the file>: the files can then be cached for a year (netlify.toml)

    def versioned(m):
        url = m.group(1)[m.group(1).index('/'):]
        if url not in stamp:
            body = out.get(url.lstrip('/')) or read(url.lstrip('/'))
            stamp[url] = hashlib.md5(body.encode('utf-8')).hexdigest()[:8]
        return f'{m.group(1)}?v={stamp[url]}"'
    for path in [p for p in out if p.endswith('.html')]:
        out[path] = STAMP_RE.sub(versioned, out[path])
    for path, content in out.items():
        write(path, content)
    print('wrote   ', len(out), 'files (Italian pages, /en/ pages, js/en.js)')
    if n:
        print(f'WARNING: {n} Italian phrase(s) on the English pages have no translation (python3 tools/build-pages.py --check)')


if __name__ == '__main__':
    main()
