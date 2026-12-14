import json
import hashlib
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from server.db import initialize_schema
from server.api import handle_api
from server.listings import add_listing
from server.practices import create_practice, create_reply, delete_contribution
from server.search import search_destination, search_text


def body(*nodes):
    return {"root": {"type": "root", "children": list(nodes)}}


def text(value):
    return {"type": "paragraph", "children": [{"type": "text", "text": value}]}


def link(url):
    return {"type": "paragraph", "children": [{"type": "link", "url": url, "children": [{"type": "text", "text": "tool"}]}]}


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        initialize_schema(self.conn)
        self.conn.execute("INSERT INTO profiles(id, google_subject, display_name) VALUES ('profile-1', 'subject-1', 'Contributor')")
        self.conn.commit()
        self.profile = {"id": "profile-1"}

    def tearDown(self):
        self.conn.close()

    def test_search_matches_inline_links_preview_cards_and_plain_urls_by_destination(self):
        base = "https://github.com/Owner/repo/tree/main/tools/alpha"
        practice = create_practice(self.conn, self.profile, body(
            link("https://GITHUB.com/Owner/repo/tree/main/tools/alpha"),
            {"type": "url-preview", "url": "https://github.com/owner/repo/tree/main/tools/alpha", "title": "Repository tool"},
            text("Also see https://github.com/owner/repo/tree/main/tools/alpha."),
        ))
        create_practice(self.conn, self.profile, body(link("https://github.com/owner/repo/tree/main/tools/beta")))
        results = search_destination(self.conn, "https://github.com/Owner/repo/tree/main/tools/alpha")
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])

    def test_paths_separate_tools_and_search_includes_replies_and_folder_listings(self):
        parent = create_practice(self.conn, self.profile, body(text("A discussion")))
        reply = create_reply(self.conn, self.profile, parent["id"], body(link("https://github.com/owner/repo/tree/main/tools/alpha")))
        listing = add_listing(self.conn, "profile-1", "skill", "https://github.com/owner/repo/tree/main/tools/alpha")

        results = search_destination(self.conn, "https://github.com/owner/repo/tree/main/tools/alpha")
        self.assertEqual(results["practices"], [])
        self.assertEqual([item["id"] for item in results["replies"]], [reply["id"]])
        self.assertEqual(results["replies"][0]["permalink"], f"/#/practices/{parent['id']}?reply={reply['id']}")
        self.assertEqual([item["id"] for item in results["listings"]], [listing["id"]])
        self.assertEqual(results["listings"][0]["githubFolder"], "tools/alpha")
        self.assertEqual(search_destination(self.conn, "https://github.com/owner/repo/tree/main/tools/beta")["listings"], [])

    def test_search_results_keep_bot_author_and_current_listing_identity(self):
        self.conn.execute("INSERT INTO bots(id, owner_profile_id, name, picture_url, is_default, created_at) VALUES ('bot-1', 'profile-1', 'Search bot', 'https://example.test/bot.png', 0, 'now')")
        actor = {"actor_type": "bot", "bot_id": "bot-1"}
        url = "https://github.com/owner/repo"
        practice = create_practice(self.conn, self.profile, body(link(url)), actor=actor)
        reply = create_reply(self.conn, self.profile, practice["id"], body(link(url)), actor=actor)
        listing = add_listing(self.conn, "profile-1", "skill", url, actor=actor)
        results = search_destination(self.conn, url)
        self.assertEqual(results["practices"][0]["author"]["display_name"], "Search bot")
        self.assertTrue(results["practices"][0]["author"]["is_bot"])
        self.assertEqual(results["replies"][0]["author"]["bot_id"], "bot-1")
        self.assertEqual(results["listings"][0]["id"], listing["id"])
        self.assertEqual(results["listings"][0]["author"]["picture_url"], "https://example.test/bot.png")

    def test_migrated_search_uses_current_artifact_and_omits_removed_artifact(self):
        old=add_listing(self.conn,"profile-1","skill","https://github.com/owner/old","Old")
        self.conn.execute("INSERT INTO artifacts(id,profile_id,category,title,slug,source_url,github_owner,github_repo) VALUES(?,?,?,?,?,?,?,?)",
                          (old["id"],"profile-1","skill","Current","current","https://github.com/owner/new","owner","new"))
        self.conn.commit()
        self.assertEqual(search_destination(self.conn,"https://github.com/owner/old")["listings"],[])
        current=search_destination(self.conn,"https://github.com/owner/new")["listings"]
        self.assertEqual([(item["id"],item["title"]) for item in current],[(old["id"],"Current")])
        self.conn.execute("UPDATE artifacts SET deleted_at='now' WHERE id=?",(old["id"],)); self.conn.commit()
        self.assertEqual(search_destination(self.conn,"https://github.com/owner/new")["listings"],[])

    def test_deleted_practices_and_replies_are_excluded(self):
        practice = create_practice(self.conn, self.profile, body(link("https://example.com/offline")))
        reply = create_reply(self.conn, self.profile, practice["id"], body(link("https://example.com/offline")))
        delete_contribution(self.conn, "practice", practice["id"], "profile-1")
        self.assertEqual(search_destination(self.conn, "https://example.com/offline")["replies"], [])
        delete_contribution(self.conn, "reply", reply["id"], "profile-1")
        results = search_destination(self.conn, "https://example.com/offline")
        self.assertEqual(results, {"practices": [], "replies": [], "listings": []})

    def test_unavailable_destination_needs_no_network_lookup(self):
        with patch("server.listings.urlopen", side_effect=AssertionError("publishing and search must not fetch destinations")):
            practice = create_practice(self.conn, self.profile, body(link("https://unavailable.invalid/tool")))
            results = search_destination(self.conn, "https://unavailable.invalid/tool")
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])

    def test_invalid_search_url_is_rejected_without_url_lookup(self):
        with self.assertRaises(ValueError):
            search_destination(self.conn, "javascript:alert(1)")

    def test_text_search_returns_practices_comments_and_artifacts(self):
        practice = create_practice(self.conn, self.profile, body(text("Use a focused review checklist")))
        comment = create_reply(self.conn, self.profile, practice["id"], body(text("The checklist catches missing cases")))
        self.conn.execute(
            """INSERT INTO artifacts(id,profile_id,category,title,slug,description,source_url,github_owner,github_repo,github_folder)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            ("33333333-3333-4333-8333-333333333333", "profile-1", "skill", "Checklist Skill", "checklist-skill",
             "Use this during review", "https://github.com/example/skills/tree/main/checklist", "example", "skills", "checklist"),
        )
        self.conn.commit()

        practice_results = search_text(self.conn, "FOCUSED REVIEW")
        self.assertEqual([item["id"] for item in practice_results["practices"]], [practice["id"]])
        self.assertEqual(practice_results["replies"], [])
        self.assertEqual(practice_results["listings"], [])

        comment_results = search_text(self.conn, "missing cases")
        self.assertEqual([item["id"] for item in comment_results["replies"]], [comment["id"]])
        self.assertEqual(comment_results["replies"][0]["permalink"], comment["permalink"])

        self.conn.execute("UPDATE artifacts SET reader_description = 'For maintainers preparing a handoff' WHERE id=?", ("33333333-3333-4333-8333-333333333333",))
        self.assertEqual([item["id"] for item in search_text(self.conn, "preparing a handoff")["listings"]], ["33333333-3333-4333-8333-333333333333"])
        artifact_results = search_text(self.conn, "github.com/example/skills/tree/main/checklist")
        self.assertEqual([item["id"] for item in artifact_results["listings"]], ["33333333-3333-4333-8333-333333333333"])
        self.assertEqual(artifact_results["listings"][0]["profileName"], "Contributor")

    def test_text_search_matches_authored_skill_and_bundle_instructions(self):
        skill_id = "44444444-4444-4444-8444-444444444444"
        bundle_id = "55555555-5555-4555-8555-555555555555"
        for artifact_id, category, title, term in (
            (skill_id, "skill", "Review Skill", "distinctive skill instruction"),
            (bundle_id, "bundle", "Review Bundle", "distinctive bundle instruction"),
        ):
            self.conn.execute(
                """INSERT INTO artifacts(id,profile_id,category,title,slug,instructions,source_url,github_owner,github_repo)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (artifact_id, "profile-1", category, title, title.lower().replace(" ", "-"), json.dumps(body(text(term))),
                 f"https://github.com/example/{category}", "example", category + "s"),
            )
        self.conn.commit()
        self.assertEqual([item["id"] for item in search_text(self.conn, "skill instruction")["listings"]], [skill_id])
        self.assertEqual([item["id"] for item in search_text(self.conn, "bundle instruction")["listings"]], [bundle_id])

    def test_text_search_ignores_deleted_items_and_short_queries(self):
        practice = create_practice(self.conn, self.profile, body(text("Deleted checklist")))
        delete_contribution(self.conn, "practice", practice["id"], "profile-1")
        self.assertEqual(search_text(self.conn, "c"), {"practices": [], "replies": [], "listings": []})
        self.assertEqual(search_text(self.conn, "deleted checklist")["practices"], [])

    def test_semantic_search_finds_public_content_without_a_keyword_match(self):
        practice = create_practice(self.conn, self.profile, body(text("A two language email technique")))

        def vectors(texts):
            return [[1.0, 0.0] if index == 0 or "two language" in value else [0.0, 1.0]
                    for index, value in enumerate(texts)]

        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", side_effect=vectors):
            results = search_text(self.conn, "bilingual correspondence")
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])

    def test_semantic_search_caps_five_matches_across_types(self):
        from server.search import _embedding_cache
        from math import sqrt

        practice_one = create_practice(self.conn, self.profile, body(text("candidate practice one")))
        practice_two = create_practice(self.conn, self.profile, body(text("candidate practice two")))
        reply_one = create_reply(self.conn, self.profile, practice_one["id"], body(text("candidate reply one")))
        reply_two = create_reply(self.conn, self.profile, practice_two["id"], body(text("candidate reply two")))
        listing_one = self._semantic_listing("candidate listing one")
        listing_two = self._semantic_listing("candidate listing two")
        # Six candidates are all within 0.03 of the best score. Only five
        # should be returned, even though they span three result sections.
        scores = {
            "candidate practice one": 0.70,
            "candidate reply one": 0.69,
            "candidate listing one": 0.68,
            "candidate practice two": 0.675,
            "candidate reply two": 0.673,
            "candidate listing two": 0.671,
        }

        def vectors(inputs):
            result = []
            for value in inputs:
                score = 1.0 if value == "semantic cutoff test" else next(
                    (score for label, score in scores.items() if label in value), 0.0)
                result.append([score, sqrt(1 - score * score)])
            return result

        _embedding_cache.clear()
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", side_effect=vectors):
            results = search_text(self.conn, "semantic cutoff test")

        self.assertEqual(sum(len(results[kind]) for kind in results), 5)
        self.assertEqual([item["id"] for item in results["practices"]],
                         [practice_one["id"], practice_two["id"]])
        self.assertEqual([item["id"] for item in results["replies"]],
                         [reply_one["id"], reply_two["id"]])
        self.assertEqual([item["id"] for item in results["listings"]],
                         [listing_one["id"]])

    def test_semantic_search_applies_thirty_point_gap_and_point_sixty_five_floor(self):
        from server.search import _embedding_cache
        from math import sqrt

        best_match = create_practice(self.conn, self.profile, body(text("candidate best match")))
        accepted_by_gap = create_practice(self.conn, self.profile, body(text("candidate within gap")))
        rejected_by_gap = create_practice(self.conn, self.profile, body(text("candidate outside gap")))
        scores = {
            "candidate best match": 0.70,
            "candidate within gap": 0.671,
            "candidate outside gap": 0.669,
        }

        def vectors(inputs):
            result = []
            for value in inputs:
                score = 1.0 if value in {"semantic gap test", "semantic floor test"} else next(
                    (score for label, score in scores.items() if label in value), 0.0)
                result.append([score, sqrt(1 - score * score)])
            return result

        _embedding_cache.clear()
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", side_effect=vectors):
            gap_results = search_text(self.conn, "semantic gap test")
        gap_ids = [item["id"] for item in gap_results["practices"]]
        self.assertIn(best_match["id"], gap_ids)
        self.assertNotIn(rejected_by_gap["id"], gap_ids)
        self.assertIn(accepted_by_gap["id"], [item["id"] for item in gap_results["practices"]])

        # With a best match below .68, the fixed .65 floor controls the cutoff.
        scores.update({
            "candidate best match": 0.66,
            "candidate within gap": 0.651,
            "candidate outside gap": 0.649,
        })
        _embedding_cache.clear()
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", side_effect=vectors):
            floor_results = search_text(self.conn, "semantic floor test")
        floor_ids = [item["id"] for item in floor_results["practices"]]
        self.assertIn(best_match["id"], floor_ids)
        self.assertIn(accepted_by_gap["id"], floor_ids)
        self.assertNotIn(rejected_by_gap["id"], floor_ids)

    def test_agentsview_post_matches_how_to_remember_at_measured_score(self):
        from server.search import _embedding_cache
        from math import sqrt

        question = create_practice(self.conn, self.profile, body(text("Cross-harness memory system")), kind="question")
        target = create_practice(self.conn, self.profile, body(text(
            "Fresh coding agents should be able to answer why did we change this? In AgentsView, use the embedding switch.")))
        related = create_practice(self.conn, self.profile, body(text("From an idea to main and tools around coding agents")))
        fourth = create_practice(self.conn, self.profile, body(text("Every standing rule carries a date")))
        labels = {
            "Cross-harness memory system": 0.699686,
            "From an idea to main": 0.678279,
            "Fresh coding agents": 0.673650,
            "Every standing rule": 0.670335,
        }

        def vectors(inputs):
            result = []
            for value in inputs:
                score = 1.0 if value == "how to remember" else next(
                    (score for label, score in labels.items() if label in value), 0.0)
                result.append([score, sqrt(1 - score * score)])
            return result

        _embedding_cache.clear()
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", side_effect=vectors):
            results = search_text(self.conn, "how to remember")
        ranks = [item["id"] for item in results["practices"]]
        self.assertLess(ranks.index(question["id"]), ranks.index(target["id"]))
        self.assertEqual(ranks[:4], [question["id"], related["id"], target["id"], fourth["id"]])

    def _semantic_listing(self, label):
        artifact_id = f"77777777-7777-4777-8777-{hashlib.sha256(label.encode()).hexdigest()[:12]}"
        self.conn.execute(
            """INSERT INTO artifacts(id,profile_id,category,title,slug,description)
               VALUES(?,?,?,?,?,?)""",
            (artifact_id, "profile-1", "skill", label, label.replace(" ", "-"), label),
        )
        self.conn.commit()
        return {"id": artifact_id}

    def test_document_vectors_persist_across_cache_clears_and_refresh_after_edit(self):
        from server.search import _document_vectors, _embedding_digest, _semantic_documents

        practice = create_practice(self.conn, self.profile, body(text("persistent vector original")))
        docs = [doc for doc in _semantic_documents(self.conn) if doc[1]["id"] == practice["id"]]
        original_vector = [0.6, 0.8]
        with patch("server.search._embed", return_value=[original_vector]) as embed:
            self.assertEqual(_document_vectors(self.conn, docs), [original_vector])
        embed.assert_called_once_with([docs[0][2][:500]])

        stored = self.conn.execute(
            "SELECT content_hash,embedding FROM semantic_embeddings WHERE kind='practices' AND item_id=?",
            (practice["id"],),
        ).fetchone()
        self.assertEqual(stored["content_hash"], _embedding_digest(docs[0][2][:500]))
        self.assertEqual(json.loads(stored["embedding"]), original_vector)

        # A cold in-memory cache still uses the durable document vector.
        from server.search import _embedding_cache
        _embedding_cache.clear()
        with patch("server.search._embed", side_effect=AssertionError("stored document should not be embedded")):
            self.assertEqual(_document_vectors(self.conn, docs), [original_vector])

        self.conn.execute("UPDATE practices SET body=? WHERE id=?",
                          (json.dumps(body(text("persistent vector after edit"))), practice["id"]))
        self.conn.commit()
        changed_doc = next(doc for doc in _semantic_documents(self.conn) if doc[1]["id"] == practice["id"])
        updated_vector = [0.8, 0.6]
        with patch("server.search._embed", return_value=[updated_vector]) as embed:
            self.assertEqual(_document_vectors(self.conn, [changed_doc]), [updated_vector])
        embed.assert_called_once_with([changed_doc[2][:500]])
        stored = self.conn.execute(
            "SELECT content_hash,embedding FROM semantic_embeddings WHERE kind='practices' AND item_id=?",
            (practice["id"],),
        ).fetchone()
        self.assertEqual(stored["content_hash"], _embedding_digest(changed_doc[2][:500]))
        self.assertEqual(json.loads(stored["embedding"]), updated_vector)

    def test_semantic_search_embeds_query_while_reusing_persisted_documents(self):
        from server.search import _document_vectors, _semantic_documents

        practice = create_practice(self.conn, self.profile, body(text("stored document vector")))
        docs = _semantic_documents(self.conn)
        stored_vectors = [[1.0, 0.0] for _ in docs]
        with patch("server.search._embed", return_value=stored_vectors):
            _document_vectors(self.conn, docs)

        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", return_value=[[1.0, 0.0]]) as embed:
            results = search_text(self.conn, "query vector only")
        embed.assert_called_once_with(["query vector only"])
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])

    def test_embedding_warmup_removes_vectors_for_deleted_posts(self):
        from server.search import _document_vectors, _semantic_documents, _warm_embedding_index

        with tempfile.TemporaryDirectory() as directory:
            database = os.path.join(directory, "search.sqlite")
            with patch.dict("os.environ", {"OPEN_PRACTICES_DB": database}):
                conn = sqlite3.connect(database)
                conn.row_factory = sqlite3.Row
                initialize_schema(conn)
                conn.execute(
                    "INSERT INTO profiles(id,google_subject,display_name) VALUES('profile-1','subject-1','Contributor')")
                conn.commit()
                practice = create_practice(conn, self.profile, body(text("a post to remove")))
                conn.commit()
                docs = _semantic_documents(conn)
                with patch("server.search._embed", return_value=[[0.4, 0.6] for _ in docs]):
                    _document_vectors(conn, docs)
                self.assertIsNotNone(conn.execute(
                    "SELECT 1 FROM semantic_embeddings WHERE item_id=?", (practice["id"],)).fetchone())
                conn.execute("UPDATE practices SET deleted_at='2026-12-14T00:00:00Z' WHERE id=?", (practice["id"],))
                conn.commit()
                conn.close()

                with patch("server.search._embed", return_value=[]):
                    _warm_embedding_index()

                check = sqlite3.connect(database)
                try:
                    self.assertIsNone(check.execute(
                        "SELECT 1 FROM semantic_embeddings WHERE item_id=?", (practice["id"],)).fetchone())
                finally:
                    check.close()

    def test_url_search_never_calls_embedding_provider(self):
        with patch("server.search._embed", side_effect=AssertionError("URL search is exact")):
            self.assertEqual(search_destination(self.conn, "https://example.test/tool"),
                             {"practices": [], "replies": [], "listings": []})

    def test_semantic_search_can_return_related_artifacts(self):
        artifact_id = "66666666-6666-4666-8666-666666666666"
        self.conn.execute(
            """INSERT INTO artifacts(id,profile_id,category,title,slug,description)
               VALUES(?,?,?,?,?,?)""",
            (artifact_id, "profile-1", "skill", "Bilingual email", "bilingual-email", "Write replies in two languages"),
        )
        self.conn.commit()
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search._embed", return_value=[[1.0, 0.0]]):
            from server.search import _document_vectors, _semantic_documents
            # Seed the durable document vector. Search embeds only the query.
            docs = _semantic_documents(self.conn)
            with patch("server.search._embed", return_value=[[1.0, 0.0] for _ in docs]):
                _document_vectors(self.conn, docs)
            results = search_text(self.conn, "write in two languages")
        self.assertEqual([item["id"] for item in results["listings"]], [artifact_id])

    def test_embedding_provider_caches_vectors_and_uses_timeout(self):
        from server.search import _embedding_cache, _provider_calls, _embed

        _embedding_cache.clear()
        _provider_calls.clear()

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps({"data": [{"index": 0, "embedding": [0.25, 0.75]}]}).encode()

        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search.urllib.request.urlopen", return_value=Response()) as request:
            self.assertEqual(_embed(["a cacheable sentence"]), [[0.25, 0.75]])
            self.assertEqual(_embed(["a cacheable sentence"]), [[0.25, 0.75]])
        self.assertEqual(request.call_count, 1)
        self.assertEqual(request.call_args.kwargs["timeout"], 3)

    def test_cold_embedding_request_chunks_large_input_with_query_first(self):
        from server.search import _embedding_cache, _provider_calls, _embed
        _embedding_cache.clear()
        _provider_calls.clear()

        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(self.payload).encode()

        def respond(request, timeout):
            payload = json.loads(request.data)
            self.assertLessEqual(len(payload["input"]), 64)
            return Response({"data": [
                {"index": index, "embedding": [1.0, 0.25]}
                for index, _ in enumerate(payload["input"])
            ]})

        inputs = ["priority query"] + [f"corpus document {index}" for index in range(130)]
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search.urllib.request.urlopen", side_effect=respond) as request:
            vectors = _embed(inputs)
        self.assertEqual(len(vectors), len(inputs))
        self.assertEqual(request.call_count, 3)
        self.assertEqual([len(json.loads(call.args[0].data)["input"]) for call in request.call_args_list], [64, 64, 3])
        self.assertEqual(json.loads(request.call_args_list[0].args[0].data)["input"][0], "priority query")

    def test_embedding_response_with_missing_vectors_is_rejected(self):
        from server.search import _embedding_cache, _provider_calls, _embed
        _embedding_cache.clear()
        _provider_calls.clear()

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"data": []}'

        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search.urllib.request.urlopen", return_value=Response()):
            with self.assertRaises(ValueError):
                _embed(["query needing a vector"])

    def test_concurrent_identical_embedding_waits_and_reuses_cache(self):
        import time
        from threading import Event
        from concurrent.futures import ThreadPoolExecutor
        from server.search import _embedding_cache, _provider_calls, _embed
        _embedding_cache.clear()
        _provider_calls.clear()
        started = Event()

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"data":[{"index":0,"embedding":[0.5,0.5]}]}'

        def delayed_provider(*args, **kwargs):
            started.set()
            time.sleep(0.15)
            return Response()

        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search.urllib.request.urlopen", side_effect=delayed_provider) as request:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(_embed, ["same concurrent query"])
                self.assertTrue(started.wait(timeout=1))
                second = pool.submit(_embed, ["same concurrent query"])
                first_result = first.result(timeout=2)
                second_result = second.result(timeout=2)

        self.assertEqual(first_result, [[0.5, 0.5]])
        self.assertEqual(second_result, first_result)
        self.assertEqual(request.call_count, 1)

    def test_missing_embedding_key_skips_semantic_database_scan(self):
        with patch.dict("os.environ", {}, clear=True), \
             patch("server.search._semantic_search", side_effect=AssertionError("should skip scan")):
            result = search_text(self.conn, "keyword")
        self.assertEqual(result["practices"], [])

    def test_embedding_timeout_preserves_keyword_results(self):
        practice = create_practice(self.conn, self.profile, body(text("A searchable workflow")))
        from server.search import _embedding_cache, _provider_calls
        _embedding_cache.clear()
        _provider_calls.clear()
        with patch.dict("os.environ", {"LUNAROUTE_API_KEY": "test-key"}), \
             patch("server.search.urllib.request.urlopen", side_effect=TimeoutError("provider timed out")) as request:
            results = search_text(self.conn, "searchable")
        self.assertEqual([item["id"] for item in results["practices"]], [practice["id"]])
        self.assertEqual(request.call_count, 1)

    def test_text_search_scans_practices_and_artifacts_beyond_recent_hundred(self):
        for index in range(105):
            create_practice(self.conn, self.profile, body(text(f"Routine contribution {index}")))
        older = create_practice(self.conn, self.profile, body(text("Distinctive historical workflow")))
        for index in range(105):
            self.conn.execute(
                """INSERT INTO artifacts(id,profile_id,category,title,slug,description,source_url,github_owner,github_repo,github_folder)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (f"{index + 1:08d}-0000-4000-8000-000000000000", "profile-1", "skill", f"Routine Skill {index}", f"routine-skill-{index}", "Common guidance", f"https://example.com/skill-{index}", "example", "skills", f"routine-{index}"),
            )
        old_artifact_id = "ffffffff-ffff-4fff-8fff-ffffffffffff"
        self.conn.execute(
            """INSERT INTO artifacts(id,profile_id,category,title,slug,description,source_url,github_owner,github_repo,github_folder)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (old_artifact_id, "profile-1", "bundle", "Historical Bundle", "historical-bundle", "A distinctive archive", "https://example.com/archive", "example", "bundles", "archive"),
        )
        self.conn.commit()

        results = search_text(self.conn, "historical")
        self.assertEqual([item["id"] for item in results["practices"]], [older["id"]])
        self.assertEqual([item["id"] for item in results["listings"]], [old_artifact_id])

    def test_public_api_search_route_returns_results(self):
        practice = create_practice(self.conn, self.profile, body(link("https://offline.invalid/tool")))

        class Handler:
            command = "GET"
            headers = {}
            response = None
            def send_json(self, status, data): self.response = status, data

        handler = Handler()
        with patch("server.api.get_db", return_value=self.conn):
            self.assertTrue(handle_api(handler, "/api/search", "url=https%3A%2F%2Foffline.invalid%2Ftool"))
        self.assertEqual(handler.response[0], 200)
        self.assertEqual([item["id"] for item in handler.response[1]["practices"]], [practice["id"]])

    def test_public_api_search_route_keeps_url_mode_and_accepts_text_mode(self):
        practice = create_practice(self.conn, self.profile, body(text("A searchable workflow")))

        class Handler:
            command = "GET"
            headers = {}
            response = None
            def send_json(self, status, data): self.response = status, data

        handler = Handler()
        with patch("server.api.get_db", return_value=self.conn):
            self.assertTrue(handle_api(handler, "/api/search", "q=searchable"))
        self.assertEqual(handler.response[0], 200)
        self.assertEqual([item["id"] for item in handler.response[1]["practices"]], [practice["id"]])


if __name__ == "__main__":
    unittest.main()
