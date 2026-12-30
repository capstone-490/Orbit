set -euo pipefail
umask 077
 
case "${1:-}" in
  app)
    SECRET=orbit-staging-app
    OUT=/run/orbit/app.env
    REQUIRED="ENVIRONMENT PUBLIC_HOST BACKEND_URL FRONTEND_URL CORS_ORIGINS VITE_API_URL DB_NAME DB_USER POSTGRES_USER SECRET_KEY ORBIT_AUTH_SECRET ORBIT_ANONYMIZATION_SECRET GOOGLE_TOKEN_ENCRYPTION_KEY DB_PASSWORD POSTGRES_PASSWORD" ;;
  monitoring)
    SECRET=orbit-staging-monitoring
    OUT=/run/orbit/monitoring.env
    REQUIRED="GRAFANA_ADMIN_PASSWORD" ;;
  *) echo "usage: render-secrets.sh app|monitoring" >&2; exit 2 ;;
esac
 
if [ ! -d /run/orbit ] || [ ! -w /run/orbit ]; then
  echo "/run/orbit is missing or not writable. Create it with:" >&2
  echo "  sudo systemd-tmpfiles --create /etc/tmpfiles.d/orbit.conf" >&2
  exit 1
fi
 
export DIGITALOCEAN_ACCESS_TOKEN="$(cat /etc/orbit/do-token)"
tmp="$(mktemp /run/orbit/.render.XXXXXX)"
trap 'rm -f "$tmp"' EXIT
 
# --kvs prints the whole secret as KEY=VALUE lines
doctl secrets get "$SECRET" --region tor1 --kvs </dev/null > "$tmp"
 
# Every non-blank line must be KEY=VALUE. A '$' would be expanded by Compose.
# Messages name the line number only, never the value.
n=0
while IFS= read -r line || [ -n "$line" ]; do
  n=$((n + 1))
  case "$line" in ''|'#'*) continue ;; esac
  if ! printf '%s' "$line" | grep -Eq '^[A-Za-z_][A-Za-z0-9_]*='; then
    echo "$SECRET: line $n is not KEY=VALUE" >&2; exit 1
  fi
  case "$line" in
    *'$'*) echo "$SECRET: line $n contains a dollar sign, which Compose would expand" >&2; exit 1 ;;
  esac
done < "$tmp"
 
# Fail fast if anything the stack needs is missing or empty
for k in $REQUIRED; do
  v="$(grep -m1 "^$k=" "$tmp" | cut -d= -f2- || true)"
  if [ -z "$v" ] || [ "$v" = '""' ] || [ "$v" = "''" ]; then
    echo "$SECRET: missing or empty $k" >&2; exit 1
  fi
done
 
# Safety net: this script only ever renders staging
if [ "$1" = app ]; then
  envv="$(grep -m1 '^ENVIRONMENT=' "$tmp" | cut -d= -f2- | tr -d "\"'")"
  if [ "$envv" != staging ]; then
    echo "$SECRET: ENVIRONMENT must be 'staging' (got '$envv')" >&2; exit 1
  fi
fi
 
mv "$tmp" "$OUT"
echo "rendered $OUT ($(grep -c '=' "$OUT") variables)"