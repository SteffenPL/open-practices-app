"""Discover public SKILL.md files from GitHub source links."""
from __future__ import annotations

import re
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, build_opener

_MAX_SKILL_BYTES = 1_000_000
_MAX_CANDIDATES = 30
_FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---(?:\s*\n|\Z)", re.S)


class _SkillFileMissing(ValueError):
    pass


def _read_raw(owner: str, repo: str, ref: str, path: str) -> str:
    from server.listings import _NoRedirect
    url = f"https://raw.githubusercontent.com/{quote(owner, safe='')}/{quote(repo, safe='')}/{quote(ref, safe='/')}/{quote(path, safe='/')}"
    request = Request(url, headers={"User-Agent": "OpenPractices/1", "Accept": "text/plain"})
    try:
        with build_opener(_NoRedirect).open(request, timeout=5) as response:
            if urlsplit(response.geturl()).hostname != "raw.githubusercontent.com":
                raise ValueError("GitHub returned an unsafe redirect while reading a Skill.")
            content = response.read(_MAX_SKILL_BYTES + 1)
    except HTTPError as error:
        if error.code in (404, 410):
            raise _SkillFileMissing("A public Skill file was not found at this path.") from error
        raise ValueError("GitHub could not read this Skill right now. Retry in a moment.") from error
    except (URLError, TimeoutError, OSError) as error:
        raise ValueError("GitHub could not read this Skill right now. Retry in a moment.") from error
    if len(content) > _MAX_SKILL_BYTES:
        raise ValueError("This SKILL.md is too large to preview safely.")
    return content.decode("utf-8")


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return value.replace("\\n", "\n")


def _metadata(markdown: str, fallback: str) -> tuple[str, str]:
    match = _FRONTMATTER.match(markdown)
    fields = {}
    if match:
        lines = match.group(1).splitlines()
        index = 0
        while index < len(lines):
            line = lines[index]
            key, separator, value = line.partition(":")
            if separator and key in ("name", "description"):
                value = value.strip()
                if key == "description" and value in (">", ">-", ">+", "|", "|-", "|+"):
                    block = []
                    index += 1
                    while index < len(lines) and (not lines[index].strip() or lines[index][:1].isspace()):
                        if lines[index].strip():
                            block.append(lines[index].strip())
                        elif value.startswith("|"):
                            block.append("")
                        index += 1
                    fields[key] = ("\n" if value.startswith("|") else " ").join(block).strip()
                    continue
                fields[key] = _scalar(value)
            index += 1
    return fields.get("name") or fallback, fields.get("description", "")


def discover_skills(source_url: str) -> list[dict[str, str]]:
    """Return matching Skills with exact SKILL.md blob links and frontmatter metadata."""
    from server.listings import _github_json, parse_github_source, verify_public_source

    parsed = parse_github_source(source_url)
    owner, repo, folder, ref, _ = parsed
    is_blob = urlsplit(parsed[4]).path.split("/")[3:4] == ["blob"]
    if not ref:
        repository = _github_json(f"/repos/{owner}/{repo}")
        ref = repository.get("default_branch") if isinstance(repository, dict) else None
        if not isinstance(ref, str) or not ref:
            raise ValueError("GitHub did not provide a default branch for this repository.")

    def candidate(path, markdown):
        fallback = path.rsplit("/", 1)[0].rsplit("/", 1)[-1] if "/" in path else repo
        title, description = _metadata(markdown, fallback)
        return {
            "sourceUrl": f"https://github.com/{owner}/{repo}/blob/{quote(ref, safe='/')}/{quote(path, safe='/')}",
            "title": title,
            "description": description,
            "instructionsMarkdown": markdown[:8000],
        }

    if is_blob or folder:
        direct_path = f"{folder}/SKILL.md" if folder else "SKILL.md"
        try:
            return [candidate(direct_path, _read_raw(owner, repo, ref, direct_path))]
        except _SkillFileMissing:
            if is_blob:
                raise
        # Resolve branch names containing slashes before scanning a folder.
        _, _, folder, ref, _ = verify_public_source(parsed)

    tree = _github_json(f"/repos/{owner}/{repo}/git/trees/{quote(ref, safe='')}?recursive=1")
    if not isinstance(tree, dict) or not isinstance(tree.get("tree"), list):
        raise ValueError("GitHub did not return a readable repository tree.")
    if tree.get("truncated"):
        raise ValueError("This repository is too large to scan. Paste the link to a specific SKILL.md.")
    paths = sorted(entry["path"] for entry in tree["tree"]
                   if entry.get("type") == "blob" and entry["path"].split("/")[-1] == "SKILL.md"
                   and (not folder or entry["path"].startswith(folder + "/")))
    if len(paths) > _MAX_CANDIDATES:
        raise ValueError("This source contains too many Skills to preview. Paste a folder or SKILL.md link.")
    deadline = monotonic() + 12
    candidates = []
    for path in paths:
        if monotonic() >= deadline:
            raise ValueError("This repository took too long to preview. Paste a specific Skill folder or file.")
        candidates.append(candidate(path, _read_raw(owner, repo, ref, path)))
    return candidates
