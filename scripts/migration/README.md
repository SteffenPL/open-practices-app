# Supabase migration snapshot

`export-supabase.mjs` uses `VITE_SUPABASE_URL` and `SUPABASE_ACCESS_TOKEN` from the repository `.env.local`. It targets the app URL (not `SUPABASE_DB_URL`), makes one aggregate data query for a consistent read, and does not issue writes to Supabase.

The exporter writes timestamped JSON and SQLite archives under `~/open-practices-migration` (directory mode `0700`, files mode `0600`). Existing artifacts are never overwritten. The archive keeps source rows in `source_rows` and records the Google provider subject to owner UUID mapping in `google_identities`; auth backups omit password hashes, provider tokens, refresh tokens, and sessions.

The separate runtime SQLite database contains named public application tables with source columns, native SQLite numeric affinity, JSON arrays/objects encoded as JSON text, primary keys, and `google_identities(subject, owner_id)`. It preserves `my_skills_configs` and `my_skills_setups`, and omits `agent_grants` and `mention_create_requests`. Media object metadata is inventoried; the source currently has no storage objects or practice image references.

For a later export, choose a new runtime path so the existing runtime DB remains intact:

```sh
MIGRATION_APP_DB_PATH="$HOME/open-practices-migration/app-next.sqlite" node scripts/migration/export-supabase.mjs
```

Verify every archive and runtime row against the newest timestamped JSON snapshot:

```sh
python3 scripts/migration/verify-snapshot.py
```
