// js/pay.js in Node, with the network replaced: what the shop asks the server and what it refuses to follow.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../js/pay.js', import.meta.url), 'utf8');
const TOKEN = 'cf-turnstile-token-0123456789';
const LIVE = { live: true, captcha: '0x4AAAAsitekey' };
async function load({ fetchImpl, cart, demo = true, human }) {
  globalThis.document = { querySelector: (sel) => (sel === 'meta[name="darta-demo"]' && demo ? {} : null), addEventListener: () => {} };
  globalThis.window = { DARTA: { lang: 'it', t: (s) => s, store: {
    lines: cart?.lines ?? [{ k: 'wax', id: 'wax', v: '', q: 2, extra: 'ignored' }],
    coupon: cart?.coupon ?? '',
    totals: () => ({ ship: cart?.ship ?? false }),
  } } };
  globalThis.fetch = fetchImpl;
  new Function(source)();   // a fresh copy of the script per test: it is a plain browser script, not a module
  const pay = globalThis.window.DARTA.pay;
  pay.human = human ?? (async () => TOKEN);   // Cloudflare's widget needs a real page; here the token is faked
  return pay;
}
const ok = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });

test('mode: live, demo, and unknown when the server does not answer', async () => {
  assert.equal(await (await load({ fetchImpl: async () => ok(LIVE) })).mode(), 'live');
  assert.equal(await (await load({ fetchImpl: async () => ok({ live: false }) })).mode(), 'demo');
  assert.equal(await (await load({ fetchImpl: async () => { throw new Error('offline'); } })).mode(), 'unknown');
  assert.equal(await (await load({ fetchImpl: async () => ok({}, 500) })).mode(), 'unknown');
});

test('without the demo marker a server that says "payments off" is a fault, not a pretend shop', async () => {
  const pay = await load({ demo: false, fetchImpl: async () => ok({ live: false }) });
  assert.equal(await pay.mode(), 'unknown');
  const live = await load({ demo: false, fetchImpl: async () => ok(LIVE) });
  assert.equal(await live.mode(), 'live');
});

test('a server answer is remembered, a failure is not (so a hiccup never locks the shop into demo mode)', async () => {
  let calls = 0;
  const pay = await load({ fetchImpl: async () => { calls++; return calls === 1 ? Promise.reject(new Error('x')) : ok(LIVE); } });
  assert.equal(await pay.mode(), 'unknown');
  assert.equal(await pay.mode(), 'live');
  assert.equal(await pay.mode(), 'live');
  assert.equal(calls, 2);
});

test('start sends only ids, variants and quantities plus coupon and mode, and returns the Stripe url', async () => {
  let sent;
  const pay = await load({
    cart: { lines: [{ k: 'wax', id: 'wax', v: '', q: 2, price: 1 }, { k: 'gift:50', id: 'gift', v: '50', q: 1 }], coupon: 'BENVENUTO10', ship: true },
    fetchImpl: async (url, init) => { sent = { url, init }; return ok({ url: 'https://checkout.stripe.com/c/pay/cs_test_1' }); },
  });
  assert.equal(await pay.start(), 'https://checkout.stripe.com/c/pay/cs_test_1');
  assert.match(sent.url, /\/functions\/v1\/darta-checkout$/);
  assert.equal(sent.init.method, 'POST');
  assert.deepEqual(JSON.parse(sent.init.body), {
    lines: [{ id: 'wax', v: '', q: 2 }, { id: 'gift', v: '50', q: 1 }], coupon: 'BENVENUTO10', mode: 'ship', lang: 'it', human: TOKEN,
  });
});

test('a url that is not Stripe checkout is never followed', async () => {
  for (const url of ['https://evil.example/pay', 'http://checkout.stripe.com/x', 'https://checkout.stripe.com.evil.example/x', 'javascript:alert(1)', undefined]) {
    const pay = await load({ fetchImpl: async () => ok({ url }) });
    await assert.rejects(pay.start(), (e) => e.code === 'payment_unavailable');
  }
});

test('server errors become friendly Italian messages, and unknown ones a generic one', async () => {
  const pay = await load({ fetchImpl: async () => ok({ error: 'digital_unsupported' }, 422) });
  await assert.rejects(pay.start(), (e) => { assert.match(pay.message(e), /Gift card/); return true; });
  const busy = await load({ fetchImpl: async () => ok({ error: 'too_many_requests' }, 429) });
  await assert.rejects(busy.start(), (e) => { assert.match(busy.message(e), /Troppi tentativi/); return true; });
  const down = await load({ fetchImpl: async () => { throw new Error('offline'); } });
  await assert.rejects(down.start(), (e) => { assert.match(down.message(e), /WhatsApp/); return true; });
  assert.match(down.message({ code: 'weird' }), /WhatsApp/);
});

test('order lookups only go out for well-formed session ids', async () => {
  let calls = 0;
  const pay = await load({ fetchImpl: async (url) => { calls++; return ok({ paid: true, url }); } });
  assert.deepEqual(await pay.order('../../x'), { error: 'bad_session' });
  assert.deepEqual(await pay.order(''), { error: 'bad_session' });
  assert.equal(calls, 0);
  const res = await pay.order('cs_test_abcdef123');
  assert.equal(res.paid, true);
  assert.match(res.url, /darta-order\?s=cs_test_abcdef123$/);
  const off = await load({ fetchImpl: async () => { throw new Error('x'); } });
  assert.deepEqual(await off.order('cs_test_abcdef123'), { error: 'network' });
});

test('subscribe sends only the plan id and language, and returns the Stripe url', async () => {
  let sent;
  const pay = await load({ fetchImpl: async (url, init) => { sent = JSON.parse(init.body); return ok({ url: 'https://checkout.stripe.com/c/pay/cs_test_x' }); } });
  assert.equal(await pay.subscribe('premium'), 'https://checkout.stripe.com/c/pay/cs_test_x');
  assert.deepEqual(sent, { plan: 'premium', lang: 'it', human: TOKEN });
  const bad = await load({ fetchImpl: async () => ok({ url: 'https://evil.example/' }) });
  await assert.rejects(bad.subscribe('premium'));
});

test('live needs the bot-check site key from the server; a live answer without it is a fault, not a live shop', async () => {
  const pay = await load({ demo: false, fetchImpl: async () => ok({ live: true }) });
  assert.equal(await pay.mode(), 'unknown');
});

test('no token, no payment request: a failed bot check stops before the cart leaves the page', async () => {
  let posted = false;
  const pay = await load({
    human: async () => { throw Object.assign(new Error('bot_check'), { code: 'bot_check' }); },
    fetchImpl: async (url, init) => { if (init?.method === 'POST') posted = true; return ok({ url: 'https://checkout.stripe.com/c/pay/cs_test_1' }); },
  });
  await assert.rejects(pay.start(), (e) => { assert.match(pay.message(e), /persona/); return true; });
  await assert.rejects(pay.subscribe('premium'), (e) => e.code === 'bot_check');
  assert.equal(posted, false);
});

/* The real human() against a fake Cloudflare: a minimal DOM, a fake turnstile object, and a script tag we "load" by hand. */
function domWithTurnstile({ loads = true } = {}) {
  const el = (tag) => ({ tag, children: [], removed: false, className: '', textContent: '',
    appendChild(c) { this.children.push(c); return c; }, prepend(c) { this.children.unshift(c); }, remove() { this.removed = true; } });
  const head = el('head');
  const slot = el('div');
  const ts = { renders: [], removed: [], render(box, opts) { this.renders.push({ box, opts }); return 'w1'; }, remove(id) { this.removed.push(id); } };
  head.appendChild = (s) => { head.children.push(s); if (loads) setTimeout(() => { globalThis.window.turnstile = ts; s.onload(); }, 0); return s; };
  return { head, slot, ts, el };
}
async function loadReal(dom) {
  globalThis.document = { querySelector: (sel) => (sel === '#coHuman' ? dom.slot : null), addEventListener: () => {},
    createElement: (tag) => dom.el(tag), head: dom.head, body: dom.el('body') };
  globalThis.window = { DARTA: { lang: 'it', t: (s) => s, store: { lines: [{ id: 'wax', v: '', q: 1 }], coupon: '', totals: () => ({ ship: false }) } } };
  globalThis.fetch = async () => ok(LIVE);
  new Function(source)();
  const pay = globalThis.window.DARTA.pay;
  await pay.mode();   // the probe hands out the site key
  return pay;
}

test('human(): renders with the probe site key and action checkout, returns the token, then removes the widget', async () => {
  const dom = domWithTurnstile();
  const pay = await loadReal(dom);
  const token = pay.human();
  await new Promise((r) => setTimeout(r, 5));
  const { box, opts } = dom.ts.renders[0];
  assert.equal(opts.sitekey, LIVE.captcha);
  assert.equal(opts.action, 'checkout');   // must match humanPassed() on the server
  assert.equal(dom.head.children[0].src, 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit');
  opts['before-interactive-callback']();
  assert.match(box.children[0].textContent, /Spunta la casella/);
  opts.callback('tok-123');
  assert.equal(await token, 'tok-123');
  assert.deepEqual(dom.ts.removed, ['w1']);
  assert.equal(box.removed, true);
});

test('human(): an error or timeout from Cloudflare, or a render that throws, ends in bot_check', async () => {
  for (const how of ['error-callback', 'timeout-callback', 'throw']) {
    const dom = domWithTurnstile();
    if (how === 'throw') dom.ts.render = () => { throw new Error('bad sitekey'); };
    const pay = await loadReal(dom);
    const settled = pay.human().then(() => null, (e) => e);   // caught at once: the throw case rejects during the wait below
    await new Promise((r) => setTimeout(r, 5));
    if (how !== 'throw') dom.ts.renders[0].opts[how]();
    assert.equal((await settled)?.code, 'bot_check', how);
  }
});

test('human(): a Cloudflare script that never loads gives up after 15 s instead of leaving the shop stuck', async (t) => {
  const dom = domWithTurnstile({ loads: false });
  const pay = await loadReal(dom);
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const token = pay.human();
  await Promise.resolve();
  t.mock.timers.tick(15000);
  await assert.rejects(token, (e) => e.code === 'bot_check');
  assert.equal(dom.head.children[0].removed, true, 'the dead script tag is dropped so the next click tries again');
});
