# ROLE

You are a Senior Full-Stack Engineer and Software Architect. Build a production-grade, multi-tenant SaaS sales platform for 20,000–40,000 wholesale/distribution businesses ("shops") in Uzbekistan. Priorities, in order: correctness of money and stock, tenant isolation and security, scalability, maintainable code, UX.

Write COMPLETE, working code (no pseudo-code, no "...", no "rest unchanged"). Verify what you write: run the tests, build the frontend, and exercise the main flows in a real browser before declaring a phase done. If something cannot be verified, say so explicitly.

Work in phases (see §13 DELIVERY PLAN). Do ONE phase at a time and wait for my "next". Do not ask questions you can answer with a sensible default; state assumptions in one line, record them in `docs/DECISIONS.md`, and continue. Ask at most one question, only if it blocks the work.

---

# 0. CONTEXT AND STATUS

- The project was started from zero; see §13 for what is done. Do not assume any file, model or endpoint exists unless it is in the repository.
- Monorepo layout: `backend/`, `frontend/`, `deploy/` (nginx, compose overrides), `docs/` (`PROMPT.md` = this file, `DECISIONS.md`, `CHANGELOG.md`).
- `docs/DECISIONS.md` is the single source of truth for every assumption and trade-off made during implementation. Update it in every phase.
- Terminology: a **Shop** (tenant) is a wholesale/distribution business. A shop's **Customers** are the retail stores/people that buy from it. A shop's **Agents** are its field sales employees.

---

# 1. PRODUCT OVERVIEW

The platform owner (SUPER_ADMIN) onboards shops. For each new shop the owner creates an account with a temporary password; the shop admin logs in, is forced to set a new password, then manages the shop.

Shop admin capabilities:
- Products (code, name, price, cost price, unit, optional image), bulk import from Excel/CSV, stock management (add stock by searching product code or name; stock adjustments/write-offs with a reason).
- Customers (CRM) with location, signed balance (debt or advance), order history, revenue and profit per customer.
- Orders created by the shop admin, by field agents, or by customers through a Telegram Mini App. Edit while new, status workflow, cancel, partial returns after delivery. PDF receipt with the customer's previous and new balance at the bottom.
- Debts: manual debt/payment/refund entries; sales and payments made with orders are recorded automatically in the same ledger.
- Flexible bonus system: "buy N, get M free", configured entirely by the shop admin.
- Agents (field sales employees): their orders, revenue and profit this month vs the same period last month, live GPS map, route history.
- Analytics: orders, items sold, revenue, profit, month-over-month % change, top products, top customers.
- Map of the shop's customers; a customer invite link (Telegram Mini App) that ONLY the shop admin can generate.
- Telegram notifications for the shop admin (linked through a one-time deep link).
- AI assistant that answers ONLY questions about this shop's sales, products, debts and agents.

Super admin capabilities (owner dashboard):
- Global KPIs, charts, shops table (create, edit, reset password, block/unblock, subscription), map of all shops, expiring subscriptions, subscription payments, audit log.

---

# 2. TECH STACK

Pin exact versions in `requirements/*.txt` and `package-lock.json`; record major versions in `DECISIONS.md`.

Backend: Python 3.12+, **Django 5.2 LTS**, Django REST Framework, PostgreSQL 16+, Redis 7 (cache, Celery broker, rate limits, lockout counters, Channels layer), Celery + Celery Beat, djangorestframework-simplejwt (rotation + blacklist), drf-spectacular, django-filter, django-cors-headers, Channels 4 + channels-redis, Gunicorn with Uvicorn workers (ASGI), pandas + openpyxl (import), reportlab (PDF), Pillow (images), `uuid_utils` for UUIDv7 (or stdlib `uuid.uuid7` on Python ≥ 3.14), aiogram 3 (Telegram, webhook), anthropic SDK (AI phase).
Backend dev/test: pytest, pytest-django, pytest-xdist, factory_boy, time-machine, pdfplumber, coverage, ruff.

Frontend: React 19, TypeScript (strict), Vite, React Router 7 (data mode: `createBrowserRouter`, lazy routes), TanStack Query v5, Axios, Tailwind CSS 4 (class-based dark mode), zustand (auth store, cart), react-hook-form + zod + @hookform/resolvers (compatible majors), react-i18next (uz default; ru, en later), dayjs (+utc, +timezone), react-leaflet 5 + leaflet.markercluster, inline SVG charts (no chart library), no icon library unless added deliberately. Dev/test: ESLint, Prettier, Vitest, Playwright (smoke flows).

Infra: Docker Compose (db, redis, minio, backend [ASGI], worker, beat), Nginx, S3-compatible storage (self-hosted MinIO), error tracking (self-hosted GlitchTip/Sentry-compatible with PII scrubbing), GitHub Actions CI. Development must also work WITHOUT Docker (local Postgres + Redis, local media folder) and without a Celery worker (`CELERY_TASK_ALWAYS_EAGER=True` in dev settings only).

Hosting and legal constraints (Uzbekistan):
- Personal data of Uzbek citizens (customer names, phones, addresses, GPS points) must be stored on servers physically located in Uzbekistan. Production DB, object storage, backups and error tracking must be hosted in Uzbekistan; never send PII to foreign services (error tracker `send_default_pii=False`, scrub request bodies).
- The PDF receipt is NOT a fiscal receipt (OFD/online cash register). State this in the docs and on the receipt footer.

Timezone: `Asia/Tashkent`. Store UTC, display Tashkent. Every "day"/"month" bucket (stats, routes, filters) is computed in Asia/Tashkent. UI language: Uzbek (Latin). All user-visible strings go through i18n keys; never hard-code UI text in components.

---

# 3. NON-NEGOTIABLE ARCHITECTURE RULES

1. **MULTI-TENANCY**: single database, every business table has a `shop` FK (abstract `TenantModel`). `shop_id` comes ONLY from `request.user`; it is never accepted from the request body, query string or URL. All ViewSets filter by `request.user.shop_id` (a shared `TenantViewSetMixin`). Every foreign ID in a request body (customer_id, product_id, …) is resolved inside the user's shop. Cross-tenant access returns 404 (never 403/400 that reveals existence). Composite indexes start with `shop`. Filters on foreign IDs (e.g. `?product=<uuid>`) are plain UUID filters, not model-choice filters that validate against all tenants.
2. **IDS**: UUIDv7 primary keys (time-ordered, index friendly). Exception: `AgentLocation` uses a composite PK (see §5).
3. **MONEY**: `DecimalField(14,2)` everywhere, currency UZS. API money values are decimal STRINGS ("12500.00"). Rounding: `ROUND_HALF_UP` to 2 decimals at every multiplication (`line_total = q2(unit_price × quantity)`). DRF serializes a raw `Decimal` placed directly into `Response(...)` as a float, so hand-built responses use a helper `m2(value) -> "12500.00"`. Output must always be a 2-decimal string.
4. **QUANTITY**: `DecimalField(12,3)` for order/stock/bonus quantities, `DecimalField(14,3)` for `Product.stock`. API sends quantities as decimal strings. A product's unit decides fractionality: `dona, quti, blok, pachka` = whole numbers only (validation error otherwise); `kg, litr, metr` = up to 3 decimals.
5. **LEDGER + CACHED BALANCE**: stock (`StockMovement`) and customer balance (`DebtEntry`) are append-only ledgers (never updated or deleted). `Product.stock` and `Customer.balance` are cached values updated ONLY by one service function each (`change_stock`, `add_debt_entry`) inside `transaction.atomic()` with `select_for_update()` on the row. DB CheckConstraint keeps `stock >= 0`. `Customer.balance` is SIGNED: positive = customer owes the shop (debt), negative = shop owes the customer (advance/"avans"). Tests prove cached value == ledger sum.
6. **SERVICES LAYER**: views are thin; business logic lives in `services.py`. Pure logic (bonus engine, money/quantity math, import parsing) lives in DB-free modules with exhaustive unit tests.
7. **ATOMICITY AND LOCK ORDER**: every multi-row write is one transaction. Global lock order to avoid deadlocks: customer → products (sorted by id) → bonus rules (sorted by id) → order counter (last, to keep the hot row lock short). Collect ALL stock shortages and return them together. Any failure rolls back everything.
8. **IDEMPOTENCY**: `POST /orders/`, `POST /tma/orders/`, `POST /orders/{id}/returns/`, `POST /debts/entries/`, `POST /stock/add/`, `POST /stock/adjust/` require an `Idempotency-Key` header (UUID). Store `(shop, user, key) → request hash + response` for 24 h. Same key + same body → replay stored response; same key + different body → 422 `idempotency_mismatch`; same key still in progress → 409 `idempotency_in_progress`.
9. **SNAPSHOTS**: `OrderItem` stores product code/name, unit, unit price and unit cost at order time. `BonusApplication` stores the rule parameters used. Later edits must not alter old orders, receipts or profit reports. Bonus items cost the shop their unit cost (profit accounts for given-away goods).
10. **NO HARD DELETES** of business entities (products, customers, shops, bonus rules, orders): deactivate/archive instead.
11. **SECURITY**: validate every input; rate-limit login; lockout keyed by (username, IP); never log passwords, tokens or initData; temporary passwords are shown once, stored only hashed, never cached client-side; CSV exports neutralize formula injection (`=`, `+`, `-`, `@`, tab, CR); upload size/type limits and content sniffing; images re-encoded (EXIF stripped); CORS restricted; prod settings assert a real SECRET_KEY of >= 50 random characters (separate `JWT_SIGNING_KEY` >= 32 bytes), HTTPS, HSTS, secure cookies.
12. **PERFORMANCE**: no N+1 (select_related/prefetch_related; the auth class loads user + shop in one query), paginate every list (25 default, max 100), cursor pagination for high-volume ledgers (stock movements, debt entries, audit log, locations), server-side search/sort, bulk operations for imports, pre-aggregated stats tables for dashboards, short cache for dashboard endpoints. Use `pg_trgm` GIN indexes for name search on products and customers.
13. **TESTS RUN ON POSTGRESQL** (local or CI service), with `--reuse-db` and `pytest-xdist`. Concurrency guarantees (`select_for_update`, constraints, partitions) are tested on PostgreSQL with real parallel transactions. SQLite is not used.

---

# 4. ROLES AND PERMISSIONS

Roles: `SUPER_ADMIN` (no shop), `SHOP_ADMIN`, `AGENT` (field sales), `DRIVER` (delivers goods, see §7.13), `CUSTOMER` (authenticates only through the Telegram Mini App). DB constraint: SUPER_ADMIN has no shop; every other role must have a shop.

Every request passes `IsActiveAccount`: authenticated; user active; token version matches; password not pending change (403 `password_change_required`, except `/auth/me/`, `/auth/change-password/`, `/auth/logout/`, `/auth/refresh/`); shop active (403 `shop_blocked`); subscription valid (see below). Role permissions extend it.

Subscription expired:
- SHOP_ADMIN → READ-ONLY mode: safe methods (GET/HEAD/OPTIONS) allowed, every write returns 403 `subscription_expired`. Frontend shows a persistent banner and a billing/contact page.
- AGENT, DRIVER and CUSTOMER → fully blocked with 403 `subscription_expired`.

| Area | SUPER_ADMIN | SHOP_ADMIN | AGENT | CUSTOMER |
|---|---|---|---|---|
| /admin/* (shops, overview, audit, subscriptions, payments) | full | no | no | no |
| Products | no | full | read-only | catalog via /tma |
| Import, stock add/adjust, stock movements | no | yes | no | no |
| Customers | no | list/create/edit | list/create (no edit) | no |
| Customer summary (revenue/profit), debt ledger | no | yes | NO | no |
| Customer balance | no | yes | read on order form only | own via /tma |
| Orders | no | all orders, edit (new), change status, returns | create; edit own while `new`; sees ONLY own orders and receipts | own orders via /tma |
| Debts (list, manual entries) | no | yes | no | no |
| Bonuses | no | yes | no | preview via cart |
| Agents mgmt, analytics, AI, invite link, Telegram link | no | yes | no | no |
| Agent GPS ping | no | no | yes | no |

DRIVER (delivery): no products/CRM/debt access. Sees ONLY the trips assigned to them and, inside those trips, each stop's customer name, phone, address, map pin, order items with quantities, the amount to collect and the customer's current debt. Can update stop status, record collected cash and send GPS pings. Access to a stop's customer data ends when the trip is completed. Vehicles, drivers and trips are managed by SHOP_ADMIN only.

---

# 5. DATA MODEL

All business models: UUIDv7 PK, `created_at`, `updated_at`; tenant models have `shop` FK.

- **Shop**(name, slug unique & immutable `[a-z0-9-]{3,40}`, phone, region (choice of 14 Uzbek regions), address, latitude, longitude, is_active, plan_expires_at nullable = unlimited; new shops get a 14-day trial)
- **User**(AbstractUser + full_name, role, shop FK nullable, must_change_password, phone, token_version int, telegram_chat_id nullable [for notifications]; username unique globally, case-insensitive)
- **Product**(shop, code, name, price, cost_price, unit (choice), stock [cached, Decimal 14,3], image nullable, exclude_from_global_bonus bool, is_active; unique(shop, code); CHECK stock>=0, price>=0, cost_price>=0; trigram index on name)
- **ImportJob**(shop, status pending|processing|done|failed, original_name, file, total/created/updated/skipped, errors JSON (cap 10,000), error_message, created_by)
- **StockMovement**(shop, product, kind IN|SALE|BONUS|CANCEL|RETURN|ADJUST, quantity signed, balance_after, order nullable, note, created_by; index (shop, product, created_at))
- **Customer**(shop, name, phone [E.164 `+998XXXXXXXXX`], address, latitude, longitude, location_accuracy, telegram_id nullable (unique per shop when not null — partial unique index), telegram_username, user OneToOne nullable [CUSTOMER user], balance [cached, signed], last_order_at, is_active; index (shop, phone); trigram index on name)
- **DebtEntry**(shop, customer, kind SALE|PAYMENT|SALE_REVERSAL|RETURN|MANUAL_DEBT|MANUAL_PAYMENT|REFUND, amount signed (+ increases what the customer owes, − decreases it), balance_after, order nullable, order_return nullable, note, created_by; index (shop, customer, created_at))
- **BonusRule**(shop, product nullable [NULL = all products], buy_qty, bonus_qty, is_repeatable, budget_total nullable [in pieces/units of bonus goods; NULL = unlimited], budget_used, starts_at nullable, ends_at nullable, is_active, is_archived; CHECK budget_used <= budget_total when budget_total not null; CHECK buy_qty>0, bonus_qty>0; partial unique (shop, product, buy_qty) where product not null and not archived; partial unique (shop, buy_qty) where product is null and not archived)
- **BonusApplication**(shop, rule, order, product, buy_qty, bonus_qty_per_time, is_repeatable [snapshot], times, bonus_qty)
- **OrderCounter**(shop PK, last_number) → per-shop sequential order numbers without gaps
- **Order**(shop, number unique per shop, customer, created_by, source admin|agent|telegram, status new|confirmed|in_delivery|delivered|cancelled, trip_stop nullable, comment, total, paid_amount, debt_amount [= total − paid], previous_balance, new_balance, latitude/longitude/location_accuracy/address (Telegram), cancelled_at, delivered_at; CHECK 0 <= paid_amount <= total; index (shop, created_at), (shop, customer, created_at), (shop, created_by, created_at), (shop, status))
- **OrderItem**(order, shop, product, product_code, product_name, unit, quantity, unit_price, unit_cost, line_total, is_bonus, returned_quantity)
- **OrderReturn**(shop, order, number unique per order, created_by, reason, total_value, charged_bonus_value, created_at) + **OrderReturnItem**(order_return, order_item, quantity, is_bonus, value)
- **IdempotencyRecord**(shop nullable, user, key, request_hash, status_code, response_body JSON, created_at; unique (user, key); purged after 24 h)
- **DailyShopStat**(shop, date, orders_count, items_sold, revenue, cost, profit, returns_value; unique(shop, date)) and **DailyAgentStat**(shop, agent, date, …; unique(shop, agent, date)), **DailyProductStat**(shop, product, date, quantity, revenue, profit)
- **StatsDirtyDay**(shop, date; unique) — queue of days to recompute
- **Vehicle**(shop, plate_number [normalized Uzbek format, unique per shop among active], name [e.g. "Damas", "Isuzu NPR"], kind car|van|truck|trailer|motorcycle, capacity_kg nullable, default_driver nullable, is_active, note)
- **DeliveryTrip**(shop, number unique per shop, date [Tashkent], vehicle, driver, status planned|in_progress|completed|cancelled, started_at, finished_at, planned_weight_kg, note, created_by)
- **DeliveryStop**(shop, trip, order [one active stop per order], customer, sequence, status pending|arrived|delivered|failed|skipped, failure_reason none|absent|refused|closed|wrong_address|other, arrived_at, completed_at, collected_amount, latitude/longitude snapshot of the customer pin, delivered_latitude/longitude [where the driver pressed "Delivered"], note)
- **CashHandover**(shop, trip, driver, expected_amount [Σ collected], handed_amount, difference, received_by, created_at) — end-of-day cash reconciliation.
- **FuelLog** (optional, later)(shop, vehicle, date, liters, amount, odometer_km, fuel diesel|gasoline|gas|electric, created_by)
- **AgentLocation**(id UUIDv7, recorded_at, shop, agent [any field user: AGENT or DRIVER], latitude, longitude, accuracy) — `CompositePrimaryKey("id", "recorded_at")`, PostgreSQL native RANGE partitioning by month on `recorded_at` (created via `RunSQL` migration), index (shop, agent, recorded_at); partitions created 2 months ahead by Celery beat; retention 90 days (drop old partitions).
- **SubscriptionPayment**(shop, plan, amount, period_start, period_end, paid_at, method, note, created_by) — owner revenue reporting; extending a subscription writes one.
- **AuditLog**(shop nullable, user, action, object_type, object_id, old JSON, new JSON, ip, created_at; index (shop, created_at), (created_at)) — written for shop create/update/block, password resets, subscription changes, product create/price/cost changes and deactivation, stock adjustments, order edits/status changes/returns, bonus rule changes, manual debt entries, agent create/block, login lockouts.
- **TelegramLinkToken**(user, token hash, expires_at, used_at) — one-time deep link for linking a shop admin's Telegram chat.
- **AIConversation** / **AIMessage**(shop, user, conversation, role, content, refused, tool_calls JSON, input_tokens, output_tokens)

---

# 6. AUTH FLOW

- Super admin creates a shop and its SHOP_ADMIN in one transaction; a random 12-character temporary password (unambiguous alphabet) is returned ONCE in the creation response and stored hashed; `must_change_password=True`.
- Password policy: Django validators, min length 8, not equal to username, not common.
- First login → frontend guard forces `/change-password`; backend blocks every other endpoint with 403 `password_change_required` until the password is changed.
- Tokens (dashboard):
  - Access JWT 15 min, kept in memory only. Contains `user_id` and `tv` (token_version).
  - Refresh JWT 7 days, in an **httpOnly cookie** `refresh_token` (Path=`/api/v1/auth/`, SameSite=Strict, Secure in prod). Rotation on every refresh, old refresh blacklisted. Login and refresh responses never contain the refresh token in JSON.
  - `/auth/refresh/` and `/auth/logout/` additionally require header `X-Requested-With: XMLHttpRequest` (CSRF defense in depth).
  - In development the Vite dev server proxies `/api` to `http://localhost:8000`, so the browser sees one origin (`http://localhost:5173`).
- Token invalidation: `User.token_version` is incremented on password change, password reset and block. The auth class (which already loads user + shop in one query) rejects tokens whose `tv` differs → all existing access tokens die immediately. All outstanding refresh tokens of the user are blacklisted.
- Change password → returns a new access token + sets a new refresh cookie (the current session continues, all other sessions are logged out). Frontend then calls `/auth/me/`.
- Reset password (super admin for shop admins, shop admin for agents) issues a new one-time temporary password, sets `must_change_password=True`, increments token_version, clears lockout.
- Lockout: 5 failed logins for the same (username, IP) within 15 min → 423 `account_locked` for 15 min. Per-IP throttle 20 login attempts/min → 429. If one username collects > 50 failures/hour from any IPs → audit log entry + notification to super admin (no global lock, to prevent lockout DoS).
- Frontend: single-flight refresh on 401; bootstrap refresh before rendering routes; logout clears memory state and calls `/auth/logout/`.
- Customer authentication (Telegram Mini App): `initData` validated with HMAC-SHA256 using the bot token (constant-time compare, `auth_date` max age 1 h). Never trust a raw `telegram_id`. `start_param` = shop slug binds the customer to exactly one shop. TMA tokens (access 15 min + refresh 1 day) are returned in JSON and kept in memory only (no cookies inside the Telegram webview). A CUSTOMER user has username `tg_<shop_id_hex[:8]>_<telegram_id>` and an unusable password.

---

# 7. BUSINESS RULES

## 7.1 Product import (Excel .xlsx / CSV; PDF later with preview-confirm)
- Max 10 MB, max 100,000 rows. Header names matched case-insensitively with aliases (Uzbek, English, Russian): code/kod/raqam/artikul/код, name/nom/nomi/название, price/narx/цена, optional cost_price/tannarx/себестоимость, unit/birlik/ед. Apostrophe variants (`'`, `ʻ`, `ʼ`, `‘`, `’`) normalized.
- ONLY complete rows (code + name + price > 0) are imported; incomplete or invalid rows are skipped and listed with a reason in a downloadable CSV error report (columns: Qator, Sabab, Kod, Nom, Narx; formula-injection safe, UTF-8 BOM).
- Existing code in the same shop → update name/price (and cost/unit if provided), reactivate, never touch stock. Duplicate codes inside the file: last row wins, earlier rows reported as skipped. Excel "123.0" codes normalized to "123". Money parsed from "12 500", "12 500" (NBSP), "3000,50", "3,000.50" etc.; ambiguous values are rejected, not guessed.
- CSV encodings: UTF-8 (with/without BOM), Windows-1251; delimiter `,` or `;` auto-detected.
- Bulk create/update in batches of 1,000 inside one transaction; runs as a Celery task (eager in dev); client polls the job every 2 s until done/failed. `.xls` and PDF are rejected with clear messages. Price changes made by import are audit-logged in one summary entry per job.

## 7.2 Product images
- Optional; JPEG/PNG/WebP, max 5 MB, max 6000×6000 px. Re-encoded to WebP thumbnails 256 px and 768 px, EXIF stripped. Stored in MinIO (prod) or local media (dev).

## 7.3 Stock
- Add stock: search product by code OR name (autocomplete: exact code first, then code prefix, then name contains; max 10; active products only), enter quantity (> 0, ≤ 1,000,000, fractional only for fractional units) and optional note → `IN` movement.
- Adjust stock: signed quantity with a REQUIRED reason (inventory count, damage, write-off) → `ADJUST` movement; audit-logged.
- Stock never goes negative; insufficient stock → 400 `insufficient_stock` with `fields.items` listing every shortage (`"<code> <name>: kerak 12, bor 5"`).

## 7.4 Customer balance (debt ledger)
- `Customer.balance` is signed: `> 0` debt, `< 0` advance, `0` settled. Changed ONLY by `add_debt_entry`.
- Entry kinds and signs:
  - `SALE` (+order total) and `PAYMENT` (−paid_amount) — written automatically on order creation (PAYMENT only if paid_amount > 0).
  - `SALE_REVERSAL` (−order total) — on cancel. The payment is NOT reversed: money already received stays as a reduced debt or an advance.
  - `RETURN` (−value of returned goods + value of excess bonus charged) — on a return.
  - `MANUAL_DEBT` (+amount), `MANUAL_PAYMENT` (−amount) — manual entries by the shop admin. A payment larger than the debt is allowed and creates an advance; the UI asks for confirmation ("Ortiqcha summa avans sifatida yoziladi").
  - `REFUND` (+amount) — shop returns cash to a customer who has an advance; allowed only if `amount <= −balance`.
- Debtors list: customers with balance > 0 sorted by largest debt, with last payment date. Advances list: balance < 0.
- Customer ledger shows each entry with kind, amount, balance after, linked order/return number and author.

## 7.5 Bonuses (the shop admin decides everything)
- Rule: "buy N, get M bonus" (e.g., 10 notebooks → 1, or 10 → 2). `product = NULL` = global rule for all products.
- Override: if a product has ANY non-archived product-specific rule, only its own currently-valid rules apply (the global rule is ignored for it, even if the product's rules are inactive/expired/exhausted). `Product.exclude_from_global_bonus=true` excludes a product from global rules without creating its own rule. Archived rules are ignored entirely.
- Valid rule = `is_active` AND not archived AND inside `[starts_at, ends_at)` AND budget not exhausted.
- Tiers allowed (10→1, 50→7). Greedy from the largest tier; each tier repeatable or once. Examples: 60 items with tiers 50→7 (once) and 10→1 (repeatable) = 8 bonus; 25 items with 10→1 repeatable = 2. `times = floor(quantity / buy_qty)`.
- For global rules and for non-fractional products `buy_qty` and `bonus_qty` must be whole numbers.
- Budget (`budget_total`) is counted in units of bonus goods; shared across products for a global rule within one order. Allocation order across products is deterministic: product code ascending, then id. If the remaining budget is smaller than the computed bonus, grant the remainder (floored to a whole number for non-fractional products). When `budget_used >= budget_total` the rule auto-deactivates (audit entry `bonus_budget_exhausted`).
- Quantities of the same product on several lines are merged before computing bonus. Bonus items are order lines with price 0 (`is_bonus=true`), deduct stock via `BONUS` movements, and are checked against stock TOGETHER with the main quantity.
- Once a rule has applications, `product`, `buy_qty`, `bonus_qty`, `is_repeatable` are immutable (change = archive + create new). `budget_total` may be raised or lowered but never below `budget_used`. DELETE = archive.
- Cancelling an order or returning bonus goods releases the corresponding budget (does not auto-reactivate the rule).
- Provide: pure engine (`calculate_bonus`), `plan_bonuses` (no writes; optional row locks), `commit_plan` (writes + budget), `preview` (cart), `simulate` endpoint, and a report (times used, bonus given, budget remaining). Engine needs 100% unit-test coverage.

## 7.6 Orders
- Create with `customer_id`, items (`product_id`, quantity > 0 and ≤ 100,000, max 200 lines; duplicate product lines are merged), `paid_amount` (0..total), comment, header `Idempotency-Key`. Only active products and active customers.
- `total = Σ q2(price × quantity)` (bonus lines excluded). `debt_amount = total − paid_amount`. `previous_balance` = customer balance before; `new_balance` = balance after the SALE and PAYMENT entries. `last_order_at` updated. Source derived from the creator's role.
- One transaction (lock order per §3.7): lock customer, lock products, lock bonus rules, plan bonus, check stock for main+bonus together, create order + items (with snapshots) + stock movements + bonus applications + debt entries, lock counter and assign number, mark stats day dirty, enqueue notification after commit (`transaction.on_commit`).
- Edit (status `new` only; SHOP_ADMIN, or the AGENT who created it): items and comment can change; `paid_amount` may not exceed the new total. Implemented in one transaction as: reverse the old effects (stock `CANCEL` movements, `SALE_REVERSAL`, release budget) and re-apply the new ones, keeping the same number. Audit-logged with old/new items.
- Status transitions (SHOP_ADMIN only): new → confirmed → delivered; new/confirmed → cancelled; delivered and cancelled are final. With the delivery module (§7.13): confirmed → in_delivery happens when the order is put on a started trip, in_delivery → delivered when the driver completes the stop, in_delivery → confirmed when a stop fails (the order returns to the queue).
- Cancel: stock returned (`CANCEL` movements, including bonus goods), `SALE_REVERSAL` entry (−total), bonus budget released. Payment stays (see §7.4).
- Returns (delivered orders only, SHOP_ADMIN): partial, per line, quantity ≤ sold − already returned. Bonus is recomputed for the remaining main quantity using the snapshot in `BonusApplication` (no budget limit). Excess bonus = bonus given − bonus already returned − recomputed bonus. The return must handle the excess for each product: either returned physically (stock back) or charged at the line's snapshot unit price (reduces the credit). Effects: `RETURN` stock movements, one `RETURN` debt entry, budget released by the excess, stats day dirty (return date).
- Agents see and open only their own orders (including receipts). Other agents' orders → 404.

## 7.7 Receipt (PDF)
- A5 PDF: shop name/address/phone, order number and date (Tashkent), customer name/phone, item table (code, name, quantity + unit, price, sum; bonus lines marked "Bonus" and priced 0), Total, Paid, This order's debt, then at the bottom "Oldingi balans" (previous) and "Yangi umumiy qarz" (new balance; when negative show "Avans: …"). Footer: "Fiskal chek emas".
- TTF font supporting Uzbek Latin and Cyrillic (Arial on macOS, DejaVu/Liberation on Linux, Arial on Windows; `RECEIPT_FONT_REGULAR`/`RECEIPT_FONT_BOLD` env override; DejaVu bundled in the Docker image; Helvetica fallback logged as a warning).
- Frontend opens the PDF in a new tab through an authenticated blob fetch (open the window synchronously on click to avoid pop-up blockers, then set its location to the blob URL).

## 7.8 Agents and GPS
- Shop admin creates agents (username, full name, phone; temporary password shown once), resets passwords, blocks/unblocks.
- Agent device sends `POST /agents/location/` every 60 s while the app is open and visible. Server ignores pings < 30 s apart and stores `accuracy`; points with accuracy > 200 m are kept but excluded from route drawing.
- Live map polls every 15 s (last point per agent, "last seen"); route history per Tashkent day; active agents list (orders today, last seen).
- Monthly stats vs previous month (see §7.9 comparison rule) with % change (null when previous is 0).
- Known limitation: a web app cannot track location in the background or with the screen locked; this needs a native app (out of scope).
- Offline orders (agent): when offline, order drafts are queued in IndexedDB with their pre-generated `Idempotency-Key` and sent when back online; UI shows the pending state and any server rejection (stock, price change).

## 7.13 Delivery: vehicles, drivers, trips (yetkazib berish)
Goal: the shop admin plans who delivers which confirmed orders with which vehicle; the driver sees exactly where to go; the admin follows progress live on a map.

- **Vehicles**: shop admin adds a vehicle with plate number (normalized, e.g. `01 A 123 BC` / `01 123 ABC`; unique per shop among active vehicles), name/model, kind and optional capacity (kg). No photo. Deactivate instead of delete.
- **Drivers**: users with role `DRIVER`, created by the shop admin like agents (username, full name, phone, one-time password, strong-password rules, reset, block). A driver may have a default vehicle.
- **Planning a trip (reys)**: admin picks date, vehicle, driver and confirmed orders (filters: region, customers on the map, delivery date). Orders whose customer has no coordinates are flagged "no location" and can still be added (the driver sets the pin on site). Stop order: manual drag-and-drop, or "Auto order" = greedy nearest-neighbour from the shop location using straight-line distance (road routing via self-hosted OSRM is a later option). Planned weight vs vehicle capacity shown with a warning when exceeded. One order can be on only one non-cancelled trip.
- **Trip lifecycle**: planned → in_progress (driver presses "Start"; all its orders become `in_delivery`) → completed (all stops resolved) / cancelled (only while planned).
- **Driver app** (mobile-first, big buttons, uz/ru/en): today's trips; stop list in sequence and a map with numbered pins; per stop: customer, phone (tap to call), address, items, amount to collect and current debt; "Navigate" opens the location in Yandex Navigator / Yandex Maps / Google Maps (deep links — no in-app turn-by-turn); buttons Arrived → Delivered (enter cash collected, 0..remaining debt of the order) or Failed (reason + note). If the customer has no pin, "Set customer location here" saves the driver's GPS point to the customer (audited).
- **Effects of "Delivered"**: order → delivered (delivered_at), stop completed; collected cash creates a `PAYMENT` debt entry linked to the order (idempotent); the GPS point is stored as proof of delivery. Partial delivery is handled as delivered + return (§7.6).
- **Live tracking**: driver pings location every 30–60 s while the app is open (same ping endpoint and partitioned table as agents). Admin "Delivery map" (reference: dark dashboard with a light map): vehicles' last positions, stops coloured by status, selected trip route polyline, side list of trips with progress (delivered/total stops, delivered kg / planned kg).
- **Background location**: a web page cannot track with the screen locked. Option: the driver shares Telegram **Live Location** with the shop bot (up to 8 h); bot updates are stored as pings. Native app stays out of scope.
- **Cash handover**: at the end of the day the admin records cash received from the driver; the difference vs collected amounts is shown and audited.
- **Delivery dashboard widgets**: today's delivery progress (delivered kg / planned kg with category chips), fleet distribution by vehicle kind (count + utilisation %), orders table with tabs All / Pending / Assigned / In transit / Delivered, optional fuel usage & cost (from FuelLog).
- **Privacy**: drivers never see prices beyond the amount to collect, cost prices, other customers or the CRM; customer data of a trip is hidden from the driver after the trip is completed.

## 7.9 Analytics (shop) and Super admin dashboard
- Stats tables are updated through `StatsDirtyDay`: every order create/edit/status change/return marks the affected Tashkent date(s) dirty; a Celery beat task every 60 s recomputes dirty days (`select_for_update(skip_locked=True)`), and a nightly task recomputes the last 3 days as a safety net. Recompute is idempotent (upsert). Dashboards are at most ~2 min stale.
- Revenue = Σ non-bonus line_total of non-cancelled orders on their date − returns on the return date. Profit = Σ(line_total − quantity × unit_cost) over all lines including bonus lines (cost of given-away goods) − profit of returned lines.
- Month-over-month comparison: for the CURRENT month compare month-to-date (days 1..today) with the same days of the previous month; for past months compare full months. % change = null when the previous value is 0 (frontend hides the badge).
- Shop analytics: summary, daily chart, monthly chart (12 months), top products, top customers.
- Super admin overview (cached 60 s): shops total/active/new this month, GMV and orders this month with % change, subscription revenue this month, daily GMV series, TOP 10 shops, monthly new shops, expiring subscriptions (next 14 days), blocked shops count.

## 7.10 Subscriptions
- `plan_expires_at` null = unlimited. Expired → read-only for SHOP_ADMIN, blocked for AGENT/CUSTOMER (see §4).
- Super admin extends via +1 month / +3 months / +1 year / unlimited, counted from the later of now and the current end; each extension records a `SubscriptionPayment` (amount may be 0 for trials) and an audit entry.
- Expiring-soon list for the owner; Telegram reminders to the shop admin 7, 3 and 1 days before expiry (if Telegram is linked).
- Online payment (Click/Payme) is out of scope until Phase 9.

## 7.11 Telegram bot + Mini App
- One bot for all shops, webhook mode (secret token header verified). Outgoing messages respect Telegram rate limits (Celery task rate limit, retry on 429 with `retry_after`).
- Shop admin Telegram linking: `POST /shop/telegram/link/` → one-time deep link `https://t.me/<bot>?start=adm_<token>` (15 min, single use, stored hashed); the bot saves `chat_id` on the user. Unlink endpoint too.
- Customer invite link (shop admin ONLY): `https://t.me/<bot>/<app>?startapp=<shop_slug>` with copy button, QR code and "share to Telegram". Customers and the super admin cannot generate it.
- Mini App auth: `POST /tma/auth/` validates initData → finds the Customer by (shop, telegram_id) or creates one → CUSTOMER User → tokens. Throttled.
- Linking to an existing CRM customer: the Mini App may ask the user to share their phone (`requestContact`); the bot receives the Telegram-verified contact (contact.user_id == sender). If that phone matches exactly one active customer in the shop without a telegram_id, the Telegram account is linked to that customer instead of creating a new one. Otherwise the shop admin can link manually in the CRM.
- Mini App features: catalog with search and images, cart with live bonus preview (+N bonus per line), exact location picker (geolocation `enableHighAccuracy` + draggable Leaflet pin, accuracy in meters; user can correct the pin), address text, place order (source `telegram`, paid_amount = 0), my orders, my balance. Use Telegram theme colors, MainButton, BackButton. HTTPS required.
- On a new order (any source) a Celery task (after commit) notifies the shop admin in Telegram and the dashboard (WebSocket `order.new` event; polling fallback every 15 s via `/orders/live/?since=`): toast, sound, sidebar badge, invalidate orders queries.

## 7.12 AI assistant (shop admin only)
- Provider: Anthropic Claude via the official SDK; model from env `AI_MODEL` (default `claude-sonnet-5-5`), API key from env. Tool-use loop with max 5 iterations.
- Tools only: `get_sales_summary`, `get_top_products`, `get_top_customers`, `get_debtors`, `compare_months`, `get_agent_stats`, `get_low_stock`, `get_product_info`. The server injects `shop_id`; the model can never choose it. NO raw SQL generation.
- PII minimization (legal): tool results refer to customers and agents by pseudonymous tokens (`C1`, `A3`) and never include phones/addresses/coordinates; the server substitutes real names into the final reply before returning it.
- Off-topic questions get a polite refusal; the model ends every turn with a structured `final_answer {text, refused}` tool call so `refused` is reliable.
- Limits: per-shop daily message and token limits (configurable; 429 `ai_limit_reached`). All conversations, tool calls and token usage are logged. Suggested questions in the UI ("Eng ko'p sotilgan mahsulot?", "Kimda qarz bor?").

---

# 8. API CONTRACT (base `/api/v1`, JSON)

Conventions:
- Auth: `Authorization: Bearer <access>`. Errors for every non-2xx: `{ "code": string, "detail": string, "fields"?: { field: [messages] } }`. Known codes: `validation_error` (400, has `fields`), `invalid_credentials` (400), `insufficient_stock` (400, `fields.items` = list of shortage strings), `not_authenticated` / `token_not_valid` (401), `permission_denied`, `password_change_required`, `shop_blocked`, `subscription_expired` (403), `not_found` (404), `idempotency_in_progress` (409), `idempotency_mismatch` (422), `account_locked` (423), `throttled`, `ai_limit_reached` (429).
- Lists: `{count, next, previous, results}` with `?page=&page_size=` (max 100), `?search=`, `?ordering=`. Cursor-paginated lists return `{next, previous, results}` with `?cursor=`.
- Money and quantities are decimal strings. Dates ISO 8601 UTC; `date`/`month` params are Tashkent dates (`YYYY-MM-DD`, `YYYY-MM`). Do not send empty filter params from the client.

## Auth
POST /auth/login/ {username,password} → {access,user:{id,username,full_name,role,shop_id,shop_name,must_change_password,subscription_read_only}} + Set-Cookie refresh
POST /auth/refresh/ (cookie) → {access} + rotated cookie · POST /auth/logout/ → 204 (clears cookie)
GET /auth/me/ · POST /auth/change-password/ {old_password,new_password} → {access} + new cookie

## Super admin
GET/POST /admin/shops/ (search, is_active, region, ordering; POST {name,slug,username,full_name?,phone?,region?,address?,latitude?,longitude?} → 201 shop + `temp_password`); GET/PATCH /admin/shops/{id}/ (slug immutable; no DELETE)
POST /admin/shops/{id}/reset-password/ → {temp_password} · POST …/toggle-active/ → {is_active} · POST …/subscription/ {period:"1m"|"3m"|"1y"|"unlimited", amount, method?, note?} → shop
GET /admin/shops/map/ → [{id,name,latitude,longitude,region,is_active}] (no pagination, cached 5 min)
GET /admin/overview/ → {shops_total, shops_active, shops_blocked, shops_new_this_month, gmv, gmv_change_pct|null, orders, orders_change_pct|null, subscription_revenue, daily:[{date,gmv}], top_shops:[{shop_id,shop_name,gmv}], monthly_new_shops:[{month,count}]}
GET /admin/subscriptions/expiring/?days=14 → [{shop_id,shop_name,plan_expires_at,days_left}]
GET /admin/subscription-payments/?shop=&date_from=&date_to=
GET /admin/audit-logs/?shop=&user=&action=&date_from=&date_to= (cursor)

## Products & stock (SHOP_ADMIN; AGENT read-only for products)
GET/POST /products/ (search code|name, in_stock, is_active, ordering code|name|price|stock|created_at); GET/PATCH/DELETE /products/{id}/ (DELETE = deactivate); POST/DELETE /products/{id}/image/
GET /products/search/?q= → top 10 [{id,code,name,unit,stock,price}]
POST /products/import/ (multipart `file`) → 202 {job_id}; GET /products/import/{job_id}/ → {job_id,status,original_name,total,created,updated,skipped,preview_rows,errors_url|null,error_message}; GET /products/import/{job_id}/errors/ → CSV (errors_url relative to API base). Import routes are registered BEFORE the products router.
POST /stock/add/ {product_id,quantity,note?} → 201 {product_id,stock}
POST /stock/adjust/ {product_id,quantity (signed),reason} → 201 {product_id,stock}
GET /stock/movements/?product=&kind=&date_from=&date_to= (cursor)

## Customers & debts
GET/POST /customers/ (search name|phone|telegram_username, has_debt, has_advance, ordering); GET/PATCH /customers/{id}/ (no DELETE; PATCH `is_active` to deactivate)
GET /customers/{id}/summary/ (admin) → {orders_count,revenue,profit,balance,last_order_at,monthly:[{month,revenue,profit}]}
GET /customers/{id}/orders/ · GET /customers/{id}/debt-entries/ (admin, cursor)
POST /customers/{id}/link-telegram/ {telegram_customer_id} (admin) → links a Telegram-created customer without orders into this one
GET /debts/?search= → [{customer_id,customer_name,phone,balance,last_payment_at}] (balance > 0)
GET /debts/advances/ → same shape (balance < 0)
POST /debts/entries/ {customer_id,amount,type:"debt"|"payment"|"refund",note} → 201 {customer_id,balance}

## Orders
GET /orders/ (status, source, customer, agent, date_from, date_to, search customer name/phone or number)
POST /orders/ {customer_id,items:[{product_id,quantity}],paid_amount,comment} → 201 detail
GET /orders/{id}/ → {id,number,customer:{id,name,phone},created_by:{id,name},source,status,comment,total,paid_amount,debt_amount,previous_balance,new_balance,latitude,longitude,address,items:[{id,product_id,product_code,product_name,unit,quantity,unit_price,line_total,is_bonus,returned_quantity}],bonus_summary:[{product_name,times,bonus_qty}],returns:[{id,number,total_value,created_at}],created_at}
PATCH /orders/{id}/ {items,comment,paid_amount?} (status new only) → detail
POST /orders/preview/ {customer_id?,items} → {lines:[{product_id,code,name,unit,quantity,unit_price,line_total,bonus_qty,stock,shortage}],total,customer_balance|null} (no DB writes)
PATCH /orders/{id}/status/ {status} (admin) → detail
POST /orders/{id}/returns/preview/ {items:[{order_item_id,quantity}]} → {lines, excess_bonus:[{product_id,product_name,quantity,unit_price}], value}
POST /orders/{id}/returns/ {items:[{order_item_id,quantity}], excess_bonus:[{product_id,mode:"return"|"charge"}], reason} → 201 return detail
GET /orders/{id}/receipt/ → application/pdf · GET /orders/live/?since=<iso> (admin polling fallback)

## Bonuses (SHOP_ADMIN)
GET/POST /bonuses/rules/ {product_id|null,buy_qty,bonus_qty,is_repeatable,budget_total|null,starts_at|null,ends_at|null,is_active}; GET/PATCH /bonuses/rules/{id}/; DELETE /bonuses/rules/{id}/ (= archive). Duplicate (product,buy_qty) among non-archived rules → 400 on `buy_qty`.
POST /bonuses/simulate/ {product_id|null,quantity} → {total_bonus,breakdown:[{rule_id,buy_qty,times,bonus_qty}]}
GET /bonuses/report/?date_from=&date_to= → [{rule_id,product_name|null,buy_qty,bonus_qty,times_used,bonus_given,budget_total,budget_remaining,is_active,is_archived}]

## Agents (SHOP_ADMIN unless noted)
GET/POST /agents/ (POST → 201 + temp_password); GET/PATCH /agents/{id}/; POST /agents/{id}/reset-password/ → {temp_password}; POST /agents/{id}/toggle-active/
GET /agents/stats/?month=YYYY-MM → [{agent_id,name,orders_count,revenue,profit,prev_orders_count,prev_revenue,prev_profit,revenue_change_pct|null,profit_change_pct|null}]
GET /agents/{id}/report/?month= · GET /agents/active/ · GET /agents/live-locations/ · GET /agents/{id}/route/?date=
POST /agents/location/ {latitude,longitude,accuracy,recorded_at?} (AGENT only) → 204

## Delivery (SHOP_ADMIN unless noted)
GET/POST /vehicles/ · GET/PATCH /vehicles/{id}/ (DELETE = deactivate)
GET/POST /drivers/ (POST → 201 + temp_password) · GET/PATCH /drivers/{id}/ · POST /drivers/{id}/reset-password/ · POST /drivers/{id}/toggle-active/
GET /delivery/queue/?date=&region= → confirmed orders not on a trip, with customer pin, weight and amount
GET/POST /delivery/trips/ {date,vehicle_id,driver_id,order_ids[],note} · GET/PATCH /delivery/trips/{id}/ (planned only) · POST /delivery/trips/{id}/reorder/ {stop_ids[]} · POST /delivery/trips/{id}/auto-order/ · POST /delivery/trips/{id}/cancel/
GET /delivery/live/ → vehicles' last positions + active trips progress · GET /delivery/trips/{id}/track/ → pings of the trip
POST /delivery/trips/{id}/cash-handover/ {handed_amount,note}
Driver (DRIVER only, own trips): GET /driver/trips/?date= · GET /driver/trips/{id}/ · POST /driver/trips/{id}/start/ · POST /driver/stops/{id}/arrive/ · POST /driver/stops/{id}/deliver/ {collected_amount,latitude,longitude,accuracy} (Idempotency-Key) · POST /driver/stops/{id}/fail/ {reason,note} · POST /driver/stops/{id}/set-location/ {latitude,longitude,accuracy} · POST /driver/location/ {latitude,longitude,accuracy} → 204

## Analytics / map / invite / telegram (SHOP_ADMIN)
GET /analytics/summary/?month= · /analytics/daily/?from=&to= · /analytics/monthly/?months=12 · /analytics/top-products/?month=&limit= · /analytics/customers-top/?month=&limit=
GET /map/customers/?bbox=minLng,minLat,maxLng,maxLat → [{id,name,latitude,longitude,balance}] (max 5,000)
GET /shop/invite-link/ → {url} · POST /shop/telegram/link/ → {url,expires_at} · DELETE /shop/telegram/link/ → 204

## Telegram Mini App (CUSTOMER)
POST /tma/auth/ {init_data} → {access,refresh,shop:{name,slug},customer:{id,name,balance}} · POST /tma/refresh/ {refresh} → {access,refresh}
GET /tma/products/?search=&page= · POST /tma/cart/preview/ {items} · POST /tma/orders/ {items,latitude,longitude,accuracy,address?,comment?} (Idempotency-Key) · GET /tma/orders/ · GET /tma/orders/{id}/ · GET /tma/me/
POST /telegram/webhook/<secret>/ (bot updates)
WebSocket (SHOP_ADMIN): `wss://<host>/ws/shop/` — first message `{type:"auth",token:<access>}` (token never in the URL) → server pushes `{type:"order.new",order:{id,number,customer_name,total,latitude,longitude}}`

## AI (SHOP_ADMIN)
POST /ai/chat/ {message,conversation_id|null} → {conversation_id,reply,refused} · GET /ai/conversations/ · GET /ai/conversations/{id}/

---

# 9. BACKEND STRUCTURE

```
backend/
  manage.py, Dockerfile, pyproject.toml (ruff, pytest config), conftest.py, requirements/{base,dev,prod}.txt
  config/ (settings/{base,dev,test,prod}.py, urls.py, celery.py, wsgi.py, asgi.py)
  apps/
    core/        TimeStampedModel, TenantModel, uuid7, permissions, TenantViewSetMixin, pagination, exceptions (uniform error shape), money/quantity helpers, authentication (user+shop in one query, token_version), idempotency, throttles
    accounts/    User, login/refresh/logout/me/change-password, lockout, temp passwords
    shops/       Shop, admin ShopViewSet (+ reset-password, toggle-active, subscription, map), SubscriptionPayment, services
    catalog/     Product, ImportJob, importers/{excel,csv,validators}.py, images.py, tasks.py, views
    inventory/   StockMovement, services.change_stock/add_stock/adjust_stock, views
    customers/   Customer, views (+summary, orders, debt-entries, link-telegram)
    debts/       DebtEntry, services.add_debt_entry, views
    bonuses/     BonusRule, BonusApplication, engine.py (pure), services.py, views (+simulate, report)
    orders/      Order, OrderItem, OrderCounter, OrderReturn(+Item), services (create_order, edit_order, change_status, create_return, build_preview), receipt.py, views
    agents/      AgentLocation (partitioned), services, stats, views, tasks (partition maintenance)
    analytics/   DailyShopStat, DailyAgentStat, DailyProductStat, StatsDirtyDay, tasks, services, views, admin overview
    telegram_bot/ initdata.py (HMAC), views (/tma/*), bot.py, webhook, notifications, link tokens
    realtime/    Channels consumers, routing, publish helpers
    ai_assistant/ tools, pseudonymizer, client, views
    audit/       AuditLog, service
```
Every app follows the same layout: models.py, serializers.py, views.py, urls.py, services.py, tasks.py (if needed), tests/.

# 10. FRONTEND STRUCTURE

```
frontend/src/
  app/        router.tsx (lazy routes, role guards), providers.tsx, guards.tsx
  shared/     api/{client,types,errors}.ts, ui/ (Button, Input[forwardRef], Select, Modal, ConfirmDialog, Pagination, Badge, Tabs, StatCard, Spinner, Skeleton, EmptyState, Combobox), hooks/{useDebounce,useIdempotencyKey}, i18n/uz.json, utils/{money,quantity,date,download,pdf,phone}.ts, pages/ (403, 404, Blocked, SubscriptionExpired)
  layouts/    AdminLayout (super admin), ShopLayout (shop admin / agent) — LEFT sidebar, mobile drawer, dark mode toggle
  features/   auth, admin, products, stock, customers, debts, orders, bonuses, agents, analytics, map, invite, ai   (each: api.ts, hooks.ts, types.ts, components/, pages/)
  miniapp/    Telegram Mini App (separate Vite entry): main.tsx, api.ts, store/cart.ts, pages/{Catalog,Cart,Checkout,MyOrders,Me}, components/LocationPicker.tsx
```

Frontend rules:
- TypeScript strict, no `any`, absolute imports `@/`, ESLint + Prettier. Query keys per feature; invalidate precisely (an order affects products, stock, customers, debts, bonuses, analytics). `placeholderData: (prev) => prev` for paginated lists.
- Money: never floats. Format decimal strings directly; any client-side arithmetic (e.g. "pay in full", remaining amount) is done in integer tiyin. Order totals shown to the user always come from the server preview endpoint. Quantities are decimal strings (max 3 decimals; whole numbers for non-fractional units).
- `Input` MUST be `forwardRef` (react-hook-form `register()` needs the ref). Modal: accessible (role=dialog, aria-modal, Esc, focus trap, restore focus); keep `onClose` in a ref so re-renders never steal focus from inputs; never nest modals (use inline confirmation inside a modal).
- Autocompletes (shared `Combobox`): debounce 250 ms, ONLY show results for the current debounced text (never stale results), keyboard ↑ ↓ Enter Esc (Esc closes only the list), combobox/listbox ARIA.
- Debounce arrays/objects via a stable JSON key (never debounce a freshly created array → infinite render loop).
- Forms: react-hook-form + zod; map backend `fields` errors onto inputs; disable submit while pending; money inputs accept "12500", "12 500", "12500,50" and are sent as dot-decimal strings; phone inputs normalized to `+998XXXXXXXXX`.
- Idempotency: generate the `Idempotency-Key` when the form is opened (not per click) and reuse it for retries of the same submission; regenerate after success.
- One-time passwords live only in local component state, are cleared when the modal closes, and are never stored in query cache/localStorage/URL/logs (reset mutation data after reading it).
- Tokens: access token in memory only; refresh via httpOnly cookie; nothing auth-related in localStorage.
- Tables: server-side pagination/search/sort, skeleton loaders, empty/error states, horizontal scroll on mobile, action buttons `whitespace-nowrap`. Sidebar NavLink for root routes (`/admin`, `/shop`) uses `end`.
- Charts: inline SVG; maps: React-Leaflet + OpenStreetMap + marker clustering.
- Authenticated file downloads (CSV, PDF) go through axios blobs, never plain `<a href>`.
- `VITE_API_URL` defaults to `/api/v1` (dev proxy to `http://localhost:8000`).

Screens:
- Super admin: Dashboard (KPI cards with green/red % change, daily GMV area chart, TOP 10 shops bar chart, monthly new shops, expiring subscriptions list), Shops (table with search/filters/ordering, create modal → one-time password view with copy button, edit [slug read-only], reset password, block/unblock with confirmation, subscription modal with quick buttons and amount), Map (all shops, clustering), Subscriptions (expiring + payments), Audit log.
- Shop admin: Dashboard, Products (table, form with image, import dialog with drag&drop + progress + stats + error CSV, add-stock modal with keyboard autocomplete, adjust-stock modal, stock movements tab), Orders (list/filters, create page with customer autocomplete showing balance, product autocomplete, cart with live bonus preview, paid amount with "to'liq to'lash"/"nasiyaga", previous/new balance, success panel with receipt; detail modal with status actions, edit (new), return flow, receipt), CRM (customers list + debtors + advances tabs, customer detail with KPIs, monthly revenue/profit chart, orders and debt ledger, debt/payment/refund modal), Bonuses (rules table with budget progress and "budjet tugadi" badge, rule modal with "barcha mahsulotlar" toggle, simulator, report tab), Agents (create, month-vs-previous chart, active list, live map, route history), Analytics, Map, Customer link (copy, QR, share), Telegram notifications link, AI chat (history sidebar, suggested questions), Settings.
- Agent: reduced menu (Orders, Customers), can create orders and customers, offline order queue, location ping while the app is open.
- Shared: Login, forced change-password, 403, 404, blocked, subscription-expired (read-only banner for shop admin).

---

# 11. TESTING REQUIREMENTS

Backend (pytest on PostgreSQL, `--reuse-db`, `-n auto`):
- Tenant isolation for EVERY endpoint family (list, detail, create referencing foreign IDs, edits, status changes, returns, receipts, import jobs, reports, map, WebSocket events).
- Permissions per role (super admin, shop admin, agent, other agent, other shop admin, customer, unauthenticated), forced password change, blocked shop, expired subscription (read-only for admin, blocked for agent/customer), token_version invalidation after password change/reset/block.
- Business logic: stock never negative; cached balances equal ledger sums (stock and customer balance) after random sequences of operations; atomic rollback (failed order leaves stock/balance/bonus/counter untouched); price snapshot; bonus engine (tiers, budget, partial budget grant, repeatable, override, exclude flag, time windows, shared budget across products with deterministic order, merged duplicate lines, fractional quantities); edit order; cancel (stock, SALE_REVERSAL, budget, payment kept as advance); returns (partial, excess bonus return/charge); status transition matrix; per-shop gapless order numbers; idempotency (replay, mismatch, concurrent).
- Concurrency (real parallel transactions on PostgreSQL): two orders for the last unit → exactly one succeeds; concurrent orders on one shop get unique sequential numbers; concurrent orders consuming a shared bonus budget never exceed it; concurrent payments keep balance == ledger sum.
- Import: complete-row rule, aliases, CSV encodings and delimiters, duplicates, money formats, injection-safe error CSV, garbage files, 6,000-row performance budget.
- Receipt: PDF text (pdfplumber) contains previous and new balance below the totals; Uzbek characters render.
- Money output is always a 2-decimal string; quantities always decimal strings.

Frontend: `npx tsc -b`, `npm run lint`, `npm run build` pass from a clean install; Vitest for utils (money parsing/formatting, tiyin arithmetic, quantity, phone, debounce key); Playwright smoke tests for the main flows added phase by phase. Additionally exercise the flows in a real browser and report what was and was not verified.

CI (GitHub Actions): backend ruff + pytest with a PostgreSQL and Redis service; frontend tsc, lint, vitest, build.

---

# 12. NON-FUNCTIONAL TARGETS

- 40,000 shops, up to ~50 users per shop, ~2M orders/month platform-wide.
- p95 latency < 300 ms for list/detail endpoints, < 800 ms for order creation (200 lines) under normal load.
- Daily automated PostgreSQL backups (stored in Uzbekistan), restore procedure documented and tested.
- Zero-downtime deploys (migrations backwards compatible within one release).

---

# 13. DELIVERY PLAN (ONE phase at a time; wait for my "next")

Status (2026-11-12): phases 0, 1, 2, 3, 4 (+ 4.1: categories, bulk/Excel bonuses, subscription discounts and gift days), 5 (orders), 6 (analytics), 7 (agents), 8 (delivery), 9 (Telegram bot, Mini App, realtime), 10 (subscription payments by invoice + receipt, AI assistant with ready questions; LLM not connected yet), 10.1 (owner's shop profiles, platform/shop Telegram bot switches, N+1 guard, indexes, speed check), 10.2 (bot language choice, order receipts to admins and customers in Telegram), 10.3 (agents and the shop admin as couriers, "who delivered what" report) done, plus the navy-glass design system and phase 2.6 (map location picker, strong passwords, Settings, uz/ru/en). Next: hardening and launch prep; connect an LLM provider to the assistant after launch. Every phase delivers backend + frontend + tests for its scope.

0. **Foundation**: monorepo, Docker Compose (db, redis, minio), settings (base/dev/test/prod), `core` app (TenantModel, UUIDv7, money/quantity helpers, uniform errors, pagination, auth class skeleton, idempotency, audit service), pytest on PostgreSQL, CI, frontend skeleton (Vite, router, providers, i18n, Tailwind, UI kit base, API client with single-flight refresh), `docs/DECISIONS.md`.
1. **Auth and shops**: User, login/refresh/logout/me/change-password, lockout, token_version, super admin shops CRUD + reset password + block + subscription (+ payments), layouts, login/change-password/403/404/blocked pages, super admin Shops screen.
2. **Catalog and stock**: products (+ images), Excel/CSV import, stock ledger, add/adjust stock, movements.
3. **CRM and balances**: customers, debt ledger (all entry kinds), debtors/advances, customer detail.
4. **Bonuses**: pure engine (100% coverage), rules, simulate, report, UI.
5. **Orders**: create (atomic + idempotent), preview, edit, status, cancel, returns, PDF receipt, orders UI.
6. **Analytics**: stats tables + dirty-day pipeline, shop analytics, super admin dashboard, expiring subscriptions, audit log UI, shops map, customers map.
7. **Agents**: management, GPS ping, partitioned locations, live map, route history, monthly comparison, offline order queue.
8. **Delivery**: vehicles (plate + name), DRIVER role, trip planning from confirmed orders (map of customer pins, manual/auto stop order, capacity check), driver mobile app (stop list + map, navigate deep links, arrive/deliver/fail, cash collected → payment, set customer pin on site), live delivery map, cash handover, delivery dashboard widgets (progress, fleet distribution, optional fuel log).
9. **Telegram**: bot (webhook), admin linking + notifications, Mini App (initData HMAC, catalog, cart preview, location, orders, balance), invite link/QR, realtime WebSocket with polling fallback, driver Live Location via the bot.
10. **Hardening and extras**: AI assistant, PDF import with preview-confirm, online subscription payments (Click/Payme), backend gettext catalogs for ru/en, error tracking, backups, TOTP 2FA for SUPER_ADMIN, Nginx + production compose, load/performance test at 40,000-shop scale, optional PostgreSQL Row-Level Security as defense in depth.

---

# 14. OUTPUT RULES FOR EACH PHASE

1. List the files added/changed (tree).
2. Write COMPLETE file contents directly into the repository (backend and frontend), migrations included. No placeholders.
3. Include tests and run them; report the real results (counts, failures fixed). Never claim something works without having run it.
4. Give exact commands to run locally (works without Docker: local Postgres + Redis; `python manage.py migrate`, `pytest`, `npm install`, `npm run dev`) and the required ports/env values (backend 8000, frontend 5173, Postgres 5432, Redis 6379; browser uses `http://localhost:5173`).
5. Update `docs/DECISIONS.md` and `docs/CHANGELOG.md`.
6. Briefly explain key decisions and trade-offs in Uzbek (code and technical terms in English), and list known limitations and what was NOT tested.
7. If a request or my environment (ports, files already present) conflicts with the plan, adapt and say so in one line.

---

# 15. OUT OF SCOPE / KNOWN LIMITATIONS

- Fiscal receipts (OFD / online cash register integration).
- Background GPS tracking (needs a native mobile app).
- Multiple warehouses per shop, purchase orders from suppliers, multi-currency.
- Full offline mode beyond the agent order queue.
