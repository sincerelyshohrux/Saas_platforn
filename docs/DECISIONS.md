# Decisions

Each entry: decision, why, and the phase it was made in. Newest at the bottom of each section.

## Business rules

| # | Decision | Why | Phase |
|---|---|---|---|
| B1 | Quantities are `Decimal(12,3)`. `dona/quti/blok/pachka` whole numbers only; `kg/litr/metr` up to 3 decimals. | Shops sell both piece goods and weighed goods. | 0 |
| B2 | `Customer.balance` is signed: `> 0` debt, `< 0` advance. | Cancelling a paid order or overpaying must not lose money. | 0 |
| B3 | Creating a shop also writes a `SubscriptionPayment` of plan `trial`, amount 0. | Owner revenue reports see every period, including trials. | 1 |
| B4 | Users of a blocked shop can still log in and call `/auth/me/`, `/auth/logout/`; everything else is 403 `shop_blocked`. | The frontend can show a clear "blocked" page with a logout button instead of a generic login error. | 1 |
| B5 | Subscription extension from "unlimited" to a finite period counts from now. | There is no "current end" to extend from. | 1 |
| B6 | `Product.min_stock` (reorder point, 0 = not tracked) drives "kam qoldi" badges, the low-stock filter and KPI. | Not in the original spec; shops need to see what to reorder. | 2 |
| B7 | Agents see only active products and never `cost_price`. | Profit data is admin-only. | 2 |
| B8 | Import: unknown unit text → row skipped with a reason; a unit change that would make a fractional stock invalid is ignored. | Never guess units; never corrupt the stock ledger. | 2 |
| B9 | Adding stock to an inactive product is rejected (400 on `product_id`). | Autocomplete shows active products only; reactivate first. | 2 |
| B10 | Password resets stay system-generated (owner never knows a shop admin's password). Users may change their password any time in Settings, but ONLY to a strong one: ≥10 chars, upper + lower + digit + special, no 3 identical chars in a row, no spaces, no username/name, not common, not numeric, not equal to the current one. Same rules for the forced first-login change. | Owner request: no simple passwords; the platform owner must not know shop passwords. | 2.6 |
| B11 | Shop admins edit their own phone, region, address and map location in Settings; name and slug stay owner-only. | The owner may not know the exact location; the shop admin does. | 2.6 |
| B12 | The language picked on the sign-in screen wins over the profile language and is saved to the profile. | Found in browser testing: picking RU on the login page reverted to UZ after sign-in. | 2.6 |
| B13 | Customer phone numbers are NOT unique (one owner, several stores); the form warns when the phone already exists and links to the other customer. | Real-world shared numbers; duplicates are visible instead of blocked. | 3 |
| B14 | Customers are never deleted; `is_active=false` hides them from agents and new orders while debts and history stay. | No hard deletes of business entities. | 3 |
| B15 | Manual entries: "debt" (+), "payment" (−, overpayment becomes an advance after an explicit confirmation), "refund" (+, only from an existing advance, ≤ advance). | Money is never lost or silently capped. | 3 |
| B16 | Agents can list, open and create customers but never see balances, notes, the ledger, the debt pages or the customer map; they cannot sort by balance. | Debt data is admin-only. | 3 |
| B17 | Customer summary already returns order figures (0 until Phase 5) so the UI layout is final. | Orders do not exist yet; zeros are real values, not placeholders. | 3 |

## Technical

| # | Decision | Why | Phase |
|---|---|---|---|
| T1 | Django 5.2 LTS (5.2.19), DRF 3.18, simplejwt 5.5, Python 3.13 locally (3.12+ supported). | 5.1 is EOL; 5.2 has `CompositePrimaryKey` for partitioned `AgentLocation`. | 0 |
| T2 | Tests run on PostgreSQL (`test_saas_platf`), never SQLite. Local Postgres is 15 (Homebrew), Docker/CI use 16. | `select_for_update`, constraints and concurrency must be tested on the real engine. Nothing used so far is 16-only. | 0 |
| T3 | UUIDv7 PKs via `uuid_utils.compat.uuid7()` (returns stdlib `uuid.UUID`). | Time-ordered ids keep B-tree inserts local; cursor pagination can order by `id`. | 0 |
| T4 | `Shop` and `User` models are created in Phase 0 (endpoints come in Phase 1). | `AUTH_USER_MODEL` must exist before the first migration; changing it later is very painful. | 0 |
| T5 | `token_version` claim `tv` in every JWT; checked on every request by `TenantJWTAuthentication` (same single user+shop query). | Instantly revokes all tokens on password change/reset/block without blacklisting access tokens. | 0 |
| T6 | Exception classes live in `apps/core/errors.py`; the handler in `apps/core/exceptions.py`. | DRF settings import permissions at startup; importing `rest_framework.views` from there causes an import cycle. | 0 |
| T7 | Idempotency stores only 2xx responses; non-2xx deletes the record. In-progress records older than 120 s are treated as dead. | A retry after "insufficient stock" must re-execute, not replay the error forever. | 0 |
| T8 | Extra error code `idempotency_key_required` (400) for a missing/invalid `Idempotency-Key`. | Clearer than a generic validation error. | 0 |
| T9 | `parse_money` rejects ambiguous "1,234" / "1.234" (single separator + exactly 3 digits). | Spec: ambiguous values are rejected, not guessed. | 0 |
| T10 | Client IP uses `X-Forwarded-For` only for exactly `NUM_PROXIES` trusted hops. | Prevents IP spoofing in lockout/audit logs. | 0 |
| T11 | Production settings refuse to start unless `SECRET_KEY` ≥ 50 bytes and `JWT_SIGNING_KEY` ≥ 32 bytes, random-looking and different. | Weak keys make JWTs forgeable. | 0 |
| T12 | Frontend: React 19, React Router 8 (`createBrowserRouter` from `react-router`), TanStack Query 5, zod 4 + @hookform/resolvers 7, Tailwind 4, Vite 8, TypeScript 7, Vitest 5. | Current stable majors at project start. | 0 |
| T13 | Linting with **oxlint** (from the Vite template) instead of ESLint; Prettier for formatting. | Much faster, covers the React hooks rules we need. | 0 |
| T14 | Dev uses the Vite proxy (`/api` → `localhost:8000`); browser only talks to `http://localhost:5173`. | Same-origin → the httpOnly `SameSite=Strict` refresh cookie works in dev without CORS hacks. | 0 |
| T15 | The theme (light/dark) is remembered in `localStorage` (try/catch). | Per-viewer convenience only; nothing auth-related is ever stored there. | 0 |
| T16 | Docker Compose maps Postgres to host port 5433 and Redis to 6380. | Avoid clashing with the local Homebrew Postgres (5432) and Redis (6379). | 0 |
| T17 | `select_for_update(of=("self",))` whenever the locked query also `select_related`s a nullable FK. | PostgreSQL refuses `FOR UPDATE` on the nullable side of an outer join (caught by the PG test suite; SQLite would have hidden it). | 1 |
| T18 | Lockout uses a per-username "generation" counter in the cache key; a password reset bumps it. | Clears lockouts for all IPs without key scanning, works on any cache backend. | 1 |
| T19 | Refresh rotation: a second tab refreshing with an already-rotated cookie gets 401 and must log in again. | Strict rotation + blacklist; a grace window can be added later if it is a real problem. | 1 |
| T20 | Shops list filter `subscription=active` means "more than 14 days left"; `expiring` = within 14 days. | Matches the badge shown in the table. | 1 |
| T21 | Shops list state (page, filters, ordering, search) lives in the URL query string. | Shareable links, survives reload, back button works. | 1 |
| T22 | `/status` keeps the technical health page; `/` redirects by role (or to `/login`). | | 1 |
| T23 | Import uses openpyxl (read-only streaming) + stdlib csv instead of pandas. | Much lighter, streams 100k rows, no numpy in the image. | 2 |
| T24 | Excel floats are converted with `Decimal(repr(value))` then rounded to 2 decimals. | `repr` gives the shortest round-trip text; avoids 0.30000000000000004. | 2 |
| T25 | The header row is detected within the first 20 rows. | Price lists often start with a title row. | 2 |
| T26 | Product images: Pillow, WebP 768px + 256px, EXIF dropped, decompression-bomb limit; paths stored as plain strings. | Small, private-metadata-free images; storage backend can switch to S3/MinIO later. | 2 |
| T27 | `apply_stock_changes` locks products ordered by id, merges deltas per product and raises ONE `insufficient_stock` with every shortage. | Ready for multi-line orders in Phase 5; no deadlocks. | 2 |
| T28 | `pg_trgm` extension + GIN trigram indexes on product name/code. | Fast `ILIKE '%term%'` search for 100k-product catalogs. | 2 |
| T29 | Stock movements use cursor pagination (newest first by UUIDv7 id). | Append-only, high-volume ledger; no COUNT(*). | 2 |
| T30 | Dev Vite proxy also forwards `/media` to Django. | Product images load from the same origin in dev. | 2 |
| T31 | After login, `from` is used only if it is inside the signed-in role's area. | Found in browser testing: a shop admin landed on /403 after a super admin logged out on /admin. | 2 |
| T32 | Design system "navy glass": semantic CSS tokens (`bg-surface`, `border-line`, `text-muted`, `bg-field`, …) defined once in `index.css` for dark and light; `.card` glass panel. | One place to theme both modes; pages never hard-code palette colours. | design |
| T33 | Dark navy is the default theme; light mode is opt-in (remembered in `localStorage`). | Matches the chosen reference style ("biznes" feel); still accessible in bright environments. | design |
| T34 | Inline SVG icon set (`shared/ui/icons.tsx`) instead of an icon library. | Spec: no icon library unless deliberate; a dozen icons do not justify a dependency. | design |
| T35 | Sidebar active-item highlight is positioned imperatively in a layout effect (no extra render); ⌘K / Ctrl+K opens a quick-navigation palette. | Smooth "sliding pill" effect without an animation library (no GSAP). | design |
| T36 | Dashboard panels for data that does not exist yet (revenue chart, order queue, sales sources) are shown as clearly labelled placeholders — never fake numbers. | The layout is final; real data arrives in Phases 5–6. | design |
| T37 | `StrongPasswordValidator` (backend) mirrored by `passwordRules.ts` (frontend checklist, submit disabled until all pass). | Users see exactly which rule fails; the server stays authoritative. | 2.6 |
| T38 | Map: Leaflet + react-leaflet with OpenStreetMap tiles, CSS pin (no image assets), dark-mode tile filter. Coordinates from map click, draggable pin, browser geolocation (high accuracy) or a pasted link. | No API key or paid map service; works in modals. | 2.6 |
| T39 | `parseCoordinates` understands plain "lat, lng", `geo:`, Google (`!3d/!4d` pin preferred over `@` viewport, `q=`/`query=`), Yandex (`ll`/`pt` = lng,lat), OSM (`mlat/mlon`, `#map=`), 2GIS. Short links (`maps.app.goo.gl`) are detected and explained — they cannot be resolved in the browser. | Paste-what-you-have UX without a server-side URL fetcher (no SSRF surface). | 2.6 |
| T40 | i18n: uz (default), ru, en JSON files with a test that enforces identical keys and placeholders; `User.language` stored server-side; `Accept-Language` header + Django `LocaleMiddleware`; currency label, unit labels and long dates are localized. | One source of truth for UI text; a missing translation fails CI. | 2.6 |
| T41 | Custom backend messages (validation texts written in this codebase) are still Uzbek; DRF/Django built-in messages follow `Accept-Language`. Top-level errors are shown from the frontend `errors.<code>` translations. | Full gettext catalogs for backend strings are planned with Phase 9 i18n hardening. | 2.6 |
| T42 | `add_debt_entry` requires an open transaction and an already locked customer (`lock_customer` = SELECT … FOR UPDATE); it refuses to run outside `transaction.atomic()`. | Callers (orders, returns, delivery) compose it inside their own transaction and lock order. | 3 |
| T43 | `DebtEntry.amount` is stored signed; the sign is derived from the kind (`KIND_SIGN`), callers pass the absolute amount. | Impossible to write a payment that increases debt by mistake. | 3 |
| T44 | Customer list/map use trigram indexes on name and phone; the map endpoint returns at most 5,000 pins and accepts an optional bbox. | Fast search and bounded payloads for large customer bases. | 3 |
| T45 | Customers migration depends explicitly on `catalog.0001_pg_trgm`. | On a fresh database the trigram indexes need the extension first. | 3 |
| T46 | Bonus engine (`bonuses/engine.py`) is pure Python with no Django imports; services translate models to `RuleView`s. Exhausted tiers are skipped without consuming quantity, so a smaller tier can still apply. | 100% unit-test coverage; same code path for preview, simulate and orders. | 4 |
| T47 | `budget_used` is counted for unlimited rules too. | The report and future budgets work without recomputing from applications. | 4 |
| T48 | `plan_bonuses(lock=True)` locks the relevant rules (own + global) by id inside the caller's transaction; `commit_plan` refuses an unlocked plan. Auto-deactivation writes the audit entry `bonus_budget_exhausted`. | A shared budget can never be over-spent by concurrent orders (tested with parallel transactions on PostgreSQL). | 4 |
| T49 | A rule with an exhausted budget cannot be switched on until its budget is raised; archived rules cannot be edited or restored. | Avoids an "active" rule that silently gives nothing; archive = history. | 4 |
| T50 | `BonusApplication.order` is added in phase 5 together with the orders app. | Avoids a dangling FK to a model that does not exist yet. | 4 |
| T51 | Bonus precedence: product rule → category rule → global rule; any non-archived rule of a more specific scope hides the broader ones (even when paused/expired). `exclude_from_global_bonus` affects only global rules. | Predictable: the most specific decision of the shop admin wins. | 4.1 |
| T52 | Category rules and bulk-created rules use whole numbers unless every target product is fractional. | A category may mix units; a whole bonus is always valid. | 4.1 |
| T53 | Bulk rules for many products create one rule per product per tier (not a hidden "group" object). Existing rules are skipped unless "replace" is chosen (then archived, never deleted). | Each rule stays editable, reportable and auditable on its own; history is kept. | 4.1 |
| T54 | Category delete clears products' category but is refused while any bonus rule (even archived) refers to it. | Archived rules keep their history. | 4.1 |
| T55 | Subscription price list is one `PlatformPricing` row; each `SubscriptionPayment` snapshots `list_amount` and `discount_percent`; gift days are 0-sum payments with `gift_days`. | Price changes never rewrite history; gifts are visible in revenue reports. | 4.1 |
| T56 | Frontend price preview reproduces the server quote with BigInt tiyin arithmetic and half-up rounding (tested against the same numbers as the backend). | The number the owner sees is the number that is charged. | 4.1 |
| T57 | Money input: one "." or "," followed by exactly 3 digits is a thousands separator ("12.500" → 12 500); 1–2 digits are tiyin. Same rule in `parse_money` and `parseMoneyInput`. | Money never has 3 decimals, so the old "ambiguous" rejection only blocked prices people actually type. | 4.1 |
| T58 | Product name: letters, digits, spaces, `_ -` and common price-list signs (`' . , / ( ) % + " № # & : × *`); code: letters, digits, `_ - . /`, no spaces. Enforced in the API, the import and the form. | Clean catalog data; emoji/markup never reach receipts. | 4.1 |
| T59 | Orders take locks in the order: order row → customer → products by id → bonus rules by id → order counter (acquired last, just before the order row is inserted). Stock is pre-checked before the counter lock so a failing order never holds it. | No deadlocks; the hot counter row is held for the shortest time; a rollback leaves no gap. | 5 |
| T60 | Editing a `new` order reverses its effects (CANCEL movements, SALE_REVERSAL, budget release, old bonus applications deleted) and re-applies them; a lower payment is written as REFUND, a higher one as PAYMENT. | Same number, ledgers stay append-only and equal to cached balances. Known limit: a rule auto-paused by this order's own bonus stays paused, so the edited order may get less bonus. | 5 |
| T61 | Returns: excess bonus = bonus given − bonus already settled − bonus recomputed (without budget) from the BonusApplication snapshots for the remaining quantity. Charged excess is priced at the main line's unit price; if the charge exceeds the returned value the difference is written as MANUAL_DEBT. | Customers never keep bonus they no longer earn; history uses the rules as they were at sale time. | 5 |
| T62 | Revenue = order totals (non-cancelled) − (returned value − charged bonus); profit = kept main lines × (price − cost) − kept bonus × cost + charged bonus. Monthly figures use Tashkent months. | Bonus goods cost the shop money; charged bonus is income. | 5 |
| T63 | Statistics "dirty day" marking and order notifications are left to phases 6 and 9 (no consumers yet). | Avoids dead code until the analytics/Telegram pipelines exist. | 5 |
| T64 | Rows whose keys never change (customers, products, bonus rules, orders, shops, users) are locked with `SELECT … FOR NO KEY UPDATE`. | Inserts elsewhere that reference them by foreign key take a KEY SHARE lock; plain FOR UPDATE conflicts with it and deadlocked orders against the stats worker (caught by a real concurrency test). NO KEY UPDATE still serialises writers. | 6 |
| T65 | Stats recompute: one dirty day per transaction, guarded by a transaction-scoped advisory lock per (shop, day); the worker touches only the queue and stats tables. Dev runs it right after commit (`STATS_RECOMPUTE_ON_COMMIT`), production every 60 s from beat plus a nightly 3-day safety net. | Idempotent, never waits on order rows, dashboards ≤ 2 min stale. | 6 |
| T66 | `AgentLocation` is a PostgreSQL RANGE-partitioned table (monthly, UTC) created by `SeparateDatabaseAndState` + raw SQL; the model stays managed in Django's state so test flushes truncate it. Partitions: previous + current + 2 ahead (nightly beat), 90-day retention by dropping whole partitions; a ping into a missing month creates its partition on the spot. | Drop-a-partition retention is instant; the ORM still reads and writes the table normally. | 7 |
| T67 | Live map reads `AgentLastLocation` (one row per agent) instead of the big points table; a late (buffered) point never replaces a newer last location. Pings < 30 s apart are dropped with a cache `add`; device time is trusted only within the last 24 h and up to 2 min ahead. | Constant-time live map; no flooding; no forged history. | 7 |
| T68 | Agent offline orders: a draft is stored in IndexedDB with its pre-generated Idempotency-Key; only "no response" (status 0), 5xx, 409 and 429 are retried automatically — any other refusal is shown with the server's reason and never resent silently. Online totals come from the server; the offline total is a local estimate (price × quantity, no bonus) shown as "≈". | A draft can never create two orders, and a stock/price problem is visible to the agent. | 7 |
| T69 | Blocking an agent bumps `token_version` and blacklists refresh tokens in the same transaction. | Access ends immediately, not when the token expires. | 7 |
