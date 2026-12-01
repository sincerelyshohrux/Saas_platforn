# Karvon'ni serverga joylash

Bitta server, Docker Compose. Tarkibi:
- **web** — Caddy: avtomatik HTTPS, React build, `/api` va `/ws` uchun proksi;
- **backend** — Django ASGI (gunicorn + uvicorn);
- **worker** va **beat** — Celery;
- **db** — PostgreSQL 16;
- **redis**.

Telegram bot alohida jarayon emas: u webhook orqali backend ichida ishlaydi.

```
Internet ──443──▶ web (Caddy) ──▶ /api, /ws ──▶ backend ──▶ db, redis
                       │                          worker, beat ──▶ db, redis
                       └─ /media/products/ (faqat o'qish)
```

## 1. Kerakli narsalar

- **Server:** Ubuntu 24.04, kamida 2 vCPU, 4 GB RAM, 40 GB SSD. O'zbekistondagi mijozlar uchun yaqin joylashgan data-markaz tanlang.
- **Domen** (masalan, `karvon.uz`). Uning DNS **A** yozuvi serverning IP manziliga qaratilgan bo'lishi kerak.
- **GitHub repozitoriyasi.** Kodni o'zingiz push qilasiz.
- **Telegram bot uchun yangi token.** Eski token oshkor bo'lgan, shuning uchun 4-qadamga qarang.

## 2. Serverni tayyorlash (bir marta)

```bash
ssh root@SERVER_IP
```

```bash
apt update && apt upgrade -y && apt install -y git ufw fail2ban unattended-upgrades
```

```bash
curl -fsSL https://get.docker.com | sh
```

Firewall: faqat SSH, HTTP va HTTPS ochiq. PostgreSQL va Redis tashqariga ochilmaydi.

```bash
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable
```

**SSH xavfsizligi.** Avval o'z SSH kalitingizni qo'shing (`ssh-copy-id`). Keyin `/etc/ssh/sshd_config` faylida quyidagilarni o'rnating va `systemctl restart ssh` qiling:
- `PasswordAuthentication no`
- `PermitRootLogin prohibit-password`

## 3. Kodni yuklab olish va sozlash

```bash
git clone https://github.com/<siz>/<repo>.git /opt/karvon
```

```bash
cd /opt/karvon && cp .env.prod.example .env.prod && nano .env.prod
```

`.env.prod` ichida:
- `DOMAIN`, `ACME_EMAIL`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` va `TELEGRAM_MINIAPP_URL`ga o'z domeningizni yozing.
- Har bir sir (`SECRET_KEY`, `JWT_SIGNING_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `TELEGRAM_WEBHOOK_SECRET`) uchun alohida qiymat yarating:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Bo'sh qolgan majburiy qiymat yo'qligini tekshiring:

```bash
./deploy/karvon.sh check
```

## 4. Telegram bot tokeni

1. @BotFather → `/mybots` → @UzKarvon_bot → **API Token → Revoke current token**. Eski token shu zahoti ishlamay qoladi.
2. Yangi tokenni faqat serverdagi `.env.prod` faylidagi `TELEGRAM_BOT_TOKEN`ga yozing. Uni chatga, GitHub'ga yoki skrinshotga qo'ymang.
3. Kompyuteringizdagi `backend/.env`ga ham yangi tokenni yozing, yoki u yerda alohida test bot ishlating.

## 5. Ishga tushirish

```bash
./deploy/karvon.sh up
```

Birinchi ishga tushirish 3–6 daqiqa davom etadi (image'lar yig'iladi). Bu vaqtda:
- `migrate` xizmati bazani yaratadi;
- Caddy Let's Encrypt sertifikatini oladi (DNS to'g'ri bo'lishi shart).

Holatni tekshirish:

```bash
./deploy/karvon.sh ps
```

```bash
curl -s https://DOMAIN/api/v1/health/
```

Javob `{"status":"ok","db":true,"cache":true}` bo'lishi kerak.

Platforma egasini (super admin) yarating:

```bash
./deploy/karvon.sh superadmin
```

Telegram webhook'ni ulang:

```bash
./deploy/karvon.sh webhook
```

```bash
./deploy/karvon.sh bot-info
```

`https://DOMAIN/login` sahifasiga kiring va "Do'konlar" bo'limida do'kon yarating.

## 6. Zaxira nusxa (backup)

Har kuni soat 03:15 da baza va fayllar `/var/backups/karvon` papkasiga saqlanadi. Har biri 14 kun turadi.

```bash
(crontab -l 2>/dev/null; echo "15 3 * * * /opt/karvon/deploy/backup.sh >> /var/log/karvon-backup.log 2>&1") | crontab -
```

**Muhim:** nusxalarni boshqa joyga ham ko'chiring (boshqa server, S3, Google Drive va hokazo). Server diski buzilsa, uning ustidagi zaxira ham yo'qoladi.

**Tiklash** (avval sinov serverida mashq qilib ko'ring):

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < /var/backups/karvon/db-YYYYMMDD-HHMMSS.dump
```

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T backend tar -C /app -xzf - < /var/backups/karvon/files-YYYYMMDD-HHMMSS.tar.gz
```

## 7. Yangilash

Kompyuteringizdan GitHub'ga push qilganingizdan keyin serverda:

```bash
cd /opt/karvon && ./deploy/karvon.sh update
```

Bu buyruq `git pull` qiladi, image'larni qayta yig'adi, migratsiyalarni ishga tushiradi va konteynerlarni almashtiradi. Agar CHANGELOG'da "re-run `telegram_bot set-webhook`" deb yozilgan bo'lsa, `./deploy/karvon.sh webhook` buyrug'ini ham bajaring.

`deploy/Caddyfile` o'zgargan bo'lsa (CHANGELOG'da yoziladi), Caddy yangi faylni o'qishi uchun:

```bash
./deploy/karvon.sh reload-web
```

## 7a. Xatolarni kuzatish (Sentry)

1. sentry.io'da bepul hisob oching va **Django** turidagi loyiha yarating.
2. Loyiha sozlamalaridagi **DSN**ni serverdagi `.env.prod` faylidagi `SENTRY_DSN=` ga yozing.
3. `./deploy/karvon.sh update` (yoki faqat `up`) qiling.

Shundan keyin backend va Celery'dagi har bir xato emailingizga keladi. Shaxsiy ma'lumot yuborilmaydi: IP, cookie va parollar Sentry'ga tushmaydi (`backend/config/sentry.py`). `SENTRY_DSN` bo'sh bo'lsa, hech narsa yuborilmaydi.

## 8. Kundalik ishlar

| Vazifa | Buyruq |
|---|---|
| Loglar (hammasi / bitta xizmat) | `./deploy/karvon.sh logs` / `./deploy/karvon.sh logs backend` |
| Django buyrug'i | `./deploy/karvon.sh manage <buyruq>` |
| To'xtatish | `./deploy/karvon.sh down` (ma'lumotlar volume'larda saqlanib qoladi) |
| Disk joyi | `docker system df` |

## 9. Xavfsizlik: nima qayerda

- **Ochiq portlar:** faqat 80 va 443 (Caddy). PostgreSQL va Redis faqat Docker ichki tarmog'ida, Redis paroli bilan.
- **HTTPS:**
  - HSTS (preload) yoqilgan.
  - Dashboard uchun CSP: faqat o'z domenidan skript; iframe ichida ochib bo'lmaydi.
  - Mini App uchun alohida CSP: `telegram.org` skripti, faqat Telegram iframe ichida ochiladi.
- **Fayllar:**
  - `/media/products/` — faqat mahsulot rasmlari, hammaga ochiq.
  - To'lov cheklari va import fayllari `private_media` volume'ida turadi. Bu volume web konteynerga umuman ulanmagan; fayllar faqat ruxsat tekshirilgandan keyin API orqali beriladi.
- **Sirlar:**
  - Faqat `.env.prod`da (fayl huquqi `600`, git'da yo'q).
  - Server zaif `SECRET_KEY`/`JWT_SIGNING_KEY` bilan ishga tushmaydi.
- **Limitlar:**
  - Login: IP bo'yicha 20/daqiqa. Bitta (login, IP) juftligi 5 marta xato kiritsa, 15 daqiqaga bloklanadi.
  - Ko'p IP'dan bitta login'ga hujum bo'lsa, notanish IP'lar 30 soniya kutadi.
  - Kirgan foydalanuvchi uchun 300/daqiqa va 6000/soat.
- **Avtomatik tekshiruv:** GitHub Actions (`.github/workflows/ci.yml`) har push'da quyidagilarni bajaradi:
  - backend testlari, lint va migratsiyalar tekshiruvi;
  - `check --deploy`;
  - `pip-audit` va `npm audit`;
  - frontend build;
  - Docker image'lar va Caddyfile tekshiruvi.

## 10. Muammo bo'lsa

| Belgisi | Sabab va yechim |
|---|---|
| Sertifikat olinmayapti | DNS A yozuvi serverga qaramayapti yoki 80/443 port yopiq. `./deploy/karvon.sh logs web` |
| `backend` "unhealthy" | `./deploy/karvon.sh logs backend`. Ko'pincha `.env.prod`da xato bo'ladi (masalan, `ALLOWED_HOSTS`da `localhost` yo'q yoki sir juda qisqa). |
| Login'da 400 "Bad Request" | `ALLOWED_HOSTS`da domen yo'q. |
| Bot javob bermayapti | `./deploy/karvon.sh bot-info`: webhook URL va oxirgi xato. Token yangilangan bo'lsa, `./deploy/karvon.sh webhook`. |
| Dashboard'da jonli buyurtmalar kelmayapti | WebSocket `/ws/shop/`: `./deploy/karvon.sh logs backend`; brauzer konsolini tekshiring. |
