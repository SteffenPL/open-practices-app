import io
import os
import sqlite3
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from server import google_login as login


class Request:
    def __init__(self, path, cookie=""):
        self.path = path
        self.headers = {"Cookie": cookie}
        self.response_headers = []
        self.wfile = io.BytesIO()

    def send_response(self, status): self.status = status
    def send_header(self, name, value): self.response_headers.append((name, value))
    def end_headers(self): pass


def login_cookie(subject):
    return f"{login.SESSION}={login.sign(login.SESSION, subject, 3600)}"


class GoogleLoginTests(unittest.TestCase):
    def test_authorization_header_prevents_browser_session_fallback(self):
        request = Request("/api/profile", login_cookie("subject"))
        request.headers["Authorization"] = "Bearer invalid"
        self.assertIsNone(login.session_owner(request))

    def test_missing_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            request = Request("/auth/google/start")
            self.assertTrue(login.handle_google(request, request.path))
            self.assertEqual(request.status, 503)

    @patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret")
    def test_simulated_provider_completes_oauth_without_database(self):
        start = Request("/auth/google/start")
        login.handle_google(start, "/auth/google/start")
        headers = dict(start.response_headers)
        params = parse_qs(urlsplit(headers["Location"]).query)
        cookie = next(value.split(";", 1)[0] for name, value in start.response_headers if name == "Set-Cookie" and value.startswith(login.FLOW + "="))
        callback = Request("/auth/google/callback?code=simulated&state=" + params["state"][0], cookie)
        with patch.object(login, "google_subject", return_value="simulated-google-subject"):
            login.handle_google(callback, "/auth/google/callback")
        self.assertEqual(callback.status, 303)
        self.assertEqual(dict(callback.response_headers)["Location"], "/")
        session = dict(callback.response_headers)["Set-Cookie"]
        self.assertIn("HttpOnly", session)
        self.assertIn("Secure", session)
        token = session.split(";")[0].split("=", 1)[1]
        self.assertEqual(login.verified(token, login.SESSION), "simulated-google-subject")

    @patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret")
    def test_sign_in_returns_to_the_selected_destination(self):
        for query, target in (("create=skill", "/#/feed?type=skill&new=1"), ("create=bundle", "/#/feed?type=bundle&new=1"), ("compose=practice", "/#/feed?compose=practice"), ("compose=question", "/#/feed?compose=question"), ("compose=practice&parent=00000000-0000-4000-8000-000000000001", "/#/?parent=00000000-0000-4000-8000-000000000001"), ("compose=practice&about=00000000-0000-4000-8000-000000000002", "/#/?about=00000000-0000-4000-8000-000000000002")):
            with self.subTest(query=query):
                start = Request("/auth/google/start?" + query)
                login.handle_google(start, "/auth/google/start")
                state = parse_qs(urlsplit(dict(start.response_headers)["Location"]).query)["state"][0]
                cookies = "; ".join(value.split(";", 1)[0] for name, value in start.response_headers if name == "Set-Cookie")
                callback = Request("/auth/google/callback?code=simulated&state=" + state, cookies)
                with patch.object(login, "google_subject", return_value="simulated-google-subject"):
                    login.handle_google(callback, "/auth/google/callback")
                self.assertEqual(dict(callback.response_headers)["Location"], target)

    @patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret")
    def test_callback_requires_valid_browser_flow(self):
        start = Request("/auth/google/start")
        login.handle_google(start, "/auth/google/start")
        headers = dict(start.response_headers)
        state = parse_qs(urlsplit(headers["Location"]).query)["state"][0]
        cookie = next(value.split(";", 1)[0] for name, value in start.response_headers if name == "Set-Cookie" and value.startswith(login.FLOW + "="))
        callback_url = "/auth/google/callback?code=simulated&state=" + state
        with patch.object(login, "google_subject", return_value="subject") as exchange:
            for value in ("", cookie + "x"):
                denied = Request(callback_url, value)
                login.handle_google(denied, "/auth/google/callback")
                self.assertEqual(denied.status, 400)
            exchange.assert_not_called()

    @patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret")
    def test_link_flow_proves_second_google_identity_without_replacing_session(self):
        from server.db import initialize_schema
        from server.groups import member_ids
        from server.profiles import ensure_profile
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        initialize_schema(conn)
        source = ensure_profile(conn, "source-subject")
        class SharedConnection:
            def __getattr__(self, name): return getattr(conn, name)
            def close(self): pass
        start = Request("/auth/google/link/start", login_cookie("source-subject"))
        start.headers["Sec-Fetch-Site"] = "same-origin"
        self.assertTrue(login.handle_google(start, "/auth/google/link/start"))
        headers = dict(start.response_headers)
        params = parse_qs(urlsplit(headers["Location"]).query)
        self.assertEqual(params["prompt"], ["select_account"])
        self.assertEqual(params["scope"], ["openid profile"])
        flow_cookie = next(value.split(";", 1)[0] for name, value in start.response_headers if name == "Set-Cookie")
        callback = Request("/auth/google/callback?code=simulated&state=" + params["state"][0], flow_cookie)
        self.assertTrue(login.handle_google(callback, "/auth/google/callback"))
        self.assertEqual(callback.status, 403)
        callback = Request(callback.path, flow_cookie + "; " + login_cookie("source-subject"))
        with patch.object(login, "google_subject", return_value={"subject": "target-subject", "display_name": "Target Person", "picture_url": "https://example.test/target.png"}), patch("server.db.get_db", return_value=SharedConnection()):
            self.assertTrue(login.handle_google(callback, "/auth/google/callback"))
        self.assertEqual(callback.status, 303)
        self.assertEqual(dict(callback.response_headers)["Location"], "/#/settings?tab=accounts")
        self.assertFalse(any(name == "Set-Cookie" and value.startswith(login.SESSION + "=") for name, value in callback.response_headers))
        target = conn.execute("SELECT id FROM profiles WHERE google_subject='target-subject'").fetchone()[0]
        self.assertEqual(member_ids(conn, source["id"]), sorted([source["id"], target]))
        profile = conn.execute("SELECT display_name, picture_url FROM profiles WHERE id=?", (target,)).fetchone()
        self.assertEqual(tuple(profile), ("Target Person", "https://example.test/target.png"))
        self.assertNotIn("access_token", {row[1] for row in conn.execute("PRAGMA table_info(profiles)")})
        conn.close()
