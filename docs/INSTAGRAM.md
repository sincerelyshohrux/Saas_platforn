# Instagram avtomatlashtirish (@karvon_tech)

Postga kimdir **kalit so'z** yozsa ("BOT", "CRM", "NASIYA", "KARVON", "SAYT"), tizim quyidagilarni o'zi qiladi:

1. **Lid ochadi.** "Arizalar"ga Instagram manbasi, @username va izoh matni bilan yangi lid tushadi. Sizga Telegram'da xabar keladi.
2. **Direct'ga xabar yuboradi.** Shaxsiy javobda (Instagram "private reply") ariza formasi havolasi va 2 ta savol bo'ladi.
3. **Izohga javob yozadi.** Ostiga "Rahmat! Direct'ga yozdik 📩" kabi qisqa javob qoldiradi. 3 xil matn navbatma-navbat ishlatiladi.

Har dushanba soat 09:00 da Telegram'ga **haftalik hisobot** ham keladi: yangi arizalar soni va manbalari, "mijoz bo'ldi" soni, obunachilar o'sishi va kalit so'zli izohlar.

Bundan tashqari, **Postlar** sahifasida Reels'ni oldindan yuklab, vaqtini belgilab qo'yish mumkin. Tasdiqlangan post o'z vaqtida avtomatik joylanadi (pastdagi "Rejalashtirilgan postlar" bo'limi).

Hammasi Meta'ning **rasmiy API**'si orqali ishlaydi: parol, brauzer boti yoki "follow/unfollow" ishlatilmaydi. Sozlamalar bo'sh bo'lsa, hech narsa ishlamaydi (webhook 404 qaytaradi).

## Qoidalar
- **Meta cheklovi:** har bir izohga Direct'ga faqat **bitta** xabar yuborish mumkin, izoh yozilganidan keyin **7 kun ichida**.
- **Takroriy izoh:** bir odam bir hafta ichida yana kalit so'z yozsa, izoh yoziladi, lekin qayta javob berilmaydi.
- **Qaysi izohlarga javob berilmaydi:**
  - o'zimizning izohlarimiz;
  - boshqa izohlarga yozilgan javoblar (thread ichidagi);
  - kalit so'zi yo'q izohlar.
- **Kalit so'z** butun so'z sifatida qidiriladi, katta-kichik harf farqi yo'q: "bot kerak!" mos keladi, "robot" mos kelmaydi.
- **Matnlarni o'zgartirish:** Direct va izohga javob matnlari [`backend/apps/instagram/services.py`](../backend/apps/instagram/services.py) faylida (`DM_TEXT`, `PUBLIC_REPLIES`).

## Ulash (bir marta, o'zingiz qilasiz)

1. **Instagram hisobi professional bo'lsin.** Instagram ilovasida: Sozlamalar → Hisob turi → **Professional** (Biznes yoki Kreator).
2. **Direct'ga ruxsat bering.** Instagram ilovasida: Sozlamalar → Xabarlar → **Ulangan vositalar** → ruxsat berish yoqilgan bo'lsin.
3. **Meta ilovasini yarating.** [developers.facebook.com](https://developers.facebook.com) → My Apps → Create app → turi **Business**.
4. **Instagram mahsulotini qo'shing.** Ilova ichida: Add product → **Instagram** → **API setup with Instagram login**.
5. **@karvon_tech'ni ulab, token oling.** Generate access token bo'limida hisobni ulang. Ruxsatlar:
   - `instagram_business_basic`
   - `instagram_business_manage_comments`
   - `instagram_business_manage_messages`
   - `instagram_business_content_publish` (rejalashtirilgan postlar uchun)

   Chiqqan **token** va **Instagram account ID**'ni saqlab qo'ying.
6. **App secret'ni oling.** App settings → Basic (yoki Instagram → API setup) → **Instagram app secret**.
7. **Tasdiqlash so'zini yarating.** Terminalda:
   ```bash
   openssl rand -hex 16
   ```
8. **Serverdagi `.env` faylini to'ldiring:**
   ```
   INSTAGRAM_ACCOUNT_ID=<5-qadamdagi ID>
   INSTAGRAM_ACCESS_TOKEN=<5-qadamdagi token>
   INSTAGRAM_APP_SECRET=<6-qadamdagi secret>
   INSTAGRAM_VERIFY_TOKEN=<7-qadamdagi so'z>
   PUBLIC_SITE_URL=https://<saytingiz>
   ```
   Keyin backend, Celery worker va Celery beat'ni qayta ishga tushiring.
9. **Webhook'ni ulang.** Meta'da: Instagram → Webhooks:
   - Callback URL: `https://<saytingiz>/api/v1/instagram/webhook/`
   - Verify token: 7-qadamdagi so'z.
   - **Verify and save** tugmasini bosing, keyin **comments** maydoniga obuna bo'ling.
10. **Tekshiring.** Boshqa Instagram hisobidan postingizga `BOT` deb yozing. Bir necha soniyada:
    - o'sha hisobga Direct keladi;
    - izoh ostida javob paydo bo'ladi;
    - "Arizalar"da yangi lid ko'rinadi;
    - Telegram'ingizga xabar keladi.

**Muhim:** Meta ilovasi Live rejimga o'tmaguncha (App Review va Business verification) avtomatika faqat ilovaga "tester" qilib qo'shilgan hisoblar uchun ishlaydi. Begona odamlarning izohlariga javob berish uchun App Review'dan o'tish kerak, bu bir necha kun oladi.

## Token
- **Muddati:** uzoq muddatli token 60 kun yashaydi.
- **Yangilanishi:** tizim uni har yakshanba soat 04:00 da o'zi yangilab, bazada saqlaydi.
- **Qayta ulash:** token baribir eskirsa (masalan, parolni almashtirsangiz), 5-qadamni qaytarib, yangi tokenni `.env`'ga yozing.

## Rejalashtirilgan postlar

Super admin → **Postlar** (`/admin/posts`).

1. **Yangi post.** Kontent fabrikasi yaratgan `post.json` faylini tanlasangiz, sarlavha, matn va AI belgisi o'zi to'ladi. Keyin video (MP4/MOV, 9:16, 100 MB gacha) va ixtiyoriy muqovani (JPEG/PNG) tanlang.
2. **Vaqt.** Toshkent vaqti bilan, kamida 10 daqiqa keyin. Standart taklif: ertaga 19:00.
3. **Qoralama.** Post qoralama bo'lib saqlanadi: matn, vaqt va AI belgisini o'zgartirish mumkin.
4. **Tasdiqlash.** "Tasdiqlash" tugmasi qachon joylanishini va AI belgisi qo'yilishi yoki qo'yilmasligini yana bir bor ko'rsatadi. **Tasdiqlanmagan post hech qachon joylanmaydi.**
5. **Joylash.** Celery har 2 daqiqada vaqti kelgan postlarni tekshiradi va ularni joylaydi:
   - Meta videoni yuklab oladi va tayyorlaydi (odatda 1–3 daqiqa);
   - post joylanadi, sahifada "Instagram'da ochish" havolasi paydo bo'ladi;
   - Telegram'ingizga natija keladi: "joylandi" yoki xato sababi.

### Qoidalar
- **Kuniga 1 ta post** (Toshkent kuni). O'sha kunga ikkinchi postni tasdiqlab bo'lmaydi.
- **AI belgisi.** Ovoz yoki tasvir sun'iy intellekt bilan yaratilgan bo'lsa, belgi yoqiq qoladi. Instagram post ostida "AI info" ko'rsatadi (`is_ai_generated`).
- **Bekor qilish.** Tasdiqlangan postni vaqti kelguncha bekor qilish mumkin. Joylanayotgan yoki joylangan postni bekor qilib bo'lmaydi: uni Instagram ilovasining o'zida o'chirasiz.
- **Xato bo'lsa.** Post "Xato" holatiga o'tadi va sababi yoziladi (masalan, Meta videoni qabul qilmadi yoki 1 soatda tayyorlamadi). Tuzatib, yangi post sifatida yuklang.

### Video qanday uzatiladi
- **Saqlash.** Video va muqova yopiq papkada (`PRIVATE_MEDIA_ROOT`) turadi, ochiq `/media/` orqali berilmaydi.
- **Imzoli havola.** Meta ularni 6 soat amal qiladigan imzoli havoladan yuklab oladi: `/api/v1/instagram/media/<token>/`.
- **Sayt manzili.** Havola `PUBLIC_SITE_URL` dan yasaladi. Bu sozlama bo'sh bo'lsa, postni tasdiqlab bo'lmaydi.
- **Yuklash chegarasi.** Caddy faqat post yuklash manzili uchun 105 MB gacha so'rovga ruxsat beradi (qolgan API uchun 12 MB). Django chegarasi: `INSTAGRAM_VIDEO_MAX_BYTES` (standart 100 MB).
