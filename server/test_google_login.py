import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from server import google_login as login


class Request:
    def __init__(self, path, cookie=""):
        self.path = path
        self.headers = {"Cookie": cookie}
        self.response_headers = []
        self.wfile = io.BytesIO()

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.response_headers.append((name, value))

    def end_headers(self):
        pass


class GoogleLoginTests(unittest.TestCase):
    def test_missing_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            request = Request("/auth/google/start")
            self.assertTrue(login.handle_google(request, request.path))
            self.assertEqual(request.status, 503)

    def test_matches_only_provider_subject(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "app.sqlite"
            with sqlite3.connect(path) as db:
                db.execute("create table google_identities(subject, owner_id)")
                db.execute("insert into google_identities values ('google-sub','original-owner')")
            with patch.dict(os.environ, SQLITE_DB_PATH=str(path)):
                self.assertEqual(login.owner_for("google-sub"), "original-owner")
                self.assertIsNone(login.owner_for("other-sub"))

    @patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret")
    def test_return_destination_is_allowlisted_and_survives_callback(self):
        for return_to, expected in (("tool", "/#/tools/new"), ("practice", "/#/new"), ("https://attacker.example", "/")):
            start = Request("/auth/google/start?returnTo=" + return_to)
            login.handle_google(start, "/auth/google/start")
            headers = dict(start.response_headers)
            params = parse_qs(urlsplit(headers["Location"]).query)
            cookie = headers["Set-Cookie"].split(";")[0]
            callback = Request("/auth/google/callback?code=example&state=" + params["state"][0], cookie)
            with patch.object(login, "google_subject", return_value="subject"), patch.object(login, "owner_for", return_value="owner"):
                login.handle_google(callback, "/auth/google/callback")
            self.assertEqual(dict(callback.response_headers)["Location"], expected)

    @patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="secret")
    def test_callback_requires_browser_flow_and_links_existing_owner(self):
        start = Request("/auth/google/start")
        login.handle_google(start, start.path)
        headers = dict(start.response_headers)
        params = parse_qs(urlsplit(headers["Location"]).query)
        cookie = headers["Set-Cookie"].split(";")[0]
        url = "/auth/google/callback?code=example&state=" + params["state"][0]
        with patch.object(login, "google_subject", return_value="subject") as exchange:
            for value in ("", cookie + "x"):
                denied = Request(url, value)
                login.handle_google(denied, "/auth/google/callback")
                self.assertEqual(denied.status, 400)
            exchange.assert_not_called()
            for owner, status in ((None, 403), ("original-owner", 303)):
                callback = Request(url, cookie)
                with patch.object(login, "owner_for", return_value=owner):
                    login.handle_google(callback, "/auth/google/callback")
                self.assertEqual(callback.status, status)
                if owner:
                    session = dict(callback.response_headers)["Set-Cookie"]
                    self.assertIn("HttpOnly", session)
                    self.assertIn("Secure", session)
                    token = session.split(";")[0].split("=", 1)[1]
                    self.assertEqual(login.verified(token, login.SESSION), owner)
