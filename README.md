# Savdo SaaS

Multi-tenant sales platform for wholesale/distribution businesses in Uzbekistan.
Spec: [docs/PROMPT.md](docs/PROMPT.md) · Decisions: [docs/DECISIONS.md](docs/DECISIONS.md) · Changelog: [docs/CHANGELOG.md](docs/CHANGELOG.md)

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

## Tests

```bash
cd backend && .venv/bin/pytest -n auto
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
```
