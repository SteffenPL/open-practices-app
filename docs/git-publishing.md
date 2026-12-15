# Publish Skills and Bundles from GitHub

To keep an Open Practices page up to date from Git, verify your GitHub account in Settings and connect a public repository owned by that account. If you want to write about someone else's repository, use the ordinary GitHub link in the Skill or Bundle editor.

## Choose what to publish

Open **Skills** or **Bundles** on your profile, choose **Manage Skills and Bundles from GitHub**, paste the repository or folder URL and choose **Preview**. Select the entries you want people to find on Open Practices.

- **One Skill.** Put `SKILL.md` at the root or in a folder. Keep scripts, references and assets alongside it. Readers can follow the source link to the complete directory.
- **One Bundle.** Choose the repository or a folder. Keep your existing setup instructions, `apm.yml`, plugin manifest or installation scripts. Open Practices doesn't install anything or publish dependencies on your behalf.
- **A mixed repository.** Select individual Skills and Bundles. A folder can be part of a Bundle and also have its own Skill page. Leave internal tools and duplicate entry points unselected.

No Open Practices files are required. Discovery previews up to 50 inferred Skills. If a large repository has more, paste a link to the folder you need. Each connection tracks one branch per repository.

## Write for readers

Keep the Skill's activation guidance in the `description` field of `SKILL.md` and the instructions in its Markdown body. For a human introduction, add `open-practices.md` beside it or use the folder's `README.md`. The same options work in a Bundle directory. The dedicated file takes precedence so you can keep a longer README for GitHub.

Here is an example `open-practices.md` for a Skill called `review`.

```markdown
---
open_practices:
  title: Review a patch
  reader_description: A second look at the riskiest change in a patch.
  agents: [codex, claude]
---

I run this after the tests pass. I ask the agent to start with
the change that would be hardest to undo.
```

The frontmatter is optional. Use the [agent keys](../server/agents.json) for the tools you use.

## Manage the publication list in Git

An optional `open-practices.yml` at the repository root can give each entry a stable key. For example, this repository has two Skills and a Bundle that uses its own APM configuration.

```yaml
artifacts:
  review:
    kind: skill
    path: skills/review
  research:
    kind: skill
    path: skills/research
  toolkit:
    kind: bundle
    path: bundles/toolkit
    skills: [review]
```

Use `.` for the repository root. Keep a key such as `review` when moving its folder. That lets Open Practices update the existing page and retain citations and discussion.

The optional `skills` list is for discovery. Entries can be keys of published Skills in this connection or full HTTPS links to external Skills. Here, the Toolkit page can link to Review while its APM file installs other dependencies. Omit the list entirely if your setup already explains what it includes.

## Update or disconnect

Push changes to the connected branch. Open Practices checks hourly for repositories due for a refresh after six hours. Choose **Sync now** in the GitHub manager to check immediately. Each successful update uses a single commit for the page's metadata, article and agent instructions. The manager shows the last successful revision and any error.

By default, a new file doesn't publish a new page. To add entries, preview the repository again and select the additions. If you opt in to automatic publication, a new key added to the manifest in a later commit can publish a page. Existing unchecked entries stay unselected.

If a selected path disappears, restore it or fix its manifest path and sync again. For a connection with several pages, choose **Stop syncing** on the missing entry to keep the others connected. Failed updates leave the previous publication and discussion in place. Open Practices reads the article and instructions from public GitHub files, so those documents may become unavailable if access changes.

Use **Disconnect** to stop refreshing the repository and make the pages editable on Open Practices. Each page keeps its last linked revision and discussion. The Git-managed article and included Skill list stop displaying when you disconnect.
