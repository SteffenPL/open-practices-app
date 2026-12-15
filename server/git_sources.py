"""Git-managed Skills and Bundles published from public GitHub repositories."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from server.listings import parse_github_source


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _profile(handler, conn, *, write=False):
    from server import google_login
    from server.api import _same_origin
    if handler.headers.get("Authorization") is not None:
        return None, "Git repository connections require the signed-in human profile."
    if write and not _same_origin(handler):
        return None, "Requests must come from this site."
    subject = google_login.session_owner(handler)
    if subject is None:
        return None, "Sign in to manage Git repositories."
    from server.profiles import ensure_profile
    from server.groups import primary_id
    profile = ensure_profile(conn, subject)
    conn.commit()
    return primary_id(conn, profile["id"]), None


def _github_id(conn, profile_id):
    row = conn.execute("SELECT github_user_id FROM github_account_claims WHERE profile_id=?", (profile_id,)).fetchone()
    return row[0] if row else None


def _connection(conn, source_id):
    row = conn.execute("SELECT * FROM git_sources WHERE id=?", (source_id,)).fetchone()
    if not row:
        return None
    items = conn.execute(
        "SELECT i.item_key,i.kind,i.path,i.artifact_id,a.title FROM git_source_items i "
        "LEFT JOIN artifacts a ON a.id=i.artifact_id WHERE i.source_id=? ORDER BY i.item_key",
        (source_id,),
    ).fetchall()
    return {"id": row["id"], "sourceUrl": row["source_url"], "branch": row["branch"], "sha": row["sha"],
            "lastSync": row["last_sync"], "error": row["error"], "autoPublish": bool(row["auto_publish"]),
            "sourceAvailable": bool(row["source_available"]),
            "items": [{"key": x["item_key"], "kind": x["kind"], "path": x["path"], "title": x["title"],
                       "artifactId": x["artifact_id"]} for x in items]}


def _record_failure(conn, source_id, profile_id, expected_sha, github_id, message):
    conn.execute("BEGIN IMMEDIATE")
    row=conn.execute("SELECT sha FROM git_sources WHERE id=? AND profile_id=?",(source_id,profile_id)).fetchone()
    if row and row["sha"] == expected_sha and _github_id(conn,profile_id) == github_id:
        inaccessible = any(fragment in str(message).lower() for fragment in
                           ("not publicly accessible", "private or github denied", "connect a public github repository"))
        conn.execute("UPDATE git_sources SET error=?,last_attempt=?,source_available=CASE WHEN ? THEN 0 ELSE source_available END WHERE id=?",
                     (str(message)[:500],_now(),int(inaccessible),source_id))
    conn.commit()


def _check_repository_owner(conn, profile_id, source_url, selection=None, auto_publish=False, known_manifest_keys=None):
    github_id = _github_id(conn, profile_id)
    if github_id is None:
        raise ValueError("Verify your GitHub account before connecting a repository.")
    from server.git_source import inspect_repository
    snapshot = inspect_repository(source_url, github_id, selection=selection, auto_publish=auto_publish,
                                  known_manifest_keys=known_manifest_keys)
    return snapshot, github_id


def _publish(conn, source_id, profile_id, snapshot, *, auto_publish, selection=None, expected_github_id=None,
             expected_sha=None, allow_selected_keys=None):
    """Apply a fully fetched snapshot under one short write transaction."""
    from server.artifacts import _allocate
    from server.agents import encode_agents

    listed = snapshot["items"]
    if selection is not None:
        selected_keys = {item["key"] for item in selection}
        listed = [item for item in listed if item["key"] in selected_keys]
        # The source adapter resolves selected keys to moved paths and validates
        # that the requested selection is still present in this revision.
        if len(listed) != len(selected_keys):
            raise ValueError("One or more selected Git publications are unavailable.")
    own_transaction = not conn.in_transaction
    if own_transaction:
        conn.execute("BEGIN IMMEDIATE")
    try:
        source = conn.execute("SELECT * FROM git_sources WHERE id=?", (source_id,)).fetchone()
        if source is None or source["profile_id"] != profile_id:
            raise ValueError("Repository connection not found.")
        if expected_github_id is not None and _github_id(conn, profile_id) != expected_github_id:
            raise ValueError("GitHub verification changed during synchronization. Retry.")
        if str(source["repo_id"]) != str(snapshot["repoId"]):
            raise ValueError("The connected GitHub repository changed identity.")
        if expected_sha is not None and source["sha"] != expected_sha:
            raise ValueError("The repository changed during synchronization. Retry.")
        existing = {r["item_key"]: r for r in conn.execute(
            "SELECT i.*,a.title FROM git_source_items i JOIN artifacts a ON a.id=i.artifact_id WHERE i.source_id=?",
            (source_id,),
        )}
        if expected_sha is not None:
            previously_seen = set(json.loads(source["manifest_keys"]))
            current_manifest = set(snapshot.get("manifestKeys", []))
            permitted_new = set(allow_selected_keys or ())
            listed = [item for item in listed if item["key"] in existing or item["key"] in permitted_new or
                      (auto_publish and item["key"] in current_manifest - previously_seen)]
        incoming = {item["key"]: item for item in listed}
        stamp = _now()
        for key, item in incoming.items():
            old = existing.get(key)
            title = item["title"].strip()[:160] or item["path"].split("/")[-1] or "Bundle"
            category = item["kind"]
            description = item.get("description", "")[:1000]
            reader_description = item.get("readerDescription", "")[:2000]
            agents = encode_agents(item.get("agents", []))
            url = item["sourceUrl"]
            owner, repo, folder, ref, _ = parse_github_source(url)
            if old:
                artifact_id = old["artifact_id"]
                row = conn.execute("SELECT profile_id,category FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
                if not row or row["profile_id"] != profile_id:
                    raise ValueError("A managed publication is no longer available.")
                if old["kind"] != category:
                    raise ValueError("A published artifact cannot change between Skill and Bundle.")
                if old["path"] != item["path"] and key not in snapshot.get("manifestKeys",[]):
                    raise ValueError("Change the path for a published key in open-practices.yml before syncing.")
                slug = _allocate(conn, profile_id, category, title, artifact_id)
                conn.execute(
                    "UPDATE artifacts SET category=?,title=?,slug=?,description=?,reader_description=?,instructions='',"
                    "source_url=?,github_owner=?,github_repo=?,github_folder=?,github_ref=?,agents=?,deleted_at=NULL WHERE id=?",
                    (category,title,slug,description,reader_description,url,owner,repo,folder,ref,agents,artifact_id),
                )
                conn.execute("UPDATE git_source_items SET kind=?,path=? WHERE id=?", (category,item["path"],old["id"]))
                conn.execute("DELETE FROM git_source_item_skills WHERE item_id=?", (old["id"],))
                item_id = old["id"]
            else:
                artifact_id = str(uuid.uuid4())
                slug = _allocate(conn, profile_id, category, title)
                conn.execute(
                    "INSERT INTO artifacts(id,profile_id,category,title,slug,description,reader_description,instructions,"
                    "source_url,github_owner,github_repo,github_folder,github_ref,created_at,agents,actor_type,editor_actor_type,editor_profile_id) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (artifact_id,profile_id,category,title,slug,description,reader_description,"",url,owner,repo,folder,ref,stamp,agents,"human","human",profile_id),
                )
                item_id = str(uuid.uuid4())
                conn.execute("INSERT INTO git_source_items(id,source_id,item_key,kind,path,artifact_id) VALUES(?,?,?,?,?,?)",
                             (item_id,source_id,key,category,item["path"],artifact_id))
            for position, skill_key in enumerate(item.get("skills", [])):
                conn.execute("INSERT OR IGNORE INTO git_source_item_skills(item_id,skill_key,position) VALUES(?,?,?)",
                             (item_id,skill_key,position))
        missing = set(existing) - set(incoming)
        if missing:
            raise ValueError("A selected Git publication is missing from this revision. Restore it or disconnect the repository before changing its publication list.")
        conn.execute("UPDATE git_sources SET branch=?,sha=?,last_sync=?,last_attempt=?,error=NULL,source_available=1,auto_publish=?,manifest_keys=? WHERE id=?",
                     (snapshot["branch"],snapshot["sha"],stamp,stamp,int(auto_publish),json.dumps(snapshot.get("manifestKeys",[])),source_id))
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise


def _sync(conn, source_id, profile_id):
    source = conn.execute("SELECT * FROM git_sources WHERE id=? AND profile_id=?", (source_id,profile_id)).fetchone()
    if source is None:
        raise ValueError("Repository connection not found.")
    github_id = _github_id(conn, profile_id)
    if github_id is None:
        raise ValueError("Verify your GitHub account before syncing this repository.")
    from server.git_source import inspect_repository
    selection = [{"key":row["item_key"],"kind":row["kind"],"path":row["path"]} for row in conn.execute(
        "SELECT item_key,kind,path FROM git_source_items WHERE source_id=?", (source_id,))]
    # GitHub reads happen outside database write transactions.
    snapshot = inspect_repository(source["source_url"],github_id,selection=selection,
                                  previous_sha=source["sha"],auto_publish=bool(source["auto_publish"]),
                                  known_manifest_keys=json.loads(source["manifest_keys"]))
    if snapshot is None:
        conn.execute("BEGIN IMMEDIATE")
        current=conn.execute("SELECT sha FROM git_sources WHERE id=? AND profile_id=?",(source_id,profile_id)).fetchone()
        if not current or current["sha"] != source["sha"] or _github_id(conn,profile_id) != github_id:
            conn.rollback(); raise ValueError("The repository connection changed during synchronization. Retry.")
        now=_now()
        conn.execute("UPDATE git_sources SET last_sync=?,last_attempt=?,error=NULL,source_available=1 WHERE id=?", (now,now,source_id)); conn.commit()
        return _connection(conn,source_id)
    _publish(conn,source_id,profile_id,snapshot,auto_publish=bool(source["auto_publish"]),
             expected_github_id=github_id,expected_sha=source["sha"])
    return _connection(conn,source_id)


def _send_error(handler, status, message):
    handler.send_json(status, {"error": message})


def handle_routes(handler, conn: sqlite3.Connection, path: str, query=None) -> bool:
    if path == "/api/git-sources/preview":
        if handler.command != "POST":
            handler.send_response(405); handler.send_header("Allow","POST"); handler.end_headers(); return True
        profile_id, error = _profile(handler,conn,write=True)
        if error:
            _send_error(handler,401 if error.startswith("Sign in") else 403,error); return True
        try:
            source_url = _body(handler).get("sourceUrl")
            if not isinstance(source_url,str) or not source_url.strip():
                raise ValueError("Paste a GitHub repository or folder URL.")
            snapshot, _ = _check_repository_owner(conn,profile_id,source_url.strip())
            handler.send_json(200,snapshot)
        except (ValueError,UnicodeError) as exc:
            _send_error(handler,400,str(exc))
        return True
    if path == "/api/git-sources":
        if handler.command not in ("GET","HEAD","POST"):
            handler.send_response(405); handler.send_header("Allow","GET, HEAD, POST"); handler.end_headers(); return True
        profile_id,error = _profile(handler,conn,write=handler.command=="POST")
        if error:
            _send_error(handler,401 if error.startswith("Sign in") else 403,error); return True
        if handler.command in ("GET","HEAD"):
            rows=conn.execute("SELECT id FROM git_sources WHERE profile_id=? ORDER BY created_at,id",(profile_id,)).fetchall()
            handler.send_json(200,{"items":[_connection(conn,row["id"]) for row in rows]}); return True
        try:
            payload=_body(handler)
            source_url=payload.get("sourceUrl")
            if not isinstance(source_url,str) or not source_url.strip(): raise ValueError("Paste a GitHub repository URL.")
            selection=payload.get("selection")
            if not isinstance(selection,list) or not selection: raise ValueError("Select at least one Skill or Bundle to publish.")
            if any(not isinstance(x,dict) or x.get("kind") not in ("skill","bundle") or not isinstance(x.get("key"),str) or not isinstance(x.get("path"),str) for x in selection):
                raise ValueError("Choose valid Skills and Bundles.")
            if len({x["key"] for x in selection}) != len(selection): raise ValueError("Each publication needs a unique key.")
            auto=bool(payload.get("autoPublish",False))
            snapshot,github_id=_check_repository_owner(conn,profile_id,source_url.strip(),selection=selection,auto_publish=False)
            preview_sha=payload.get("previewSha")
            if preview_sha is not None and preview_sha != snapshot["sha"]:
                raise ValueError("The repository changed after preview. Refresh the preview and select the artifacts again.")
            existing_source=conn.execute("SELECT * FROM git_sources WHERE profile_id=? AND repo_id=?",
                                         (profile_id,str(snapshot["repoId"]))).fetchone()
            if existing_source and existing_source["branch"] != snapshot["branch"]:
                raise ValueError("This repository is already connected on another branch. Disconnect it before changing branches.")
            source_id=existing_source["id"] if existing_source else str(uuid.uuid4())
            previous_sha=existing_source["sha"] if existing_source else None
            combined=list(selection)
            if existing_source:
                current=[{"key":r["item_key"],"kind":r["kind"],"path":r["path"]} for r in conn.execute(
                    "SELECT item_key,kind,path FROM git_source_items WHERE source_id=?",(source_id,))]
                by_key={item["key"]:item for item in current}
                by_key.update({item["key"]:item for item in selection})
                snapshot,github_id=_check_repository_owner(conn,profile_id,source_url.strip(),selection=list(by_key.values()),auto_publish=auto,
                                                             known_manifest_keys=json.loads(existing_source["manifest_keys"]))
            if preview_sha is not None and preview_sha != snapshot["sha"]:
                raise ValueError("The repository changed after preview. Refresh the preview and select the artifacts again.")
            if existing_source and snapshot["branch"] != existing_source["branch"]:
                raise ValueError("This repository is already connected on another branch. Disconnect it before changing branches.")
            owner,repo,*_=parse_github_source(snapshot["sourceUrl"])
            conn.execute("BEGIN IMMEDIATE")
            if existing_source:
                conn.execute("UPDATE git_sources SET source_url=?,github_owner=?,github_repo=?,error=NULL,auto_publish=? WHERE id=?",
                             (snapshot["sourceUrl"],owner,repo,int(auto),source_id))
            else:
                conn.execute("INSERT INTO git_sources(id,profile_id,source_url,github_owner,github_repo,repo_id,branch,sha,auto_publish,manifest_keys) VALUES(?,?,?,?,?,?,?,?,?,?)",
                             (source_id,profile_id,snapshot["sourceUrl"],owner,repo,str(snapshot["repoId"]),snapshot["branch"],snapshot["sha"],int(auto),json.dumps(snapshot.get("manifestKeys",[]))))
            _publish(conn,source_id,profile_id,snapshot,auto_publish=auto,expected_github_id=github_id,
                     expected_sha=previous_sha,allow_selected_keys={item["key"] for item in combined})
            handler.send_json(201,_connection(conn,source_id))
        except (ValueError,UnicodeError) as exc:
            if conn.in_transaction: conn.rollback()
            _send_error(handler,400,str(exc))
        except sqlite3.IntegrityError:
            if conn.in_transaction: conn.rollback()
            _send_error(handler,409,"This repository is already connected.")
        return True
    item_match=re.fullmatch(r"/api/git-sources/([0-9a-fA-F-]{36})/items/([0-9a-fA-F-]{36})",path)
    if item_match:
        source_id,artifact_id=item_match.groups()
        if handler.command != "DELETE":
            handler.send_response(405); handler.send_header("Allow","DELETE"); handler.end_headers(); return True
        profile_id,error=_profile(handler,conn,write=True)
        if error:
            _send_error(handler,401 if error.startswith("Sign in") else 403,error); return True
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT id FROM git_sources WHERE id=? AND profile_id=?",(source_id,profile_id)).fetchone()
        item=conn.execute("SELECT id FROM git_source_items WHERE source_id=? AND artifact_id=?",(source_id,artifact_id)).fetchone()
        if not row or not item:
            conn.rollback(); _send_error(handler,404,"Repository publication not found."); return True
        conn.execute("DELETE FROM git_source_items WHERE id=?",(item["id"],))
        remaining=conn.execute("SELECT COUNT(*) FROM git_source_items WHERE source_id=?",(source_id,)).fetchone()[0]
        if not remaining:
            conn.execute("DELETE FROM git_sources WHERE id=?",(source_id,))
            conn.commit(); handler.send_json(200,{"disconnected":True,"artifactId":artifact_id}); return True
        conn.commit(); handler.send_json(200,_connection(conn,source_id)); return True
    match=re.fullmatch(r"/api/git-sources/([0-9a-fA-F-]{36})(?:/(sync))?",path)
    if not match: return False
    source_id,action=match.groups()
    if (handler.command not in ("POST","DELETE") or
            (action == "sync" and handler.command != "POST") or
            (action is None and handler.command != "DELETE")):
        handler.send_response(405); handler.send_header("Allow","POST, DELETE"); handler.end_headers(); return True
    profile_id,error=_profile(handler,conn,write=True)
    if error:
        _send_error(handler,401 if error.startswith("Sign in") else 403,error); return True
    source=conn.execute("SELECT id,sha FROM git_sources WHERE id=? AND profile_id=?",(source_id,profile_id)).fetchone()
    if not source:
        _send_error(handler,404,"Repository connection not found."); return True
    if handler.command=="DELETE":
        conn.execute("BEGIN IMMEDIATE")
        # Deleting a connection leaves the published artifacts in place and
        # returns source-owned fields to normal human editing.
        conn.execute("DELETE FROM git_source_items WHERE source_id=?",(source_id,))
        conn.execute("DELETE FROM git_sources WHERE id=? AND profile_id=?",(source_id,profile_id))
        conn.commit(); handler.send_json(200,{"disconnected":True}); return True
    expected_sha=source["sha"]
    github_id=_github_id(conn,profile_id)
    try:
        connection=_sync(conn,source_id,profile_id)
        handler.send_json(200,connection)
    except ValueError as exc:
        _record_failure(conn,source_id,profile_id,expected_sha,github_id,exc)
        _send_error(handler,400,str(exc))
    return True


_refresh_started = False


def schedule_refresh(interval_seconds=60 * 60, stale_after_seconds=6 * 60 * 60):
    """Refresh connected repositories periodically from the app process."""
    global _refresh_started
    if _refresh_started:
        return
    _refresh_started = True

    def run():
        while True:
            from datetime import timedelta
            cutoff = (datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)).isoformat(timespec="milliseconds").replace("+00:00","Z")
            from server.db import get_db
            try:
                conn = get_db()
                try:
                    ids = [tuple(row) for row in conn.execute(
                        "SELECT id,profile_id,sha FROM git_sources WHERE COALESCE(last_attempt,last_sync) IS NULL OR COALESCE(last_attempt,last_sync)<? ORDER BY COALESCE(last_attempt,last_sync),id",(cutoff,))]
                finally:
                    conn.close()
            except Exception:
                threading.Event().wait(interval_seconds)
                continue
            for source_id,profile_id,expected_sha in ids:
                conn = get_db()
                github_id=None
                try:
                    github_id=_github_id(conn,profile_id)
                    if github_id:
                        _sync(conn,source_id,profile_id)
                    else:
                        _record_failure(conn,source_id,profile_id,expected_sha,None,"Verify your GitHub account before syncing this repository.")
                except Exception as exc:
                    try:
                        _record_failure(conn,source_id,profile_id,expected_sha,github_id,str(exc))
                    except sqlite3.Error:
                        pass
                finally:
                    conn.close()
                time.sleep(0.2)
            threading.Event().wait(interval_seconds)

    threading.Thread(target=run,name="git-source-refresh",daemon=True).start()


from server.api import _body
