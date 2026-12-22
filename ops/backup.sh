#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /opt/orbit
mkdir -p backups/nightly

ts=$(date -u +%Y%m%dT%H%M%SZ)
tag=$(cat .current_tag 2>/dev/null || echo unknown)
f="backups/nightly/nightly-${ts}-${tag}.dump"

docker exec orbit-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$f.tmp"

# the archive must be readable by pg_restore, otherwise treat the backup as failed
docker exec -i orbit-db-1 pg_restore -l < "$f.tmp" > /dev/null

mv "$f.tmp" "$f"

# keep the newest 14 nightly dumps
ls -1t backups/nightly/*.dump | tail -n +15 | xargs -r rm --

echo "$(date -u +%FT%TZ) backup ok: $f ($(du -h "$f" | cut -f1))"