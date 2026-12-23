// The clothing collection: sizes are catalog variants at one price, sold-out sizes cannot be bought, every photo a page asks for exists.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { parseCart, quote, translateCatalog } from '../supabase/functions/darta-checkout/pricing.ts';

const root = new URL('../', import.meta.url);
const read = (p) => readFileSync(new URL(p, root), 'utf8');
const catalog = JSON.parse(read('data/catalog.json'));
const clothes = catalog.products.filter((p) => p.cat === 'outfit');
const buy = (id, v, cat = catalog) => quote(cat, parseCart({ lines: [{ id, v, q: 1 }] }).value);

test('every piece has sizes at its own price, and the server sells exactly those sizes', () => {
  assert.equal(clothes.length, 13);
  const en = translateCatalog(catalog, JSON.parse(read('data/catalog.en.json')));
  for (const p of clothes) {
    for (const v of p.variants) {
      assert.equal(v.price, p.price, p.id);
      assert.equal(buy(p.id, v.id).value.items[0].name, `${p.name} ${v.label}`);
      assert.equal(buy(p.id, v.id, en).value.items[0].unit, p.price, 'English: ' + p.id);
    }
    assert.equal(buy(p.id, '').error, 'bad_variant', p.id + ' without a size');
    for (const s of p.soldOut ?? []) assert.equal(buy(p.id, s.toLowerCase()).error, 'bad_variant', `${p.id} ${s} is sold out`);
  }
});

test('each page preselects no size, shows sold-out sizes as disabled, and its photos exist', () => {
  for (const p of clothes) {
    for (const file of [`prodotti/${p.slug}.html`, `en/products/${p.slug}.html`]) {
      const html = read(file);
      const sizes = html.match(/<input type="radio" name="pv"[^>]*>/g);
      assert.equal(sizes.length, p.variants.length + (p.soldOut ?? []).length, file);
      assert.ok(!sizes.some((s) => s.includes('checked')), file);
      assert.equal(sizes.filter((s) => s.includes('disabled')).length, (p.soldOut ?? []).length, file);
      for (const [, src] of html.matchAll(/(\/img\/[\w/-]+\.webp)/g)) assert.ok(existsSync(new URL('.' + src, root)), `${file}: ${src}`);
    }
    assert.ok(read('shop/outfit.html').includes(`href="/prodotti/${p.slug}"`), p.slug);
  }
});

test('gift card: every amount has its own pictures and its own look on the order page', () => {
  const css = read('css/pages.css');
  for (const v of catalog.products.find((p) => p.id === 'gift').variants) {
    for (const s of ['', '-m']) assert.ok(existsSync(new URL(`img/cut/gift-card-${v.id}${s}.webp`, root)), v.id + s);
    assert.ok(v.id === '50' || css.includes(`.gcard.g${v.price / 100}{`), 'look ' + v.id);   // 50 is the base look
  }
});
