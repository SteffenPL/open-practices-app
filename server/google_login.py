"""Google sign-in with an ephemeral signed browser session."""

import base64
import hashlib
from http.cookies import CookieError, SimpleCookie
import hmac
import json
import os
import re
import secrets
import time
from urllib.error import URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen

CALLBACK = "https://open-practices.exe.xyz/auth/google/callback"
FLOW = "__Host-op-flow"
LINK_FLOW = "__Host-op-link-flow"
GITHUB_CLAIM_FLOW = "__Host-op-github-claim-flow"
ABOUT_FLOW = "__Host-op-about-flow"
GITHUB_CALLBACK = "https://open-practices.exe.xyz/auth/github/claim/callback"
SESSION = "__Host-op-session"
ARTIFACT_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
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


def google_subject(code, verifier, client_id, client_secret, include_profile=False):
    # Both calls use fixed Google HTTPS endpoints. Tokens exist only for this request.
    params = urlencode(dict(code=code, code_verifier=verifier, client_id=client_id,
                            client_secret=client_secret, redirect_uri=CALLBACK,
                            grant_type="authorization_code")).encode()
    with urlopen(Request("https://oauth2.googleapis.com/token", data=params), timeout=10) as response:
        token = json.load(response)["access_token"]
    request = Request("https://openidconnect.googleapis.com/v1/userinfo",
                      headers={"Authorization": "Bearer " + token})
    with urlopen(request, timeout=10) as response:
        userinfo = json.load(response)
        subject = userinfo["sub"]
    if not isinstance(subject, str) or not subject:
        raise ValueError("Missing Google subject")
    if include_profile:
        return {"subject": subject, "display_name": userinfo.get("name"), "picture_url": userinfo.get("picture")}
    return subject


def github_identity(code, client_id, client_secret):
    """Exchange a short-lived OAuth code for the stable public GitHub identity."""
    payload = json.dumps({"client_id": client_id, "client_secret": client_secret,
                          "code": code, "redirect_uri": GITHUB_CALLBACK}).encode()
    with urlopen(Request("https://github.com/login/oauth/access_token", data=payload,
                         headers={"Accept": "application/json", "Content-Type": "application/json"}), timeout=10) as response:
        access_token = json.load(response)["access_token"]
    with urlopen(Request("https://api.github.com/user", headers={"Authorization": "Bearer " + access_token,
                         "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                         "User-Agent": "Open-Practices"}), timeout=10) as response:
        identity = json.load(response)
    if not isinstance(identity.get("id"), int) or not isinstance(identity.get("login"), str) or not identity["login"]:
        raise ValueError("Missing GitHub identity")
    return identity


def _handle_github_claim(handler, path):
    if path == "/auth/github/claim/start":
        owner = session_owner(handler)
        if not owner:
            reply(handler, 401, "Sign in before verifying GitHub."); return True
        if not _same_site_navigation(handler):
            reply(handler, 403, "Open profile settings to verify GitHub."); return True
        client_id, secret = os.environ.get("GITHUB_CLIENT_ID"), os.environ.get("GITHUB_CLIENT_SECRET")
        if not client_id or not secret:
            reply(handler, 503, "GitHub verification is awaiting configuration."); return True
        verifier = secrets.token_urlsafe(48)
        params = urlencode(dict(client_id=client_id, redirect_uri=GITHUB_CALLBACK, scope="read:user",
                                state=digest("github-claim:" + verifier)))
        reply(handler, 303, location="https://github.com/login/oauth/authorize?" + params,
              cookies=[cookie(GITHUB_CLAIM_FLOW, sign(GITHUB_CLAIM_FLOW, owner + ":" + verifier, 600), 600)])
        return True
    if path != "/auth/github/claim/callback":
        return False
    query = parse_qs(urlsplit(handler.path).query)
    flow = verified(cookie_value(handler, GITHUB_CLAIM_FLOW), GITHUB_CLAIM_FLOW)
    clear = cookie(GITHUB_CLAIM_FLOW, "", 0)
    try:
        owner, verifier = flow.split(":", 1) if flow else ("", "")
    except ValueError:
        owner, verifier = "", ""
    if not owner or session_owner(handler) != owner or query.get("state") != [digest("github-claim:" + verifier)] or len(query.get("code", [])) != 1:
        reply(handler, 400, "GitHub verification expired or cancelled.", cookies=[clear]); return True
    client_id, secret = os.environ.get("GITHUB_CLIENT_ID"), os.environ.get("GITHUB_CLIENT_SECRET")
    try:
        identity = github_identity(query["code"][0], client_id, secret)
    except (URLError, OSError, ValueError, TypeError, KeyError):
        reply(handler, 303, location="/#/settings?githubClaimError=verification-failed", cookies=[clear]); return True
    from server.db import get_db
    from server.profiles import ensure_profile
    conn = get_db()
    try:
        profile = ensure_profile(conn, owner)
        # Replace a claim only after uniqueness checks pass; a conflict leaves the old claim intact.
        conflict = conn.execute("SELECT profile_id FROM github_account_claims WHERE (github_user_id=? OR github_login=?) AND profile_id<>?",
                                (str(identity["id"]), identity["login"], profile["id"])).fetchone()
        if conflict:
            conn.rollback()
            reply(handler, 303, location="/#/settings?githubClaimError=already-claimed", cookies=[clear]); return True
        conn.execute("INSERT INTO github_account_claims(profile_id,github_user_id,github_login) VALUES(?,?,?) "
                     "ON CONFLICT(profile_id) DO UPDATE SET github_user_id=excluded.github_user_id, github_login=excluded.github_login, verified_at=CURRENT_TIMESTAMP",
                     (profile["id"], str(identity["id"]), identity["login"]))
        conn.execute("UPDATE profiles SET github_handle=? WHERE id=?", (identity["login"], profile["id"]))
        conn.commit()
    finally:
        conn.close()
    reply(handler, 303, location="/#/settings?githubClaim=" + quote(identity["login"]), cookies=[clear])
    return True


def session_owner(handler):
    # A token request must never inherit an accompanying browser session.
    if handler.headers.get("Authorization") is not None:
        return None
    return verified(cookie_value(handler, SESSION), SESSION)


def sign_out(handler):
    origin = handler.headers.get("Origin")
    # With Referrer-Policy: no-referrer, browsers send Origin: null on a form POST.
    same_site_form = origin == "null" and handler.headers.get("Sec-Fetch-Site") == "same-origin"
    host = handler.headers.get("Host", "").split(":", 1)[0].lower()
    local_dev = os.environ.get("OPEN_PRACTICES_DEV_AUTH") == "1" and host in ("127.0.0.1", "localhost", "::1")
    local_origin = origin == "http://" + handler.headers.get("Host", "")
    if origin != "https://" + urlsplit(CALLBACK).netloc and not same_site_form and not (local_dev and (local_origin or handler.headers.get("Sec-Fetch-Site") == "same-origin") ):
        reply(handler, 403, "Open the site to sign out.")
        return
    reply(handler, 303, location="/", cookies=[cookie(SESSION, "", 0), cookie(FLOW, "", 0), cookie(LINK_FLOW, "", 0), cookie(ABOUT_FLOW, "", 0)])


def _same_site_navigation(handler) -> bool:
    origin = handler.headers.get("Origin")
    host = handler.headers.get("Host", "")
    proto = handler.headers.get("X-Forwarded-Proto", "https").split(",", 1)[0].strip()
    if origin:
        return origin == f"{proto}://{host}" or (origin == "null" and handler.headers.get("Sec-Fetch-Site") == "same-origin")
    return handler.headers.get("Sec-Fetch-Site") in ("same-origin", "none")


def handle_google(handler, path):
    if path == "/auth/local/sign-in":
        host = handler.headers.get("Host", "").split(":", 1)[0].lower()
        if os.environ.get("OPEN_PRACTICES_DEV_AUTH") != "1" or host not in ("127.0.0.1", "localhost", "::1"):
            reply(handler, 404, "Not found.")
            return True
        if handler.command != "GET" or handler.headers.get("Sec-Fetch-Site") not in ("same-origin", "none"):
            reply(handler, 403, "Open local sign-in from the local site.")
            return True
        from server.db import get_db
        from server.profiles import ensure_profile
        conn = get_db()
        try:
            ensure_profile(conn, "open-practices-local-account", "Local contributor")
            conn.commit()
        finally:
            conn.close()
        reply(handler, 303, location="/", cookies=[cookie(SESSION, sign(SESSION, "open-practices-local-account", 3600), 3600)])
        return True
    if _handle_github_claim(handler, path):
        return True
    if path == "/auth/session":
        owner = session_owner(handler)
        response = {
            "signedIn": owner is not None,
            "loginAvailable": bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET")) or os.environ.get("OPEN_PRACTICES_DEV_AUTH") == "1",
            "localLoginAvailable": os.environ.get("OPEN_PRACTICES_DEV_AUTH") == "1",
            "displayName": None,
        }
        if owner is not None:
            from server.db import get_db
            from server.profiles import ensure_profile
            conn = get_db()
            try:
                profile = ensure_profile(conn, owner)
                from server.groups import primary_id, member_ids
                from server.profiles import get_group_profile
                profile = get_group_profile(conn, profile["id"])
                conn.commit()
                response.update({
                    "profileId": profile["id"],
                    "ownedProfileIds": member_ids(conn, profile["id"]),
                    "displayName": profile["display_name"],
                    "avatarUrl": profile["picture_url"],
                })
            finally:
                conn.close()
        handler.send_json(200, response)
        return True
    if path == "/auth/google/link/start":
        client_id = os.environ.get("GOOGLE_CLIENT_ID")
        secret = os.environ.get("GOOGLE_CLIENT_SECRET")
        source = session_owner(handler)
        if not source:
            reply(handler, 401, "Sign in before linking another profile.")
            return True
        if not _same_site_navigation(handler):
            reply(handler, 403, "Open profile settings to link another account.")
            return True
        if not client_id or not secret:
            reply(handler, 503, "Google sign-in is awaiting configuration.")
            return True
        verifier = secrets.token_urlsafe(48)
        params = urlencode(dict(client_id=client_id, redirect_uri=CALLBACK, response_type="code",
                                scope="openid profile", state=digest("link-state:" + verifier),
                                code_challenge=digest(verifier), code_challenge_method="S256",
                                prompt="select_account"))
        reply(handler, 303, location="https://accounts.google.com/o/oauth2/v2/auth?" + params,
              cookies=[cookie(LINK_FLOW, sign(LINK_FLOW, source + ":" + verifier, 600), 600)])
        return True
    if path not in ("/auth/google/start", "/auth/google/callback"):
        return False
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    if not client_id or not secret:
        reply(handler, 503, "Google sign-in is awaiting configuration.")
    elif path.endswith("/start"):
        verifier = secrets.token_urlsafe(48)
        params = urlencode(dict(client_id=client_id, redirect_uri=CALLBACK, response_type="code",
                                scope="openid profile", state=digest("state:" + verifier),
                                code_challenge=digest(verifier), code_challenge_method="S256"))
        about_query = parse_qs(urlsplit(handler.path).query).get("about", [])
        about_id = about_query[0] if len(about_query) == 1 and ARTIFACT_ID.fullmatch(about_query[0]) else ""
        about_cookie = cookie(ABOUT_FLOW, sign(ABOUT_FLOW, about_id, 600), 600) if about_id else cookie(ABOUT_FLOW, "", 0)
        reply(handler, 303, location="https://accounts.google.com/o/oauth2/v2/auth?" + params,
              cookies=[cookie(FLOW, sign(FLOW, verifier, 600), 600), about_cookie])
    else:
        query = parse_qs(urlsplit(handler.path).query)
        flow = verified(cookie_value(handler, FLOW), FLOW)
        about_id = verified(cookie_value(handler, ABOUT_FLOW), ABOUT_FLOW)
        link_flow = verified(cookie_value(handler, LINK_FLOW), LINK_FLOW)
        clear = cookie(FLOW, "", 0)
        clear_about = cookie(ABOUT_FLOW, "", 0)
        clear_link = cookie(LINK_FLOW, "", 0)
        source_subject = None
        verifier = ""
        if link_flow:
            try:
                candidate_subject, candidate_verifier = link_flow.split(":", 1)
                if query.get("state") == [digest("link-state:" + candidate_verifier)]:
                    source_subject, verifier = candidate_subject, candidate_verifier
            except ValueError:
                pass
        if not verifier and flow and query.get("state") == [digest("state:" + flow)]:
            verifier = flow
        if not verifier or len(query.get("code", [])) != 1:
            reply(handler, 400, "Sign-in expired or cancelled.", cookies=[clear, clear_link, clear_about])
            return True
        if source_subject and session_owner(handler) != source_subject:
            reply(handler, 403, "Sign in again to link these accounts.", cookies=[clear_link])
            return True
        try:
            identity = google_subject(query["code"][0], verifier, client_id, secret, include_profile=True)
            if isinstance(identity, dict):
                owner = identity["subject"]
                display_name, picture_url = identity.get("display_name"), identity.get("picture_url")
            else:  # Keep integrations that replace google_subject with a subject-only mock compatible.
                owner, display_name, picture_url = identity, None, None
        except (URLError, OSError, ValueError, TypeError, KeyError):
            reply(handler, 502, "Sign-in could not be completed.", cookies=[clear, clear_link, clear_about])
            return True
        if source_subject:
            if owner == source_subject:
                reply(handler, 303, location="/#/settings?linkError=" + quote("Choose a different Google account to link."), cookies=[clear_link])
                return True
            from server.db import get_db
            from server.groups import link_profiles
            from server.profiles import ensure_profile
            conn = get_db()
            try:
                source = ensure_profile(conn, source_subject)
                target = ensure_profile(conn, owner, display_name, picture_url)
                link_profiles(conn, source["id"], target["id"])
                conn.commit()
            except ValueError as exc:
                conn.rollback()
                reply(handler, 303, location="/#/settings?linkError=" + quote(str(exc)), cookies=[clear_link])
                return True
            finally:
                conn.close()
            reply(handler, 303, location="/#/settings", cookies=[clear_link])
            return True
        from server.db import get_db
        from server.profiles import ensure_profile
        conn = get_db()
        try:
            ensure_profile(conn, owner, display_name, picture_url)
            conn.commit()
        finally:
            conn.close()
        subject_route = "/#/?about=" + about_id if about_id and ARTIFACT_ID.fullmatch(about_id) else "/"
        reply(handler, 303, location=subject_route, cookies=[clear, clear_about, cookie(SESSION, sign(SESSION, owner, 3600), 3600)])
    return True
