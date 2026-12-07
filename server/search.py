"""Public search for contributions and listings that reference a destination URL."""
from __future__ import annotations

import json
import sqlite3

from server.content import destination, read_content
from server.listings import _listing
from server.practices import (_attribution_joins, _attribution_select,
                              _practice_dto, _reply_dto)


def search_destination(conn: sqlite3.Connection, value: object) -> dict:
    """Return matching public records without resolving or fetching their URLs."""
    requested = destination(value)
    if requested is None:
        raise ValueError("Enter a valid http or https URL.")

    practices = []
    rows = conn.execute(
        f"""SELECT p.*, a.id AS author_id, {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id
           {_attribution_joins('p')}
           WHERE p.deleted_at IS NULL ORDER BY p.published_at DESC, p.id DESC"""
    ).fetchall()
    for row in rows:
        body = json.loads(row["body"]) if row["body"] else None
        if body and any(destination(url) == requested for url in read_content(body)["source_urls"]):
            practices.append(_practice_dto(row))

    replies = []
    rows = conn.execute(
        f"""SELECT r.*, a.id AS author_id, {_attribution_select('r', 'a')}
           FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id
           {_attribution_joins('r')}
           JOIN practices p ON p.id=r.practice_id
           WHERE r.deleted_at IS NULL AND p.deleted_at IS NULL ORDER BY r.published_at DESC, r.id DESC"""
    ).fetchall()
    for row in rows:
        body = json.loads(row["body"]) if row["body"] else None
        if body and any(destination(url) == requested for url in read_content(body)["source_urls"]):
            replies.append(_reply_dto(row))

    listings = []
    rows = conn.execute(
        """SELECT l.*, p.display_name AS profile_name,
                  p.display_name AS owner_name, p.picture_url AS owner_picture,
                  b.name AS bot_name, b.picture_url AS bot_picture
           FROM github_listings l JOIN profiles p ON p.id=l.profile_id
           LEFT JOIN bots b ON b.id=l.actor_bot_id
           ORDER BY l.created_at DESC, l.id"""
    ).fetchall()
    for row in rows:
        if destination(row["source_url"]) == requested:
            listings.append({
                **_listing(row),
                "profileName": row["profile_name"] or "Open Practices contributor",
            })
    return {"practices": practices, "replies": replies, "listings": listings}
