# 1-post: "Nasiya daftaringiz yo'qolsa nima bo'ladi?"

**Format:** karusel, 6 ta slayd, 1080×1350 (4:5).
**Maqsad:** ulgurji do'kon egasi muammoni o'zida tanisin va batafsil ma'lumot uchun Direct'ga yoki izohga yozsin.
**Kim uchun:** ulgurji do'kon egalari (oziq-ovqat, xo'jalik mollari, qurilish mollari), agentlar bilan ishlaydiganlar.
**Qachon joylash:** seshanba yoki chorshanba, 20:00–21:30 (do'kon yopilgandan keyin telefon ko'riladi).

## Dizayn

- Fon: to'q ko'k `#05080f`, sarlavhalar oq, urg'u so'zlar to'q sariq `#f59e0b`.
- Har slaydda pastki burchakda kichik Karvon logosi (`marketing/brand/karvon-logo.svg`).
- Shrift: katta va qalin. Bir slaydda ko'pi bilan 12–15 so'z.
- 4–5-slaydlarda dastur ekranining chizilgan namunasi (chek va katalog), haqiqiy mijoz ma'lumoti emas.

## Slaydlar

1. **Ilgak (hook).**
   "Nasiya daftaringiz yo'qolsa, kim sizga qancha qarz — eslay olasizmi?"
   Rasm: yirtilgan, chizilgan qog'oz daftar.

2. **Og'riq.**
   "Ulgurji do'konning 3 ta bosh og'rig'i:
   ❌ Qarzlar daftarda, hisob chalkash
   ❌ Agent qancha buyurtma olgani noma'lum
   ❌ Qaysi mijozga nima yetkazilgani esdan chiqadi"

3. **Yechim.**
   "Karvon — ulgurji do'kon uchun bitta dastur.
   Nasiya, buyurtma, agentlar va yetkazib berish — hammasi bir joyda."

4. **Qanday ishlaydi.** (skrinshot: buyurtma + chek)
   "Buyurtma tushdi → sizga va mijozga Telegram'da chek keladi.
   Mijozning umumiy qarzi chekda avtomatik yoziladi."

5. **Mijoz o'zi buyurtma beradi.** (skrinshot: Mini App katalog)
   "Mijoz Telegram'dan katalogni ochib, o'zi buyurtma beradi.
   Siz faqat yetkazasiz — lokatsiya bilan."

6. **Chaqiruv (CTA).**
   "Qanday ishlashini bilmoqchimisiz? Batafsil tushuntirib beramiz.
   Direct'ga yozing yoki izohga "MA'LUMOT" deb yozing"

## Izoh (caption)

```
Nasiya daftari yo'qolsa — pul ham yo'qoladi. 📒💸

Karvon ulgurji do'konlar uchun:
✅ Nasiya va qarzlar avtomatik hisoblanadi
✅ Har buyurtmaga Telegram'da chek (sizga ham, mijozga ham)
✅ Agentlar qancha sotgani va kim nimani yetkazgani ko'rinib turadi
✅ Mijoz Telegram'dan o'zi buyurtma beradi

Qanday ishlashini batafsil tushuntirib beramiz 👇
Direct'ga yozing yoki izohga "MA'LUMOT" deb yozing.

#ulgurji #optom #dokon #biznes #nasiya #savdo #toshkent #uzbekistan #tadbirkor #crm #karvon
```

## Joylashdan keyin (birinchi 1 soat)

- Har bir izohga 15 daqiqa ichida javob bering. "MA'LUMOT" yozganlarga Direct'da salomlashib, qanday ishlashini qisqa tushuntiring va qo'ng'iroq yoki uchrashuv taklif qiling.
- Postni Story'ga ulashing va unga "Savol" stikerini qo'ying: "Nasiyani hozir qanday yuritasiz?"
- Postni 5–10 ta tanish do'kon egasiga shaxsan yuboring. Spam emas, shaxsiy xabar.

## O'lchov (7 kundan keyin)

| Ko'rsatkich | Maqsad |
|---|---|
| Qamrov (reach) | 500+ |
| Saqlashlar | 10+ |
| "MA'LUMOT" izohlari yoki Direct | 3+ |
| Qo'ng'iroq yoki uchrashuvga kelishilganlar | 1+ |

## Tayyorlash uchun kerak

- [x] Profil: ism, bio, logo. Link qo'yilmaydi, server tayyor bo'lgunicha.
- [x] 6 ta slayd rasmi (1080×1350): `marketing/posts/01/slide-1.png` … `slide-6.png`. Qayta chizish: `backend/.venv/bin/python marketing/posts/render_01.py`. Rasmdagi raqam va nomlar namuna uchun, haqiqiy mijozlar emas.
- [ ] Server hali yo'q: postda bot va demo havolasi berilmaydi. Server tayyor bo'lgach, keyingi postlarda "Bepul sinab ko'ring" chaqiruvi qo'shiladi.
