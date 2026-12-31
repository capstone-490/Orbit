Above 50% AI-generated

# Staging environment

A DigitalOcean Droplet in Toronto (TOR1) running the docker images from main. Every merge to `main` builds the backend and frontend images, deploys them, runs database migrations, and smoke-tests

- **URL:** https://staging.orbit-project.online
- **Host:** DigitalOcean Droplet , region TOR1, Docker on Ubuntu
- **Images:** `ghcr.io/capstone-490/orbit-backend` and `ghcr.io/capstone-490/orbit-frontend`, tagged with the full commit SHA
- **Compose file on the server:** `/opt/orbit/compose.yml` (the base, shared with production) layered with `/opt/orbit/compose.server-staging.yml` (GHCR images and staging settings)
- **Helper:** `/opt/orbit/dc`, the only supported way to run Compose by hand
- **Secrets and configuration:** DigitalOcean Secrets Manager, region `tor1`

## How it works

```
merge to main
   |
   v
GitHub Actions: .github/workflows/staging.yml
   build        backend + frontend images -> GHCR (tag = commit SHA)
   deploy       copy files, render secrets, back up the DB, migrate, start services
   smoke-test   GET https://staging.orbit-project.online/health -> {"status":"ok"}
   monitoring   only when ops/monitoring changed, or when started by hand
```

On the Droplet, Docker Compose runs 6 services for `orbit`: `db`, `migration`, `backend`, `frontend`
It also runs 3 services for `orbit-monitoring`: `prometheus`, `node-exporter`, `grafana`

### Files shipped by the deploy job

The deploy job copies these from the repository to `/opt/orbit/` on every run, so none of them is created by hand:

| In the repo | On the server | Purpose |
|---|---|---|
| `compose.yml` | `/opt/orbit/compose.yml` | Base compose file |
| `compose.server-staging.yml` | `/opt/orbit/compose.server-staging.yml` | Staging override |
| `ops/dc` | `/opt/orbit/dc` | Compose wrapper |
| `ops/render-secrets.sh` | `/opt/orbit/render-secrets.sh` | Writes the env file from Secrets Manager |
| `ops/ghcr-login.sh` | `/opt/orbit/ghcr-login.sh` | Logs in to GHCR for one pull |
| `ops/backup.sh` | `/opt/orbit/backup.sh` | Verified database backups |
| `ops/orbit-secrets.service` | `/opt/orbit/orbit-secrets.service` | systemd unit, installed once |
| `ops/monitoring/` | `/opt/orbit/monitoring/` | Monitoring stack |

## One-time server setup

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

mkdir -p /opt/orbit/certs /opt/orbit/certbot_www /opt/orbit/backups /opt/orbit/monitoring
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

UID 101 is the `nginx` user in the `nginx-unprivileged` image. The hook finds the container by Compose labels, because a `docker compose` command from a hook would need an `IMAGE_TAG`.

The frontend only answers for the hostname in `PUBLIC_HOST`. Requests with another `Host` header, or to the bare IP address, are refused (HTTP: connection closed; HTTPS: handshake rejected).

### Secrets Manager access

1. **Create a limited API token** with read access to secrets only (`secret:read`).
2. **Install doctl** (version 1.164.0 or later) on the Droplet as `root`, and check it:
   ```bash
   sudo snap install doctl
   ```
3. **Store the token and create the memory-backed folder:**
   ```bash
   sudo mkdir -p /etc/orbit && sudo chown deploy:deploy /etc/orbit && chmod 700 /etc/orbit
   read -rs -p "Token: " T && printf '%s' "$T" > /etc/orbit/do-token && unset T && chmod 600 /etc/orbit/do-token
   echo 'd /run/orbit 0700 deploy deploy -' | sudo tee /etc/tmpfiles.d/orbit.conf
   sudo systemd-tmpfiles --create /etc/tmpfiles.d/orbit.conf
   ```
4. **Check that the token is limited.** The first command must work, and the second must be refused:
   ```bash
   export DIGITALOCEAN_ACCESS_TOKEN=$(cat /etc/orbit/do-token)
   doctl secrets list
   doctl compute droplet list
   ```
5. **Create the three secrets** In the DigitalOcean Secret Manager in the TOR1 zone
orbit-staging-app:
   ENVIRONMENT=staging
   COOKIE_SECURE=true
   DEBUG=false
   ENABLE_DEBUG_ROUTES=false
   METRICS_ENABLED=true
   LOG_LEVEL=INFO
   LOG_FULL_STACK=false
   PUBLIC_HOST=staging.orbit-project.online
   FRONTEND_URL=https://staging.orbit-project.online
   BACKEND_URL=https://staging.orbit-project.online
   CORS_ORIGINS=["https://staging.orbit-project.online"]
   VITE_API_URL=https://staging.orbit-project.online/api/v2
   SECRET_KEY=<64 random bytes in hex>
   ORBIT_AUTH_SECRET=<64 random bytes in hex>
   ORBIT_ANONYMIZATION_SECRET=<64 random bytes in hex>
   GOOGLE_TOKEN_ENCRYPTION_KEY=<32 random bytes encoded in base64> (How to generate written below)
   DB_HOST=db
   DB_PORT=5432
   DB_DRIVER=postgresql+psycopg
   DB_NAME=orbit
   DB_USER=orbit_app
   DB_PASSWORD=<64 random bytes in hex>
   POSTGRES_USER=orbit_admin
   POSTGRES_PASSWORD=<64 random bytes in hex>
   DB_POOL_SIZE=10
   DB_MAX_OVERFLOW=20

Generate the GOOGLE_TOKEN_ENCRYPTION_KEY in Linux: (openssl rand -base64 32 | tr '+/' '-_')

orbit-staging-monitoring:
   GRAFANA_ADMIN_PASSWORD=<64 random bytes in hex>

orbit-staging-deploy:
   GHCR_USER=<Github Username>
   GHCR_TOKEN=<GHCR pull token with only read:packages scope (talked in section below)>


## GitHub configuration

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

### After the first deploy

1. **Switch certificate renewal to webroot.** Standalone mode needs port 80 free, which nginx now holds. Run each command as one line:
   ```bash
   sudo certbot reconfigure --cert-name staging.orbit-project.online --authenticator webroot --webroot-path /opt/orbit/certbot_www
   sudo certbot renew --dry-run
   systemctl list-timers | grep certbot
   ```
2. **Install the boot unit** so the secrets file exists again after every reboot:
   ```bash
   sudo cp /opt/orbit/orbit-secrets.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now orbit-secrets.service
   systemctl status orbit-secrets.service --no-pager
   ```
3. **Schedule the nightly backup.** As `deploy`, run `crontab -e` and add:
   ```
   30 7 * * * /usr/bin/bash /opt/orbit/backup.sh >> /opt/orbit/backups/backup.log 2>&1
   ```
4. **Check the stack:** `./dc ps` shows `db`, `backend`, both workers and `frontend` up, with `migration` exited (0).

## Running Compose by hand

Always use `/opt/orbit/dc`. It is shipped from `ops/dc` by the deploy job (section 1), so it exists after the first deploy.

```bash
cd /opt/orbit
./dc ps
./dc logs -f backend
./dc logs migration
IMAGE_TAG=<full sha> ./dc up -d --no-deps backend
```

## Rollback

### Roll back the application (images only)

Use this when a deploy is bad but the database is fine, which covers most cases.

1. Find the SHA to return to. The server records the last two deploys:
   ```bash
   cat /opt/orbit/.current_tag /opt/orbit/.previous_tag
   ```
   Or read the SHA from an earlier Actions run.
2. In GitHub, run **Actions, Roll back staging** with that full 40-character SHA. Leaving it blank uses `.previous_tag`.
3. The workflow renders the secrets, logs in to GHCR, pulls those images, restarts `backend`, **both workers** (they run the backend image) and `frontend`, updates the tag files, and runs the smoke test.

Manual alternative on the server (it must log in to GHCR to pull):

```bash
cd /opt/orbit
TAG=<full sha>
bash render-secrets.sh app </dev/null
bash ghcr-login.sh </dev/null
IMAGE_TAG=$TAG ./dc pull backend frontend
docker logout ghcr.io
IMAGE_TAG=$TAG ./dc up -d --no-deps backend financial-deletion-worker meeting-reminder-worker frontend
cp .current_tag .previous_tag && echo "$TAG" > .current_tag
```

Notes:

- The rollback **skips the migration**. An older image's Alembic cannot find a revision that only a newer image knows about, and fails.
- Old images must still exist in GHCR. Keep generous package retention.
- A blank tag flips between the last two deploys, because each rollback stores the current tag as the previous one. Give the SHA explicitly when it matters.
- The rollback uses the compose files and scripts that the last deploy copied to the server. A broken file in the last deploy is inherited, and has to be fixed by hand.
- A failed smoke test does **not** roll back automatically. If the migration already ran, reverting the images does not revert the schema, and a script cannot judge whether that is safe.

### Roll back the database

Use this when a migration was destructive or incompatible with the older code. **A restore discards everything written after the dump was taken.**

1. **Pick the dump.** Pre-deploy dumps are in `/opt/orbit/backups/pre-deploy/` and named `pre-deploy-<UTC timestamp>-<sha>.dump`. The SHA in the name is the deploy the dump was taken **before**. The images you roll back to are the ones that were live when the dump was taken, which is the deploy before that one (see the Actions history, or `.previous_tag` if nothing has been deployed since).
2. **Stop the app and restore:**
   ```bash
   cd /opt/orbit
   ./dc stop backend financial-deletion-worker meeting-reminder-worker frontend
   docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < backups/pre-deploy/<file>.dump
   ```
3. **Run Roll back staging** with the SHA of that earlier deploy.
4. **Verify** that the database revision equals the head of that image:
   ```bash
   IMAGE_TAG=<sha> ./dc run --rm --no-deps -T migration alembic -c /app/alembic.ini current </dev/null
   IMAGE_TAG=<sha> ./dc run --rm --no-deps -T migration alembic -c /app/alembic.ini heads </dev/null
   ```

Database roles live outside the dump but persist in the Postgres volume, so a restore into the existing database keeps `orbit_app` and its password. A server rebuilt from scratch needs the migration and `provision_db_credentials` to run first.
