// SEO and GEO wiring of the generated pages: canonical URLs, the sitemap, structured data, and noindex on the order page only.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const read = (p) => readFileSync(join(root, p), 'utf8');
const SITE = 'https://dartabarberstudio.it';
const htmlFiles = (dir) => readdirSync(join(root, dir), { recursive: true }).filter((f) => f.endsWith('.html')).map((f) => join(dir, f));
const pages = ['index.html', 'shop.html', 'servizi.html', 'ordine.html', ...htmlFiles('shop'), ...htmlFiles('prodotti'), ...htmlFiles('servizi'), ...htmlFiles('en')];
const urlOf = (file) => '/' + file.replace(/(^|\/)index\.html$/, '$1').replace(/\.html$/, '');
const ld = (html) => [...html.matchAll(/<script type="application\/ld\+json">(.*?)<\/script>/gs)].map((m) => JSON.parse(m[1]));

test('every page except the order page is open to search engines and points its canonical at its own URL on the real domain', () => {
  for (const file of pages) {
    const html = read(file);
    const order = /(^|\/)(ordine|order)\.html$/.test(file);
    assert.equal(/<meta name="robots" content="noindex">/.test(html), order, `${file}: noindex belongs on the order page only`);
    assert.ok(!html.includes('name="darta-demo"'), `${file}: still marked as a demo (pretend checkout)`);
    assert.ok(!/Nessun pagamento reale|Sito in prova/.test(html), `${file}: demo wording left on a live page`);
    assert.ok(!html.includes('darta-demo.netlify.app'), `${file}: still points at the old Netlify domain`);
    const canon = /<link rel="canonical" href="([^"]+)">/.exec(html);
    assert.ok(canon, `${file}: no canonical`);
    assert.equal(canon[1], SITE + urlOf(file), file);
    assert.match(html, new RegExp(`<meta property="og:url" content="${SITE}${urlOf(file)}">`), `${file}: og:url`);
    const og = /<meta property="og:image" content="([^"]+)">/.exec(html);
    if (og) assert.ok(og[1].startsWith(SITE + '/') && existsSync(join(root, og[1].slice(SITE.length + 1))), `${file}: og:image ${og[1]}`);
    for (const block of ld(html)) assert.ok(block['@type'], `${file}: JSON-LD without @type`);
  }
  assert.ok(!/X-Robots-Tag/.test(read('netlify.toml')), 'a site-wide X-Robots-Tag header would hide every page');
  assert.ok(!/Disallow/.test(read('robots.txt')), 'a blocked page cannot show Google its noindex');
});

test('the sitemap lists every Italian and English page once, and each one exists', () => {
  const xml = read('sitemap.xml');
  const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  assert.equal(new Set(locs).size, locs.length, 'duplicate URLs');
  for (const loc of locs) {
    const path = loc.slice(SITE.length);
    const file = path === '/' ? 'index.html' : path === '/en/' ? 'en/index.html' : path.slice(1) + '.html';
    assert.ok(existsSync(join(root, file)), `sitemap lists ${loc} but ${file} does not exist`);
  }
  for (const must of ['/shop', '/shop/hairstyling', '/shop/outfit', '/en/shop/hairstyling', '/en/shop/outfit']) assert.ok(locs.includes(SITE + must), must);
  assert.ok(!locs.some((l) => /\/(ordine|order)$/.test(l)), 'the order page is not for search engines');
  assert.match(read('robots.txt'), new RegExp(`Sitemap: ${SITE}/sitemap.xml`));
});

test('structured data: the salon on the home pages, a priced Product on each product page, breadcrumbs on inner pages', () => {
  for (const file of ['index.html', 'en/index.html']) {
    const salon = ld(read(file)).find((b) => b['@type'] === 'HairSalon');
    assert.ok(salon, file);
    assert.equal(salon.address.streetAddress, 'Via Piero Gobetti 184');
    assert.equal(salon.telephone, '+39 393 903 1656');
    assert.deepEqual(salon.openingHoursSpecification[0].dayOfWeek, ['Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']);
    assert.ok(!('aggregateRating' in salon) && !('review' in salon), 'no ratings or reviews in the markup');
  }
  const catalog = JSON.parse(read('data/catalog.json'));
  for (const p of catalog.products) {
    for (const file of [`prodotti/${p.slug}.html`, `en/products/${p.slug}.html`]) {
      const blocks = ld(read(file));
      const prod = blocks.find((b) => b['@type'] === 'Product');
      assert.equal(prod.offers.price, (p.price / 100).toFixed(2), file);
      assert.equal(prod.offers.priceCurrency, 'EUR');
      const crumbs = blocks.find((b) => b['@type'] === 'BreadcrumbList').itemListElement;
      assert.equal(crumbs.at(-1).item, SITE + urlOf(file), `${file}: the last crumb is the page itself`);
      assert.equal(crumbs.length, 4, `${file}: Home / Shop / Hairstyling or Outfit / product`);
    }
  }
  assert.ok(!ld(read('shop/outfit.html')).some((b) => b['@type'] === 'Product'), 'the Product markup sits on each piece, not on the list');
});

test('llms.txt describes the salon and both shops with the data prices', () => {
  const txt = read('llms.txt');
  assert.match(txt, /^# Darta Barber Studio/);
  for (const s of ['Via Piero Gobetti 184', '+39 393 903 1656', `${SITE}/en/shop/hairstyling`, `${SITE}/en/shop/outfit`, 'Tuesday to Saturday']) assert.ok(txt.includes(s), s);
  const en = JSON.parse(read('data/catalog.en.json'));
  for (const p of JSON.parse(read('data/catalog.json')).products) assert.ok(txt.includes(`${en.products[p.id].name} (`), p.id);
});

test('local search: the listino and each service name Pescara, and the FAQ markup matches the visible FAQ', () => {
  const svc = read('servizi.html');
  assert.match(svc, /<title>Barbiere a Pescara/);
  const faq = ld(svc).find((b) => b['@type'] === 'FAQPage');
  assert.ok(faq && faq.mainEntity.length >= 5, 'FAQPage on the listino');
  for (const q of faq.mainEntity) assert.ok(svc.includes(`<summary>${q.name.replace(/'/g, '&#x27;')}</summary>`), `visible FAQ: ${q.name}`);
  for (const s of JSON.parse(read('data/services.json')).services) {
    assert.match(read(`servizi/${s.slug}.html`), /<title>[^<]*Pescara[^<]*<\/title>/, s.slug);
    assert.match(read(`en/services/${s.slug}.html`), /<title>[^<]*Pescara[^<]*<\/title>/, 'en ' + s.slug);
  }
  assert.equal(ld(read('index.html')).find((b) => b['@type'] === 'HairSalon').areaServed.name, 'Pescara');
});
