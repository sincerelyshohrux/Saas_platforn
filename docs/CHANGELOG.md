# Changelog

## Security hardening and production deployment kit (2026-11-17)

Security (fixes from `docs/SECURITY_AUDIT.md`)
- Payment receipts and import files moved to a private storage (`PRIVATE_MEDIA_ROOT`, `apps.core.storage`) that the web server never serves; only product images stay in the public `MEDIA_ROOT`. Migration `catalog 0005`; `manage.py move_private_media` moves existing files (run automatically on deploy).
- Receipt downloads are sent as attachments with `Content-Security-Policy: sandbox`.
- Every authenticated API request is rate limited per user (300/min, 6000/hour; `THROTTLE_USER_*`).
- Distributed password guessing: after 20 failures for one username within an hour, IPs that never signed in to that account wait 30 s between attempts (423 `login_slowed`); known IPs are not affected.
- The shop WebSocket closes when its access token expires (the client refreshes and reconnects), so revoked sessions stop receiving events.
- XLSX imports refuse zip bombs (uncompressed size and ratio checked before openpyxl).
- The dashboard's inline theme script moved to `/theme-init.js` so the CSP can forbid inline scripts.
- 775 backend tests (10 new in `apps/core/tests/test_hardening.py`), 179 frontend tests.

Deployment
- `docker-compose.prod.yml`: Caddy (automatic HTTPS, CSP and security headers, `/api` + `/ws` proxy, only `/media/products/` public), backend (gunicorn + uvicorn, health check), Celery worker and beat (production settings), PostgreSQL 16, Redis with a password, one-shot `migrate`.
- `frontend/Dockerfile` (build + Caddy), `deploy/Caddyfile`, `.env.prod.example`, `deploy/karvon.sh` (check, up, update, logs, superadmin, webhook, backup), `deploy/backup.sh` (daily DB + files, 14 days).
- GitHub Actions CI: backend lint/tests/migrations/deploy checks/pip-audit, frontend lint/typecheck/tests/build/npm audit, Docker image builds and Caddyfile validation.
- Guide: `docs/DEPLOY.md`.

## Phase 10.3 — Agents and the shop admin as couriers, "who delivered what" (2026-11-12)

Backend
- A trip's courier can be a driver, an agent or the shop admin themself; the vehicle is optional ("own transport"; migration `delivery 0002`). Couriers use the same trip API (`/driver/trips/`, stop actions) and see only their own trips; customers and other shops' users are refused.
- The courier gets the trip in Telegram when it is created or reassigned: every stop with the customer, order number and total, phone, address, a Google Maps link (or "no location"), and a link to open the trip.
- `GET /delivery/report/?date_from&date_to&courier` (shop admin): per courier — trips, delivered and failed stops, value delivered, cash collected, weight — and the products each courier delivered (quantity net of returns, amount, number of orders); with `courier`, also their delivered orders. Covered by the N+1 guard.
- 765 backend tests (was 754).

Frontend
- Trip planner: "Courier" list with "Me (admin)", drivers and agents (role shown); vehicle can be "Own transport".
- Delivery → "Who delivered what" tab: date range, courier table, click a courier for their products and delivered orders.
- "My deliveries" in the shop menu for agents and the shop admin: the driver's trip pages (start, arrive, deliver with cash, fail, set location) under `/shop/my-trips`.
- Trips without a vehicle show "Own transport"; the trips table shows the courier's role.
- 179 frontend tests.

Verified in the browser (QA shop): trip planned for agent Sardor with own transport; report shows the driver's delivered pens (4 pcs, 6 000) and the agent's open trip; "My deliveries" opens for the shop admin. Not checked in the browser: an agent delivering from their phone (covered by API tests).

## Phase 10.2 — Bot language choice and order receipts in Telegram (2026-11-12)

Backend
- Language picker: the first `/start` shows 🇺🇿 O'zbekcha / 🇷🇺 Русский / 🇬🇧 English buttons; an invite or staff link opened before choosing waits for the choice (1 hour) and then runs. `/lang` changes it any time (bot menu command added). The choice is stored per chat (`TelegramChat`, migration `telegram_bot 0002`) and wins everywhere: bot replies, new-order alerts, subscription and payment messages, and the Mini App (`language` in the `/tma/auth/` session).
- Receipts: every new order — entered by the shop admin, by an agent or by the customer in the Mini App — sends a receipt in Telegram (text + PDF) to:
  - every linked shop admin, including the author, with the customer's phone, address, a Google Maps link to the delivery point (or a "no location" warning) and the customer's debt after the order;
  - the customer, when linked to Telegram, in their chosen language (Uzbek by default), with their total debt or advance.
  Respects both bot switches; a retry after the text never sends it twice; long orders list 25 lines in the text (the PDF has all of them).
- Bot API client can upload files (multipart `sendDocument`); webhook/polling now also receive `callback_query` (re-run `telegram_bot set-webhook` in production).
- 754 backend tests (was 734).

Frontend
- Mini App switches to the language picked in the bot.

## Phase 10.1 — Shop profiles for the owner, bot switches, speed check (2026-11-12)

Backend
- Owner's shop profile: `GET /admin/shops/{id}/overview/?month=YYYY-MM` — month summary (revenue, profit, orders), 6-month chart, top products and customers, order sources, receivables (who owes and how much, advances), catalog counts, recent orders, staff with last sign-in, Telegram state. 17 SQL queries whatever the shop size.
- Telegram bot switches. Platform-wide (owner, `GET/POST /admin/telegram/`): when off, the bot answers everyone "technical works" (once per chat per 10 minutes), sends nothing, Mini App returns 403 `bot_paused`. Per shop (shop admin, `POST /telegram/shop-switch/`): only that shop's alerts, staff linking, invites and Mini App stop (`shop_bot_paused`); platform messages (subscription reminders, payment results) still go out. Both are audited (`platform.telegram_bot`, `shop.telegram`); the link status returns `bot_enabled` and `shop_enabled`.
- Last seen: `last_login` is now set on sign-in and on each session refresh (simplejwt's own update was off, so it was always empty).
- Speed: N+1 fixed on `/delivery/live/` (cash handover per trip); partial indexes for Telegram chat lookups on users and customers; new N+1 guard test over 43 endpoints (query count at 1 vs 4 batches of data must not grow); opt-in large-shop speed test (`PERF=1`).
- Telegram TLS uses the certifi CA bundle (macOS Python had none, so the bot could not reach Telegram).
- Migrations: `shops 0005` (switches), `accounts 0004` and `customers 0003` (`telegram_lookup_idx`).
- 734 backend tests (was 718), 1 opt-in speed test skipped by default.

Frontend
- Owner: shop name in the shops table opens the shop profile (badges, 8 KPI cards, monthly chart, top lists, recent orders, staff, the shop's full activity log). The activity feed is shared with the audit log page.
- Owner Settings: "Telegram bot (whole platform)" card with a switch and a confirm step before turning it off.
- Shop admin Settings → Telegram: switch for the shop's bot, paused notices, link button disabled while paused.
- Only Uzbek is bundled; Russian/English load on demand (language chunk 214 → 109 kB, gzip 72 → 40 kB).
- 177 frontend tests.

Speed check (`PERF=1`, 3000 customers, 1500 products, 20 000 orders / 60 000 lines, 40 000 ledger rows, 20 000 audit rows, 301 shops, 130 MB database, cache off): all 23 screens 2–46 ms median (slowest: customer map 46 ms, shop profile 36 ms; budget 300 ms).

Verified in the browser: shop profile on the QA shop; shop switch off/on (notice, disabled link); owner switch off (confirm dialog, "paused" badge) and back on.

## Phase 10 — Subscription payments and AI assistant (2026-11-12)

Backend
- `billing` app: provider-agnostic invoice + receipt flow, no payment gateway yet. Shop admin picks a period → invoice with the price snapshot and a unique reference `KRV-XXXXXX` → pays by card/bank transfer in any banking app → uploads the receipt (image re-encoded to WebP, or PDF; 5 MB; stored privately, served only through the API with `no-store`) → super admin approves (subscription extended through the existing `extend_subscription`, payment linked, Telegram ✅ to the shop admin) or rejects with a reason (Telegram ❌). One open invoice per shop; works with an expired plan.
- Endpoints: `/shop/billing/`, `/shop/billing/requests/` (create, `receipt`, `cancel`), `/admin/payment-requests/` (queue, `file`, `approve`, `reject`).
- Platform pricing gets the payment details (card number normalised to `8600 1234 5678 9012`, holder, bank details); online payment is on only when a price and details are set.
- `assistant` app: read-only, shop-scoped tools (sales summary, today's orders, top debtors, low stock, top products, agent sales, customer balance lookup) behind `/shop/assistant/` (`quick`, `customer`, `ask`). No LLM is connected: `ASSISTANT_PROVIDER=none` by default and free-text questions answer 503 `assistant_not_configured`. The provider seam (`apps/assistant/providers.py`) takes the same tools when a model is added.
- Apostrophe-insensitive search everywhere (`core.search`): `G'ayrat`, `Gʻayrat`, `G‘ayrat`… all find the same name in customers, products, debtors, orders, product autocomplete, the Mini App catalog and the assistant (project-wide `SearchFilter` subclass + `text_contains`).
- Migrations: `shops 0004` (payment details), `billing 0001`.
- 718 backend tests (was 669).

Frontend
- Settings → Subscription: "Online payment" panel (period choice, invoice with copy buttons, steps, receipt upload, review status polling, rejection reason).
- Owner panel: "Payments" page (queue / all, receipt preview, approve / reject) with a menu badge of receipts waiting; payment details form on the pricing page; the read-only banner points to Settings → Subscription.
- "AI assistant" page for shop admins: six ready-question buttons, customer balance search, free-text box disabled with a "not connected yet" note.
- New order page: tap-to-add product catalog under the cart (category chips, tiles with price and stock, +1 per tap, quantity badge).
- Products: warning in the product form and a "No cost" badge in the table when the cost price is 0 (profit would otherwise be overstated).
- 177 frontend tests.

Verified in the browser: assistant answers on the QA shop (sales, debtors, low stock, today, agents, customer lookup); invoice → receipt upload → approval (via the admin API) → plan extended by 3 months on the shop's screen. Fixed during testing: customer lookup missed `Gʻayrat` when typed as `G'ayrat`. Not checked in the browser: the owner's Payments page (needs a super-admin login).

## Phase 9 — Telegram bot, Mini App, realtime (2026-11-11)

Backend
- `telegram_bot` app (bot @UzKarvon_bot, Bot API over stdlib HTTPS): webhook `/telegram/webhook/<secret>/` (secret in the path and in the `X-Telegram-Bot-Api-Secret-Token` header, each update handled once), `manage.py telegram_bot info|poll|set-webhook|delete-webhook` (`poll` = local development without a public URL).
- Staff linking: `/telegram/link/` (GET status, POST one-time 15-minute deep link, DELETE) for shop admins, agents and drivers. Linked admins get a message for every new order (in their language, author excluded); linked drivers/agents can share Telegram Live Location, saved as GPS pings. Subscription reminders 7/3/1 days before expiry (beat, 09:00).
- Customer invites: `/customers/{id}/telegram-invite/` (one-time, 7 days, QR code as SVG) and `/customers/{id}/telegram/` DELETE. Strangers who open the bot only get "ask your shop for an invite".
- Mini App API `/tma/*`: `auth` (initData HMAC, max age 1 h → 15-minute access + 1-day rotating refresh), `refresh`, `me`, `categories`, `products` (no cost price, no stock — only `in_stock`), `cart/preview/` (only a `short` flag, never the stock), `orders` (list/detail/create with Idempotency-Key; location required, saved to the customer when they had no pin).
- Realtime: Django Channels WebSocket `/ws/shop/` for shop admins (token in the first message, 4401/4403 close codes), event `order.new` published after commit for every order; dev `runserver` serves ASGI through daphne.
- 669 backend tests (was 599).

Frontend
- Settings: "Telegram bot" card (link with deep link + copy, waits for the bot and shows "linked", unlink).
- Customer page (admin): Telegram status, invite modal with QR, copy and "Send in Telegram", unlink.
- Shop admin: new-order toasts with a beep, orders badge in the menu (clears on the orders page), lists and analytics refresh; WebSocket with backoff and a 15-second `/orders/live/` fallback while it is down.
- Telegram Mini App (`tma.html`, separate Vite entry): catalog with search, categories and steppers, cart with server preview, bonus and "may be short" hints, comment, checkout with map/GPS location and address, Telegram MainButton/BackButton, my orders and order detail, balance. Language and theme follow Telegram; tokens only in memory; cart saved per shop on the device.
- 177 frontend tests (was 173).

Verified in the browser: staff link panel (link → bot confirmation detected → unlink), customer invite with a scannable QR, Mini App opened with Telegram-signed data on a phone-sized screen → catalog → cart → checkout → order #5 placed, admin toast + badge over the WebSocket, badge cleared on the orders page, balance tab. Fixed during testing: QR code not rendering (SVG had no namespace), cart preview exposing exact stock to customers, WebSocket dropping every ~10 s (redis-py 8 default 5 s socket timeout vs the channel layer's 5 s blocking read), balance hint wording. Not tested with a real Telegram client (needs an HTTPS tunnel, see README).

## Phase 8 — Delivery (2026-11-11)

Backend
- New role `DRIVER` (`IsDriver`, `IsFieldUser`); drivers are managed at `/drivers/` like agents (one-time password, block, reset) and send GPS pings to the same endpoint. `Product.weight_kg` (optional) for trip load.
- `delivery` app: `Vehicle` (normalized plate, name, kind, capacity, default driver), `DeliveryTrip` (per-shop number, date, vehicle, driver, status planned → in_progress → completed/cancelled), `DeliveryStop` (one active stop per order, failure reason, collected cash, GPS proof), `CashHandover`.
- Admin API: `/vehicles/`, `/delivery/queue/` (confirmed orders not on a trip, with weight and pin), `/delivery/trips/` (+ `reorder`, `auto-order`, `cancel`, `cash-handover`, `track`), `/delivery/live/?date=`.
- Driver API: `/driver/trips/`, `start`, `/driver/stops/{id}/arrive|deliver|fail|set-location/`. Deliver writes the PAYMENT entry, marks the order delivered and the stats day dirty; fail returns the order to the queue.
- 599 backend tests (was 575).

Frontend
- Shop admin "Yetkazib berish" page: KPIs, live map (stops coloured by status, drivers, track), trips list, trip planner (queue with weight/pin warnings, load vs capacity), trip modal (▲▼ reorder, auto-order, edit, cancel, cash handover), vehicles and drivers tabs. Product form has weight.
- Driver app (`/driver`, mobile first): today's trips, start trip, stop cards with call / Yandex Navigator / Yandex Maps / Google Maps links, items, amount to collect and customer balance, arrive, set the customer's pin from GPS, deliver (amount ≤ order debt), fail with reason; GPS ping every 60 s.
- 173 frontend tests (was 171).

Verified in the browser: vehicle (plate normalized) and driver creation, trip planning and auto-order (pinned stop first) and manual reorder, driver login on a phone-sized screen, start → arrive → set pin → deliver with cash (over-amount refused) → fail with reason → trip auto-completed and customer data hidden, admin cash handover with a shortfall, KPIs and map. Fixed during testing: driver buttons overflowing on phones, a customer's advance shown as negative debt, action errors shown off-screen and "no GPS" shown as an unknown error, a stray "—" for empty addresses, the one-time-password note mentioning "admin" for agents/drivers. Browser location API stubbed (no real device).

## Phase 7 — Agents (2026-11-11)

Backend
- `agents` app: agent accounts managed by the shop admin (create with one-time password, edit, reset password, block/unblock ends sessions), `POST /agents/location/` (agent only, pings < 30 s apart ignored), `AgentLocation` on a PostgreSQL month-partitioned table (partitions 2 months ahead, 90-day retention, created on demand if missing), `AgentLastLocation` for the live map, `/agents/live-locations/`, `/agents/{id}/route/?date=`, `/agents/active/`, `/agents/stats/?month=`, `/agents/{id}/report/`.
- 575 backend tests (was 550).

Frontend
- Agents page (list with today's orders and last seen, statistics with this-vs-previous chart, live map polled every 15 s and day route), agent GPS ping every 60 s while the app is visible, offline order queue in IndexedDB with Idempotency-Key and an "unsent orders" panel.
- 171 frontend tests (was 160).

Verified in the browser: agent creation with one-time password, forced password change and reduced menu, GPS ping reaching the database (browser location API stubbed — no real device), live map and route, offline order queued → sent once on reconnect, refused draft kept with the server's reason.

## Phase 6 — Analytics (2026-11-10)

Backend
- `analytics` app: `DailyShopStat`, `DailyAgentStat`, `DailyProductStat`, `DailyCustomerStat` (Tashkent days) and the `StatsDirtyDay` queue. Order create/edit/cancel/return mark the affected day; a worker recomputes one day per short transaction (SKIP LOCKED + per-day advisory lock, idempotent delete-and-insert). Beat: every 60 s + nightly 3-day safety net; `manage.py rebuild_stats` for backfill.
- Revenue/cost/profit include bonus goods at cost, returns on the return day, charged excess bonus as income.
- Shop API: `/analytics/summary/` (month-over-month: month-to-date vs the same days of last month), `/daily/`, `/monthly/`, `/top-products/`, `/customers-top/`, `/sources/`.
- Platform API: `/admin/overview/` (cached 60 s: GMV and orders with % change, subscription revenue, daily GMV, top 10 shops, new shops per month), `/admin/subscriptions/expiring/`, `/admin/audit-logs/` (cursor; filter by shop, user, action family, dates).
- Locking hardened: `FOR NO KEY UPDATE` everywhere a row's key never changes; dirty marks are UPSERTs taken before the order-number lock. Found and fixed by new real-concurrency tests.
- 550 backend tests (was 532).

Frontend
- Shared SVG `BarChart` (validated colour tokens `--chart-1/2`, zero baseline, rounded data ends, hover tooltip with exact money, legend for 2+ series, screen-reader table).
- Shop admin: Analytics page (month picker, KPI cards with % change, daily revenue, 12-month revenue/profit, sales channels, top products and customers); dashboard sales chart and channels.
- Super admin: dashboard with platform sales, orders, subscription revenue, daily chart, top shops, new shops per month; Audit log page.
- Month names from our own uz/ru/en translations; 160 frontend tests (was 152).

## Phase 5 — Orders (2026-11-10)

Backend
- `orders` app: `Order` (per-shop gapless number via `OrderCounter`, locked last), `OrderItem` (code/name/unit/price/cost snapshots, bonus lines at price 0), `OrderReturn` + `OrderReturnItem`; stock movements, debt entries and bonus applications now link to their order/return.
- Create (atomic, idempotent): customer → products → bonus rules → counter lock order; stock checked for main + bonus together with every shortage listed; SALE/BONUS movements, SALE + PAYMENT entries, previous/new balance, `last_order_at`, audit.
- Preview (no writes), edit of `new` orders (reverse + re-apply, same number, payment change as PAYMENT/REFUND), status flow new → confirmed → delivered and cancel (stock back, SALE_REVERSAL, bonus budget released, payment kept as advance).
- Returns of delivered orders: partial per line, excess bonus recomputed from the sale-time tiers and either brought back or charged at the line price; RETURN entry, budget released (`released_qty`).
- A5 PDF receipt (reportlab, Uzbek-capable TTF, bonus lines, previous/new balance, "Fiskal chek emas").
- Agents create orders and see only their own; `/orders/live/` polling; customer summary now shows orders, revenue, profit and monthly figures; `/customers/{id}/orders/`.
- 532 backend tests (was 495), incl. last-unit race, gapless numbers under concurrency and a random create/edit/cancel/return ledger invariant.

Frontend
- Orders list (search by №/name/phone, status, dates) with detail window: items with bonus, balances, returns, confirm / delivered / cancel, edit, return, PDF receipt.
- New/edit order page: customer search with balance, product autocomplete, live server preview (bonus per line, stock shortage), "To'liq to'lash" / "Nasiyaga", previous and new balance, success panel with receipt.
- Return window with excess-bonus choice (bring back / pay) and live credit.
- Customer card: real order figures, orders tab, "Yangi buyurtma" for this customer; dashboard order queue.
- uz / ru / en; 152 frontend tests.

## Phase 4.1 — Easy bonuses and subscription discounts (2026-11-10)

QA round (browser, super admin + shop admin)
- Prices like "12.500" / "1,250,000" are accepted as thousands (tiyin precision unchanged).
- Product name/code character rules (API, import, form).
- Product import dialog lists every row that was NOT added, with the reason.
- Fixes: categories created by an import now appear without reload; pricing "saved" message; percent shown as "12,5%"; no "−0" discount line.

Backend
- Product categories: `catalog.Category` (unique name per shop, case-insensitive), `Product.category`; `/categories/` (staff read, admin write; delete refused while a bonus rule uses it), product `category_id` on create/patch, `?category=<id>|none` filter, `POST /products/bulk-category/`; product import reads a "Kategoriya" column and creates missing categories.
- Bonus rules can target a category. Precedence: product rule → category rule → global rule (`exclude_from_global_bonus` only affects global rules). Category budgets are shared across the category's products in one order. Engine still at 100% coverage.
- `POST /bonuses/rules/bulk/`: many products / one category / all products × up to 10 tiers, optional budget and period, skip or replace existing rules — one transaction.
- `POST /bonuses/rules/import/`: Excel/CSV rule import (Kod, Nechta olsa, Bonus, Takroriy, Budjet), per-row errors, replaces same product+quantity.
- Subscription pricing: `PlatformPricing` (monthly price, 3/6/12-month discounts), `GET/PATCH /admin/pricing/`; extending without an amount charges the discounted price; payments store list price and discount; new 6-month period; `POST /admin/shops/{id}/gift-days/` (free days, audited); `GET /shop/subscription/` for shop admins.
- 477 backend tests (was 435).

Frontend
- Products: category filter, category in the form and table, "Kategoriyalar" manager, row checkboxes with a bulk bar (move to category, add bonus), "exclude from global bonus" switch.
- Bonuses: "Ko'p mahsulotga" wizard (pick products with search/category filter and select-all, or a category, or all; tier editor with templates and live examples; budget, period, replace), Excel import with sample file and row errors, category scope in the rule form.
- Super admin: Tariflar page (price + discounts with exact live preview), subscription modal shows the discount breakdown and adds gift days.
- Shop admin Settings: subscription panel (end date, offers with savings, payment history).
- uz / ru / en; 132 frontend tests (was 127).

## Phase 4 — Bonuses (2026-11-10)

Backend
- `bonuses/engine.py`: pure "buy N, get M" engine — product rules override global ones, `exclude_from_global_bonus`, greedy tiers (repeatable or once), time windows, budgets shared across the products of one order in code order, partial budget grants (whole numbers for piece units), merged duplicate lines, fractional units. 100% test coverage.
- `BonusRule` (budget, window, active/archived; partial unique per product/global `buy_qty`) and `BonusApplication` (rule snapshot).
- Services: `plan_bonuses` (optional row locks), `commit_plan` (spends budget, auto-deactivates with audit `bonus_budget_exhausted`), `release_budget`, `simulate`, `report`; rule create/update/archive audited, used rules immutable, budget never below used.
- API (shop admin): `/bonuses/rules/` list/create/patch/DELETE (= archive), `POST /bonuses/simulate/`, `GET /bonuses/report/?date_from&date_to`.
- 435 backend tests (was 360), incl. concurrent orders against a shared budget on PostgreSQL.

Frontend
- Bonuses page (shop admin, menu "Savdo → Bonuslar"): KPIs, rules table with budget progress bar and "Budjet tugadi" badge, pause/activate, archive, current/archive filter and search.
- Rule form: "Barcha mahsulotlar" / one product (autocomplete), buy and bonus quantity, repeat, budget, period (Tashkent time), live sentence + example; locked fields once a rule has been used.
- Simulator (live, uses the real rules) and report by period.
- uz / ru / en translations; 127 frontend tests (was 123).

## Phase 3 — Customers (CRM) and debts (2026-11-09)

Backend
- `customers.Customer` (phone E.164, region, map location + accuracy, Telegram username, signed cached `balance`, last order, note, active flag) with trigram search.
- `/customers/` list (search, `has_debt`, `has_advance`, `has_location`, `region`, `is_active`, exact `phone`, ordering), create (admin + agent), patch (admin), `summary/`, `debt-entries/` (cursor); `/map/customers/` (bbox, ≤ 5,000).
- `debts.DebtEntry` append-only ledger with kinds SALE / PAYMENT / SALE_REVERSAL / RETURN / MANUAL_DEBT / MANUAL_PAYMENT / REFUND; `add_debt_entry` under a row lock.
- `/debts/` debtors (largest first, last payment date), `/debts/advances/`, `/debts/stats/`, `POST /debts/entries/` (idempotent: debt, payment with advance, refund ≤ advance).
- 360 backend tests (was 326), incl. concurrent payments on PostgreSQL and a random-sequence ledger invariant.

Frontend
- Customers page: KPIs (total debt, debtors, total advance, customers with advance), tabs All / Debtors / With advance, search, region and status filters, table and map view (pins coloured by balance).
- Customer form with map location picker and duplicate-phone hint; agents get a reduced view without balances.
- Customer detail: balance card, total paid, ledger with kinds and running balance, info panel with map link, edit, record debt, take payment (live "balance after" preview, explicit advance confirmation), refund from advance.
- Debts page: debtors and advances with quick payment / refund.
- uz / ru / en translations for everything new.

## Phase 2.6 — Map location, strong passwords, three languages (2026-11-09)

Backend
- `StrongPasswordValidator` added to `AUTH_PASSWORD_VALIDATORS` (min length 10); reasons reported all at once.
- `User.language` (uz/ru/en), `PATCH /auth/me/` (full name, language), `LocaleMiddleware` + `LANGUAGES`.
- `GET/PATCH /shop/settings/` for shop staff (read) / shop admin (phone, region, address, coordinates), audited.
- 326 backend tests (was 298).

Frontend
- `LocationPicker`: OpenStreetMap map, click or drag the pin, "My location" (GPS), paste a Google/Yandex/2GIS/OSM link or coordinates; warning outside Uzbekistan. Used in shop create/edit and shop Settings.
- One-time password view: "Copy all" ready-to-send message (site, shop, username, password, note).
- Settings page (super admin, shop admin, agent): profile + language, password change with live strength checklist, shop details with map (shop admin).
- Forced first-login change uses the same strong-password form.
- Russian and English translations of the whole UI, UZ/RU/EN switcher on sign-in and in the header, localized currency/units/dates.
- Fix: language chosen on the sign-in page is kept after login.
- 123 frontend tests (was 86).

## Design system — "navy glass" (2026-11-09)

- New theme tokens (dark navy default + light mode), glass cards, ambient glow backdrop.
- App shell: floating sectioned sidebar with icons and a sliding active highlight, shop/brand block, search (⌘K quick navigation), dark-mode switch and user card with logout; greeting header with Tashkent date.
- Restyled UI kit: buttons, inputs, selects, badges (with dots), alerts, modal, KPI `StatCard` (icon, delta badge, sparkline), `Segmented`, `PageHeader`/`Panel`.
- Super admin home: KPI cards, "expiring subscriptions", "recently added shops", revenue chart placeholder.
- Shop admin home: KPI cards, "needs attention" (low / out of stock) with one-click receive, placeholders for order queue, sales chart and sales sources.
- Products: card (grid) view with image or gradient initials, alongside the table; KPI cards are clickable filters.
- Login and message pages on the glass backdrop. Mobile: 2-column KPI grid, drawer sidebar, no horizontal scroll at 375 px.
- 86 frontend tests (was 81).

## Phase 2 — Catalog, import and stock (2026-11-09)

Backend
- `catalog`: `Product` (code unique per shop, price/cost, unit, cached stock, min_stock, images), `ImportJob`; `pg_trgm` search indexes.
- Products API: list (search, `in_stock`, `low_stock`, `is_active`, ordering), create, patch (price changes audited), DELETE = deactivate, `search/` autocomplete (exact code → prefix → name), `stats/`, `image/` upload/delete. Agents: read-only, active only, no cost price.
- Import: `.xlsx`/`.csv` (UTF-8/Windows-1251, `,`/`;`), header aliases uz/en/ru, title rows skipped, complete-row rule, duplicates (last wins), money formats, Celery task (eager in dev), job polling, injection-safe error CSV with BOM. 6 000 rows well under the time budget.
- `inventory`: append-only `StockMovement`, `apply_stock_changes` (row locks, all shortages at once), `POST /stock/add/`, `POST /stock/adjust/` (idempotent), `GET /stock/movements/` (cursor).
- 298 backend tests (was 198), incl. a real concurrent oversell test on PostgreSQL.

Frontend
- Products page: KPI strip (stock value at cost, units, out of stock, low stock), URL-synced search/filters/sort/pagination, stock level bars, create/edit modal with image upload, activate/deactivate.
- Import dialog: drag & drop, upload progress, 2 s polling, stats, error CSV download, sample CSV.
- Add stock with keyboard-first product autocomplete (debounced, no stale results, ↑ ↓ Enter, Esc closes only the list), adjust stock (signed, reason), idempotency keys.
- Stock movements page with filters and "load more".
- Fixes: import dialog stuck on "processing", post-login redirect into another role's area.
- 81 frontend tests (was 73).

## Phase 1 — Auth and shops (2026-11-09)

Backend
- Auth: `POST /auth/login/` (lockout per username+IP, per-IP throttle 20/min), `POST /auth/refresh/` (httpOnly cookie, rotation + blacklist), `POST /auth/logout/`, `GET /auth/me/`, `POST /auth/change-password/` (ends other sessions, returns a new token pair).
- Super admin: `/admin/shops/` list/create/retrieve/patch (search, filters `is_active`/`region`/`subscription`, ordering), `reset-password`, `toggle-active`, `subscription` (+1m/+3m/+1y/unlimited with payment record), `map`; `/admin/subscription-payments/`.
- `SubscriptionPayment` model; audit entries for shop create/update/block/unblock, subscription changes, password reset/change, lockouts.
- `IsActiveAccount`: new `allow_shop_blocked` view flag. OpenAPI schema validates with no warnings.
- 198 backend tests (was 121).

Frontend
- Login, forced password change, logout; guards for blocked shop / expired subscription / roles; `/` redirects by role.
- Layouts with left sidebar, mobile drawer, dark mode, read-only banner for expired shop admins.
- Super admin: home with KPI counts, Shops page (table, URL-synced search/filters/sort/pagination, create with one-time password, edit with read-only slug, reset password, block/unblock, subscription modal with new end date preview).
- Shop admin / agent: placeholder home under `/shop`.
- UI: Select, Pagination, ConfirmDialog, Alert, CopyButton, StatCard; modals now focus the first form field.
- 73 frontend tests (was 57).

## Phase 0 — Foundation (2026-11-09)

Backend
- Django 5.2 project: `config/settings/{base,dev,test,prod}.py`, Celery, ASGI/WSGI, health endpoint `GET /api/v1/health/`, OpenAPI at `/api/v1/docs/` (DEBUG only).
- `core`: `TimeStampedModel`, `TenantModel`, UUIDv7, money/quantity helpers (`q2`, `m2`, `parse_money`, `validate_quantity`), uniform error handler, pagination (page + cursor), `IsActiveAccount` and role permissions, `TenantViewSetMixin`, `TenantJWTAuthentication` (user+shop in one query, `token_version`), `@idempotent` decorator + `IdempotencyRecord` + purge task.
- `shops.Shop`, `accounts.User` (custom user model, role/shop DB constraints, case-insensitive username), `audit.AuditLog` + `record()` service.
- 121 tests on PostgreSQL (including a real concurrent idempotency test).

Frontend
- Vite + React 19 + TypeScript strict, Tailwind 4 (class dark mode), React Router 8 (lazy routes), TanStack Query, i18n (uz).
- API client with in-memory access token, httpOnly refresh cookie and single-flight refresh; session bootstrap before routes.
- UI base: Button, Input (forwardRef), Modal (accessible), Badge, Spinner, Skeleton, EmptyState, ThemeToggle.
- Utils: money (tiyin arithmetic), quantity, phone, date (Asia/Tashkent), blob download/open.
- Pages: system status, 403, 404, blocked, subscription expired, route error.
- 57 Vitest tests.

Infra
- `docker-compose.yml` (Postgres 16, Redis 7, MinIO; backend/worker/beat under the `app` profile), backend Dockerfile, GitHub Actions CI.
