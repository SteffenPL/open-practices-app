"""Read and describe a public GitHub repository for Git-managed artifacts."""
from __future__ import annotations

import re
from time import monotonic
from urllib.parse import quote

import yaml

from server.listings import _github_json, parse_github_source
from server.skill_sources import _SkillFileMissing, _read_raw

_MAX_ITEMS = 100
_MAX_INFERRED_SKILLS = 50
_PATH_PART = re.compile(r"^[^/\\\x00]+$")


def _safe_path(path: object) -> str:
    if not isinstance(path, str):
        raise ValueError("Each repository item needs a path.")
    path = path.strip().strip("/")
    if path == ".":
        return ""
    parts = path.split("/") if path else []
    if any(part in (".", "..") or not _PATH_PART.fullmatch(part) for part in parts):
        raise ValueError("A repository item has an invalid path.")
    return "/".join(parts)


def _api(owner: str, repo: str, suffix: str) -> str:
    base = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    return base + ("/" + suffix if suffix else "")


def _read_file(owner: str, repo: str, revision: str, path: str) -> str | None:
    try:
        return _read_raw(owner, repo, revision, path)
    except _SkillFileMissing:
        return None
    except ValueError as error:
        if "not found" in str(error).lower():
            return None
        raise


def strip_frontmatter(markdown: str) -> tuple[dict, str]:
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    if not markdown.startswith("---\n"):
        return {}, markdown
    match = re.search(r"(?m)^---[ \t]*$", markdown[4:])
    if match is None:
        return {}, markdown
    end = match.start() + 4
    try:
        data = yaml.safe_load(markdown[4:end]) or {}
    except yaml.YAMLError as error:
        raise ValueError("A repository Markdown file has invalid YAML frontmatter.") from error
    return (data if isinstance(data, dict) else {}), markdown[end + 4:].lstrip("\n")


def _metadata(owner: str, repo: str, revision: str, path: str, kind: str, skill_md: str | None,
              files: set[str]) -> dict:
    folder = path
    skill_fields, _instructions = strip_frontmatter(skill_md or "") if skill_md else ({}, "")
    title = skill_fields.get("name") if kind == "skill" else None
    description = skill_fields.get("description", "") if kind == "skill" else ""
    doc = None
    metadata_warnings = []
    for filename in ("open-practices.md", "README.md"):
        doc_path = "/".join(filter(None, (folder, filename)))
        if doc_path not in files:
            continue
        try:
            doc = _read_file(owner, repo, revision, doc_path)
        except ValueError:
            metadata_warnings.append(f"Could not read optional {doc_path} metadata.")
            continue
        if doc is not None:
            break
    reader_description = ""
    reader_markdown = ""
    agents = []
    if doc is not None:
        try:
            front, body = strip_frontmatter(doc)
            reader_markdown = body.strip()
            props = front.get("open_practices", {})
            if isinstance(props, dict):
                title = props.get("title", title)
                reader_description = props.get("reader_description", props.get("readerDescription", ""))
                selected_agents = props.get("agents", [])
                if isinstance(selected_agents, list):
                    agents = [agent for agent in selected_agents if isinstance(agent, str)][:20]
        except ValueError:
            metadata_warnings.append("Could not parse optional human-facing documentation.")
    if not isinstance(title, str) or not title.strip():
        title = (path.rsplit("/", 1)[-1] if path else repo).replace("-", " ").replace("_", " ").title()
    if not isinstance(description, str):
        description = ""
    if reader_description is not None and not isinstance(reader_description, str):
        reader_description = None
    if not isinstance(reader_description, str):
        reader_description = ""
    return {
        "title": title.strip()[:160], "description": description.strip()[:1000],
        "readerDescription": reader_description.strip()[:2000],
        "readerMarkdown": reader_markdown[:100_000],
        "agents": agents,
        "metadataWarning": " ".join(metadata_warnings),
    }


def _manifest(owner: str, repo: str, revision: str) -> dict[str, dict]:
    raw = _read_file(owner, repo, revision, "open-practices.yml")
    if raw is None:
        raw = _read_file(owner, repo, revision, "open-practices.yaml")
    if raw is None:
        return {}
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError as error:
        raise ValueError("open-practices.yml contains invalid YAML.") from error
    entries = data.get("artifacts", {}) if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        raise ValueError("open-practices.yml must contain an artifacts mapping.")
    if len(entries) > _MAX_ITEMS:
        raise ValueError("open-practices.yml contains too many artifacts.")
    result = {}
    for key, value in entries.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(value, dict):
            raise ValueError("Each open-practices.yml artifact needs a key and settings.")
        kind = value.get("kind")
        if kind not in ("skill", "bundle"):
            raise ValueError(f"Artifact '{key}' must have kind skill or bundle.")
        path = _safe_path(value.get("path", "."))
        skills = value.get("skills", [])
        if not isinstance(skills, list) or any(not isinstance(item, str) for item in skills):
            raise ValueError(f"Artifact '{key}' has invalid skill references.")
        result[key] = {"key": key, "kind": kind, "path": path, "skills": skills}
    return result


def inspect_repository(source_url: str, github_id: str, *, selection: list[dict] | None = None,
                       previous_sha: str | None = None, auto_publish: bool = False,
                       known_manifest_keys: list[str] | None = None) -> dict | None:
    """Verify repository ownership, resolve one immutable revision, and discover artifacts."""
    owner, repo, selected_folder, ref, submitted = parse_github_source(source_url)
    repository = _github_json(_api(owner, repo, ""))
    if not isinstance(repository, dict) or repository.get("private") is not False:
        raise ValueError("Connect a public GitHub repository.")
    numeric_id = repository.get("owner", {}).get("id") if isinstance(repository.get("owner"), dict) else None
    if str(numeric_id) != str(github_id):
        raise ValueError("The connected GitHub account does not own this repository.")
    canonical_owner = repository.get("owner", {}).get("login", owner)
    canonical_repo = repository.get("name", repo)
    branch = ref or repository.get("default_branch")
    if not isinstance(branch, str) or not branch:
        raise ValueError("GitHub did not provide a default branch.")
    # GitHub folder URLs can contain a slash-bearing branch followed by a path.
    # Try the parsed ref first, then consume path components into the ref if that
    # branch does not contain the requested folder.
    branch_candidates = [(branch, selected_folder)]
    if ref and selected_folder:
        parts = selected_folder.split("/")
        for count in range(1, len(parts) + 1):
            branch_candidates.append((ref + "/" + "/".join(parts[:count]), "/".join(parts[count:])))
    resolved = None
    for candidate_branch, candidate_folder in branch_candidates:
        try:
            commit = _github_json(_api(canonical_owner, canonical_repo, "commits/" + quote(candidate_branch, safe="")))
        except ValueError:
            continue
        candidate_sha = commit.get("sha") if isinstance(commit, dict) else None
        if not isinstance(candidate_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", candidate_sha):
            continue
        if not selected_folder and previous_sha == candidate_sha:
            return None
        candidate_tree = _github_json(_api(canonical_owner, canonical_repo, "git/trees/" + candidate_sha + "?recursive=1"))
        candidate_files = {entry.get("path") for entry in candidate_tree.get("tree", []) if isinstance(entry, dict) and entry.get("type") == "blob"} if isinstance(candidate_tree, dict) else set()
        if candidate_folder and not any(path.startswith(candidate_folder + "/") for path in candidate_files if isinstance(path, str)):
            continue
        tree, files = candidate_tree, candidate_files
        resolved = candidate_branch, candidate_folder, candidate_sha, tree, files
        break
    if resolved is None:
        raise ValueError("GitHub could not resolve the selected branch and folder.")
    branch, selected_folder, sha, tree, files = resolved
    if previous_sha == sha:
        return None
    if not isinstance(tree, dict) or tree.get("truncated") or not isinstance(tree.get("tree"), list):
        raise ValueError("GitHub could not return a complete repository file list.")
    warnings = []
    try:
        manifest = _manifest(canonical_owner, canonical_repo, sha) if "open-practices.yml" in files or "open-practices.yaml" in files else {}
    except ValueError as error:
        manifest = {}
        warnings.append(f"Optional Open Practices manifest was ignored. {error}")
    candidates: list[dict] = []
    if selection is None:
        candidates.append({"key": "bundle:" + (selected_folder or "root"), "kind": "bundle", "path": selected_folder, "skills": []})
        skill_paths = sorted(path for path in files if isinstance(path, str) and (path.endswith("/SKILL.md") or path == "SKILL.md"))
        if len(skill_paths) > _MAX_INFERRED_SKILLS:
            warnings.append(f"Showing the first {_MAX_INFERRED_SKILLS} Skills. Select a folder to preview more.")
        for file_path in skill_paths[:_MAX_INFERRED_SKILLS]:
            folder = file_path.rsplit("/", 1)[0] if "/" in file_path else ""
            if selected_folder and folder != selected_folder and not folder.startswith(selected_folder + "/"):
                continue
            key = folder or canonical_repo
            candidates.append({"key": key, "kind": "skill", "path": folder, "skills": []})
        # Manifest entries are authoritative and can intentionally bundle only part
        # of a folder. Prefer them when an inferred candidate has the same path/type.
        by_identity = {(item["kind"], item["path"]): item for item in candidates}
        for item in manifest.values():
            by_identity[(item["kind"], item["path"])] = item
        candidates = list(by_identity.values())
        manifest_keys = set(manifest)
        used_keys = set()
        for item in candidates:
            is_manifest = item["key"] in manifest and manifest[item["key"]]["kind"] == item["kind"] and manifest[item["key"]]["path"] == item["path"]
            if not is_manifest:
                prefix = "skill:" if item["kind"] == "skill" else "bundle:"
                item["key"] = prefix + (item["path"] or "root")
            original = item["key"]
            suffix = 2
            while item["key"] in used_keys or (not is_manifest and item["key"] in manifest_keys):
                item["key"] = f"{original}#{suffix}"
                suffix += 1
            used_keys.add(item["key"])
        if selected_folder:
            candidates = [item for item in candidates if item["path"] == selected_folder or item["path"].startswith(selected_folder + "/")]
        if len(candidates) > _MAX_ITEMS:
            candidates = candidates[:_MAX_ITEMS]
            warnings.append(f"Showing the first {_MAX_ITEMS} repository entries.")
    else:
        if not isinstance(selection, list) or len(selection) > _MAX_ITEMS:
            raise ValueError("Choose a valid set of repository artifacts.")
        manifest_by_key = manifest
        for selected in selection:
            if not isinstance(selected, dict) or selected.get("kind") not in ("skill", "bundle"):
                raise ValueError("Choose a valid set of repository artifacts.")
            key = selected.get("key")
            if not isinstance(key, str) or not key:
                raise ValueError("Each selected artifact needs a key.")
            current = manifest_by_key.get(key)
            kind = current["kind"] if current else selected["kind"]
            path = _safe_path(current["path"] if current else selected.get("path"))
            if kind == "skill" and (f"{path}/SKILL.md" if path else "SKILL.md") not in files:
                raise ValueError(f"Skill '{key}' no longer has a SKILL.md at its selected path.")
            candidates.append({"key": key, "kind": kind, "path": path,
                              "skills": current["skills"] if current else []})
        if auto_publish:
            existing = {item["key"] for item in candidates}
            candidates.extend(item for key, item in manifest.items() if key not in existing and
                              (not selected_folder or item["path"] == selected_folder or item["path"].startswith(selected_folder + "/")) and
                              (known_manifest_keys is not None and key not in set(known_manifest_keys)))
    if len(candidates) > _MAX_ITEMS:
        raise ValueError("This repository contains too many artifacts to preview.")
    items = []
    deadline = monotonic() + 12
    for item in candidates:
        if selection is None and item["kind"] == "skill" and monotonic() >= deadline:
            warnings.append("Skill discovery took too long. The selected Bundle is still available.")
            break
        if selection is not None and monotonic() >= deadline:
            raise ValueError("This repository took too long to inspect. Select a smaller folder and retry.")
        path, kind = item["path"], item["kind"]
        if kind == "skill" and (f"{path}/SKILL.md" if path else "SKILL.md") not in files:
            raise ValueError(f"Skill '{item['key']}' no longer has a SKILL.md at its selected path.")
        if path and path in files:
            raise ValueError(f"Bundle '{item['key']}' must point to a folder, not a file.")
        if path and not any(file.startswith(path + "/") for file in files):
            raise ValueError(f"Artifact '{item['key']}' points to a folder that does not exist.")
        if selection is not None and selected_folder and path != selected_folder and not path.startswith(selected_folder + "/"):
            raise ValueError(f"Artifact '{item['key']}' is outside the connected folder.")
        try:
            skill_md = _read_file(canonical_owner, canonical_repo, sha, "/".join(filter(None, (path, "SKILL.md")))) if kind == "skill" else None
            if kind == "skill" and skill_md is None:
                raise ValueError(f"Skill '{item['key']}' could not be read from its selected path.")
            metadata = _metadata(canonical_owner, canonical_repo, sha, path, kind, skill_md, files)
        except ValueError as error:
            if selection is not None and kind == "skill":
                raise
            metadata = _fallback_metadata(canonical_repo, path)
            warnings.append(f"Preview details were skipped for {item['key']}. {error}")
        if metadata.get("metadataWarning"):
            warnings.append(metadata["metadataWarning"])
        base = f"https://github.com/{canonical_owner}/{canonical_repo}/tree/{sha}"
        source = base + ("/" + quote(path, safe="/") if path else "")
        if kind == "skill":
            source = f"https://github.com/{canonical_owner}/{canonical_repo}/blob/{sha}/" + quote("/".join(filter(None, (path, "SKILL.md"))), safe="/")
        items.append({**item, **metadata, "sourceUrl": source})
    return {"sourceUrl": submitted, "repoId": str(repository.get("id")), "branch": branch,
            "sha": sha, "items": items, "manifest": bool(manifest), "manifestKeys": sorted(manifest),
            "warnings": warnings}


def _fallback_metadata(repo: str, path: str) -> dict:
    title = (path.rsplit("/", 1)[-1] if path else repo).replace("-", " ").replace("_", " ").title()
    return {"title": title[:160], "description": "", "readerDescription": "", "readerMarkdown": "",
            "agents": [], "metadataWarning": ""}
