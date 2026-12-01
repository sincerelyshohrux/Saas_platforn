# Changelog

## Code review tuzatishlari va Sentry (2026-12-01)

- **Xavfsizlik.**
  - Web `/auth/refresh/` endi mobil refresh tokenni qabul qilmaydi. Oldin "Faol qurilmalar"dan chiqarib yuborilgan telefon tokeni web sessiyaga aylanishi mumkin edi.
  - AI order draft agentga mijoz balansini qaytarmaydi (faqat do'kon admini ko'radi).
- **Qarz muddati.** Buyurtma tahrirlanganda mijoz hali qarzdor bo'lsa, eski to'lov muddati saqlanadi (oldin yangidan hisoblanib, muddati o'tgan qarz "o'tmagan" bo'lib qolardi).
- **Mayda tuzatishlar.** AI NaN qaytarsa 500 xato bo'lmaydi. Instagram post qulfi faqat o'z egasi tomonidan bo'shatiladi.
- **Sentry** (`backend/config/sentry.py`): `SENTRY_DSN` berilsa, backend va Celery xatolari yuboriladi; shaxsiy ma'lumotsiz, faqat xatolar. Yangi paket: `sentry-sdk==2.77.0`.
- **Deploy.**
  - `.env.prod`: `PUBLIC_SITE_URL` (o'z domeningiz), `SENTRY_DSN`, `SENTRY_ENVIRONMENT`, `SENTRY_TRACES_SAMPLE_RATE`.
  - `./deploy/karvon.sh check` bo'sh `PUBLIC_SITE_URL` va `SENTRY_DSN` haqida ogohlantiradi.
  - Yangi `./deploy/karvon.sh reload-web`: o'zgargan `deploy/Caddyfile`ni qo'llaydi. **Bu yangilanishda Caddyfile o'zgargan, shuning uchun `update`dan keyin uni bajaring.**
  - Yangi migratsiyalar `update` paytida o'zi ishlaydi: accounts 0005, customers 0004, shops 0006–0007, leads, instagram 0001–0002.

## Kontent fabrikasi va rejalashtirilgan Instagram postlar (2026-11-26)

- **Yangi `pop` uslubi (standart).** Har sahna o'z yorqin rangida, sahnalar doira bilan almashadi. Katta qalin sarlavhalar sakrab chiqadi, subtitr so'zma-so'z (aytilayotgan so'z ajralib turadi). 4 ta palitra bor (har biri bitta rang oilasi): `royal` (ko'k va oltin), `noir` (qora va qizil), `emerald` (yashil va yalpiz), `cream` (krem va to'q sariq). Palitra yozilmasa, post raqamiga qarab navbat bilan almashadi, shuning uchun har kuni boshqa rang. Eski to'q uslub `style = "classic"` bilan qoladi.

- **Kontent fabrikasi (`marketing/factory`).** Bitta TOML ssenariy faylidan tayyor Reels yasaladi: video (ovoz, subtitr, animatsiya), muqova, post matni va `post.json`. Qo'llanma: [marketing/factory/README.md](../marketing/factory/README.md).
  - Ovoz har sahna uchun alohida yoziladi, shuning uchun sahna vaqti ovozga aniq mos keladi.
  - Ovozli postlarda `ai_generated: true` belgisi avtomatik qo'yiladi.
- **Super admin → Postlar (`/admin/posts`).**
  - Reels yuklanadi: `post.json` dan matn o'zi to'ladi.
  - Post avval qoralama bo'ladi, keyin aniq tasdiqlanadi.
  - Tasdiqlangan post belgilangan vaqtda @karvon_tech'ga o'zi joylanadi.
- **Qoidalar.**
  - Kuniga 1 ta post. Vaqt kamida 5 daqiqa keyin bo'lishi kerak (formada 10).
  - Tasdiqlash uchun Instagram ulangan va `PUBLIC_SITE_URL` sozlangan bo'lishi kerak.
  - AI belgisi (`is_ai_generated`) Instagram'ga uzatiladi.
- **API.**
  - `GET/POST /api/v1/admin/instagram/posts/` — ro'yxat va yangi post (multipart).
  - `PATCH/DELETE /api/v1/admin/instagram/posts/<id>/` — faqat qoralamani tahrirlash yoki o'chirish.
  - `POST .../approve/`, `POST .../cancel/` — tasdiqlash va bekor qilish.
  - `GET /api/v1/admin/instagram/status/` — Instagram ulanganmi va yuklash chegarasi.
  - `GET /api/v1/instagram/media/<token>/` — Meta uchun 6 soatlik imzoli havola. Fayllar yopiq papkada qoladi.
  - Har bir amal audit jurnaliga yoziladi.
- **Celery beat:** har 2 daqiqada `publish_posts` ishlaydi:
  - Reels konteyneri yaratiladi;
  - Meta tayyorlagach, post joylanadi;
  - 1 soatda tayyor bo'lmasa, post "Xato" holatiga o'tadi.

  Natija egaga Telegram orqali boradi (uz/ru/en).
- **Caddy.** Post yuklash manzili uchun so'rov hajmi chegarasi 105 MB (qolgan API uchun 12 MB).
- **Yangi sozlama:** `INSTAGRAM_VIDEO_MAX_BYTES` (standart 100 MB).
- **Migratsiya:** `instagram 0002`.

## Instagram: kalit so'zli izoh → lid va Direct, haftalik hisobot (2026-11-26)

- **Yangi ilova `apps.instagram`.** Meta'ning rasmiy API'si orqali ishlaydi (Instagram API with Instagram Login). Sozlash qo'llanmasi: [INSTAGRAM.md](INSTAGRAM.md).
- **Webhook `GET/POST /api/v1/instagram/webhook/`.**
  - Meta obuna tekshiruvidan o'tadi. POST so'rovlari `X-Hub-Signature-256` imzosi bilan tasdiqlanadi.
  - Faqat o'z hisobimizning `comments` o'zgarishlari qabul qilinadi. Ish Celery'ga beriladi, Meta javobni darhol oladi.
- **Kalit so'zli izoh** (`INSTAGRAM_KEYWORDS`, standart: `BOT,CRM,NASIYA,KARVON,SAYT`):
  - Instagram manbali lid ochiladi va egaga Telegram xabari boradi;
  - bitta Direct xabar ketadi (ariza formasi havolasi bilan);
  - izoh ostiga qisqa javob yoziladi.
- **Takror va xatolar.**
  - Bir xil izoh ikki marta qayta ishlanmaydi.
  - Bir odamga bir haftada faqat bitta javob beriladi.
  - API xatosi izoh yozuvida saqlanadi, lid esa o'chmaydi.
- **Lid modeli.** `Lead.instagram_username` qo'shildi. Telefon Instagram lidlari uchun bo'sh bo'lishi mumkin; sayt formasida telefon avvalgidek majburiy.
- **Admin.** "Arizalar"da telefon o'rniga @username va "Instagram'da ochish" tugmasi chiqadi. Qidiruv @username bo'yicha ham ishlaydi.
- **Celery beat.**
  - Dushanba 09:00 — `weekly_report`: arizalar, mijozga aylanganlar, obunachilar o'sishi va kalit so'zli izohlar Telegram orqali yuboriladi.
  - Yakshanba 04:00 — `refresh_token`: 60 kunlik token yangilanadi.
- **Yangi sozlamalar:** `INSTAGRAM_ACCOUNT_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_VERIFY_TOKEN`, `INSTAGRAM_API_VERSION`, `INSTAGRAM_KEYWORDS`, `PUBLIC_SITE_URL`. Hammasi bo'sh bo'lsa, avtomatika o'chiq.
- **Migratsiyalar:** `leads 0002`, `instagram 0001`.

## Sayt, sinov arizasi va lidlar qutisi (2026-11-26)

- **Sayt (`/`).** Tizimga kirmagan mehmon endi login sahifasi o'rniga Karvon sahifasini ko'radi: nima qilishi, 3 qadam va "30 kun bepul" ariza formasi. Kirgan foydalanuvchi avvalgidek o'z bosh sahifasiga o'tadi.
- **Ariza formasi.** Maydonlar: ism, telefon, biznes turi (savdo, kafe, salon, klinika, boshqa), nom va izoh. Manba URL'dan olinadi: `?src=instagram`, `?src=tg` yoki `utm_source`, qolgan hollarda "sayt".
- **Ochiq API `POST /api/v1/leads/`.**
  - Login kerak emas. Telefon E.164 ko'rinishiga keltiriladi.
  - Bir IP'dan soatiga 10 ta ariza qabul qilinadi (`THROTTLE_LEAD_IP`).
  - Botlar uchun yashirin `website` maydoni bor: to'ldirilgan ariza jimgina tashlab yuboriladi.
  - Bir xil raqamdan 7 kun ichida kelgan qayta ariza yangi lid ochmaydi, mavjud ochiq lidni yangilaydi.
  - Javob doim `{"ok": true}`: raqam bazada bor-yo'qligi oshkor bo'lmaydi.
- **Telegram xabari.** Yangi ariza Telegram'i ulangan har bir super adminga boradi: ism, telefon, biznes, manba va izoh, egasining tilida (uz/ru/en). Bot to'xtatilgan bo'lsa xabar ketmaydi, lekin ariza saqlanadi.
- **Super admin → Arizalar (`/admin/leads`).**
  - Holat bo'yicha tablar: yangi, gaplashildi, mijoz bo'ldi, rad etildi, hammasi. Har tabda son ko'rinadi.
  - Ism, nom yoki telefon bo'yicha qidiruv.
  - "Qo'ng'iroq qilish" tugmasi, holat va shaxsiy eslatma.
  - Menyuda yangi arizalar soni chiqadi.
  - Holat o'zgarishi audit jurnaliga yoziladi. Birinchi aloqa vaqti va kim ishlagani saqlanadi.
- **Migratsiya:** `leads 0001`.

## AI yordamchi: erkin savollar (2026-11-23)

- `assistant.providers`: ikki provayder. `ollama` — lokal model, kalitsiz va bepul (`ASSISTANT_OLLAMA_URL`, `ASSISTANT_OLLAMA_MODEL`, standart `qwen3:14b`). `anthropic` — Claude (`ASSISTANT_API_KEY`, `ASSISTANT_MODEL`, standart `claude-opus-5-5`, `ASSISTANT_EFFORT`), rad etilganda server tomonidagi zaxira model bilan. Provayder bitta sozlama bilan almashtiriladi.
- Model faqat mavjud 7 ta o'qish vositasidan foydalanadi. Do'kon ID har doim tizimga kirgan foydalanuvchidan olinadi. Ko'pi bilan 5 marta vosita chaqiradi. Vosita xatosi butun javobni buzmaydi. Javob foydalanuvchi tilida (uz/ru/en) qaytadi.
- `/shop/assistant/ask/` endi `history` maydonini qabul qiladi: oxirgi 6 ta savol-javob. Shu bilan "Uning telefoni?" kabi davomli savollar ishlaydi. Model ishlamasa, 503 `assistant_unavailable` qaytadi.
- Web: "Erkin savol" bo'limi endi chat. Unda misol savollar, "O'ylayapti…" holati, Enter bilan yuborish va "Yangi suhbat" tugmasi bor. Xato bo'lsa, savol qutiga qaytadi.
- `anthropic` paketi o'rnatilmagan: Claude'ga o'tishda o'rnatiladi va kalit qo'yiladi.
- Buyurtma gapdan: `/shop/assistant/order-draft/` (agent va do'kon admini). Model gapni faqat mijoz, tovar va soni, to'lov turiga ajratadi (JSON sxema bo'yicha). Ularni do'konning mijoz va tovarlariga moslash bazada bajariladi: aniq moslik, nom boshlanishi, so'z boshlanishi, kod va telefon bo'yicha. Bir nechta mos kelsa, taxmin qilinmaydi, nomzodlar qaytadi. Hech narsa yozilmaydi.
- Yangi buyurtma sahifasida "AI bilan to'ldirish" bo'limi: gap yoziladi, natija tekshiriladi, kerak bo'lsa nomzod tanlanadi, so'ng "Savatga qo'shish" bosiladi. Mijoz, savat va to'langan summa formaga tushadi. Buyurtma odatdagidek "Yuborish" tugmasi bilan yaratiladi. AI ulanmagan bo'lsa, bu bo'lim ko'rinmaydi.
- Testlarda AI har doim o'chiq (`config/settings/test.py`), ishlab chiquvchining `.env` fayli ta'sir qilmaydi.

## Kun yakuni Telegram'da (2026-11-23)

- Har kuni 20:00 da (Toshkent vaqti, `telegram-daily-reports`) Telegram'i ulangan do'kon adminlariga qisqa xulosa boradi. Unda:
  - bugungi buyurtmalar, summa, to'langan va nasiyaga qolgan qism;
  - qarzdan olingan to'lovlar;
  - muddati o'tgan nasiya: soni, summasi va eng katta 3 ta qarzdor, necha kun kechikkani bilan;
  - ertaga to'lov kuni keladigan mijozlar;
  - oxirgi 14 kunlik sotuv tezligi bo'yicha 3 kunda tugaydigan yoki allaqachon tugagan, lekin so'ralayotgan tovarlar.
- AI ishlatilmaydi, hammasi bazadagi raqamlardan olinadi. Xulosa do'kon uchun kuniga bir marta yuboriladi. Bo'sh kunda xabar yuborilmaydi. Admin xabarni o'z tilida oladi (uz/ru/en).
- `Shop.daily_report_enabled` (standart holatda yoqiq; migratsiya `shops 0007`). Sozlamalardagi "Kun yakuni Telegram'da" tugmasi bosilishi bilanoq saqlanadi. Telegram ulanmagan bo'lsa, ulash haqida eslatma chiqadi.

## Sinov 30 kun va chek haqida egaga xabar (2026-11-18)

- `SHOP_TRIAL_DAYS` 14 dan 30 ga: yangi do'kon bir oy bepul ishlaydi. Mavjud do'konlarning muddati o'zgarmaydi.
- Do'kon admini to'lov chekini yuborganda Telegram'i ulangan har bir super adminga xabar boradi: do'kon nomi, muddat (oy), summa va `KRV-…` raqami.
- Super admin ham Sozlamalar → Telegram orqali botga ulana oladi (`/telegram/link/`). Ulanish matni `owner_linked`, do'kon tekshiruvlari super admin uchun o'tkazib yuboriladi.

## Nasiya limiti, to'lov muddati va Telegram eslatmalari (2026-11-18)

- **Nasiya limiti** (`Customer.credit_limit`, NULL = cheksiz, 0 = faqat naqd):
  - qarzni limitdan oshiradigan buyurtma rad etiladi (409 `credit_limit_exceeded`): yaratish, tahrirlash va Mini App;
  - faqat qarzni oshiradigan buyurtma tekshiriladi, to'langan buyurtma doim o'tadi;
  - do'kon admini `allow_over_limit: true` bilan tasdiqlab o'tkazishi mumkin, agent va mijoz esa yo'q;
  - `orders/preview/` endi `customer_credit_limit` qaytaradi. Web formada ogohlantirish chiqadi, agentda tugma bloklanadi, adminda tasdiqlash oynasi ochiladi.
- **To'lov muddati** (`Customer.debt_due_date`):
  - balans 0 dan qarzga o'tganda avtomatik qo'yiladi: bugun + `Shop.debt_term_days` (standart 14);
  - qarz to'liq yopilganda tozalanadi; qarz oshsa yoki qisman to'lansa o'zgarmaydi;
  - admin mijoz formasida o'zgartira oladi.
- **Qarzdorlar:** "Muddati o'tgan" tab (`/debts/?overdue=true`), muddat ustuni, limit belgisi; statistikada `overdue_debt` va `overdue_count`.
- **Telegram eslatmalari** (`debt_reminders`, har kuni 10:00):
  - botga ulangan mijozga muddatdan bir kun oldin, muddat kuni va kechiksa har 7 kunda (63 kungacha) qarz summasi va sana yuboriladi;
  - kuniga bittadan ortiq yuborilmaydi;
  - Sozlamalar → Nasiya'da yoqiladi (`debt_reminders_enabled`, standart o'chiq); do'kon boti, platforma boti yoki obuna o'chiq bo'lsa yuborilmaydi;
  - matnlar uz/ru/en.
- Migratsiyalar: `customers 0004`, `shops 0006`.
- Tezlik tekshiruvi: N+1 yo'q, katta do'konda (3000 mijoz, 20 000 buyurtma) barcha ekranlar 2–45 ms.
- 823 backend test (22 tasi yangi, `apps/debts/tests/test_credit_terms.py`), 179 frontend test.

## Mobil ilova: platformalar va agent ekranlari (2026-11-18)

- `mobile/` loyihasiga Android/iOS papkalari qo'shildi; bundle ID `uz.karvon.app`.
- Platforma xavfsizligi:
  - Android: zaxira o'chiq, release'da faqat HTTPS, minify va shrink;
  - iOS: ATS yoqiq (faqat lokal dev istisnosi).
- Agent ekranlari:
  - mijozlar va yangi mijoz;
  - katalog;
  - savat: server narx va bonusni tekshiradi;
  - buyurtma berish (idempotent);
  - buyurtmalarim.
- Tuzatish: Flutter 3.47+ da Material lokalizatsiyasi `material_ui` delegatlaridan olinadi; eski delegatlar bilan AppBar va TextField xato berardi.
- Backend:
  - web va ilova bitta login va parol bilan ishlashi testlar bilan tekshiriladi (`TestSamePasswordAsWeb`);
  - super admin ilovaga kirolmaydi.
## Mobile app phase 0: device-bound sessions and the Flutter skeleton (2026-11-18)

Backend
- Mobile sessions (`apps.accounts.mobile`, migration `accounts 0005`):
  - `POST /auth/mobile/login/` returns `{access, refresh, user}` in JSON and registers a `MobileDevice` (per-install UUID, name, platform, app version). Only shop admins, agents and drivers may sign in (403 `mobile_role_not_allowed` for others). It uses the web login's lockout and slowdown rules.
  - `POST /auth/mobile/refresh/` rotates the pair. Presenting an already-rotated refresh token revokes that device (audit `auth.mobile_refresh_reuse`).
  - A device idle for 14 days must sign in again; an active one stays signed in (30-day refresh tokens).
  - `POST /auth/mobile/logout/` ends this device only.
- Every mobile token carries the device id and generation. REST and the shop WebSocket reject it as soon as the device logs out, is revoked, signs in again or is caught replaying. Password change, reset and blocking still end every session.
- `GET /auth/devices/` lists the user's own active devices (marks the current one); `DELETE /auth/devices/<id>/` signs one out remotely.
- `GET /app/version/` (public) returns `min_supported`, `latest` and store links (`MOBILE_*` settings) for forced updates.
- 796 backend tests (21 new in `apps/accounts/tests/test_mobile_auth.py`).

Mobile (`mobile/`, see `mobile/README.md`)
- Flutter skeleton: flavors via `--dart-define-from-file` (HTTPS enforced outside dev), Riverpod DI, go_router with role-based redirects, dio with auth (single-flight refresh, one replay) and `Idempotency-Key` interceptors, a sealed `Failure` model, Keychain/Keystore token storage, uz/ru/en localization.
- Screens: login, forced password change, update required, agent home (tiles for phase 1), "coming soon" for drivers and owners, settings with sign-out.
- Unit tests for the auth repository, interceptors, error mapping, routing policy, versions and env parsing.
- CI: a `mobile` job (format, analyze, test).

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
