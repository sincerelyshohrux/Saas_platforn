# Karvon

Multi-tenant sales platform for wholesale/distribution businesses in Uzbekistan.
Spec: [docs/PROMPT.md](docs/PROMPT.md) · Deploy: [docs/DEPLOY.md](docs/DEPLOY.md) · Security: [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) · Decisions: [docs/DECISIONS.md](docs/DECISIONS.md) · Changelog: [docs/CHANGELOG.md](docs/CHANGELOG.md)

```
backend/   Django 5.2 + DRF + PostgreSQL + Redis + Celery
frontend/  React 19 + TypeScript + Vite + Tailwind
docs/      spec, decisions, changelog
```

## Run locally without Docker

Requirements: Python 3.12+, Node 22+, PostgreSQL 15+ on 5432, Redis on 6379.

Backend (port 8000):

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements/dev.txt
cp .env.example .env          # set POSTGRES_USER/PASSWORD if your Postgres needs them
createdb saas_platf
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 8000
```

Frontend (port 5173, proxies `/api` to the backend):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (always this origin in dev; the refresh cookie depends on it).

Create the platform owner (super admin) once:

```bash
cd backend && .venv/bin/python manage.py createsuperuser
```

Then sign in at http://localhost:5173/login and create shops under "Do'konlar".

## Run infra with Docker

```bash
docker compose up -d db redis minio
```

Postgres is then on host port 5433 and Redis on 6380: set `POSTGRES_PORT=5433`, `POSTGRES_USER=saas`,
`POSTGRES_PASSWORD=saas`, `REDIS_URL=redis://localhost:6380/0` in `backend/.env`.

## Telegram bot and Mini App (local)

1. In `backend/.env` set `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET` (any long random string). Never commit the token.
2. Telegram opens Mini Apps only over HTTPS. Start a tunnel to Vite: `ngrok http 5173`, then set `TELEGRAM_MINIAPP_URL=https://<your-ngrok-domain>/tma.html` in `backend/.env` and restart `runserver`.
3. Run the bot without a public webhook: `cd backend && .venv/bin/python manage.py telegram_bot poll` (Ctrl+C to stop). `telegram_bot info` checks the token.
4. Staff: Settings → "Telegram bot" → open the link → Start. Customers: customer page → "Invite to Telegram" → send the link or QR; the customer taps Start and gets the "Open shop" button.

Production: `manage.py telegram_bot set-webhook https://<api-domain>` once (Celery worker and Redis must be running for messages and realtime).

## Tests

```bash
cd backend && .venv/bin/pytest -n auto
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
```
