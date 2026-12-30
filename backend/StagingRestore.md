Above 50% AI-generated

# Staging database restore

Full procedure for restoring the staging database from a backup.

Run everything on the staging Droplet, as `deploy`, in `/opt/orbit`. Paste each command as **one line** (a stray space after a trailing `\` breaks it). Use `./dc` for every Compose command and never plain `docker compose`

## Before you start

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

1. **Make files private.** The restore log and count files can contain table contents in error messages.

   ```bash
   cd /opt/orbit && umask 077
   ```

2. **Choose a dump.** Each kind of backup has its own folder, and the SHA in the name means something different in each:

   | Folder | File name | The SHA is... |
   |---|---|---|
   | `backups/nightly/` | `nightly-<timestamp>-<sha>.dump` | the deploy that was running when it was taken |
   | `backups/pre-deploy/` | `pre-deploy-<timestamp>-<sha>.dump` | the deploy that was *about to* run, so the schema is from the deploy **before** it |
   | `backups/restore-safety/` | `restore-safety-<timestamp>-<sha>.dump` | the deploy that was running when it was taken |

   ```bash
   ls -lht backups/nightly/ backups/pre-deploy/
   ```

3. **Decide which app version runs afterwards.** The code and the schema must agree (see section 4, cases A to C). The matching image is the one that was live when the dump was taken:
   - nightly dump: the SHA in the file name,
   - pre-deploy dump: the deploy **before** the SHA in the file name. Find it in the Actions history, or in `.previous_tag` if nothing has been deployed since.
4. **Check disk space** with `df -h /`. You need room for a safety dump next to the dump you restore.
5. Make sure nobody is using staging. The app will be stopped for the whole procedure.

---

## 2. Procedure

**Step 1: stop the app.** This closes database connections, including the two background workers. Keep `db` running.

```bash
./dc stop frontend backend financial-deletion-worker meeting-reminder-worker
echo "select count(*) from pg_stat_activity where datname = current_database() and pid <> pg_backend_pid();" | docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'
```

The count should be `0`. If `./dc` stops with `Set IMAGE_TAG`, no deploy has completed yet, so pass one: `IMAGE_TAG=<full sha> ./dc stop ...`.

**Step 2: take a safety dump of the current state.** `backup.sh` writes it to its own folder, so the deploy and nightly rotations never delete it, checks that the archive is readable, and keeps the newest 20. Do not continue without it.

```bash
bash backup.sh restore-safety "" 20
ls -lh backups/restore-safety/
```

**Step 3: check the dump is readable.**

```bash
DUMP=backups/nightly/<file>.dump
docker exec -i orbit-db-1 pg_restore -l < "$DUMP" | grep -c "TABLE DATA"
```

Use the folder and file you chose in section 1. It must print a number above zero. Otherwise the file is truncated, so pick another.

**Step 4: record the current row counts.**

```bash
docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' < counts.sql > counts-before.txt
```

**Step 5: restore.**

```bash
time docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < "$DUMP" 2> restore.log
grep -i "error" restore.log
```

`--clean --if-exists` drops each object in the dump before recreating it. `grep` should print nothing, so read anything it prints. Objects that exist live but **not in the dump** are not removed. If you are undoing a migration that added tables, use the clean-slate variant in section 3.

**Step 6: check the result.**

```bash
docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' < counts.sql > counts-after.txt
diff counts-before.txt counts-after.txt
echo "select version_num from alembic_version;" | docker exec -i orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'
```

Differences in counts are expected, because the data comes from an earlier time. Check that the tables you care about match what the dump's date implies. Compare the revision with the head of the image you will run:

```bash
IMAGE_TAG=<sha> ./dc run --rm --no-deps -T migration alembic -c /app/alembic.ini heads </dev/null
```

---

## 3. Clean-slate variant (drop and recreate)

Use this when the live database has objects the dump lacks and must not keep, such as tables from a migration you are undoing. **It has not been rehearsed on staging.** Try it on a scratch database first (section 5, using a different database name).

```bash
docker exec orbit-db-1 sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE \"$POSTGRES_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$POSTGRES_DB\""'
time docker exec -i orbit-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$DUMP" 2> restore.log
grep -i "error" restore.log
```

A `-Fc` dump does not include database-level settings or grants, and a new database starts without them. After this variant, confirm the app connects as `orbit_app` (section 4, verification). If it does not, those database-level grants are the likely cause.

---

## 4. Bring the app back

| Case | Situation | Command |
|---|---|---|
| **A** | Recover data at the current schema | `./dc up -d` |
| **B** | Undo a migration together with its code | Run **Actions, Roll back staging** with the SHA of the deploy that was live when the dump was taken (section 1, step 3). It starts `backend`, both workers and `frontend`, and skips the migration, which an older image's Alembic could not read |
| **C** | Old data, latest code | `./dc up -d`. The migration moves the schema forward. If it fails, read `./dc logs migration` |

For A and C, `./dc up -d` starts the migration first (a no-op in case A, because the schema is already at head).

Then verify:

```bash
./dc ps
curl -s https://staging.orbit-project.online/health
```

`./dc ps` must show `backend`, both workers and `frontend` up, with `migration` exited (0). `/health` must return `{"status":"ok"}`. That only proves the backend is up, so also log in, open the client list, a meeting, and the tasks board, and check Google-linked features (token errors mean the encryption key differs).

When the app is healthy, clean up. Keep the safety dump for a few days: `backup.sh` rotates that folder at 20 dumps, and you can delete older ones by hand.

```bash
rm -f restore.log counts-before.txt counts-after.txt
```

---

## 5. Scratch restore: verify a dump without touching live data

Use it regularly, and whenever you doubt a dump. The app can keep running.

```bash
cd /opt/orbit && umask 077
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
- The revision should be the one that was current when the dump was taken.
- Always drop the scratch database at the end, since it holds a full copy of client data.
- After a rehearsal, add a row to the **restore test record** in section 7 of `Staging.md`, with the dump, the restore time, and the result.
