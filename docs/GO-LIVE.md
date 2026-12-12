# Darta shop: going live with real payments

Prepared 12 Dec 2026. Branch `claude/darta-go-live` holds the site change (demo marker and demo wording removed). It is **not pushed**: pushing it before the live keys are in would show "Pagamento non disponibile" on every checkout, because the payment server still answers `{"live":false}`.

The technical steps are in [`PAYMENTS.md`](PAYMENTS.md) step 6. This page says who does what, in order.

## State on 12 Dec 2026

| Item | State |
|---|---|
| Payment server (`darta-checkout`) | answers `{"live":false}`: test key set, webhook secret removed on 2 Dec on purpose |
| Supabase secrets (checked 12 Dec) | `SITE_URL` = `https://dartabarberstudio.it` (its SHA256 in the Secrets page matches), `ALLOWED_ORIGINS` accepts dartabarberstudio.it and the old Netlify address and refuses others, `STRIPE_SECRET_KEY` = the 2 Dec test key. Missing: `STRIPE_WEBHOOK_SECRET` (so payments are off) and `RESEND_API_KEY` / `ORDER_NOTIFY_TO` (so no order email reaches the salon: Thomas sees orders only in the Stripe app) |
| Stripe account `acct_1UhzvCQwG3fM0wqk` | test mode proven on 2 Dec (order DA-E2WDUEE). **Live checked 12 Dec** (Settings > Account status): no open tasks, Payments and Payouts active (only Cartes Bancaires paused, a French card network). Payouts are **manual**: money stays in Stripe until Thomas pays it out, unless he switches to automatic. Payout speed accelerated (3 business days). Bank account not visible with Manuel's Developer role; "Payouts active" means Stripe has one |
| Memberships and Darta Card | off on the server (`DARTA_PLANS_ON`, `DARTA_WALLET_ON` not set); they stay off |
| Product markup for Google | valid in Search Console (price, shipping 3 EUR, free from 40, 14-day returns); `deliveryTime` missing |
| Delivery times (Thomas, WhatsApp 9 Dec) | ships the same day; "max 2 giorni per Pescara". **Rest of Italy not given.** Sometimes delivers in person; Manuel agreed not to put that on the site |

## Steps, in this order

1. **Thomas: the OK to sell for real.** Also a yes on the product and service descriptions: the branch drops the notes that called them examples, so **do not push without this yes**.
2. **Done 12 Dec:** payments and payouts are active. Thomas may want to switch payouts from manual to automatic (Settings > Bank accounts and currencies); Manuel's role cannot change it.
2b. **Manuel: bot protection (Cloudflare Turnstile, free).** Cloudflare dashboard > Turnstile > Add widget: name `darta-shop-checkout`, hostname `dartabarberstudio.it`, mode Managed. Put the **site key** in Supabase as `TURNSTILE_SITE_KEY` and the **secret key** as `TURNSTILE_SECRET_KEY` (clipboard, never in chat). The checkout refuses every payment without a passed check, and counts as live only when both exist.
2c. **Claude, on Manuel's yes: deploy the updated `darta-checkout` function to Supabase.** Safe at any time before go-live: until every secret is set it keeps answering `{"live":false}`, as today. Deploy it **before** pushing the site (step 6): the new site needs the site key the new function hands out.
2d. **Claude, after 2c: check the visitor limit cannot be dodged.** Send two requests with different made-up `cf-connecting-ip` headers and check whether Supabase replaces them (the per-visitor limit of 10 checkouts per 10 minutes relies on it). If it does not, the shop-wide limit (2000 an hour) still applies; then decide whether to tighten it.
3. **Manuel: live key.** Stripe > Developers > API keys > Create restricted key, name `darta-shop-checkout-live`, *write* on Checkout Sessions and Coupons, nothing else. Put it in Supabase (project `kemfyrbrlsbuberjqzje` > Edge Functions > Secrets) as `STRIPE_SECRET_KEY`, replacing the test key. Never in chat or in the repo.
4. **Manuel: live webhook, but keep its secret for step 6.** Stripe (live mode) > Developers > Webhooks > Add endpoint, description `darta-shop-orders-live`, URL `https://kemfyrbrlsbuberjqzje.supabase.co/functions/v1/darta-stripe-webhook`, events `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`. Keep the failing-webhook email alerts on. Do not paste the signing secret into Supabase yet: the moment it is there, the server takes real payments, and the live pages still say "Nessun pagamento reale".
5. **Thomas (Stripe Administrator; Manuel's Developer role cannot change these):**
   - Customer receipts: Settings > Customer emails > Successful payments: on (the thank-you page promises one).
   - **Required before step 6:** Radar > Rules: switch on the built-in rule that blocks a payment when the CVC check fails. The bot check slows down who can open a payment page; this rule is what stops someone testing stolen cards on Stripe's page itself. Stripe's default rule that blocks the highest-risk payments stays on.
   - Email notifications for disputes and failed payouts, in the Stripe app.
   - Payouts: manual today; automatic if he prefers the money to reach the bank by itself.
6. **Claude, then Manuel, minutes apart: switch the site.** Claude pushes `claude/darta-go-live` to `main` and waits for the deploy (from then until the secret is in, the checkout says "Pagamento non disponibile", which is honest). Manuel then pastes the webhook's signing secret into Supabase as `STRIPE_WEBHOOK_SECRET`. Claude checks that `darta-checkout` answers `{"live":true}` and that a product page's checkout says "Paga".
7. **Manuel or Thomas: one real order.** Buy the cheapest product with a real card, check it in Stripe > Payments and in the `darta_orders` table, then refund it from Stripe.
8. **Google Merchant Center, after step 6.** Create the account (better Thomas's Google account with Manuel as admin; creating it means accepting Google's terms: the owner decides). Link the site through Search Console (already verified), set shipping (3 EUR, free from 40, Italy) with the delivery days Thomas gives (asked on WhatsApp on 6 Dec), set the 14-day return policy, and let Merchant Center import the products from the site.

## Money safety, after launch

- Payment pages now expire after 30 minutes (Stripe's minimum), and the old address `darta-demo.netlify.app` redirects to dartabarberstudio.it, so the bot check only has to know one hostname.
- If Cloudflare is down, or a browser extension blocks `challenges.cloudflare.com`, nobody can pay until it is back: the checkout says so and points to WhatsApp. This is on purpose (no unchecked payments).

- **Weekly reconciliation** (`PAYMENTS.md`): Stripe > Payments (succeeded) against the `darta_orders` table. A payment with no order row means the webhook was failing.
- **Webhook alerts** stay on (step 4): a failing webhook means paid orders the salon never hears about.
- **Keys:** restricted only; rotate on any suspicion (Stripe > API keys > Roll key, then the Supabase secret).

## Still open

- Delivery days for the rest of Italy (the courier's time): Thomas gave only Pescara. Needed for the product markup (`deliveryTime`, destination is all of Italy) and for Merchant Center. Same-day handling is known.
- Order email to the salon: decide whether Thomas wants an email per order (Resend account and three secrets, `PAYMENTS.md` step 4) or the Stripe app notifications are enough.
- "Entro natale ce l'hai" (Thomas, 9 Dec, after a voice note from Manuel): what he promised by Christmas is not in the text; Manuel knows.
- `PAYMENTS.md` advises moving the live shop to a Supabase project owned by the client. Today the project is in Manuel's organisation and holds only Darta (the PT app was removed on 6 Dec). Deciding whether to move it is Manuel's call.
