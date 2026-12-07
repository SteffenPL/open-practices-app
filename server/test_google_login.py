import io
import os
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


class GoogleLoginTests(unittest.TestCase):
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
        cookie = headers["Set-Cookie"].split(";")[0]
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
    def test_callback_requires_valid_browser_flow(self):
        start = Request("/auth/google/start")
        login.handle_google(start, "/auth/google/start")
        headers = dict(start.response_headers)
        state = parse_qs(urlsplit(headers["Location"]).query)["state"][0]
        cookie = headers["Set-Cookie"].split(";")[0]
        callback_url = "/auth/google/callback?code=simulated&state=" + state
        with patch.object(login, "google_subject", return_value="subject") as exchange:
            for value in ("", cookie + "x"):
                denied = Request(callback_url, value)
                login.handle_google(denied, "/auth/google/callback")
                self.assertEqual(denied.status, 400)
            exchange.assert_not_called()
