"""Optional Google sign-in for migrated owners. Public reads require no session."""

import base64
import hashlib
from http.cookies import CookieError, SimpleCookie
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

CALLBACK = "https://open-practices.exe.xyz/auth/google/callback"
FLOW = "__Host-op-flow"
SESSION = "__Host-op-session"
# A restart signs out existing sessions. No long-lived application key to back up.
SIGNING_KEY = secrets.token_bytes(32)


def digest(value):
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).rstrip(b"=").decode()


def sign(purpose, value, ttl):
    data = f"{purpose}|{int(time.time()) + ttl}|{value}"
    signature = hmac.new(SIGNING_KEY, data.encode(), "sha256").hexdigest()
    return f"{data}|{signature}"


def verified(cookie, purpose):
    try:
        data, signature = cookie.rsplit("|", 1)
        label, expires, value = data.split("|", 2)
        expected = hmac.new(SIGNING_KEY, data.encode(), "sha256").hexdigest()
        if label == purpose and hmac.compare_digest(expected, signature) and int(expires) > time.time():
            return value
    except (ValueError, TypeError):
        pass
    return None


def cookie_value(handler, name):
    cookies = SimpleCookie()
    try:
        cookies.load(handler.headers.get("Cookie", ""))
    except CookieError:
        return ""
    return cookies[name].value if name in cookies else ""


def cookie(name, value, ttl):
    return f"{name}={value}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age={ttl}"


def reply(handler, status, message="", location=None, cookies=()):
    payload = message.encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "text/plain; charset=utf-8")
    handler.send_header("Content-Length", str(len(payload)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Referrer-Policy", "no-referrer")
    if location:
        handler.send_header("Location", location)
    for item in cookies:
        handler.send_header("Set-Cookie", item)
    handler.end_headers()
    handler.wfile.write(payload)


def google_subject(code, verifier, client_id, client_secret):
    # Both calls use fixed Google HTTPS endpoints. Tokens exist only for this request.
    params = urlencode(dict(code=code, code_verifier=verifier, client_id=client_id,
                            client_secret=client_secret, redirect_uri=CALLBACK,
                            grant_type="authorization_code")).encode()
    with urlopen(Request("https://oauth2.googleapis.com/token", data=params), timeout=10) as response:
        token = json.load(response)["access_token"]
    request = Request("https://openidconnect.googleapis.com/v1/userinfo",
                      headers={"Authorization": "Bearer " + token})
    with urlopen(request, timeout=10) as response:
        subject = json.load(response)["sub"]
    if not isinstance(subject, str) or not subject:
        raise ValueError("Missing Google subject")
    return subject


def database_path():
    return Path(os.environ.get("SQLITE_DB_PATH", Path(__file__).resolve().parents[1] / "data" / "app.sqlite")).resolve()


def session_owner(handler):
    return verified(cookie_value(handler, SESSION), SESSION)


def owner_for(subject):
    path = database_path()
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        row = db.execute("SELECT owner_id FROM google_identities WHERE subject = ?", (subject,)).fetchone()
        return row[0] if row else None
    finally:
        db.close()


def sign_out(handler):
    origin = handler.headers.get("Origin")
    # With Referrer-Policy: no-referrer, browsers send Origin: null on a form POST.
    same_site_form = origin == "null" and handler.headers.get("Sec-Fetch-Site") == "same-origin"
    if origin != "https://" + urlsplit(CALLBACK).netloc and not same_site_form:
        reply(handler, 403, "Open the site to sign out.")
        return
    reply(handler, 303, location="/", cookies=[cookie(SESSION, "", 0), cookie(FLOW, "", 0)])


def handle_google(handler, path):
    if path == "/auth/session":
        owner = session_owner(handler)
        try:
            display_name = None
            avatar_url = None
            if owner:
                db = sqlite3.connect(database_path().as_uri() + "?mode=ro", uri=True)
                try:
                    row = db.execute("SELECT display_name, avatar_url FROM profiles WHERE id=?", (owner,)).fetchone()
                    display_name = row[0] if row else None
                    avatar_url = row[1] if row else None
                finally:
                    db.close()
        except sqlite3.Error:
            handler.send_json(503, {"error": "Session status is temporarily unavailable."})
            return True
        response = {
            "signedIn": owner is not None,
            "loginAvailable": bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET")),
            "displayName": display_name,
        }
        if avatar_url:
            response["avatarUrl"] = avatar_url
        handler.send_json(200, response)
        return True
    if path not in ("/auth/google/start", "/auth/google/callback"):
        return False
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    if not client_id or not secret:
        reply(handler, 503, "Google sign-in is awaiting configuration.")
    elif path.endswith("/start"):
        verifier = secrets.token_urlsafe(48)
        return_to = parse_qs(urlsplit(handler.path).query).get("returnTo", [""])[0]
        if return_to not in {"practice", "tool"}:
            return_to = ""
        params = urlencode(dict(client_id=client_id, redirect_uri=CALLBACK, response_type="code",
                                scope="openid", state=digest("state:" + verifier),
                                code_challenge=digest(verifier), code_challenge_method="S256"))
        reply(handler, 303, location="https://accounts.google.com/o/oauth2/v2/auth?" + params,
              cookies=[cookie(FLOW, sign(FLOW, verifier + ":" + return_to, 600), 600)])
    else:
        query = parse_qs(urlsplit(handler.path).query)
        flow = verified(cookie_value(handler, FLOW), FLOW)
        verifier, separator, return_to = flow.partition(":") if flow else ("", "", "")
        clear = cookie(FLOW, "", 0)
        if not verifier or not separator or return_to not in {"", "practice", "tool"} or query.get("state") != [digest("state:" + verifier)] or len(query.get("code", [])) != 1:
            reply(handler, 400, "Sign-in expired or cancelled.", cookies=[clear])
            return True
        try:
            owner = owner_for(google_subject(query["code"][0], verifier, client_id, secret))
        except (URLError, OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            reply(handler, 502, "Sign-in could not be completed.", cookies=[clear])
            return True
        if owner:
            destination = {"practice": "/#/new", "tool": "/#/tools/new"}.get(return_to, "/")
            reply(handler, 303, location=destination, cookies=[clear, cookie(SESSION, sign(SESSION, owner, 3600), 3600)])
        else:
            reply(handler, 403, "This Google account has no migrated owner record.", cookies=[clear])
    return True
