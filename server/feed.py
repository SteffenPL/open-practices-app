"""Page all public contributions by publication time, then UUID."""
from server.artifacts import read_artifacts
from server.practices import list_practices
from server.reactions import decorate_practices


def read_feed(conn, viewer, grouped, limit, before, before_id):
    limit = max(1, min(limit, 100))
    if not conn.in_transaction:
        conn.execute("BEGIN")
    cursor = "WHERE (published_at, id) < (?, ?)" if before else ""
    params = [before, before_id] if before else []
    rows = conn.execute(f"""
        SELECT * FROM (
            SELECT published_at, id, 'practice' AS kind FROM practices WHERE deleted_at IS NULL
            UNION ALL
            SELECT created_at, id, category FROM artifacts WHERE deleted_at IS NULL
        ) {cursor} ORDER BY published_at DESC, id DESC LIMIT ?
    """, (*params, limit + 1)).fetchall()
    page = rows[:limit]
    ids = [row["id"] for row in page if row["kind"] != "practice"]
    items = {}
    practice_count = len(page) - len(ids)
    if practice_count:
        practices, _ = list_practices(conn, practice_count, before, before_id)
        decorate_practices(conn, practices, viewer, viewer_grouped=grouped)
        items.update((item["id"], item) for item in practices)
    if ids:
        marks = ",".join("?" for _ in ids)
        artifacts = read_artifacts(conn, f"a.id IN ({marks}) AND a.deleted_at IS NULL", ids, viewer, viewer_grouped=grouped)
        items.update((item["id"], {**item, "published_at": item["createdAt"]}) for item in artifacts)
    return {"items": [items[row["id"]] for row in page], "has_more": len(rows) > limit}
