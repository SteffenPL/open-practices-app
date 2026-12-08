"""Constrain the content tables visible to a single authenticated read request."""

from __future__ import annotations


def scope_allows(actor, author_id, trusted, used):
    if author_id == actor["owner_profile_id"]:
        return True
    users = actor["user_scope"]
    content = actor["content_scope"]
    return (users == "all" or (users == "trusted" and trusted)) and (
        content == "all" or trusted or (content == "trusted_and_used" and used)
    )


def restrict_read_connection(conn, actor):
    """Filter before SQL joins, search limits and pagination, on this connection only."""
    if actor["user_scope"] == "all" and actor["content_scope"] == "all":
        return
    from server.bots import trusted_profile_ids
    owner = actor["owner_profile_id"]
    trusted = trusted_profile_ids(conn, owner)
    used = set()
    if actor["content_scope"] == "trusted_and_used":
        used = {tuple(row) for row in conn.execute(
            "SELECT target_type, target_id FROM practice_reactions WHERE profile_id=? AND reaction='use' AND human_selected=1", (owner,)
        )}
    conn.create_function("token_allows", 3, lambda author, kind, item: scope_allows(
        actor, author, author in trusted, (kind, item) in used
    ), deterministic=True)
    if actor["user_scope"] != "all":
        conn.create_function("token_includes_profile", 1, lambda profile:
                             profile == owner or (actor["user_scope"] == "trusted" and profile in trusted),
                             deterministic=True)
        conn.execute("CREATE TEMP VIEW profiles AS SELECT * FROM main.profiles WHERE token_includes_profile(id)")
    # Use the original target row for each permission lookup, even for self-references.
    # This keeps an allowed Reply visible while hiding a parent outside the scope.
    relations = {
        "practices": {"parent_practice_id": ("practices", "author_profile_id", "practice"),
                      "subject_artifact_id": ("artifacts", "profile_id", "artifact")},
        "practice_replies": {"practice_id": ("practices", "author_profile_id", "practice"),
                             "artifact_id": ("artifacts", "profile_id", "artifact"),
                             "reply_to_id": ("practice_replies", "author_profile_id", "reply")},
    }
    tables = (("artifacts", "profile_id", "artifact"), ("github_listings", "profile_id", "artifact"),
              ("practices", "author_profile_id", "practice"), ("practice_replies", "author_profile_id", "reply"))
    for table, author, kind in tables:
        columns = "*"
        if table in relations:
            fields = []
            for column in conn.execute(f"PRAGMA main.table_info({table})"):
                name = column[1]
                if name in relations[table]:
                    target, target_author, target_kind = relations[table][name]
                    fields.append(f"""(SELECT linked.id FROM main.{target} linked WHERE linked.id=source.{name}
                                       AND token_allows(linked.{target_author}, '{target_kind}', linked.id)) AS {name}""")
                else:
                    fields.append(f'source."{name}"')
            columns = ", ".join(fields)
        conn.execute(f"""CREATE TEMP VIEW {table} AS SELECT {columns} FROM main.{table} source
                         WHERE token_allows(source.{author}, '{kind}', source.id)""")
