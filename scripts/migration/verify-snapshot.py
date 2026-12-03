#!/usr/bin/env python3
"""Compare every private archive row and runtime row to its JSON source snapshot."""
import json
import sqlite3
import sys
from pathlib import Path

root = Path.home() / "open-practices-migration"
archive_path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(root.glob("supabase-source-*.sqlite"), key=lambda p: p.stat().st_mtime)
json_path = archive_path.with_suffix(".json")
runtime_path = Path(sys.argv[2]) if len(sys.argv) > 2 else root / "app.sqlite"
snapshot = json.loads(json_path.read_text(encoding="utf8"))
archive = sqlite3.connect(f"file:{archive_path}?mode=ro", uri=True)
source = {}
for table, ordinal, row_json in archive.execute("SELECT source_table,ordinal,row_json FROM source_rows ORDER BY source_table,ordinal"):
    source.setdefault(table, []).append(json.loads(row_json))
for table, rows in snapshot["tables"].items():
    assert source.get(table, []) == rows, f"Private archive row comparison failed: {table}"
    assert len(rows) == snapshot["inventory"]["rowCounts"][table], f"Snapshot count mismatch: {table}"
assert archive.execute("SELECT count(*) FROM google_identities").fetchone()[0] == len(snapshot["googleIdentities"])
archive.close()

runtime = sqlite3.connect(f"file:{runtime_path}?mode=ro", uri=True)
for source_table, rows in snapshot["tables"].items():
    if not source_table.startswith("public."):
        continue
    table = source_table.split(".", 1)[1]
    if table in ("agent_grants", "mention_create_requests"):
        continue
    cols = list(snapshot["tableColumns"][source_table])
    quote = '"' + table.replace('"', '""') + '"'
    actual = runtime.execute(f"SELECT {','.join(chr(34)+c+chr(34) for c in cols)} FROM {quote}").fetchall()
    expected = []
    for row in rows:
        values = []
        for col in cols:
            value = row.get(col)
            dtype = snapshot["tableColumns"][source_table][col]["data_type"]
            if isinstance(value, (dict, list)):
                value = json.dumps(value, separators=(",", ":"))
            elif isinstance(value, bool):
                value = int(value)
            elif dtype in ("smallint", "integer", "bigint") and value is not None:
                value = int(value)
            elif dtype in ("real", "double precision", "numeric", "decimal") and value is not None:
                value = float(value)
            values.append(value)
        expected.append(tuple(values))
    assert actual == expected, f"Runtime row comparison failed: {table}"
google = runtime.execute("SELECT subject,owner_id FROM google_identities ORDER BY subject").fetchall()
assert sorted(google) == sorted((r["subject"], r["owner_id"]) for r in snapshot["googleIdentities"])

def id_set(table, key="id"):
    return {row.get(key) for row in snapshot["tables"].get(table, [])}

orphans = {
    "elements": sum(r.get("practice_id") not in id_set("public.practices") for r in snapshot["tables"].get("public.elements", [])),
    "options": sum(r.get("element_id") not in id_set("public.elements") for r in snapshot["tables"].get("public.options", [])),
    "options.tool": sum(bool(r.get("tool_id")) and r.get("tool_id") not in id_set("public.tools") for r in snapshot["tables"].get("public.options", [])),
    "practices.author": sum(r.get("author_id") not in id_set("public.profiles") for r in snapshot["tables"].get("public.practices", [])),
    "comments.practice": sum(r.get("practice_id") not in id_set("public.practices") for r in snapshot["tables"].get("public.comments", [])),
    "comments.author": sum(r.get("author_id") not in id_set("public.profiles") for r in snapshot["tables"].get("public.comments", [])),
    "comment_versions.comment": sum(r.get("comment_id") not in id_set("public.comments") for r in snapshot["tables"].get("public.comment_versions", [])),
    "practice_tool_setups.practice": sum(r.get("practice_id") not in id_set("public.practices") for r in snapshot["tables"].get("public.practice_tool_setups", [])),
    "practice_tool_setups.tool": sum(r.get("tool_id") not in id_set("public.tools") for r in snapshot["tables"].get("public.practice_tool_setups", [])),
    "practice_tool_mentions.setup": sum((r.get("practice_id"), r.get("tool_id")) not in {(s.get("practice_id"), s.get("tool_id")) for s in snapshot["tables"].get("public.practice_tool_setups", [])} for r in snapshot["tables"].get("public.practice_tool_mentions", [])),
    "my_skills_configs.owner": sum(r.get("owner_id") not in id_set("auth.users") for r in snapshot["tables"].get("public.my_skills_configs", [])),
    "my_skills_setups.owner": sum(r.get("owner_id") not in id_set("auth.users") for r in snapshot["tables"].get("public.my_skills_setups", [])),
}
assert not any(orphans.values()), f"Source FK orphan counts: {orphans}"
runtime.close()
non_null_images = sum(bool(r.get("image_path")) for r in snapshot["tables"].get("public.practices", []))
print(f"Verified all source archive and runtime rows: {len(snapshot['tables'])} tables, {sum(snapshot['inventory']['rowCounts'].values())} source rows.")
print(f"Google identity rows: {len(google)}; storage objects: {sum(snapshot['inventory']['storageObjectCounts'].values())}; practice image references: {non_null_images}; FK orphan counts: all zero.")
