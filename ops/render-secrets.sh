#!/usr/bin/env bash
set -euo pipefail
umask 077

case "${1:-}" in
  app)
    SECRET=orbit-staging-app
    OUT=/run/orbit/app.env
    KEYS="SECRET_KEY ORBIT_AUTH_SECRET ORBIT_ANONYMIZATION_SECRET GOOGLE_TOKEN_ENCRYPTION_KEY DB_PASSWORD POSTGRES_PASSWORD" ;;
  monitoring)
    SECRET=orbit-staging-monitoring
    OUT=/run/orbit/monitoring.env
    KEYS="GRAFANA_ADMIN_PASSWORD" ;;
  *) echo "usage: render-secrets.sh app|monitoring" >&2; exit 2 ;;
esac

export DIGITALOCEAN_ACCESS_TOKEN="$(cat /etc/orbit/do-token)"
tmp="$(mktemp /run/orbit/.render.XXXXXX)"
trap 'rm -f "$tmp"' EXIT

for k in $KEYS; do
  v="$(doctl secrets get "$SECRET" --region tor1 --key "$k" --raw </dev/null)"
  if [ -z "$v" ]; then echo "missing or empty: $SECRET/$k" >&2; exit 1; fi
  case "$v" in
    *$'\n'*|*'$'*|*'"'*|*"'"*|*' '*) echo "unsupported character in $k" >&2; exit 1 ;;
  esac
  printf '%s=%s\n' "$k" "$v" >> "$tmp"
done
mv "$tmp" "$OUT"
echo "rendered $OUT ($(wc -l < "$OUT") keys)"