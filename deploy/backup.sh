#!/usr/bin/env bash
# Daily backup: PostgreSQL dump + receipts/imports + product images, kept for $KEEP_DAYS days.
# Cron (as root):  15 3 * * *  /opt/karvon/deploy/backup.sh >> /var/log/karvon-backup.log 2>&1
# Copy /var/backups/karvon to ANOTHER machine or storage as well: a backup on the same disk is not a backup.
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR=${BACKUP_DIR:-/var/backups/karvon}
KEEP_DAYS=${KEEP_DAYS:-14}
STAMP=$(date +%Y%m%d-%H%M%S)
COMPOSE=(docker compose -f docker-compose.prod.yml --env-file .env.prod)

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
umask 077

# Database (custom format: restore with pg_restore, see docs/DEPLOY.md)
"${COMPOSE[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$BACKUP_DIR/db-$STAMP.dump"

# Files: private (receipts, imports) and public (product images)
"${COMPOSE[@]}" exec -T backend tar -C /app -czf - private_media media > "$BACKUP_DIR/files-$STAMP.tar.gz"

find "$BACKUP_DIR" -type f -mtime +"$KEEP_DAYS" -delete
echo "$(date -Is) backup ok: $BACKUP_DIR/db-$STAMP.dump, files-$STAMP.tar.gz"
