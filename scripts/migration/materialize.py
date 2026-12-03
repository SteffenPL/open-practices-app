#!/usr/bin/env python3
"""Create a lossless source archive and typed, named-table runtime SQLite DB."""
import json
import os
import sqlite3
import sys
from pathlib import Path

os.umask(0o077)
snapshot_path, archive_path, runtime_path = map(Path, sys.argv[1:4])
snapshot = json.loads(snapshot_path.read_text(encoding="utf8"))


def connection_for_atomic(target: Path):
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite {target}")
    temp = target.with_name(target.name + f".tmp-{os.getpid()}")
    temp.unlink(missing_ok=True)
    return temp, sqlite3.connect(temp)


def finish(db: sqlite3.Connection, temp: Path, target: Path):
    db.commit()
    db.close()
    os.chmod(temp, 0o600)
    os.link(temp, target)  # Atomic publication fails if another export created target.
    temp.unlink()


temp, archive = connection_for_atomic(archive_path)
archive.execute("CREATE TABLE source_rows(source_table TEXT NOT NULL, ordinal INTEGER NOT NULL, row_json TEXT NOT NULL, PRIMARY KEY(source_table,ordinal))")
archive.execute("CREATE TABLE source_metadata(key TEXT PRIMARY KEY,value_json TEXT NOT NULL)")
archive.execute("CREATE TABLE google_identities(subject TEXT PRIMARY KEY,owner_id TEXT NOT NULL)")
for table, rows in snapshot["tables"].items():
    archive.executemany("INSERT INTO source_rows VALUES(?,?,?)", [(table, i, json.dumps(row, separators=(",", ":"))) for i, row in enumerate(rows)])
for key in ("capturedAt", "projectRef", "inventory"):
    archive.execute("INSERT INTO source_metadata VALUES(?,?)", (key, json.dumps(snapshot[key], separators=(",", ":"))))
archive.executemany("INSERT INTO google_identities VALUES(?,?)", [(r["subject"], r["owner_id"]) for r in snapshot["googleIdentities"]])
finish(archive, temp, archive_path)

# Only application domain tables enter the runtime DB. Grants and idempotency receipts
# remain in the private source archive; auth session/provider secrets are never exported.
app_tables = {
    "practices", "profiles", "elements", "options", "tools", "comments",
    "comment_versions", "tool_revisions", "practice_tool_setups",
    "practice_tool_mentions", "my_skills_configs", "my_skills_setups",
}
primary_keys = {
    "practices": ["id"], "profiles": ["id"], "elements": ["id"], "options": ["id"],
    "tools": ["id"], "comments": ["id"], "comment_versions": ["id"],
    "tool_revisions": ["id"], "practice_tool_setups": ["practice_id", "tool_id"],
    "practice_tool_mentions": ["practice_id", "position"],
    "my_skills_configs": ["owner_id"], "my_skills_setups": ["id"],
}
temp, app = connection_for_atomic(runtime_path)
for source, rows in snapshot["tables"].items():
    if not source.startswith("public."):
        continue
    name = source.split(".", 1)[1]
    if name not in app_tables:
        continue
    specs = snapshot["tableColumns"][source]
    if not isinstance(specs, dict):
        raise ValueError(f"Missing typed column metadata for {source}")
    columns = list(specs)
    quoted_name = '"' + name + '"'
    definitions = []
    for col in columns:
        info = specs[col]
        dtype = info["data_type"]
        affinity = "INTEGER" if dtype in ("boolean", "smallint", "integer", "bigint") else "REAL" if dtype in ("real", "double precision", "numeric", "decimal") else "TEXT"
        qcol = '"' + col.replace('"', '""') + '"'
        definitions.append(f"{qcol} {affinity}")
    keys = primary_keys.get(name, [])
    if not set(keys).issubset(columns):
        raise ValueError(f"Primary key columns missing for {name}")
    definitions.append("PRIMARY KEY(" + ",".join('"' + k + '"' for k in keys) + ")")
    app.execute(f"CREATE TABLE {quoted_name}({','.join(definitions)})")
    if rows:
        insert = f"INSERT INTO {quoted_name}({','.join('"'+c+'"' for c in columns)}) VALUES({','.join('?' for _ in columns)})"
        values = []
        for row in rows:
            record = []
            for col in columns:
                val = row.get(col)
                if isinstance(val, (dict, list)):
                    val = json.dumps(val, separators=(",", ":"))
                elif isinstance(val, bool):
                    val = int(val)
                record.append(val)
            values.append(record)
        app.executemany(insert, values)
    # Row-by-row content check, preserving integer/boolean and JSON values canonically.
    stored = app.execute(f"SELECT {','.join('"'+c+'"' for c in columns)} FROM {quoted_name}").fetchall()
    expected = []
    for row in rows:
        expected.append(tuple(
            json.dumps(row.get(c), separators=(",", ":")) if isinstance(row.get(c), (dict, list))
            else int(row[c]) if isinstance(row.get(c), bool)
            else row.get(c)
            for c in columns
        ))
    if stored != expected:
        raise ValueError(f"Runtime row comparison failed for {name}")
app.execute("CREATE TABLE google_identities(subject TEXT PRIMARY KEY,owner_id TEXT NOT NULL)")
app.executemany("INSERT INTO google_identities VALUES(?,?)", [(r["subject"], r["owner_id"]) for r in snapshot["googleIdentities"]])
finish(app, temp, runtime_path)
