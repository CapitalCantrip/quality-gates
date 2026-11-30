# `setup-standards`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/setup-matt-pocock-skills/` (`SKILL.md` and the agent-doc templates), last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Sets up the whole quality-gates standards: agent docs and the glossary, then languages and components, baselines, hooks, CI and the asking rule, ending in a report for the builder | Sets up only the agent docs (issue tracker, triage labels, domain docs) | The standards need all three layers in place, not only the workflow layer. |
| Writes the agent docs with `qg-agent-docs` from his templates, which are adapted with it | Explores and writes the docs by hand from the templates | One command keeps every project's agent docs the same and lets an upgrade show what changed in a template. |
| The GitHub issue-tracker template adds a section, *In a cloud session*, telling the agent to use the GitHub MCP tools or `gh api` | The template assumes `gh issue` works | Cloud sessions block GitHub's GraphQL API, which `gh issue`, `gh pr` and `gh label` use, so an agent there needs another way in. |

`setup-matt-pocock-skills` itself ships as a pointer to `/setup-standards` and is ours, not a copy, so the copied skills that name it stay word for word.
