# Karvon mobil ilovasi: reja (Flutter, iOS + Android)

**Sana:** 2026-11-17
**Asos:** mavjud Django API (`/api/v1/`), web dashboard, Telegram Mini App.
**Bog'liq hujjat:** `docs/SECURITY_AUDIT.md`. Uning 1–3-bandlari ilova chiqishidan oldin tuzatiladi.

**⏸ Ilova ishi to'xtatilgan (2026-11-18).** Birinchi mijozlar web va Telegram bot bilan ishlaydi; to'liq ilova keyinroq chiqariladi. Flutter kodi repodan olib chiqilgan va `~/Loyihalar/karvon-mobile` da saqlanadi (git'da emas; qaytganda repoga `mobile/` qilib qo'yiladi va CI'ga mobil job qaytariladi). Backend'dagi mobil API (B1, B5) repoda qoladi va testlari o'tadi. Pastdagi `mobile/...` yo'llari shu papkaga tegishli. Qayta boshlanganda: Android emulyatorda sinab ko'rilgan, iOS Xcode o'rnatilishini kutyapti, keyingi qadam 1-bosqichning qolgan qismi (pastda).

**Holat (2026-11-18):**
- Backend tomoni tayyor: B1 (mobil auth, qurilmalar, qayta ishlatilgan token aniqlanadi), B5 (`/app/version/`) va B6 (audit 1–3).
- Flutter skeleti `mobile/` papkasida: login, sessiya, parolni almashtirish. Ishga tushirish uchun `mobile/README.md`ga qarang.
- Android/iOS papkalari yaratilgan, bundle ID `uz.karvon.app`, platforma xavfsizligi sozlangan (`mobile/README.md`, 3-bo'lim).
- 1-bosqich (agent), onlayn qismi tayyor:
  - mijozlar ro'yxati, qidiruv, yangi mijoz;
  - katalog: qidiruv, kategoriya, qoldiq;
  - savat: narx va bonus serverda tekshiriladi;
  - buyurtma berish: bir xil savat uchun bitta `Idempotency-Key`, shuning uchun qayta urinishda buyurtma ikki marta yaratilmaydi;
  - buyurtmalarim va buyurtma tafsiloti.
- 1-bosqichda qolgani: offline kesh (drift + SQLCipher), outbox va sync, GPS (B3, B4), mijoz qarzi (backend agentga balansni hozircha ko'rsatmaydi).
- Qarorlar:
  - bundle ID — `uz.karvon.app`;
  - 1-versiya — agent uchun.
  - Ilova do'kon admini, agent va haydovchi uchun to'liq bo'ladi (2026-11-18). Super admin web'da, mijozlar Telegram Mini App'da qoladi.
  - Bitta hisob, bitta parol: web'ga qaysi login va parol bilan kirilsa, ilovaga ham shu bilan kiriladi. Parol web'da almashtirilsa ilovadagi sessiya tugaydi va yangi parol talab qilinadi (`TestSamePasswordAsWeb`).

## 1. Ilova kim uchun

Bitta ilova, kirgan foydalanuvchining roliga qarab har xil ekranlar ochiladi:

| Rol | Ilovada nima qiladi | Nega mobil kerak |
|---|---|---|
| **Agent** | Mijozlar, katalog, buyurtma olish (internetsiz ham), mijoz qarzi, kunlik natija, GPS | Kun bo'yi dalada, internet uzilib turadi |
| **Haydovchi** | Reyslar, manzillar ro'yxati, xaritada yo'l, "yetib keldim / topshirdim / topshirolmadim", olingan pul, kassa topshirish, GPS | Rul ortida tez va katta tugmalar kerak |
| **Do'kon admini** | Kundalik ishlarning hammasi: yangi buyurtmalar (push), tasdiqlash, qarzlar va to'lov kiritish, tovar qoldig'i, kunlik savdo, agentlar xaritada | Do'kondan tashqarida ham nazorat |

Do'kon admini uchun web'da qoladi: Excel import, katta hisobotlar, xodim qo'shish, sozlamalar. Ular katta ekranda qulayroq va xavfsizroq.

**Birinchi versiyaga kirmaydi:**
- **Mijozlar** Telegram Mini App'da qoladi. U allaqachon bor va o'rnatish talab qilmaydi.
- **Super admin** web'da qoladi: barcha do'konlarga kira oladigan hisob telefonda bo'lsa, telefon yo'qolganda xavf katta. Keyin kerak bo'lsa faqat ko'rish uchun panel qo'shiladi.

## 2. Texnologiyalar

| Soha | Tanlov | Sabab |
|---|---|---|
| Flutter | Barqaror kanal, Dart 3 | `sealed` klasslar, pattern matching |
| Holat va DI | **Riverpod 2** (`riverpod_generator`) | Test qilish oson, `BuildContext`siz DI, `AsyncValue` |
| Navigatsiya | **go_router** | Rolga qarab yo'naltirish (`redirect`), deep link |
| HTTP | **dio** + interceptorlar | Tokenni yangilash, `Idempotency-Key`, qayta urinish, sertifikat pinning |
| Modellar | **freezed** + **json_serializable** | O'zgarmas modellar, `copyWith`, union tiplar |
| API shartnomasi | drf-spectacular `schema.yml` → kod generatsiyasi (`swagger_parser`) | Backend o'zgarsa, kompilyatsiya xatosi chiqadi |
| Lokal baza | **drift** (SQLite) + **SQLCipher** | Offline kesh va outbox, ma'lumot diskda shifrlangan |
| Sirlar | **flutter_secure_storage** (Keychain / Android Keystore) | Refresh token va baza kaliti |
| Xarita | **flutter_map** (OSM, web'dagi Leaflet bilan bir xil) | Pullik kalit yo'q, offline tile kesh |
| Joylashuv | **geolocator** + Android foreground service | GPS ping (agent va haydovchi) |
| Push | **firebase_messaging** (FCM, iOS'da APNs orqali) | Yangi buyurtma, reys berildi |
| Tarjima | `flutter_localizations` + ARB (uz, ru, en) | Web'dagi `uz/ru/en.json` kalitlari ARB'ga ko'chiriladi |
| Xatolar | **Sentry** (`sentry_flutter`) | Crash va sekinliklar; shaxsiy ma'lumot filtrlanadi |
| Lint | **very_good_analysis** + `custom_lint` + `riverpod_lint` | Qat'iy statik tahlil |

## 3. Arxitektura

**Feature-first + Clean Architecture.** Har bir funksiya (feature) o'z ichida uch qatlamdan iborat. Bog'liqlik faqat ichkariga qarab yo'naladi: `presentation → domain ← data`.

```
lib/
  main_dev.dart / main_staging.dart / main_prod.dart   # flavor kirish nuqtalari
  app/
    app.dart                 # MaterialApp.router, tema, l10n
    router.dart              # go_router + rolga qarab redirect
    bootstrap.dart           # Sentry, baza, DI, zone'dagi xatolar
  core/
    config/                  # Env (dart-define'dan), feature flag'lar
    network/
      api_client.dart        # dio sozlamalari
      interceptors/          # auth, refresh, idempotency, retry, logging (faqat dev)
      pinning.dart           # sertifikat pinning
    auth/                    # TokenStore (secure storage), Session, AuthRepository
    database/                # drift: AppDatabase, shifrlash, migratsiyalar
    sync/                    # Outbox, SyncEngine, conflict qoidalari
    location/                # LocationService (foreground/background), batch yuborish
    push/                    # FCM token, xabar → deep link
    error/                   # Failure (sealed), xato kodlari → UI matni
    security/                # root/jailbreak belgisi, ekran himoyasi
    l10n/  theme/  widgets/  # umumiy UI komponentlar (design system)
  features/
    auth/                    # login, parolni almashtirish
    catalog/                 # mahsulotlar, kategoriyalar (offline kesh)
    customers/               # mijozlar, qarz, tarix
    orders/                  # yaratish (offline), ro'yxat, tafsilot
    agent_home/              # agent: bugungi natija
    driver/                  # reyslar, manzillar, yetkazish, kassa
    shop_dashboard/          # egasi: buyurtmalar oqimi, statistika
    settings/                # til, profil, chiqish
  generated/                 # API client (qo'lda tahrirlanmaydi)
```

Har bir feature ichida:

```
features/orders/
  domain/        # Order entity, OrderRepository (abstract), CreateOrder use case — sof Dart, Flutter'siz
  data/          # OrderDto, OrderApi (remote), OrderDao (drift), OrderRepositoryImpl
  presentation/  # ekranlar, widget'lar, Riverpod notifier'lar (holat)
```

**Qoidalar:**
- `domain` qatlami `dio`, `drift` va `flutter`'ni import qilmaydi. Buni lint qoidasi bilan majburlaymiz.
- UI hech qachon API'ni to'g'ridan-to'g'ri chaqirmaydi: UI → notifier → use case/repository.
- Xatolar `Failure` (sealed) sifatida qaytadi; istisnolar UI'gacha chiqmaydi.
- Pul faqat `Decimal` (`decimal` paketi) yoki tiyinlarda `int` bilan hisoblanadi, `double` ishlatilmaydi. API pulni string qilib beradi (`COERCE_DECIMAL_TO_STRING`).
- Har bir ekran 4 holatni ko'rsatadi: yuklanmoqda, bo'sh, xato (qayta urinish tugmasi bilan), ma'lumot.

## 4. Offline rejim (agent va haydovchi uchun eng muhim qism)

1. **Kesh.** Katalog, mijozlar va narxlar drift'da saqlanadi va ilova ochilganda hamda har 15 daqiqada fonda yangilanadi. `updated_at` bo'yicha faqat o'zgarganlari yuklanadi (backend'ga `?updated_since=` filtri kerak bo'ladi).
2. **Outbox.** Buyurtma, "topshirdim" va kassa amallari avval lokal `outbox` jadvaliga yoziladi. Har bir yozuvga yaratilgan paytdayoq `Idempotency-Key` (UUIDv4) beriladi.
3. **Sinxronizatsiya.**
   - `SyncEngine` internet paydo bo'lishi bilan ishga tushadi (`connectivity_plus` va haqiqiy `/health/` so'rovi orqali).
   - Outbox navbat bilan, eksponensial kechikish bilan yuboriladi.
   - Backend'dagi idempotency tufayli takroriy yuborish ikki marta buyurtma yaratmaydi.
4. **Ziddiyatlar.**
   - Backend javob bersa (zaxira yetmadi, mijoz bloklangan), yozuv "ko'rib chiqish kerak" holatiga o'tadi va agentga tushunarli sabab bilan ko'rsatiladi. Hech narsa jimgina yo'qolmaydi.
   - Narx serverda qayta hisoblanadi. Ilovadagi summa faqat taxminiy deb ko'rsatiladi.
5. **Ko'rinish.** Ekran tepasida "Offline · 3 ta yuborilmagan" belgisi turadi. Chiqishdan oldin yuborilmagan yozuvlar bo'lsa, ogohlantirish chiqadi.

## 5. Xavfsizlik (OWASP MASVS asosida)

### Autentifikatsiya va sessiya
- Web'dagi cookie usuli mobil ilovaga to'g'ri kelmaydi. Backend'da **alohida mobil endpointlar** qo'shiladi:
  - `POST /auth/mobile/login/` → `{access, refresh}` JSON'da. So'rovda `device_id` (ilova o'rnatilganda yaratilgan UUID) va `device_name` yuboriladi.
  - `POST /auth/mobile/refresh/` → yangi juftlik qaytadi (rotation). **Qayta ishlatilganini aniqlash:** ishlatib bo'lingan refresh token kelsa, shu qurilmadagi butun token oilasi bekor qilinadi. Bu token o'g'irlanganining belgisi.
  - `POST /auth/mobile/logout/`, va web'da "Faol qurilmalar" ro'yxati hamda masofadan chiqarib yuborish.
- **Muddatlar:**
  - access — 15 daqiqa;
  - refresh — 30 kun, faqat shu qurilma uchun (`device_id` bilan bog'langan);
  - 14 kun ishlatilmasa, sessiya tugaydi.
- **Saqlash:**
  - refresh token **faqat** `flutter_secure_storage`'da turadi (iOS'da `first_unlock_this_device`, Android'da EncryptedSharedPreferences/Keystore);
  - access token faqat xotirada turadi;
  - `SharedPreferences`'da hech qanday sir saqlanmaydi.
- **Qo'shimcha qulf (ixtiyoriy):** ilovaga kirishda PIN yoki biometrika (`local_auth`), fonda 5 daqiqadan keyin qayta so'raladi. Bu do'kon egasi uchun majburiy.
- Parol, token va `Authorization` sarlavhasi loglarga, Sentry'ga va analitikaga tushmaydi (`beforeSend` filtri bilan).

### Tarmoq
- Faqat HTTPS: Android'da `usesCleartextTraffic=false` va `network_security_config`, iOS'da ATS. Istisno faqat dev flavor'da `localhost` uchun.
- **Sertifikat pinning** (SPKI hash, kamida ikkita: joriy va zaxira kalit). Pin almashtirish rejasi oldindan yoziladi, aks holda sertifikat yangilanganda ilova ishlamay qoladi.
- Server qaytargan xato matnlari ko'rsatiladi, lekin stack trace va texnik tafsilotlar ko'rsatilmaydi.

### Qurilmadagi ma'lumot
- drift bazasi **SQLCipher** bilan shifrlanadi. Kalit tasodifiy 256 bit va secure storage'da turadi.
- Chiqishda (logout) baza, kesh va fayllar o'chiriladi.
- Narxlar va qarzlar ko'rinadigan ekranlarda ilovalar almashtirgichida ekran yashiriladi: Android'da `FLAG_SECURE`, iOS'da fon rejimida xira qatlam.
- Backup: Android'da `allowBackup=false` (yoki data extraction qoidalari), iOS'da baza fayli iCloud backup'dan chiqariladi.

### Ilova butunligi
- Release build: `--obfuscate --split-debug-info`, Android'da R8/ProGuard.
- Ilovada **hech qanday sir yo'q** (API kalitlari, bot token va hokazo). Faqat ochiq konfiguratsiya, u `--dart-define-from-file` orqali beriladi.
- Root/jailbreak va emulyator belgilari tekshiriladi (`freerasp` yoki `safe_device`): bloklamaydi, lekin ogohlantiradi va serverga signal yuboradi.
- Ixtiyoriy: Play Integrity / App Attest orqali so'rov haqiqiy ilovadan kelayotganini tekshirish (2-bosqich).
- **Majburiy yangilanish:** `GET /app/version/` → `min_supported`. Eski va xavfli versiya ishlashdan to'xtaydi.

### Ruxsatlar
- Joylashuv:
  - faqat agent va haydovchi uchun so'raladi, "nega kerak" ekrani oldindan ko'rsatiladi;
  - Android'da fon joylashuvi faqat ish vaqtida foreground service va doimiy bildirishnoma bilan ishlaydi;
  - iOS'da "Always" ruxsati App Store tekshiruvida asoslab beriladi.
- Kamera faqat chek yoki rasm uchun, kontaktlar o'qilmaydi.

## 6. Backend'ga kerak bo'ladigan o'zgarishlar

| # | O'zgarish | Nega |
|---|---|---|
| B1 | Mobil auth endpointlari, qurilmalar jadvali, refresh qayta ishlatilganini aniqlash | 5-bo'lim |
| B2 | `DeviceToken` (FCM) va push yuborish (Celery) | Yangi buyurtma, reys berildi |
| B3 | `?updated_since=` (katalog, mijozlar, narxlar) | Offline keshni tejamkor yangilash |
| B4 | Lokatsiyalarni bitta so'rovda paket qilib yuborish (`/agents/location/` ga ro'yxat) | Batareya va trafik tejaladi |
| B5 | `GET /app/version/` | Majburiy yangilanish |
| B6 | Audit 1–3-bandlar (private storage, user throttle, tarqatilgan hujumga qarshi) | Ilova API'ni ko'proq yuklaydi |
| B7 | OpenAPI sxemasini CI'da `schema.yml` qilib eksport qilish | Dart client generatsiyasi |

## 7. Sifat va jarayon

- **Testlar:**
  - unit testlar (domain, repository, sync engine) — majburiy, coverage 80%+;
  - widget testlar (asosiy ekranlar);
  - golden testlar (design system);
  - `integration_test` (login → offline buyurtma → sync).
- **Mock'lar:** `mocktail`; API uchun lokal fake server yoki dio adapter.
- **CI (GitHub Actions):**
  - har PR'da: format, analyze, test, build (android/ios), sxema farqini tekshirish;
  - release: Codemagic yoki Fastlane → TestFlight / Play Internal testing.
- **Flavor'lar:** `dev` (localhost), `staging`, `prod`. Har biri alohida bundle ID va ikonka bilan, ular aralashib ketmaydi.
- **Kod qoidalari:**
  - kichik widget'lar;
  - `const` konstruktorlar;
  - `build()` ichida mantiq yo'q;
  - nomlar ingliz tilida, UI matni faqat ARB'dan;
  - har feature uchun README.
- **Kirish imkoniyati:**
  - tugmalar kamida 48 dp;
  - katta shrift rejimida ekran buzilmaydi;
  - haydovchi uchun kontrastli, yorug' quyoshda o'qiladigan rejim.

## 8. Bosqichlar

| Bosqich | Mazmun | Natija |
|---|---|---|
| **0. Tayyorgarlik** | Audit 1–3 tuzatish; backend B1, B5, B7; Flutter skeleti: flavor'lar, DI, router, dio, secure storage, drift+SQLCipher, design system, CI | Login va bo'sh, rolga qarab ochiladigan ekranlar barcha platformada ishlaydi |
| **1. Agent** | Katalog va mijozlar (offline kesh), buyurtma yaratish (outbox + sync), mijoz qarzi, bugungi natija, GPS (B3, B4) | Agent internetsiz kun bo'yi ishlay oladi |
| **2. Haydovchi** | Reyslar, manzillar, xarita va navigatsiyaga o'tish (Yandex/Google Maps deep link), arrive/deliver/fail, pul yozish, kassa topshirish, GPS | Haydovchi web'siz to'liq ishlaydi |
| **3. Do'kon admini** | Push (B2), buyurtmalar oqimi va tasdiqlash, qarzlar va to'lov kiritish, tovar qoldig'i, kunlik statistika, agentlar xaritada | Admin kundalik ishni telefondan qiladi |
| **4. Chiqarish** | Pentest (MASVS L1, ixtiyoriy L2), App Store va Play'ga topshirish, maxfiylik siyosati, joylashuv ruxsati asoslari, beta 2–3 do'konda | Do'konlarda haqiqiy ishlatish |

**Har bosqich oxirida:** testlar yashil, xavfsizlik ro'yxati tekshirilgan, beta foydalanuvchidan fikr olingan.

## 9. Hozir hal qilinishi kerak bo'lgan savollar

1. **Apple Developer** (yiliga $99) va **Google Play Console** ($25, bir marta) akkauntlari kimning nomiga ochiladi: shaxsiy yoki tashkilot? Tashkilot uchun D-U-N-S raqami kerak.
2. **Bundle ID** (masalan, `app.karvon.mobile`) va ilova nomi: "Karvon".
3. **Firebase** loyihasi (push uchun). FCM — Google xizmati; buni maxfiylik siyosatida yozish kerak.
4. **Server domeni va HTTPS.** Sertifikat pinning va staging uchun domen oldindan kerak.
5. **Birinchi versiya** faqat agent va haydovchi uchunmi yoki do'kon egasi ham kiradimi? Tavsiya: avval agent, chunki offline buyurtma eng katta qiymat.
