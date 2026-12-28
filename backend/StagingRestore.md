Above 50% AI-generated

# Staging database restore

Full procedure for restoring the staging database from a backup. It expands section 5.2 of [`Staging.md`](staging.md).

Run everything on the staging Droplet, as `deploy`, in `/opt/orbit`. Paste each command as **one line** (a stray space after a trailing `\` breaks it).

## 1. Before you start

**One-time setup:** save the row-count query as `/opt/orbit/counts.sql`. It prints one `table: count` line per table, and is used to compare databases.

```bash
cat > /opt/orbit/counts.sql <<'SQL'
select table_name || ': ' || (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text
from information_schema.tables
where table_schema = 'public' and table_type = 'BASE TABLE'
order by table_name;
SQL
```

**Each time:**

1. **Choose a dump.**
   - `backups/nightly/nightly-<timestamp>-<sha>.dump`: the SHA is the deploy running when it was taken.
   - `backups/pre-<timestamp>-<sha>.dump`: the SHA is the deploy that was *about to* run.

   ```bash
   ls -lht backups/ backups/nightly/
   ```

2. **Decide which app version runs afterwards.** The code and the schema must agree (see section 6, cases A to C).
3. **Check disk space** with `df -h /`. You need room for a safety dump next to the dump you restore.
4. Make sure nobody is using staging.

---

## 2. Procedure

**Step 1: stop the app.** This closes database connections. Keep `db` running.

```bash
./dc stop frontend backend
echo "select count(*) from pg_stat_activity where datname = current_database() and pid <> pg_backend_pid();" | docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'
```

The count should be `0`.

**Step 2: take a safety dump of the current state.** It goes in its own folder, so retention jobs never delete it. Do not continue without it.

```bash
umask 077
mkdir -p backups/restore-safety
docker exec orbit-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/restore-safety/before-restore-$(date -u +%Y%m%dT%H%M%SZ).dump
ls -lh backups/restore-safety/
```

**Step 3: check the dump is readable.**

```bash
DUMP=backups/nightly/<file>.dump
docker exec -i orbit-db-1 pg_restore -l < "$DUMP" | grep -c "TABLE DATA"
```

It must print a number above zero. Otherwise the file is truncated, so pick another.

**Step 4: record the current row counts.**

```bash
docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' < counts.sql > counts-before.txt
```

**Step 5: restore.**

```bash
time docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < "$DUMP" 2> restore.log
grep -i "error" restore.log
```

`--clean --if-exists` drops each object in the dump before recreating it. `grep` should print nothing, so read anything it prints. Objects that exist live but **not in the dump** are not removed. If you are undoing a migration that added tables, use section 5.

**Step 6: check the result.**

```bash
docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' < counts.sql > counts-after.txt
diff counts-before.txt counts-after.txt
echo "select version_num from alembic_version;" | docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'
```

Differences in counts are expected, because the data comes from an earlier time. Check that the tables you care about match what the dump's date implies. Compare the revision with the head of the image you will run:

```bash
IMAGE_TAG=<sha> docker compose -f compose.staging.yml run --rm --no-deps -T migration alembic -c /app/alembic.ini heads </dev/null
```

---

## 3. Clean-slate variant (drop and recreate)

Use this when the live database has objects the dump lacks and must not keep, such as tables from a migration you are undoing. **It has not been rehearsed on staging.** Try it on a scratch database first.

```bash
docker exec orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE \"$POSTGRES_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$POSTGRES_DB\""'
time docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$DUMP" 2> restore.log
grep -i "error" restore.log
```

Then continue with step 6. Database-level settings that are not in the dump are lost, so check the app afterwards.

---

## 4. Bring the app back

| Case | Situation | Command |
|---|---|---|
| **A** | Recover data at the current schema | `./dc up -d` |
| **B** | Undo a migration together with its code | Run **Actions, Roll back staging** with the SHA from before the bad deploy. It skips the migration, which an older image's Alembic could not read |
| **C** | Old data, latest code | `./dc up -d`. The migration moves the schema forward. If it fails, read `./dc logs migration` |

Then verify:

```bash
./dc ps
curl -s https://staging.orbit-project.online/health
```

`/health` must return `{"status":"ok"}`. That only proves the backend is up, so also log in, open the client list, a meeting, and the tasks board, and check Google-linked features (token errors mean the encryption key differs).

When the app is healthy, clean up. Keep the safety dump for a few days, then delete it.

```bash
rm -f restore.log counts-before.txt counts-after.txt
```

---

## 5. Scratch restore: verify a dump without touching live data

Use it regularly, and whenever you doubt a dump. The app can keep running.

```bash
cd /opt/orbit
DUMP=$(ls -1t backups/nightly/*.dump | head -1); echo "$DUMP"
docker exec orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS restore_test" -c "CREATE DATABASE restore_test"'
time docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d restore_test --exit-on-error' < "$DUMP"
docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d restore_test -At' < counts.sql > counts-restored.txt
docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' < counts.sql > counts-live.txt
diff counts-live.txt counts-restored.txt && echo SAME
docker exec orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d restore_test -At -c "select version_num from alembic_version"'
docker exec orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE restore_test"'
rm -f counts-restored.txt counts-live.txt
```

- `--exit-on-error` stops at the first problem.
- `SAME` means every table has the same row count as live. If people used staging after the dump, small differences in busy tables are normal.
- Always drop the scratch database at the end, since it holds a full copy of client data.
