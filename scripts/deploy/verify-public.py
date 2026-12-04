"""Compare the public HTTP API with a private source snapshot. Prints only counts."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def verify(base, snapshot):
    tables = snapshot["tables"]

    def get(path):
        with urlopen(base + path, timeout=20) as response:
            return json.load(response)

    def compare(record, source, fields):
        for field in fields:
            if record[field] != source[field] or type(record[field]) is not type(source[field]):
                raise ValueError(f"Source mismatch in public field {field}")

    def match(rows, keys, record):
        return next(row for row in rows if all(row[k] == record[k] for k in keys))

    posts = [p for p in tables["public.practices"] if p.get("published_at") and
             datetime.fromisoformat(p["published_at"]) <= datetime.now(timezone.utc)]
    feed = []
    page = 1
    while True:
        result = get(f"/api/practices?page={page}&limit=10")
        feed.extend(result["items"])
        if not result["has_more"]:
            break
        page += 1
    if sorted(p["id"] for p in feed) != sorted(p["id"] for p in posts):
        raise ValueError("Published practice IDs differ")
    for entry in feed:
        post = get("/api/practices/" + entry["id"])
        if entry != post:
            raise ValueError("List and detail disagree")
        source = match(posts, ["id"], post)
        compare(post, source, source.keys())
        author = match(tables["public.profiles"], ["id"], post["author"])
        compare(post["author"], author, ["id", "display_name", "avatar_url"])
        elements = [row for row in tables["public.elements"] if row["practice_id"] == post["id"]]
        if len(elements) != len(post["elements"]):
            raise ValueError("Element count differs")
        for element in post["elements"]:
            row = match(elements, ["id"], element)
            compare(element, row, row.keys())
            options = [o for o in tables["public.options"] if o["element_id"] == element["id"]]
            if len(options) != len(element["options"]):
                raise ValueError("Option count differs")
            for option in element["options"]:
                row = match(options, ["id"], option)
                compare(option, row, row.keys())
                if option["tool_id"] and option["tool"] != get("/api/tools/" + option["tool_id"]):
                    raise ValueError("Option tool differs")
        mentions = [row for row in tables["public.practice_tool_mentions"] if row["practice_id"] == post["id"]]
        if len(mentions) != len(post["mentions"]):
            raise ValueError("Mention count differs")
        for mention in post["mentions"]:
            row = match(mentions, ["position"], mention)
            compare(mention, row, row.keys())
            if mention["tool"] != get("/api/tools/" + mention["tool_id"]):
                raise ValueError("Mention tool differs")
            setup = match(tables["public.practice_tool_setups"], ["tool_id", "practice_id"], mention)
            compare(mention, setup, ["install_command", "notes"])
    tools = get("/api/tools")["items"]
    if sorted(r["id"] for r in tools) != sorted(r["id"] for r in tables["public.tools"]):
        raise ValueError("Catalog IDs differ")
    for tool in tools:
        source = match(tables["public.tools"], ["id"], tool)
        compare(tool, source, ["id", "name", "urls", "repo_url", "website_url", "commands", "install_command", "install_commands"])

    for path in ("/api/my_skills_configs", "/api/my_skills_setups", "/api/agent_grants",
                 "/api/profiles", "/api/google_identities", "/auth/v1/user", "/app.sqlite", "/.env.local"):
        expect_status(Request(base + path), 404)
    for path in ("/api/practices", "/api/tools", "/api/profile"):
        expect_status(Request(base + path, data=b"{}", headers={
            "Content-Type": "application/json", "X-Open-Practices": "1",
        }), 401)
    for method in ("PUT", "PATCH", "DELETE"):
        expect_status(Request(base + "/api/practices", method=method), 405)
    print(f"Verified {len(posts)} posts, nested dependencies, {len(tools)} catalog entries, 8 private paths and anonymous write restrictions.")


def expect_status(request, expected):
    try:
        with urlopen(request, timeout=20) as response:
            actual = response.status
    except HTTPError as error:
        actual = error.code
    if actual != expected:
        raise ValueError(f"Expected {expected}, received {actual} at {request.selector}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--origin", default="https://open-practices.exe.xyz")
    args = parser.parse_args()
    verify(args.origin.rstrip("/"), json.loads(args.snapshot.read_text()))
