"""Public search for contributions and listings that reference a destination URL."""
from __future__ import annotations

import json
import sqlite3

from server.content import destination, read_content
from server.listings import _listing
from server.practices import _practice_dto, _reply_dto, _attribution_select, _attribution_joins


def search_destination(conn: sqlite3.Connection, value: object, viewer_id=None, *, viewer_grouped=True) -> dict:
    """Return matching public records without resolving or fetching their URLs."""
    requested = destination(value)
    if requested is None:
        raise ValueError("Enter a valid http or https URL.")

    practices = []
    rows = conn.execute(
        f"""SELECT p.*, (SELECT COUNT(*) FROM practice_replies c WHERE c.practice_id=p.id) AS reply_count, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, subj.category AS subject_category, {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id {_attribution_joins('p')}
           WHERE p.deleted_at IS NULL ORDER BY p.published_at DESC, p.id DESC"""
    ).fetchall()
    for row in rows:
        body = json.loads(row["body"]) if row["body"] else None
        if body and any(destination(url) == requested for url in read_content(body)["source_urls"]):
            practices.append(_practice_dto(row))

    replies = []
    rows = conn.execute(
        f"""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url, {_attribution_select('r', 'a')}
           FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id {_attribution_joins('r')}
           LEFT JOIN practices p ON p.id=r.practice_id LEFT JOIN artifacts subject ON subject.id=r.artifact_id
           WHERE r.deleted_at IS NULL AND p.deleted_at IS NULL AND subject.deleted_at IS NULL ORDER BY r.published_at DESC, r.id DESC"""
    ).fetchall()
    for row in rows:
        body = json.loads(row["body"]) if row["body"] else None
        if body and any(destination(url) == requested for url in read_content(body)["source_urls"]):
            replies.append(_reply_dto(row))

    listings = []
    rows = conn.execute(
        """SELECT l.*, p.display_name AS profile_name, p.display_name AS owner_name, p.picture_url AS owner_picture,
           b.name AS bot_name, b.picture_url AS bot_picture
           FROM github_listings l JOIN profiles p ON p.id=l.profile_id LEFT JOIN bots b ON b.id=l.actor_bot_id
           WHERE NOT EXISTS (SELECT 1 FROM artifacts a WHERE a.id=l.id)
           ORDER BY l.created_at DESC, l.id"""
    ).fetchall()
    for row in rows:
        if destination(row["source_url"]) == requested:
            listings.append({
                **_listing(row),
                "profileName": row["profile_name"] or "Open Practices contributor",
            })
    from server.artifacts import read_artifacts
    from server.reactions import decorate_practices, decorate_replies
    conn.create_function("destination", 1, destination, deterministic=True)
    matches = read_artifacts(conn, "a.deleted_at IS NULL AND destination(a.source_url)=?", (requested,), viewer_id, viewer_grouped=viewer_grouped)
    for item in matches:
        item["profileName"] = item["author"].get("owner", item["author"])["display_name"]
        listings.append(item)
    decorate_practices(conn, practices, viewer_id, viewer_grouped=viewer_grouped)
    decorate_replies(conn, replies, viewer_id, viewer_grouped=viewer_grouped)
    return {"practices": practices, "replies": replies, "listings": listings}
