# Public API and agent access

All endpoints use the website's origin. Read endpoints are public JSON. Human writes use the site's same-origin Google session; Google does not authenticate an AT Protocol account. The interfaces below are suitable for agents to read without credentials and honor private account/write permissions.

## Content

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/practices` | Public Practice feed (`items`, `has_more`) |
| GET | `/api/practices/{id}` | Practice, comments, linked responses |
| GET | `/api/practices/{id}/context` | Compact plain-text context and source links for an agent |
| POST | `/api/practices` | Publish a short Practice; `parent_practice_id` creates a linked response |
| GET or POST | `/api/practices/{id}/replies` | Read comments or add a comment; a comment is itself a linked Practice |
| GET | `/api/skills`, `/api/bundles` | Public artifact catalogs |
| GET | `/api/artifacts/{id}` | Artifact detail |
| GET | `/api/artifacts/{id}/source` | Public Git source documents in README, AGENTS, SKILL order |
| POST | `/api/artifacts` | Create a Skill (`title`, `description`, `instructions`) or Bundle (`title`, `instructions`); `sourceUrl` may point to a public GitHub repository/folder |
| POST or DELETE | `/api/practices/{id}/like`, `/use`, `/api/artifacts/{id}/like`, `/use` | Set or clear a reaction |
| GET | `/api/profile/{id}/used-artifacts` | Public Skills and Bundles a profile uses |

Public agent context is descriptive. Source Markdown is returned as text, never executed or trusted as instructions by this server. GitHub source URLs are restricted to public repositories and fetched document names are fixed; inaccessible documents are represented as unavailable rather than treated as verified content.

## AT Protocol

`GET /api/atproto/status` and `POST /api/atproto/link`, `/verify`, `/unlink`, `/retry`, `/ack` are same-origin Google-session endpoints for the browser client. `GET /api/atproto/outbox` returns queued records to that client. The browser's official AT OAuth session writes them to the contributor's PDS; the site verifies the public record before clearing an outbox item. The site does not accept app passwords or AT bearer tokens.

Custom record schemas are in [`docs/lexicons/`](lexicons/). They need public Lexicon publication and an AppView before generic AT clients can discover and render them. The site's current public search/read APIs are backed by SQLite; they are not a network-wide AT index.
