"""Incoming activity on contributions owned by the current viewer."""
from __future__ import annotations

import base64
import json
import sqlite3
from urllib.parse import quote

from server.content import read_content
from server.groups import member_ids


PAGE_SIZE = 30


def _decode_cursor(value: str) -> tuple[str, str]:
    try:
        if len(value) > 1024:
            raise ValueError
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        pair = json.loads(raw)
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(s, str) and s for s in pair):
            raise ValueError
        return pair[0], pair[1]
    except (ValueError, RecursionError) as exc:
        raise ValueError("Invalid inbox cursor.") from exc


def _excerpt(body: str) -> str:
    text = " ".join(read_content(json.loads(body))["text"].split())
    return text if len(text) <= 180 else text[:179].rstrip() + "…"


def _event_query(conn: sqlite3.Connection, profile_id: str, actor=None, *, group_reactions=True) -> tuple[str, list[str]]:
    if not conn.in_transaction:
        conn.execute("BEGIN")
    members = [profile_id] if actor else member_ids(conn, profile_id)
    # Content tables already reflect bearer scopes. Reactions are selections on
    # somebody else's post, so check the reacting identity separately.
    restricted = actor and (actor["user_scope"] != "all" or actor["content_scope"] != "all")
    allowed_reaction = "AND token_allows(r.profile_id, 'reaction', '')" if restricted else ""
    actor_group = "r.profile_id" if actor else "COALESCE(g.primary_profile_id, r.profile_id)"
    group_join = "" if actor else "LEFT JOIN profile_group_members g ON g.profile_id=r.profile_id"
    return f"""
        WITH mine(id) AS (VALUES {','.join('(?)' for _ in members)}),
        publications(kind, id, section, recipient) AS (
            SELECT 'practice', id, 'practices', author_profile_id FROM practices WHERE deleted_at IS NULL
              AND author_profile_id IN mine
            UNION ALL
            SELECT category, id, 'artifacts', profile_id FROM artifacts WHERE deleted_at IS NULL
              AND profile_id IN mine
        ),
        my_comments AS (
            SELECT c.id, c.author_profile_id AS recipient, COALESCE(c.practice_id, c.artifact_id) AS root_id,
                   CASE WHEN c.practice_id IS NULL THEN 'artifacts' ELSE 'practices' END AS section
            FROM practice_replies c
            WHERE c.author_profile_id IN mine AND c.deleted_at IS NULL AND (
                EXISTS (SELECT 1 FROM practices p WHERE p.id=c.practice_id)
                OR EXISTS (SELECT 1 FROM artifacts a WHERE a.id=c.artifact_id AND a.deleted_at IS NULL))
        ),
        targets(kind, id, reaction_type, root_id, section, recipient) AS (
            SELECT kind, id, CASE section WHEN 'artifacts' THEN 'artifact' ELSE 'practice' END, id, section, recipient
              FROM publications
            UNION ALL SELECT 'comment', id, 'reply', root_id, section, recipient FROM my_comments
        ),
        incoming_comments(id, kind, target_kind, target_id, section, root_id, recipient) AS (
            SELECT c.id, 'comment', p.kind, p.id, p.section, p.id, p.recipient
              FROM publications p JOIN practice_replies c
                ON (p.section='practices' AND c.practice_id=p.id)
                OR (p.section='artifacts' AND c.artifact_id=p.id)
             WHERE NOT EXISTS (SELECT 1 FROM my_comments parent WHERE parent.id=c.reply_to_id)
            UNION ALL
            SELECT c.id, 'reply', 'comment', parent.id, parent.section, parent.root_id, parent.recipient
              FROM my_comments parent JOIN practice_replies c ON c.reply_to_id=parent.id
        ),
        reactions AS (
            SELECT r.reaction, r.profile_id, r.created_at, t.*, {actor_group} AS actor_group,
                   row_number() OVER (PARTITION BY r.reaction, t.kind, t.id, {actor_group}
                                      ORDER BY r.created_at DESC, r.profile_id) AS rank
            FROM targets t CROSS JOIN practice_reactions r ON r.target_type=t.reaction_type AND r.target_id=t.id
            {group_join}
            WHERE r.profile_id NOT IN mine {allowed_reaction}
        ),
        events(id, stamp, kind, actor_id, bot_id, target_kind, target_id, section, root_id, comment_id, body_type, body_id, seen_key, recipient) AS (
            SELECT 'reaction:' || reaction_type || ':' || id || ':' || actor_group || ':' || reaction,
                   created_at, reaction, profile_id, NULL, kind, id, section, root_id,
                   CASE WHEN kind='comment' THEN id END, reaction_type, id,
                   'reaction:' || reaction_type || ':' || id || ':' || profile_id || ':' || reaction, recipient
              FROM reactions {"WHERE rank=1" if group_reactions else ""}
            UNION ALL
            SELECT 'comment:' || c.id, c.published_at, i.kind, c.author_profile_id,
                   c.author_bot_id, i.target_kind, i.target_id, i.section, i.root_id, c.id, 'reply', c.id, 'comment:' || c.id, i.recipient
              FROM incoming_comments i JOIN practice_replies c ON c.id=i.id
             WHERE c.deleted_at IS NULL AND c.author_profile_id NOT IN mine
            UNION ALL
            SELECT 'practice:' || child.id || ':' || p.kind, child.published_at, 'reply',
                   child.author_profile_id, child.author_bot_id, p.kind, p.id,
                   'practices', child.id, NULL, 'practice', child.id, 'practice:' || child.id, p.recipient
              FROM publications p JOIN practices child
                ON (p.section='practices' AND child.parent_practice_id=p.id)
                OR (p.section='artifacts' AND child.subject_artifact_id=p.id)
             WHERE child.deleted_at IS NULL AND child.author_profile_id NOT IN mine
        )
    """, members


def inbox_status(conn: sqlite3.Connection, profile_id: str) -> dict:
    query, members = _event_query(conn, profile_id)
    row = conn.execute(query + """
        SELECT EXISTS (
            SELECT 1 FROM events e WHERE NOT EXISTS (
                SELECT 1 FROM inbox_seen s WHERE s.profile_id=e.recipient
                    AND s.event_key=e.seen_key AND s.stamp=e.stamp
            )
        )
    """, members).fetchone()
    return {"hasUnread": bool(row[0])}


def open_inbox(conn: sqlite3.Connection, profile_id: str) -> dict:
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    # A displayed reaction may represent several linked profiles' selections.
    query, members = _event_query(conn, profile_id, group_reactions=False)
    conn.execute(query + """
        INSERT OR IGNORE INTO inbox_seen(profile_id, event_key, stamp)
        SELECT recipient, seen_key, stamp FROM events
    """, members)
    return list_inbox(conn, profile_id)


def list_inbox(conn: sqlite3.Connection, profile_id: str, cursor: str | None = None, *, actor=None) -> dict:
    query, params = _event_query(conn, profile_id, actor)
    older = ""
    if cursor is not None:
        older = "WHERE (e.stamp, e.id) < (?, ?)"
        params.extend(_decode_cursor(cursor))
    rows = conn.execute(query + f"""
        SELECT e.*, COALESCE(b.name, NULLIF(person.display_name,''), 'Contributor') AS actor_name
          FROM events e JOIN profiles person ON person.id=e.actor_id
          LEFT JOIN bots b ON b.id=e.bot_id
          {older} ORDER BY e.stamp DESC, e.id DESC LIMIT ?
    """, (*params, PAGE_SIZE + 1)).fetchall()
    page = rows[:PAGE_SIZE]
    items = []
    for row in page:
        kind = row["target_kind"]
        label = {"practice": "your Practice", "comment": "your comment", "skill": "your Skill", "bundle": "your Bundle"}[kind]
        if kind in ("skill", "bundle"):
            title = conn.execute("SELECT title FROM artifacts WHERE id=?", (row["target_id"],)).fetchone()[0]
            label += f' “{title}”'
        excerpt = ""
        if row["body_type"] in ("practice", "reply"):
            table = "practices" if row["body_type"] == "practice" else "practice_replies"
            body = conn.execute(f"SELECT body FROM {table} WHERE id=?", (row["body_id"],)).fetchone()[0]
            excerpt = _excerpt(body)
        url = f'/{row["section"]}/{quote(row["root_id"], safe="")}'
        if row["comment_id"]:
            url += "?reply=" + quote(row["comment_id"], safe="")
        items.append({"id": row["id"], "kind": row["kind"], "actorName": row["actor_name"],
                      "targetLabel": label, "excerpt": excerpt, "url": url, "createdAt": row["stamp"]})
    next_cursor = None
    if len(rows) > PAGE_SIZE:
        last = page[-1]
        raw = json.dumps([last["stamp"], last["id"]]).encode()
        next_cursor = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return {"items": items, "nextCursor": next_cursor}
