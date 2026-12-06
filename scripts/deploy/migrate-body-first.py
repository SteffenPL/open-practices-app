#!/usr/bin/env python3
"""Convert the runtime DB to titleless, body-first Practices in one transaction."""
import json
import sqlite3
import sys
from pathlib import Path


def migrate(path: Path) -> None:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in db.execute("PRAGMA table_info(practices)")}
        if "title" in columns:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            practices = db.execute("SELECT id,title,body FROM practices").fetchall()
            for practice in practices:
                parts = []
                title = (practice["title"] or "").strip()
                body = (practice["body"] or "").strip()
                if title and not body.startswith(title):
                    parts.append(title)
                if body:
                    parts.append(body)
                legacy = []
                if "elements" in tables:
                    element_columns = {r[1] for r in db.execute("PRAGMA table_info(elements)")}
                    option_columns = {r[1] for r in db.execute("PRAGMA table_info(options)")} if "options" in tables else set()
                    element_fields = [field for field in ("id", "name", "description", "require_options", "reject_options") if field in element_columns]
                    for element in db.execute(f"SELECT {','.join(element_fields)} FROM elements WHERE practice_id=? ORDER BY CAST(position AS INTEGER),id", (practice["id"],)):
                        line = (element["name"] or "").strip()
                        if element["description"]:
                            line += (" — " if line else "") + element["description"].strip()
                        options = db.execute(f"SELECT {','.join(field for field in ('id','name','description','tool_id') if field in option_columns)} FROM options WHERE element_id=? ORDER BY CAST(position AS INTEGER),id", (element["id"],)).fetchall() if option_columns else []
                        details = []
                        for option in options:
                            detail = f"{option['name']}: {option['description']}" if option["description"] else option["name"]
                            if "tool_id" in option_columns and option["tool_id"] and "tools" in tables:
                                tool = db.execute("SELECT name FROM tools WHERE id=?", (option["tool_id"],)).fetchone()
                                if tool:
                                    detail += f" (uses {tool['name']})"
                            details.append(detail)
                        option_names = {o["id"]: o["name"] for o in options}
                        for field, caption in (("require_options", "Shown when"), ("reject_options", "Hidden when")):
                            if field not in element_columns or not element[field]:
                                continue
                            try:
                                references = json.loads(element[field]) if isinstance(element[field], str) else element[field]
                            except (json.JSONDecodeError, TypeError):
                                references = []
                            names = [option_names.get(str(reference), "an earlier choice") for reference in references]
                            if names:
                                details.append(f"{caption}: {', '.join(names)}")
                        if details:
                            line += ("\n" if line else "") + "Options: " + "; ".join(details)
                        if line:
                            legacy.append(line)
                if legacy:
                    parts.append("\n\n".join(legacy))
                if "practice_tool_setups" in tables:
                    setups = db.execute("SELECT COALESCE(t.name,'Tool') AS name,s.install_command,s.notes FROM practice_tool_setups s LEFT JOIN tools t ON t.id=s.tool_id WHERE s.practice_id=? ORDER BY t.name", (practice["id"],)).fetchall()
                    for setup in setups:
                        details = [x.strip() for x in (setup["install_command"], setup["notes"]) if isinstance(x, str) and x.strip()]
                        if details:
                            parts.append(f"{setup['name']}\n" + "\n".join(details))
                db.execute("UPDATE practices SET body=? WHERE id=?", ("\n\n".join(parts), practice["id"]))
            if "options" in tables:
                db.execute("DROP TABLE options")
            if "elements" in tables:
                db.execute("DROP TABLE elements")
            db.execute("ALTER TABLE practices DROP COLUMN title")
        db.execute("CREATE TABLE IF NOT EXISTS practice_reactions (practice_id TEXT NOT NULL, owner_id TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(practice_id,owner_id))")
        db.execute("CREATE TABLE IF NOT EXISTS saved_practices (practice_id TEXT NOT NULL, owner_id TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(practice_id,owner_id))")
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: migrate-body-first.py DATABASE")
    migrate(Path(sys.argv[1]))
