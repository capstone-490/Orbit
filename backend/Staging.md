Above 50% AI-generated

# Staging environment

A DigitalOcean Droplet in Toronto (TOR1) running the docker images from main. Every merge to `main` builds the backend and frontend images, deploys them, runs database migrations, and smoke-tests

- **URL:** https://staging.orbit-project.online
- **Host:** DigitalOcean Droplet , region TOR1, Docker on Ubuntu
- **Images:** `ghcr.io/capstone-490/orbit-backend` and `ghcr.io/capstone-490/orbit-frontend`, tagged with the full commit SHA
- **Compose file on the server:** `/opt/orbit/compose.server-staging.yml`


## 1. How it works

```
merge to main
   |
   v
GitHub Actions: staging-test.yml
   1. build        -> backend + frontend images pushed to GHCR
   2. deploy       -> SSH to the Droplet, back up DB, migrate, swap containers
   3. smoke-test   -> GET https://staging.orbit-project.online/health must return {"status":"ok"}
```

On the Droplet, Docker Compose runs four services: `db`, `migration`, `backend`, `frontend`

## 2. One-time server setup

### Droplet

- Region **Toronto (TOR1)**, image **Docker on Ubuntu** (Solutions), at least 1 GB RAM, SSH key authentication only.

### Cloud Firewall

Attach a DigitalOcean Cloud Firewall with inbound TCP **22, 80, 443** only.

### DNS

Create an **A record** for `staging` pointing to the Droplet IP.

### Deploy user and folders

As root, once:

```bash
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
mkdir -p /home/deploy/.ssh
cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh
chmod 700 /home/deploy/.ssh && chmod 600 /home/deploy/.ssh/authorized_keys

mkdir -p /opt/orbit/certs /opt/orbit/certbot_www /opt/orbit/backups
chown -R deploy:deploy /opt/orbit
chmod 700 /opt/orbit/backups
```


### HTTPS certificate (Let's Encrypt)

nginx in the frontend container terminates TLS and expects `/opt/orbit/certs/fullchain.pem` and `privkey.pem`. nginx will not start without them, so the first certificate is requested in standalone mode, before the stack exists:

```bash
sudo apt update && sudo apt install -y certbot
sudo certbot certonly --standalone -d staging.orbit-project.online --dry-run
sudo certbot certonly --standalone -d staging.orbit-project.online -m <your-email> --agree-tos
```

Create the deploy hook `/etc/letsencrypt/renewal-hooks/deploy/orbit-copy-certs.sh`. It copies the real certificate files (not symlinks) into `/opt/orbit/certs` and reloads nginx after every issue or renewal:

```bash
#!/bin/sh
set -eu
DOMAIN=staging.orbit-project.online
DEST=/opt/orbit/certs

cp -L /etc/letsencrypt/live/$DOMAIN/fullchain.pem $DEST/fullchain.pem
cp -L /etc/letsencrypt/live/$DOMAIN/privkey.pem   $DEST/privkey.pem
chown 101:101 $DEST/*.pem
chmod 600 $DEST/privkey.pem

CID=$(docker ps -q \
  --filter label=com.docker.compose.project=orbit \
  --filter label=com.docker.compose.service=frontend)
[ -z "$CID" ] || docker exec "$CID" nginx -s reload
```

```bash
sudo chmod +x /etc/letsencrypt/renewal-hooks/deploy/orbit-copy-certs.sh
sudo /etc/letsencrypt/renewal-hooks/deploy/orbit-copy-certs.sh
```

UID 101 is the `nginx` user in the `nginx-unprivileged` image.

**After the first successful deploy**, switch renewals from standalone to webroot.

```bash
sudo certbot reconfigure --cert-name staging.orbit-project.online --authenticator webroot --webroot-path /opt/orbit/certbot_www
sudo certbot renew --dry-run
systemctl list-timers | grep certbot
```

### Server `.env`

Create `/opt/orbit/.env` with mode `600`.

| Key | Notes |
|---|---|
| `ENVIRONMENT` | `staging` |
| `COOKIE_SECURE` | `true` |
| `DEBUG`, `ENABLE_DEBUG_ROUTES` | `false` |
| `METRICS_ENABLED`| `true` |
| `LOG_LEVEL` | `INFO` |
| `LOG_FULL_STACK` | `false` |
| `FRONTEND_URL`, `BACKEND_URL` | `https://staging.orbit-project.online` |
| `PUBLIC_HOST` | `staging.orbit-project.online` |
| `CORS_ORIGINS` | `["https://staging.orbit-project.online"]` |
| `VITE_API_URL` | `https://staging.orbit-project.online/api/v2` |
| `SECRET_KEY`, `ORBIT_AUTH_SECRET`, `ORBIT_ANONYMIZATION_SECRET` | `openssl rand -hex 64` |
| `GOOGLE_TOKEN_ENCRYPTION_KEY` | <openssl rand -base64 32 | tr '+/' '-_'> |
| `DB_HOST`, `DB_PORT`, `DB_DRIVER` | `db`, `5432`, `postgresql+psycopg` |
| `DB_NAME` | `orbit` |
| `DB_USER` | `orbit_app` |
| `DB_PASSWORD`, `POSTGRES_PASSWORD` | `openssl rand -hex 64` |
| `POSTGRES_USER` | `orbit_admin` |
| `DB_POOL_SIZE` | `10` |
| `DB_MAX_OVERFLOW` | `20` |

## 3. GitHub configuration

### GHCR pull token (on the server)

1. Create a **classic** personal access token with only the `read:packages` scope.
2. On the Droplet: `echo '<TOKEN>' | docker login ghcr.io -u <github-username> --password-stdin`

The credential is stored in `/home/deploy/.docker/config.json`.

### CI SSH key

Generate a dedicated key, used only for this deploy:

```
ssh-keygen -t ed25519 -f orbit-staging-deploy -C "github-actions-staging"
```

Append the `.pub` line to `/home/deploy/.ssh/authorized_keys`, store the private key as a GitHub secret (below), then delete the local copy.

### Environment secrets

Settings, Environments, `staging`:

| Secret | Value |
|---|---|
| `STAGING_HOST` | `staging.orbit-project.online` |
| `STAGING_USER` | `deploy` |
| `STAGING_SSH_KEY` | Full private key, including the BEGIN and END lines |
| `STAGING_KNOWN_HOSTS` | `staging.orbit-project.online ssh-ed25519 AAAA...` (from `/etc/ssh/ssh_host_ed25519_key.pub` on the Droplet, with the hostname prepended) |

## 4. Rollback

### 4.1 Roll back the application (images only)

Use this when a deploy is bad but the database is fine, which covers most cases.

1. Find the SHA to return to. The server records the last two deploys:
   ```bash
   cat /opt/orbit/.current_tag /opt/orbit/.previous_tag
   ```
   Or read the SHA from an earlier Actions run.
2. In GitHub, run **Actions, Roll back staging** with that full 40-character SHA. Leaving it blank uses `.previous_tag`.
3. The workflow pulls those images, restarts only `backend` and `frontend`, updates the tag files, and runs the smoke test.

Manual alternative on the server:

```bash
cd /opt/orbit
TAG=<full sha>
IMAGE_TAG=$TAG docker compose -f compose.server-staging.yml pull backend frontend
IMAGE_TAG=$TAG docker compose -f compose.server-staging.yml up -d --no-deps backend frontend
cp .current_tag .previous_tag && echo "$TAG" > .current_tag
```


### 4.2 Roll back the database

Use this when a migration was destructive or incompatible with the older code. **A restore discards everything written after the dump was taken.**

1. Pick the dump. Filenames look like `pre-<UTC timestamp>-<sha>.dump`, and the SHA is the deploy the dump was taken **before**.
2. Stop the app, restore, and check the schema:
   ```bash
   cd /opt/orbit
   ./dc stop backend frontend
   docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < backups/<file>.dump
   ```
3. Run **Roll back staging** with the SHA that matches the dump.
4. Verify that `alembic current` matches `alembic heads` for that image:
   ```bash
   IMAGE_TAG=<sha> docker compose -f compose.server-staging.yml run --rm --no-deps -T migration alembic -c /app/alembic.ini current </dev/null
   IMAGE_TAG=<sha> docker compose -f compose.server-staging.yml run --rm --no-deps -T migration alembic -c /app/alembic.ini heads </dev/null
   ```

A server rebuilt from scratch needs the migration and `provision_db_credentials` to run first.

---

## 6. Backups

- Taken before every migration with `pg_dump -Fc` (compressed custom format), into `/opt/orbit/backups/`.
- Each file is written as `.tmp` and renamed only when the dump succeeds, so a failed dump never looks like a valid backup.
- A dump holds all application data, the schema (including row-level security policies), and the `alembic_version` table. It does **not** hold roles or passwords, `.env`, or the Fernet key.
- Dumps contain password hashes and encrypted Google tokens. Keep `/opt/orbit/backups` at mode `700`, and do not copy dumps around casually.

Inspect and size:

```bash
ls -lh /opt/orbit/backups/
du -sh /opt/orbit/backups/
df -h /
docker exec -i orbit-db-1 pg_restore -l < /opt/orbit/backups/<file>.dump | head -50
```
