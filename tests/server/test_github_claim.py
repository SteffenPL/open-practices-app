import http.client
import importlib
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


class GitHubClaimHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        os.environ['OPEN_PRACTICES_DB'] = str(Path(self.temp.name) / 'claims.sqlite')
        import server.server as server_module
        self.module = importlib.reload(server_module)
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), self.module.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.client = http.client.HTTPConnection('127.0.0.1', self.httpd.server_port)
        from server import google_login
        self.google_login = google_login
        self.session_cookie = google_login.SESSION + '=' + google_login.sign(google_login.SESSION, 'claim-owner', 3600)

    def tearDown(self):
        self.client.close()
        self.httpd.shutdown(); self.thread.join(); self.httpd.server_close()
        self.temp.cleanup(); os.environ.pop('OPEN_PRACTICES_DB', None)

    def request(self, method, path, *, cookie=None, headers=None):
        all_headers = dict(headers or {})
        if cookie:
            all_headers['Cookie'] = cookie
        self.client.request(method, path, headers=all_headers)
        response = self.client.getresponse()
        return response.status, dict(response.getheaders()), response.read()

    def test_signed_in_human_verifies_login_and_rename_releases_old_claim(self):
        with patch.dict(os.environ, GITHUB_CLIENT_ID='client', GITHUB_CLIENT_SECRET='secret'):
            status, headers, _ = self.request('GET', '/auth/github/claim/start', cookie=self.session_cookie, headers={'Sec-Fetch-Site': 'same-origin'})
            self.assertEqual(status, 303)
            state = parse_qs(urlsplit(headers['Location']).query)['state'][0]
            flow_cookie = headers['Set-Cookie'].split(';', 1)[0]
            with patch.object(self.google_login, 'github_identity', return_value={'id': 99881, 'login': 'octocat'}):
                status, headers, _ = self.request('GET', '/auth/github/claim/callback?code=fake&state=' + state,
                                                  cookie=self.session_cookie + '; ' + flow_cookie)
            self.assertEqual(status, 303)
            self.assertIn('githubClaim=octocat', headers['Location'])
            conn = __import__('server.db', fromlist=['get_db']).get_db()
            try:
                claim = conn.execute('SELECT github_user_id, github_login FROM github_account_claims').fetchone()
                self.assertEqual(tuple(claim), ('99881', 'octocat'))
                profile = conn.execute("SELECT github_handle FROM profiles WHERE google_subject='claim-owner'").fetchone()
                self.assertEqual(profile[0], 'octocat')
            finally:
                conn.close()

            status, headers, _ = self.request('GET', '/auth/github/claim/start', cookie=self.session_cookie, headers={'Sec-Fetch-Site': 'same-origin'})
            state = parse_qs(urlsplit(headers['Location']).query)['state'][0]
            flow_cookie = headers['Set-Cookie'].split(';', 1)[0]
            with patch.object(self.google_login, 'github_identity', return_value={'id': 99881, 'login': 'octocat-renamed'}):
                status, headers, _ = self.request('GET', '/auth/github/claim/callback?code=fake&state=' + state,
                                                  cookie=self.session_cookie + '; ' + flow_cookie)
            self.assertEqual(status, 303)
            conn = __import__('server.db', fromlist=['get_db']).get_db()
            try:
                rows = conn.execute('SELECT github_login FROM github_account_claims').fetchall()
                self.assertEqual([row[0] for row in rows], ['octocat-renamed'])
                self.assertEqual(conn.execute("SELECT github_handle FROM profiles WHERE google_subject='claim-owner'").fetchone()[0], 'octocat-renamed')
            finally:
                conn.close()

    def test_claim_rejects_tokens_and_disconnect_releases_claim(self):
        from server.db import get_db
        from server.profiles import ensure_profile
        conn = get_db()
        profile = ensure_profile(conn, 'claim-owner')
        conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login) VALUES(?,?,?)", (profile['id'], '100', 'octocat'))
        conn.execute("UPDATE profiles SET github_handle='octocat' WHERE id=?", (profile['id'],))
        conn.commit(); conn.close()
        status, _, _ = self.request('DELETE', '/api/profile/github-claim', cookie=self.session_cookie,
                                    headers={'Authorization': 'Bearer fake-token', 'Origin': 'http://127.0.0.1:' + str(self.httpd.server_port)})
        self.assertEqual(status, 403)
        status, _, body = self.request('DELETE', '/api/profile/github-claim', cookie=self.session_cookie,
                                       headers={'Origin': 'http://127.0.0.1:' + str(self.httpd.server_port)})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {'verified': False})
        conn = get_db()
        try:
            self.assertEqual(conn.execute('SELECT count(*) FROM github_account_claims').fetchone()[0], 0)
        finally:
            conn.close()

    def test_conflict_and_failed_oauth_leave_existing_claims_unchanged(self):
        from server.db import get_db
        from server.profiles import ensure_profile
        conn = get_db()
        owner = ensure_profile(conn, 'claim-owner')
        other = ensure_profile(conn, 'other-owner')
        conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login) VALUES(?,?,?)", (other['id'], '200', 'taken-login'))
        conn.commit(); conn.close()
        with patch.dict(os.environ, GITHUB_CLIENT_ID='client', GITHUB_CLIENT_SECRET='secret'):
            for identity in ({'id': 201, 'login': 'taken-login'}, OSError('temporary provider failure')):
                status, headers, _ = self.request('GET', '/auth/github/claim/start', cookie=self.session_cookie, headers={'Sec-Fetch-Site': 'same-origin'})
                state = parse_qs(urlsplit(headers['Location']).query)['state'][0]
                flow_cookie = headers['Set-Cookie'].split(';', 1)[0]
                with patch.object(self.google_login, 'github_identity', side_effect=identity if isinstance(identity, Exception) else None,
                                  return_value=None if isinstance(identity, Exception) else identity):
                    status, headers, _ = self.request('GET', '/auth/github/claim/callback?code=fake&state=' + state,
                                                      cookie=self.session_cookie + '; ' + flow_cookie)
                self.assertEqual(status, 303)
                self.assertIn('githubClaimError=', headers['Location'])
        conn = get_db()
        try:
            self.assertEqual(conn.execute('SELECT profile_id, github_login FROM github_account_claims').fetchall()[0]['profile_id'], other['id'])
            self.assertEqual(conn.execute('SELECT count(*) FROM github_account_claims WHERE profile_id=?', (owner['id'],)).fetchone()[0], 0)
        finally:
            conn.close()


if __name__ == '__main__':
    unittest.main()
