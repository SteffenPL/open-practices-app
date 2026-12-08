"""AT Protocol DID proof, durable publication queue, and public record checks.

AT OAuth and DPoP credentials live in the contributor's browser via the
official browser client. This server stores only the verified DID and queued
public records; it never receives an AT password or OAuth bearer token.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import secrets
import socket
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

POST = "xyz.exe.open-practices.post"
ARTIFACT = "xyz.exe.open-practices.artifact"
REACTION = "xyz.exe.open-practices.reaction"
IDENTITY_PROOF = "xyz.exe.open-practices.identityProof"
_MAX_RESPONSE = 1_000_000


class ATProtoError(ValueError):
    """An identity, proof or repository operation failed safely."""


def _public_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ATProtoError("The linked AT Protocol PDS did not provide a safe HTTPS endpoint.")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise ATProtoError("The AT Protocol service could not be reached.") from error
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ATProtoError("The linked AT Protocol service resolved to a non-public address.")
    return f"https://{parsed.netloc}"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _request(url: str, method: str, payload: dict | None = None) -> dict:
    body = None
    headers = {"Accept": "application/json", "User-Agent": "OpenPractices/1"}
    if method == "GET" and payload:
        url += "?" + urlencode(payload)
    elif payload is not None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        headers["Content-Type"] = "application/json"
    try:
        with build_opener(_NoRedirect).open(Request(url, data=body, headers=headers, method=method), timeout=8) as response:
            raw = response.read(_MAX_RESPONSE + 1)
            if len(raw) > _MAX_RESPONSE:
                raise ATProtoError("The AT Protocol service returned an oversized response.")
            result = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(result, dict):
                raise ATProtoError("The AT Protocol service returned an invalid response.")
            return result
    except HTTPError as error:
        if error.code == 404:
            raise ATProtoError("The requested AT Protocol record was not found.") from error
        raise ATProtoError("The AT Protocol service rejected the request.") from error
    except (URLError, TimeoutError, OSError, ValueError, UnicodeError) as error:
        if isinstance(error, ATProtoError):
            raise
        raise ATProtoError("The AT Protocol service is temporarily unavailable.") from error


def resolve_did(did: str) -> tuple[str, str]:
    if not isinstance(did, str) or not re.fullmatch(r"did:(?:plc|web):[A-Za-z0-9._:%-]{3,250}", did):
        raise ATProtoError("The AT Protocol account returned an invalid DID.")
    if did.startswith("did:plc:"):
        document = _request("https://plc.directory/" + quote(did, safe=":"), "GET")
    else:
        domain = did.removeprefix("did:web:").split(":", 1)[0]
        if not re.fullmatch(r"[A-Za-z0-9.-]+", domain):
            raise ATProtoError("That AT Protocol identity could not be resolved.")
        document = _request("https://" + domain + "/.well-known/did.json", "GET")
    if document.get("id") != did or not isinstance(document.get("service"), list):
        raise ATProtoError("The AT Protocol identity document is invalid.")
    endpoint = next((entry.get("serviceEndpoint") for entry in document["service"]
                     if isinstance(entry, dict) and entry.get("id", "").endswith("#atproto_pds")
                     and entry.get("type") == "AtprotoPersonalDataServer"), None)
    if not isinstance(endpoint, str):
        raise ATProtoError("That identity document does not name an AT Protocol PDS.")
    return did, _public_url(endpoint)


def resolve_handle(handle: str) -> dict:
    if not isinstance(handle,str) or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?",handle) or ".." in handle:
        raise ATProtoError("Enter a valid AT Protocol handle.")
    value = _request("https://bsky.social/xrpc/com.atproto.identity.resolveHandle","GET",{"handle":handle})
    did = value.get("did")
    if not isinstance(did,str) or not did.startswith("did:"):
        raise ATProtoError("That AT Protocol handle could not be resolved.")
    return {"did":did}


def start_link(conn, profile_id: str, did: str) -> dict:
    did, pds = resolve_did(did)
    challenge_id = str(uuid.uuid4())
    nonce = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM atproto_challenges WHERE profile_id=?", (profile_id,))
    conn.execute("INSERT INTO atproto_challenges(id,profile_id,did,pds_url,nonce,created_at) VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)",
                 (challenge_id, profile_id, did, pds, nonce))
    conn.commit()
    return {"challengeId":challenge_id,"challenge":nonce,"did":did,"collection":IDENTITY_PROOF}


def verify_link(conn, profile_id: str, challenge_id: str) -> dict:
    row = conn.execute("SELECT * FROM atproto_challenges WHERE id=? AND profile_id=? AND created_at>=datetime('now','-10 minutes')",
                       (challenge_id, profile_id)).fetchone()
    if not row:
        raise ATProtoError("The AT Protocol link challenge expired. Try connecting again.")
    _, pds = resolve_did(row["did"])
    if pds != row["pds_url"]:
        raise ATProtoError("The AT Protocol identity changed PDS during account linking. Try again.")
    result = _request(pds + "/xrpc/com.atproto.repo.getRecord", "GET", {
        "repo":row["did"],"collection":IDENTITY_PROOF,"rkey":challenge_id,
    })
    record = result.get("value")
    if not isinstance(record, dict) or record.get("$type") != IDENTITY_PROOF or record.get("did") != row["did"] or record.get("challenge") != row["nonce"]:
        raise ATProtoError("AT Protocol account ownership could not be verified.")
    handle = record.get("handle")
    if isinstance(handle, str) and handle and len(handle) <= 253:
        try:
            if resolve_handle(handle).get("did") != row["did"]:
                handle = row["did"]
        except ATProtoError:
            handle = row["did"]
    else:
        handle = row["did"]
    conn.execute("INSERT INTO atproto_identities(profile_id,did,handle,pds_url,linked_at) VALUES(?,?,?,?,CURRENT_TIMESTAMP) "
                 "ON CONFLICT(profile_id) DO UPDATE SET did=excluded.did,handle=excluded.handle,pds_url=excluded.pds_url,linked_at=CURRENT_TIMESTAMP",
                 (profile_id,row["did"],handle,row["pds_url"]))
    conn.execute("DELETE FROM atproto_challenges WHERE profile_id=?", (profile_id,))
    conn.commit()
    return status(conn, profile_id)


def unlink(conn, profile_id: str) -> None:
    conn.execute("DELETE FROM atproto_identities WHERE profile_id=?", (profile_id,))
    conn.execute("DELETE FROM atproto_challenges WHERE profile_id=?", (profile_id,))
    conn.execute("DELETE FROM atproto_outbox WHERE profile_id=?", (profile_id,))
    conn.commit()


def status(conn, profile_id: str) -> dict:
    row = conn.execute("SELECT did,handle FROM atproto_identities WHERE profile_id=?", (profile_id,)).fetchone()
    pending = conn.execute("SELECT COUNT(*) FROM atproto_outbox WHERE profile_id=?", (profile_id,)).fetchone()[0]
    if not row:
        return {"linked":False,"ready":False,"pending":pending}
    return {"linked":True,"ready":True,"did":row["did"],"handle":row["handle"],"pending":pending}


def require_ready(conn, profile_id: str) -> None:
    if not status(conn, profile_id)["linked"]:
        raise ATProtoError("Connect an AT Protocol account in Settings before sharing.")


def record_for(conn, profile_id: str, record_type: str, record_id: str) -> dict | None:
    row = conn.execute("SELECT uri,cid FROM atproto_records WHERE profile_id=? AND record_type=? AND record_id=?",
                       (profile_id,record_type,record_id)).fetchone()
    return dict(row) if row else None


def stage(conn, profile_id: str, record_type: str, record_id: str, collection: str, record: dict) -> None:
    rkey = hashlib.sha256(f"{record_type}:{record_id}".encode()).hexdigest()[:32]
    conn.execute("INSERT INTO atproto_outbox(profile_id,record_type,record_id,collection,rkey,record_json) VALUES(?,?,?,?,?,?) "
                 "ON CONFLICT(profile_id,record_type,record_id) DO UPDATE SET record_json=excluded.record_json,updated_at=CURRENT_TIMESTAMP",
                 (profile_id,record_type,record_id,collection,rkey,json.dumps(record,ensure_ascii=False,separators=(",",":"))))


def pending(conn, profile_id: str) -> list[dict]:
    return [{"id":row["id"],"collection":row["collection"],"rkey":row["rkey"],"record":json.loads(row["record_json"])}
            for row in conn.execute("SELECT * FROM atproto_outbox WHERE profile_id=? ORDER BY id LIMIT 100",(profile_id,)).fetchall()]


def acknowledge(conn, profile_id: str, row_id: int, uri: str, cid: str) -> dict:
    identity = conn.execute("SELECT did,pds_url FROM atproto_identities WHERE profile_id=?",(profile_id,)).fetchone()
    outbox = conn.execute("SELECT * FROM atproto_outbox WHERE id=? AND profile_id=?",(row_id,profile_id)).fetchone()
    if not identity or not outbox:
        raise ATProtoError("This queued record is no longer available.")
    expected_uri = f"at://{identity['did']}/{outbox['collection']}/{outbox['rkey']}"
    if uri != expected_uri or not isinstance(cid,str) or not re.fullmatch(r"b[a-z2-7]{20,120}",cid):
        raise ATProtoError("The AT Protocol record address is invalid.")
    result = _request(identity["pds_url"]+"/xrpc/com.atproto.repo.getRecord","GET",{
        "repo":identity["did"],"collection":outbox["collection"],"rkey":outbox["rkey"],
    })
    if result.get("uri") != uri or result.get("cid") != cid or result.get("value") != json.loads(outbox["record_json"]):
        raise ATProtoError("The AT Protocol record could not be verified on its repository.")
    conn.execute("INSERT INTO atproto_records(profile_id,record_type,record_id,collection,rkey,uri,cid) VALUES(?,?,?,?,?,?,?) "
                 "ON CONFLICT(profile_id,record_type,record_id) DO UPDATE SET collection=excluded.collection,rkey=excluded.rkey,uri=excluded.uri,cid=excluded.cid",
                 (profile_id,outbox["record_type"],outbox["record_id"],outbox["collection"],outbox["rkey"],uri,cid))
    conn.execute("DELETE FROM atproto_outbox WHERE id=?",(row_id,))
    conn.commit()
    return status(conn,profile_id)
