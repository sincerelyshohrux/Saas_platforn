# Xavfsizlik tekshiruvi: Karvon web (backend + frontend)

**Sana:** 2026-11-17
**Qamrov:** `backend/` (Django 5.2, DRF, SimpleJWT, Channels, Celery), `frontend/` (React 19, Vite), Telegram bot va Mini App, `docker-compose.yml`, `Dockerfile`.
**Usul:** kodni qo'lda ko'rib chiqish, `manage.py check --deploy` (prod sozlamalari bilan), `pip-audit`, `npm audit`, backend testlari.

## Xulosa

Loyiha xavfsizlik jihatidan **yaxshi darajada** qurilgan. **Kritik yoki yuqori xavfli zaiflik topilmadi.** Do'konlar (tenantlar) ma'lumoti bir-biridan to'g'ri ajratilgan, autentifikatsiya puxta. Production'ga chiqishdan oldin **4 ta o'rta** va **6 ta past** darajadagi kamchilikni tuzatish tavsiya etiladi. Ulardan eng muhimi **1-band**: to'lov cheklari ochiq papkada saqlanadi.

| Tekshiruv | Natija |
|---|---|
| `manage.py check --deploy` (prod) | 0 ta muammo |
| `pip-audit` (prod bog'liqliklari) | Zaiflik yo'q |
| `npm audit --omit=dev` | 0 ta zaiflik |
| Backend testlari (pytest) | Hammasi o'tdi; 21 ta test faylida tenant izolyatsiyasi tekshiriladi |

## Tuzatish holati (2026-11-17)

| # | Topilma | Holat |
|---|---|---|
| 1 | Cheklar va importlar ochiq papkada | ✅ Tuzatildi: alohida `private_media` storage, web server unga ulanmagan |
| 2 | Umumiy so'rov limiti yo'q | ✅ Tuzatildi: foydalanuvchiga 300/daqiqa, 6000/soat |
| 3 | Ko'p IP'dan parol tanlash | ✅ Tuzatildi: notanish IP'lar uchun 30 soniyalik kechikish |
| 4 | Bot tokeni oshkor bo'lgan | ⏳ Siz qilasiz: `/revoke` (`docs/DEPLOY.md`, 4-qadam) |
| 5 | CSP va sarlavhalar | ✅ `deploy/Caddyfile` (inline skript `theme-init.js`ga ko'chirildi) |
| 6 | WebSocket token tugaganda | ✅ Token muddati tugashi bilan socket yopiladi |
| 7 | XLSX zip bomb | ✅ Ochilgandan keyingi hajm va siqish nisbati tekshiriladi |
| 8 | PDF chek inline ochiladi | ✅ `attachment` + `CSP: sandbox` |
| 9 | Celery base settings bilan | ✅ `docker-compose.prod.yml`da hamma xizmat `config.settings.prod` bilan ishlaydi |
| 10 | `rel` yo'q havola | ✅ Tuzatildi |

Testlar: `apps/core/tests/test_hardening.py` (10 ta).

## Yaxshi qilingan joylar

- **Tenant izolyatsiyasi.** `TenantViewSetMixin` har so'rovni `request.user.shop_id` bilan cheklaydi; `shop_id` hech qachon so'rovdan olinmaydi. Begona do'kon obyekti 404 qaytaradi. Body'dagi ID'lar `get_tenant_object_or_404` orqali tekshiriladi.
- **JWT.**
  - Access token 15 daqiqa yashaydi, refresh token 7 kun.
  - Refresh token har ishlatilganda yangilanadi va eskisi qora ro'yxatga tushadi.
  - `token_version` orqali parol o'zgarganda yoki foydalanuvchi bloklanganda barcha tokenlar bir zumda bekor bo'ladi.
- **Web sessiya.**
  - Refresh token `HttpOnly + Secure + SameSite=Strict` cookie'da, `/api/v1/auth/` yo'lida turadi.
  - Access token faqat xotirada saqlanadi, `localStorage`'da emas.
  - CSRF uchun qo'shimcha `X-Requested-With` sarlavhasi talab qilinadi.
- **Login himoyasi.**
  - Bitta (username, IP) juftligi uchun 5 marta xato kiritilsa, 15 daqiqaga bloklanadi.
  - Har bir IP'dan daqiqasiga 20 ta urinishgacha ruxsat.
  - Noma'lum username'da ham parol xeshlanadi, shuning uchun javob vaqtidan username borligini bilib bo'lmaydi.
  - Hujumlar audit jurnaliga yoziladi.
- **Parollar.** Kamida 10 belgi va kuchli parol validatori. Vaqtinchalik parol `secrets` bilan yaratiladi va birinchi kirishda almashtirish majburiy.
- **Production sirlari.** `checks.py` zaif yoki o'xshash `SECRET_KEY`/`JWT_SIGNING_KEY` bilan serverni ishga tushirmaydi.
- **Telegram.**
  - Webhook yo'ldagi sir va `X-Telegram-Bot-Api-Secret-Token` sarlavhasi bilan tekshiriladi (`hmac.compare_digest`).
  - Mini App `initData` HMAC bilan tekshiriladi: yoshi 1 soatdan oshmasligi, takror kalit yo'qligi va bot emasligi ham tekshiriladi.
  - Mini App tokenlari alohida (`tma` belgisi bilan) va qisqa muddatli.
- **WebSocket.** Token URL'da emas, birinchi xabarda yuboriladi. Faqat `SHOP_ADMIN` ulanadi. Origin `AllowedHostsOriginValidator` bilan tekshiriladi.
- **Fayllar.**
  - Rasmlar Pillow bilan tekshiriladi va WebP'ga qayta kodlanadi; EXIF va metadata o'chiriladi.
  - Rasm hajmi va piksel soni cheklangan (decompression bomb'ga qarshi).
  - Import faylining "magic bytes"i tekshiriladi.
  - Xatolar CSV hisobotida formula injection zararsizlantirilgan.
- **Production sozlamalari.** HSTS (preload), SSL redirect, `X-Frame-Options: DENY`, `nosniff`, secure cookie'lar. Swagger va Django admin faqat `DEBUG` rejimida ochiladi.
- **Ikki marta yuborish himoyasi.** Pul va zaxirani o'zgartiradigan POST'larda `Idempotency-Key` bor.
- **Audit jurnali.** Muhim amallar (`apps.audit`) yoziladi.
- **Docker.** Konteyner root bo'lmagan `app` foydalanuvchisi nomidan ishlaydi.
- **Sirlar git'da emas.** `.env` fayllari kuzatilmaydi, faqat `.env.example` bor.

## Topilmalar

### O'rta daraja

#### 1. To'lov cheklari va import fayllari ochiq media papkasida
**Joy:** `apps/billing/receipts.py`, `apps/catalog/models.py:78` (`upload_to="imports/..."`), `apps/catalog/images.py`.

**Muammo:** mahsulot rasmlari ochiq URL orqali beriladi (`default_storage.url`), ya'ni production'da `/media/` nginx yoki S3 orqali hammaga ochiq bo'ladi. Cheklar (`receipts/<shop>/<uuid>.webp|pdf`) va import fayllari (`imports/YYYY/MM/<shop>-<vaqt>-<fayl nomi>`) ham **xuddi shu storage va papkada** turadi. Kodda "cheklar faqat API orqali beriladi" deb yozilgan, lekin `/media/` ochilsa, fayl yo'lini bilgan yoki taxmin qilgan odam ularni to'g'ridan-to'g'ri yuklab olishi mumkin.
- Cheklarda karta raqamlari va ismlar bor.
- Import fayl nomi taxmin qilinadigan qismlardan iborat: do'kon UUID'si (vaqtga asoslangan UUIDv7), sekundgacha aniq vaqt va asl fayl nomi.

**Tuzatish:**
- Ikki xil storage qiling:
  - `public` — faqat `products/` uchun;
  - `private` — cheklar va importlar uchun. U ochiq papkadan tashqarida (`PRIVATE_MEDIA_ROOT`) yoki yopiq S3/MinIO bucket'da turadi.
- Fayllar faqat API orqali, ruxsat tekshirilgandan keyin beriladi.
- Nginx'da faqat `/media/products/` ochilsin.

#### 2. Autentifikatsiyadan o'tgan so'rovlarga umumiy limit yo'q
**Joy:** `config/settings/base.py` → `REST_FRAMEWORK`. `DEFAULT_THROTTLE_CLASSES` berilmagan; limitlar faqat login, Mini App va assistant'da bor.

**Xavf:** o'g'irlangan token bilan yoki noto'g'ri ishlayotgan mobil ilova orqali (cheksiz qayta urinish sikli) API'ni minglab so'rov bilan to'ldirish yoki butun katalog va mijozlar bazasini tez ko'chirib olish mumkin.

**Tuzatish:** `UserRateThrottle` qo'shing (masalan, `user: 600/min`). Og'ir endpointlar (eksport, import, hisobot) uchun alohida past limit qo'ying. Ayniqsa mobil ilova chiqishidan oldin kerak.

#### 3. Ko'p IP'dan tarqatilgan parol tanlash
**Joy:** `apps/accounts/lockout.py`.

**Muammo:** blok (username, IP) juftligiga qo'yiladi. Ko'p IP'dan bitta username'ga hujum qilinsa, soatiga 50 ta xatodan keyin faqat audit yozuvi qo'shiladi, hujum to'xtatilmaydi.

**Tuzatish:**
- Username bo'yicha bosqichma-bosqich kechikish qo'shing: soatiga 20 tadan ortiq xato bo'lsa, har urinish orasida kamida 30–60 soniya.
- Haqiqiy foydalanuvchi o'z IP'idan kira olishi uchun bu kechikish uning muvaffaqiyatli kirgan IP'lariga qo'llanmasin.
- Hujum boshlanganda do'kon adminiga Telegram orqali xabar yuboring.

#### 4. Telegram bot tokeni oshkor bo'lgan
**Joy:** `backend/.env` (kodda emas, ishlatish jarayonida).

**Muammo:** token avval chatga yozilgan, shuning uchun uni oshkor bo'lgan deb hisoblash kerak.

**Tuzatish:** production'dan oldin @BotFather'da `/revoke` qiling, yangi tokenni faqat serverdagi `.env`ga yozing. Shu bilan birga `TELEGRAM_WEBHOOK_SECRET`ni ham yangilang.

### Past daraja

#### 5. Frontend uchun CSP va boshqa sarlavhalar yo'q
`index.html` va `tma.html` statik holda beriladi. Django'ning xavfsizlik sarlavhalari ularga tegmaydi. **Tuzatish:** nginx (yoki CDN) darajasida quyidagilarni qo'shing:
- `Content-Security-Policy`:
  - `default-src 'self'`;
  - `script-src 'self' https://telegram.org` (bu manba faqat `tma.html` uchun);
  - `img-src 'self' data: https://*.tile.openstreetmap.org`;
  - `connect-src 'self' wss://<domen>`;
  - `frame-ancestors 'none'` (Mini App uchun Telegram domenlariga ruxsat bering).
- `Permissions-Policy`.
- `Referrer-Policy`.
- `X-Content-Type-Options`.

#### 6. WebSocket tokeni bekor qilinganidan keyin ham ulanish davom etadi
`apps/realtime/consumers.py`: ulanish faqat birinchi xabarda tekshiriladi. Parol almashtirilsa, admin bloklansa yoki obuna tugasa, ochiq socket buyurtma xabarlarini olishda davom etadi. **Tuzatish:** access token tugash vaqtida (`exp`) socket'ni yoping, mijoz qayta ulanadi. Yana bir yo'l: `token_version` oshirilganda shu foydalanuvchi guruhiga "yopil" signali yuboring. Obuna holatini ham tekshiring.

#### 7. XLSX "zip bomb"
`apps/catalog/importers/readers.py`: fayl hajmi 10 MB bilan cheklangan, lekin ochilgandan keyingi hajm tekshirilmaydi. openpyxl `sharedStrings`ni to'liq xotiraga yuklaydi. **Tuzatish:** `load_workbook`dan oldin `zipfile.ZipFile(...).infolist()` orqali ochilgandan keyingi umumiy hajmni (masalan, 100 MB gacha) va siqish nisbatini tekshiring.

#### 8. PDF cheklar tekshirilmasdan saqlanadi va brauzerda ochiladi
`store_receipt` faqat `%PDF-` boshlanishini tekshiradi. `_receipt_response` faylni `inline` qilib beradi. **Tuzatish:** javobga `Content-Disposition: attachment` (yoki `Content-Security-Policy: sandbox`) qo'shing; xohlasangiz PDF'ni rasmga aylantirib saqlang.

#### 9. Celery worker va beat `config.settings.base` bilan ishga tushiriladi
`docker-compose.yml`'da shunday. Bu dev uchun normal. Production'da worker va beat **`config.settings.prod`** bilan ishlashi shart, aks holda zaif sirlarni tekshiradigan `validate_production_secrets` ular uchun ishlamaydi.

#### 10. `target="_blank"` havolalarda `rel` yo'q
Bir nechta `<a>`/`<Link target="_blank">` (masalan, `CustomerDetailPage.tsx:258`, `TelegramLinkPanel.tsx`) uchun. Zamonaviy brauzerlar `noopener`ni o'zi qo'shadi, lekin `rel="noopener noreferrer"`ni aniq yozgan ma'qul.

## Production'dan oldin bajariladigan ro'yxat

- [ ] 1-band: private storage (cheklar, importlar).
- [ ] 2-band: umumiy foydalanuvchi limitlari.
- [ ] 3-band: tarqatilgan hujumga qarshi username bo'yicha kechikish.
- [ ] Bot tokenini `/revoke` qilish; yangi `TELEGRAM_WEBHOOK_SECRET`; `set-webhook`.
- [ ] Yangi tasodifiy `SECRET_KEY` (≥50 bayt) va `JWT_SIGNING_KEY` (≥32 bayt), ikkalasi har xil.
- [ ] `NUM_PROXIES` nginx soniga mos (aks holda IP bo'yicha limit va audit noto'g'ri IP'ni ko'radi).
- [ ] Nginx: CSP va boshqa sarlavhalar, faqat `/media/products/` ochiq, `client_max_body_size 10m`.
- [ ] PostgreSQL va Redis tashqi internetdan yopiq, parollar kuchli, Redis'da `requirepass`.
- [ ] Ma'lumotlar bazasining kunlik shifrlangan zaxira nusxasi va uni tiklash sinovi.
- [ ] Sentry yoki shunga o'xshash xato monitoringi; loglarda token va parol yo'qligini tekshirish.
