"""Public search for contributions and listings that reference a destination URL."""
from __future__ import annotations

import json
import sqlite3

from server.content import destination, read_content
from server.listings import _listing
from server.practices import _practice_dto, _reply_dto, _attribution_select, _attribution_joins


def search_destination(conn: sqlite3.Connection, value: object) -> dict:
    """Return matching public records without resolving or fetching their URLs."""
    requested = destination(value)
    if requested is None:
        raise ValueError("Enter a valid http or https URL.")

    practices = []
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, {_attribution_select('p', 'a')}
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
           JOIN practices p ON p.id=r.practice_id
           WHERE r.deleted_at IS NULL AND p.deleted_at IS NULL ORDER BY r.published_at DESC, r.id DESC"""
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
    legacy_ids = {item["id"] for item in listings}
    rows = conn.execute("SELECT a.*,p.display_name AS profile_name,b.name AS bot_name FROM artifacts a JOIN profiles p ON p.id=a.profile_id LEFT JOIN bots b ON b.id=a.actor_bot_id WHERE a.deleted_at IS NULL AND a.source_url IS NOT NULL ORDER BY a.created_at DESC,a.id").fetchall()
    for row in rows:
        if row["id"] in legacy_ids or destination(row["source_url"]) != requested: continue
        listings.append({"id":row["id"],"profileId":row["profile_id"],"category":row["category"],"name":row["title"],"title":row["title"],"slug":row["slug"],"description":row["description"],"sourceUrl":row["source_url"],"githubOwner":row["github_owner"],"githubRepo":row["github_repo"],"githubFolder":row["github_folder"],"profileName":row["profile_name"] or "Open Practices contributor","author":{"id":row["profile_id"],"type":row["actor_type"],"is_bot":row["actor_type"]=="bot","display_name":row["bot_name"] if row["actor_type"]=="bot" else row["profile_name"] or "Open Practices contributor"}})
    return {"practices": practices, "replies": replies, "listings": listings}
