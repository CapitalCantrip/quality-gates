# `setup-standards`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/setup-matt-pocock-skills/SKILL.md`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Sets up the whole quality-gates standards: agent docs and the glossary, then languages and components, baselines, hooks, CI and the asking rule, ending in a report for the builder | Sets up only the agent docs (issue tracker, triage labels, domain docs) | The standards need all three layers in place, not only the workflow layer. |
| Writes the agent docs with `qg-agent-docs` from his templates, which are tracked as copies | Explores and writes the docs by hand from the templates | One command keeps every project's agent docs the same and lets an upgrade show what changed in a template. |

`setup-matt-pocock-skills` itself ships as a pointer to `/setup-standards` and is ours, not a copy, so the copied skills that name it stay word for word.
