#!/usr/bin/env bash
# Karvon server helper. Run from the repository root on the server:  ./deploy/karvon.sh <command>
set -euo pipefail
cd "$(dirname "$0")/.."

ENV_FILE=.env.prod
COMPOSE=(docker compose -f docker-compose.prod.yml --env-file "$ENV_FILE")

[[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE (copy .env.prod.example and fill it in)"; exit 1; }
chmod 600 "$ENV_FILE"

domain() { grep -E '^DOMAIN=' "$ENV_FILE" | cut -d= -f2-; }

case "${1:-help}" in
  check)      # validate the env file before the first start
    for key in DOMAIN ACME_EMAIL SECRET_KEY JWT_SIGNING_KEY POSTGRES_PASSWORD REDIS_PASSWORD \
               TELEGRAM_BOT_TOKEN TELEGRAM_WEBHOOK_SECRET; do
      value=$(grep -E "^${key}=" "$ENV_FILE" | cut -d= -f2- || true)
      [[ -n "$value" ]] || { echo "EMPTY: $key"; missing=1; }
    done
    for key in PUBLIC_SITE_URL SENTRY_DSN; do   # recommended: the app runs without them
      value=$(grep -E "^${key}=" "$ENV_FILE" | cut -d= -f2- || true)
      [[ -n "$value" ]] || echo "RECOMMENDED: $key is empty (see .env.prod.example)"
    done
    [[ -z "${missing:-}" ]] && echo "OK: required values are set" ;;
  up)         "${COMPOSE[@]}" up -d --build && "${COMPOSE[@]}" ps ;;
  down)       "${COMPOSE[@]}" down ;;
  ps)         "${COMPOSE[@]}" ps ;;
  logs)       "${COMPOSE[@]}" logs -f --tail=200 "${@:2}" ;;
  update)     # pull the latest code and redeploy (migrations run automatically)
    git pull --ff-only && "${COMPOSE[@]}" up -d --build && docker image prune -f ;;
  reload-web) # apply a changed deploy/Caddyfile: it is a single-file mount, and `git pull` replaces the
              # file, so the running container keeps the old copy until it is recreated
    "${COMPOSE[@]}" up -d --force-recreate --no-deps web && "${COMPOSE[@]}" exec web caddy validate --config /etc/caddy/Caddyfile ;;
  superadmin) "${COMPOSE[@]}" exec backend python manage.py createsuperuser ;;
  manage)     "${COMPOSE[@]}" exec backend python manage.py "${@:2}" ;;
  webhook)    "${COMPOSE[@]}" exec backend python manage.py telegram_bot set-webhook "https://$(domain)" ;;
  bot-info)   "${COMPOSE[@]}" exec backend python manage.py telegram_bot info ;;
  backup)     ./deploy/backup.sh ;;
  *)
    echo "usage: $0 {check|up|down|ps|logs [service]|update|reload-web|superadmin|manage <cmd>|webhook|bot-info|backup}" ;;
esac
