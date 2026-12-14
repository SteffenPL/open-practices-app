# How projects publish agent skills on GitHub

A repository URL alone cannot tell us which skills the author wants to share. Preserve the selected repository or folder and let the publisher choose Skill or Bundle. The [Open Practices glossary](../../GLOSSARY.md) allows a Skill to describe a set, and [ADR 0008](../adr/0008-artifact-permalinks.md) gives each publication its own identity even when sources overlap.

## What the repository layout tells us

| Example | What a reader finds | Implication for a source preview |
| --- | --- | --- |
| [Humanizer](https://github.com/blader/humanizer#readme) | The README explains installation and shows edits. Both the [root instructions](https://github.com/blader/humanizer/blob/main/SKILL.md) and [nested instructions](https://github.com/blader/humanizer/blob/main/skills/humanizer/SKILL.md) declare `humanizer` with the same multiline description. | A root skill can have a second entry point. Counting files would suggest two skills. |
| [Next.js](https://github.com/vercel/next.js/blob/canary/.agents/skills/README.md) | The framework monorepo keeps contributor workflows in `.agents/skills/`. Its README teaches contributors how to write skills. | A folder README can describe the authoring process. Use the selected skill’s own metadata for its purpose. |
| [agent-browser](https://github.com/vercel-labs/agent-browser#readme) | The [public browser skill](https://github.com/vercel-labs/agent-browser/blob/main/skills/agent-browser/SKILL.md) directs agents to versioned CLI guidance. A separate [writing skill](https://github.com/vercel-labs/agent-browser/blob/main/.agents/skills/technical-writer/SKILL.md) sets `metadata.internal` to true. | Recursive discovery can include tools intended for maintainers. Show paths when asking a publisher to select entries. |
| [Anthropic’s skills marketplace](https://github.com/anthropics/skills/blob/main/.claude-plugin/marketplace.json) | The manifest groups `xlsx`, `docx`, `pptx` and `pdf` into the `document-skills` plugin. Other skills under the same parent belong to another plugin. | A curated Bundle can cover only part of a folder. Preserve an explicit selection when available. |

## What to keep with a skill

The [Agent Skills specification](https://agentskills.io/specification) requires a directory containing `SKILL.md`. Its YAML frontmatter supplies `name` and `description`, followed by Markdown instructions. A README is optional. Parse YAML so multiline descriptions survive, and keep any human-facing README separate from the instructions.

Preserve the directory link even when displaying the instructions inline. Anthropic’s [PDF skill](https://github.com/anthropics/skills/blob/main/skills/pdf/SKILL.md) sends form tasks to [FORMS.md](https://github.com/anthropics/skills/blob/main/skills/pdf/FORMS.md), which calls `scripts/check_fillable_fields.py` relative to that directory. Copying only the Markdown entry point loses part of the workflow.

## How this could fit Open Practices

This is a proposal for discussion. The existing [artifact API](../api.md#skills-and-bundles) separates agent instructions, agent activation guidance and a short reader description. [Source discovery](../../server/skill_sources.py) already scans for Skills, with a 30-candidate preview limit. [Human documentation lookup](../../server/listings.py) already prefers open-practices.md over README.md. A large repository needs a path picker before fetching every preview.

Connect a public GitHub repository once. Preview what would be published and let the owner select individual Skills, a whole Skill set, or explicitly chosen Bundles. Keep ordinary links to other people's work available independently. Require verified repository authority before enabling automatic publishing under a profile.

For a single Skill, use SKILL.md at the root or in a selected folder. A single Bundle can point to the repository or a folder using its own packaging conventions. For an author who wants to manage the publication list in Git, an optional root open-practices.yml could look like this.

```yaml
artifacts:
  review:
    kind: skill
    path: skills/review
  release:
    kind: bundle
    path: bundles/release
  toolkit:
    kind: bundle
    path: "."
```

The keys identify publications within a connection. Moving a folder while retaining its key updates the same [artifact permalink](../adr/0008-artifact-permalinks.md). Without a key, ask the owner to confirm a move. The manifest describes what to publish. Bundle membership and installation can stay in the repository's existing files.

Use the Markdown body of a sibling open-practices.md or README.md as the human article on the artifact. Only interpret explicitly namespaced fields in README frontmatter. For example, a skill author might write this in skills/review/open-practices.md.

```markdown
---
open_practices:
  title: Review a patch
  agents: [codex, claude]
---

I run this after tests pass, while the change is still small enough to revise.
```

Keep the document separate from the short reader description and from independent Practices. Show which fields Git controls before enabling sync. Offer local editing for fields outside that agreement.

Use one refresh operation for manual sync, scheduled checks and eventual push events. [GitHub recommends webhooks or authenticated conditional requests](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api). Resolve the branch to one commit, validate from that revision, show the last successful commit and skip repeats. Keep public access checks independent of update detection. Never execute repository code. Preserve discussions on missing paths and withhold upstream content if public access is lost. Default to review for additions and removals, with an explicit opt-in for automatic publication of new manifest entries.
