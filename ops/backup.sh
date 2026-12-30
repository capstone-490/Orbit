#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "${ORBIT_DIR:-/opt/orbit}"
 
label="${1:-nightly}"
tag="${2:-$(cat .current_tag 2>/dev/null || echo unknown)}"
keep="${3:-14}"
 
[[ "$label" =~ ^[a-z0-9-]+$ ]]      || { echo "bad label: use a-z, 0-9 and -" >&2; exit 2; }
[[ "$tag" =~ ^[A-Za-z0-9._-]+$ ]]   || { echo "bad tag" >&2; exit 2; }
[[ "$keep" =~ ^[0-9]+$ ]] && [ "$keep" -ge 1 ] || { echo "bad keep: use a number >= 1" >&2; exit 2; }
 
dir="backups/$label"
mkdir -p "$dir"
f="$dir/$label-$(date -u +%Y%m%dT%H%M%SZ)-$tag.dump"
trap 'rm -f "$f.tmp"' EXIT
 
docker exec orbit-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' </dev/null > "$f.tmp"
 
# the archive must be readable by pg_restore, otherwise treat the backup as failed
docker exec -i orbit-db-1 pg_restore -l < "$f.tmp" > /dev/null
 
mv "$f.tmp" "$f"
 
# keep the newest $keep of this label
ls -1t "$dir"/*.dump | tail -n +"$((keep + 1))" | xargs -r rm --
 
echo "$(date -u +%FT%TZ) backup ok: $f ($(du -h "$f" | cut -f1))"