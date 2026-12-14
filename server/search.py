"""Public search for contributions and listings that reference a destination URL."""
from __future__ import annotations

import json
import math
import os
import sqlite3
import hashlib
import threading
import urllib.request
import time
from collections import deque
from collections import OrderedDict

from server.content import destination, read_content
from server.listings import _listing
from server.practices import _practice_dto, _reply_dto, _accepted_answer_select, _attribution_select, _attribution_joins

_embedding_cache: OrderedDict[str, list[float]] = OrderedDict()
_embedding_lock = threading.Lock()
_provider_lock = threading.Lock()
_EMBEDDING_CACHE_LIMIT = 512
_provider_calls: deque[float] = deque()
_PROVIDER_CALLS_PER_MINUTE = 30
_EMBEDDING_BATCH_LIMIT = 64
_EMBEDDING_TOTAL_TIMEOUT = 6.0
_EMBEDDING_MODEL = "emb-gemma"
_refresh_lock = threading.Lock()
_refresh_thread: threading.Thread | None = None
_refresh_pending = False


def _embed(texts: list[str]) -> list[list[float]]:
    """Embed text through Lunaroute. Keys come only from the server environment."""
    key = os.environ.get("LUNAROUTE_API_KEY")
    if not key:
        return []
    normalized = [" ".join(text.split())[:4000] for text in texts]
    result: list[list[float] | None] = [None] * len(normalized)
    missing: dict[str, list[int]] = {}
    with _embedding_lock:
        for i, text in enumerate(normalized):
            digest = hashlib.sha256(text.encode()).hexdigest()
            vector = _embedding_cache.get(digest)
            if vector is not None:
                _embedding_cache.move_to_end(digest)
                result[i] = vector
            else:
                missing.setdefault(digest, []).append(i)
    if missing:
        # The lock wait and all provider requests share one wall-clock budget.
        deadline = time.monotonic() + _EMBEDDING_TOTAL_TIMEOUT
        if not _provider_lock.acquire(timeout=max(0.0, deadline - time.monotonic())):
            return [vector for vector in result if vector is not None]
        try:
            with _embedding_lock:
                missing = {digest: indices for digest, indices in missing.items() if digest not in _embedding_cache}
                for i, text in enumerate(normalized):
                    digest = hashlib.sha256(text.encode()).hexdigest()
                    if result[i] is None and digest in _embedding_cache:
                        result[i] = _embedding_cache[digest]
            if missing:
                unique = list(missing.items())
                dimension = next((len(vector) for vector in result if vector is not None), None)
                for offset in range(0, len(unique), _EMBEDDING_BATCH_LIMIT):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("Embedding request exceeded its total time budget")
                    chunk = unique[offset:offset + _EMBEDDING_BATCH_LIMIT]
                    now = time.monotonic()
                    while _provider_calls and _provider_calls[0] <= now - 60:
                        _provider_calls.popleft()
                    if len(_provider_calls) >= _PROVIDER_CALLS_PER_MINUTE:
                        raise RuntimeError("Semantic search is temporarily rate limited")
                    _provider_calls.append(now)
                    inputs = [normalized[indices[0]] for _, indices in chunk]
                    request = urllib.request.Request(
                        "https://gw.lunaroute.com/v1/embeddings",
                        data=json.dumps({"model": _EMBEDDING_MODEL, "input": inputs}).encode(),
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(request, timeout=min(3.0, remaining)) as response:
                        payload = json.loads(response.read())
                    entries = payload.get("data") if isinstance(payload, dict) else None
                    if not isinstance(entries, list) or len(entries) != len(chunk):
                        raise ValueError("Embedding response has an unexpected number of vectors")
                    ordered = [None] * len(chunk)
                    for entry in entries:
                        if not isinstance(entry, dict):
                            raise ValueError("Embedding response contains an invalid vector")
                        index, vector = entry.get("index"), entry.get("embedding")
                        if not isinstance(index, int) or index < 0 or index >= len(chunk) or ordered[index] is not None:
                            raise ValueError("Embedding response contains an invalid index")
                        if (not isinstance(vector, list) or not vector or
                                any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in vector)):
                            raise ValueError("Embedding response contains an invalid vector")
                        if dimension is None:
                            dimension = len(vector)
                        if len(vector) != dimension:
                            raise ValueError("Embedding response vector dimensions do not match")
                        ordered[index] = vector
                    if any(vector is None for vector in ordered):
                        raise ValueError("Embedding response is missing a vector")
                    with _embedding_lock:
                        for (digest, indices), vector in zip(chunk, ordered):
                            _embedding_cache[digest] = vector
                            _embedding_cache.move_to_end(digest)
                            for i in indices:
                                result[i] = vector
                        while len(_embedding_cache) > _EMBEDDING_CACHE_LIMIT:
                            _embedding_cache.popitem(last=False)
        finally:
            _provider_lock.release()
    return [vector for vector in result if vector is not None]


def _semantic_documents(conn):
    """Return the same recent public content and text used for semantic search."""
    docs = []
    for row in conn.execute(f"""SELECT p.*, (SELECT COUNT(*) FROM practice_replies c WHERE c.practice_id=p.id AND c.deleted_at IS NULL) AS reply_count, {_accepted_answer_select()},
          a.id AS author_id,a.display_name,a.picture_url,subj.title AS subject_title,subj.deleted_at AS subject_deleted_at,subj.category AS subject_category,{_attribution_select('p','a')}
          FROM practices p JOIN profiles a ON a.id=p.author_profile_id LEFT JOIN artifacts subj ON subj.id=p.subject_artifact_id {_attribution_joins('p')}
          WHERE p.deleted_at IS NULL ORDER BY p.published_at DESC LIMIT 60"""):
        body = read_content(json.loads(row["body"]) if row["body"] else {})
        docs.append(("practices", row, body["text"] + " " + " ".join(body["source_urls"])))
    for row in conn.execute(f"""SELECT r.*,a.id AS author_id,a.display_name,a.picture_url,{_attribution_select('r','a')}
          FROM practice_replies r JOIN profiles a ON a.id=r.author_profile_id {_attribution_joins('r')}
          LEFT JOIN practices p ON p.id=r.practice_id LEFT JOIN artifacts subj ON subj.id=r.artifact_id
          WHERE r.deleted_at IS NULL AND (r.practice_id IS NULL OR p.deleted_at IS NULL) AND (r.artifact_id IS NULL OR subj.deleted_at IS NULL)
          ORDER BY r.published_at DESC LIMIT 60"""):
        body = read_content(json.loads(row["body"]) if row["body"] else {})
        docs.append(("replies", row, body["text"] + " " + " ".join(body["source_urls"])))
    for row in conn.execute("""SELECT id,title,description,reader_description,instructions,source_url
            FROM artifacts WHERE deleted_at IS NULL ORDER BY created_at DESC LIMIT 60"""):
        instruction = read_content(json.loads(row["instructions"]) if row["instructions"] else {})
        docs.append(("listings", row, " ".join((row["title"] or "", row["description"] or "",
            row["reader_description"] or "", instruction["text"], row["source_url"] or ""))))
    return docs


def _embedding_digest(text: str) -> str:
    return hashlib.sha256(" ".join(text.split())[:4000].encode()).hexdigest()


def _document_vectors(conn, docs):
    """Return stored vectors for (kind, row, text) tuples, embedding misses."""
    if not docs:
        return []
    digests = [(kind, row["id"], _embedding_digest(text[:500])) for kind, row, text in docs]
    found = {}
    for kind, item_id, digest in digests:
        entry = conn.execute(
            "SELECT content_hash,embedding FROM semantic_embeddings WHERE kind=? AND item_id=? AND model=?",
            (kind, item_id, _EMBEDDING_MODEL),
        ).fetchone()
        if not entry or entry["content_hash"] != digest:
            continue
        try:
            vector = json.loads(entry["embedding"])
            if isinstance(vector, list) and vector and all(isinstance(v, (int, float)) and math.isfinite(v) for v in vector):
                found[(kind, item_id)] = vector
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
    missing = [i for i, (kind, row, _) in enumerate(docs) if (kind, row["id"]) not in found]
    if missing:
        try:
            vectors = _embed([docs[i][2][:500] for i in missing])
        except Exception:
            vectors = []
        if len(vectors) == len(missing):
            indexed = list(zip(missing, vectors))
            path = conn.execute("PRAGMA database_list").fetchone()[2]
            if path:
                # The provider call is complete before acquiring a write lock.
                persist_conn = None
                try:
                    persist_conn = sqlite3.connect(path, timeout=1)
                    persist_conn.row_factory = sqlite3.Row
                    persist_conn.execute("BEGIN IMMEDIATE")
                    current = _semantic_documents(persist_conn)
                    current_hashes = {(kind, row["id"]): _embedding_digest(text[:500])
                                      for kind, row, text in current}
                    for i, vector in indexed:
                        kind, row, _ = docs[i]
                        if current_hashes.get((kind, row["id"])) != digests[i][2]:
                            continue
                        found[(kind, row["id"])] = vector
                        persist_conn.execute(
                            "INSERT INTO semantic_embeddings(kind,item_id,model,content_hash,embedding) VALUES(?,?,?,?,?) "
                            "ON CONFLICT(kind,item_id,model) DO UPDATE SET content_hash=excluded.content_hash,embedding=excluded.embedding",
                            (kind, row["id"], _EMBEDDING_MODEL, digests[i][2], json.dumps(vector, separators=(",", ":"))),
                        )
                    persist_conn.commit()
                except Exception:
                    if persist_conn is not None and persist_conn.in_transaction:
                        persist_conn.rollback()
                finally:
                    if persist_conn is not None:
                        persist_conn.close()
            else:
                for i, vector in indexed:
                    kind, row, _ = docs[i]
                    found[(kind, row["id"])] = vector
                    conn.execute(
                        "INSERT INTO semantic_embeddings(kind,item_id,model,content_hash,embedding) VALUES(?,?,?,?,?) "
                        "ON CONFLICT(kind,item_id,model) DO UPDATE SET content_hash=excluded.content_hash,embedding=excluded.embedding",
                        (kind, row["id"], _EMBEDDING_MODEL, digests[i][2], json.dumps(vector, separators=(",", ":"))),
                    )
    return [found.get((kind, row["id"])) for kind, row, _ in docs]


def _warm_embedding_index() -> None:
    from server.db import get_db
    conn = get_db()
    try:
        docs = _semantic_documents(conn)
        for offset in range(0, len(docs), _EMBEDDING_BATCH_LIMIT):
            _document_vectors(conn, docs[offset:offset + _EMBEDDING_BATCH_LIMIT])
        if conn.in_transaction:
            conn.rollback()
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""DELETE FROM semantic_embeddings WHERE
            (kind='practices' AND NOT EXISTS (SELECT 1 FROM practices p WHERE p.id=item_id AND p.deleted_at IS NULL)) OR
            (kind='replies' AND NOT EXISTS (SELECT 1 FROM practice_replies r LEFT JOIN practices p ON p.id=r.practice_id
                LEFT JOIN artifacts a ON a.id=r.artifact_id WHERE r.id=item_id AND r.deleted_at IS NULL
                AND (r.practice_id IS NULL OR p.deleted_at IS NULL) AND (r.artifact_id IS NULL OR a.deleted_at IS NULL))) OR
            (kind='listings' AND NOT EXISTS (SELECT 1 FROM artifacts a WHERE a.id=item_id AND a.deleted_at IS NULL))""")
        conn.commit()
    finally:
        conn.close()


def schedule_embedding_refresh() -> None:
    """Coalesce a startup/write refresh into a daemon worker."""
    global _refresh_thread, _refresh_pending
    if not os.environ.get("LUNAROUTE_API_KEY"):
        return
    with _refresh_lock:
        if _refresh_thread is not None and _refresh_thread.is_alive():
            _refresh_pending = True
            return

        def run():
            global _refresh_thread, _refresh_pending
            while True:
                try:
                    _warm_embedding_index()
                except Exception:
                    pass  # Search can fill a missing vector on demand.
                with _refresh_lock:
                    if _refresh_pending:
                        _refresh_pending = False
                        continue
                    _refresh_thread = None
                    return

        _refresh_thread = threading.Thread(target=run, name="semantic-embedding-refresh", daemon=True)
        _refresh_thread.start()


def _semantic_search(conn, query, viewer_id, viewer_grouped):
    """Return up to five relevant public records across all sections."""
    docs = _semantic_documents(conn)
    if not docs:
        return {"practices": [], "replies": [], "listings": []}
    query_vectors = _embed([query])
    if len(query_vectors) != 1:
        return {"practices": [], "replies": [], "listings": []}
    q = query_vectors[0]
    vectors = _document_vectors(conn, docs)
    ranked = []
    for doc, vector in zip(docs, vectors):
        if vector is None or len(vector) != len(q):
            continue
        denom = (sum(x*x for x in q) * sum(x*x for x in vector)) ** 0.5
        score = sum(a*b for a, b in zip(q, vector)) / denom if denom else 0
        ranked.append((score, doc))
    output = {"practices": [], "replies": [], "listings": []}
    if not ranked:
        return {"practices": [], "replies": [], "listings": []}
    best_score = max(score for score, _ in ranked)
    cutoff = max(0.65, best_score - 0.03)
    for score, (kind, row, _) in sorted(ranked, key=lambda pair: pair[0], reverse=True):
        if score < cutoff or sum(len(rows) for rows in output.values()) >= 5:
            continue
        output[kind].append(row)
    practices = [_practice_dto(row) for row in output["practices"]]
    replies = [_reply_dto(row) for row in output["replies"]]
    from server.artifacts import read_artifacts
    artifact_ids = [row["id"] for row in output["listings"]]
    listings = read_artifacts(conn, "a.deleted_at IS NULL AND a.id IN (" + ",".join("?" for _ in artifact_ids) + ")",
                              artifact_ids, viewer_id, viewer_grouped=viewer_grouped) if artifact_ids else []
    listings_by_id = {item["id"]: item for item in listings}
    listings = [listings_by_id[row["id"]] for row in output["listings"] if row["id"] in listings_by_id]
    for item in listings:
        item["profileName"] = item["author"].get("owner", item["author"])["display_name"]
    from server.reactions import decorate_practices, decorate_replies
    decorate_practices(conn, practices, viewer_id, viewer_grouped=viewer_grouped)
    decorate_replies(conn, replies, viewer_id, viewer_grouped=viewer_grouped)
    output["practices"], output["replies"], output["listings"] = practices, replies, listings
    return output


def search_text(conn: sqlite3.Connection, value: object, viewer_id=None, *, viewer_grouped=True) -> dict:
    """Search public content lexically, adding semantic matches when available."""
    results = _keyword_search(conn, value, viewer_id, viewer_grouped=viewer_grouped)
    if not isinstance(value, str) or len(" ".join(value.split())) < 2:
        return results
    if not os.environ.get("LUNAROUTE_API_KEY"):
        return results
    try:
        semantic = _semantic_search(conn, " ".join(value.split()), viewer_id, viewer_grouped)
    except Exception:
        # Search must remain useful when the optional embedding service is down.
        return results
    for kind in results:
        seen = {item["id"] for item in results[kind]}
        for item in semantic[kind]:
            if item["id"] not in seen and len(results[kind]) < 20:
                results[kind].append(item)
                seen.add(item["id"])
    return results


def _keyword_search(conn: sqlite3.Connection, value: object, viewer_id=None, *, viewer_grouped=True) -> dict:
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
                  {_accepted_answer_select()},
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
        f"""SELECT p.*, (SELECT COUNT(*) FROM practice_replies c WHERE c.practice_id=p.id) AS reply_count, {_accepted_answer_select()}, a.id AS author_id, a.display_name, a.picture_url, subj.title AS subject_title, subj.deleted_at AS subject_deleted_at, subj.category AS subject_category, {_attribution_select('p', 'a')}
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
