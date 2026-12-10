"""Public search for contributions and listings that reference a destination URL."""
from __future__ import annotations

import json
import sqlite3

from server.content import destination, read_content
from server.listings import _listing
from server.practices import _practice_dto, _reply_dto, _attribution_select, _attribution_joins


def search_text(conn: sqlite3.Connection, value: object, viewer_id=None, *, viewer_grouped=True) -> dict:
    """Find public Practices, comments, Skills, and Bundles by readable text."""
    if not isinstance(value, str):
        raise ValueError("Enter a search term.")
    term = " ".join(value.split())
    if len(term) > 120:
        raise ValueError("Search terms must be 120 characters or fewer.")
    empty = {"practices": [], "replies": [], "listings": []}
    if len(term) < 2:
        return empty
    needle = term.casefold()

    def contains_text(value):
        return isinstance(value, str) and needle in value.casefold()

    def body_text(serialized):
        try:
            return read_content(json.loads(serialized))
        except (TypeError, ValueError, json.JSONDecodeError):
            return {"text": "", "source_urls": []}

    practice_rows = conn.execute(
        f"""SELECT p.*, (SELECT COUNT(*) FROM practice_replies c
                  WHERE c.practice_id=p.id AND c.deleted_at IS NULL) AS reply_count,
                  a.id AS author_id, a.display_name, a.picture_url,
                  subj.title AS subject_title, subj.deleted_at AS subject_deleted_at,
                  subj.category AS subject_category, {_attribution_select('p', 'a')}
           FROM practices p JOIN profiles a ON a.id=p.author_profile_id
           LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id
           {_attribution_joins('p')}
           WHERE p.deleted_at IS NULL ORDER BY p.published_at DESC, p.id DESC"""
    )
    practices = []
    for row in practice_rows:
        content = body_text(row["body"])
        searchable = " ".join((content["text"], *content["source_urls"], row["subject_title"] or ""))
        if contains_text(searchable):
            practices.append(_practice_dto(row))
            if len(practices) == 20:
                break

    comment_rows = conn.execute(
        f"""SELECT r.*, a.id AS author_id, a.display_name, a.picture_url,
                  {_attribution_select('r', 'a')}
           FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id
           {_attribution_joins('r')}
           LEFT JOIN practices p ON p.id=r.practice_id
           LEFT JOIN artifacts subject ON subject.id=r.artifact_id
           WHERE r.deleted_at IS NULL AND (r.practice_id IS NULL OR p.deleted_at IS NULL)
             AND (r.artifact_id IS NULL OR subject.deleted_at IS NULL)
           ORDER BY r.published_at DESC, r.id DESC"""
    )
    replies = []
    for row in comment_rows:
        content = body_text(row["body"])
        searchable = " ".join((content["text"], *content["source_urls"]))
        if contains_text(searchable):
            replies.append(_reply_dto(row))
            if len(replies) == 20:
                break

    from server.artifacts import read_artifacts
    from server.reactions import decorate_practices, decorate_replies

    # Check compact artifact metadata first, then parse instructions only when the
    # searchable card fields do not match. Full card DTOs are hydrated for matches.
    artifact_rows = conn.execute(
        """SELECT a.id, a.title, a.description, a.reader_description, a.instructions, a.github_owner, a.github_repo,
                  a.github_folder, a.source_url
           FROM artifacts a WHERE a.deleted_at IS NULL ORDER BY a.created_at DESC,a.id"""
    )
    artifact_ids = []
    for row in artifact_rows:
        metadata = " ".join(row[key] or "" for key in (
            "title", "description", "reader_description", "github_owner", "github_repo", "github_folder", "source_url"
        ))
        matched = contains_text(metadata)
        if not matched:
            instruction_content = body_text(row["instructions"])
            matched = contains_text(" ".join((instruction_content["text"], *instruction_content["source_urls"])))
        if matched:
            artifact_ids.append(row["id"])
            if len(artifact_ids) == 20:
                break
    listings = []
    if artifact_ids:
        marks = ",".join("?" for _ in artifact_ids)
        for item in read_artifacts(conn, f"a.id IN ({marks})", tuple(artifact_ids), viewer_id, viewer_grouped=viewer_grouped):
            item["profileName"] = item["author"].get("owner", item["author"])["display_name"]
            listings.append(item)

    # Keep support for installations that still have an un-migrated listing row.
    rows = conn.execute(
        """SELECT l.*, p.display_name AS profile_name, p.display_name AS owner_name,
                  p.picture_url AS owner_picture, b.name AS bot_name, b.picture_url AS bot_picture
           FROM github_listings l JOIN profiles p ON p.id=l.profile_id
           LEFT JOIN bots b ON b.id=l.actor_bot_id
           WHERE NOT EXISTS (SELECT 1 FROM artifacts a WHERE a.id=l.id)
           ORDER BY l.created_at DESC, l.id"""
    )
    if len(listings) < 20:
        for row in rows:
            searchable = " ".join((row["name"], row["source_url"], row["github_owner"], row["github_repo"], row["github_folder"]))
            if contains_text(searchable):
                listings.append({**_listing(row), "profileName": row["profile_name"] or "Open Practices contributor"})
                if len(listings) == 20:
                    break

    decorate_practices(conn, practices, viewer_id, viewer_grouped=viewer_grouped)
    decorate_replies(conn, replies, viewer_id, viewer_grouped=viewer_grouped)
    return {"practices": practices, "replies": replies, "listings": listings[:20]}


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
