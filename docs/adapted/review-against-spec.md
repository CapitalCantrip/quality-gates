# `review-against-spec`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/code-review/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Named `review-against-spec` | Named `code-review` | A project skill named `code-review` hides Claude Code's own `/code-review`, a bug hunt, and the builder wants both. |
| Without a tool to spawn sub-agents, runs the Standards review, then the Spec review, one after the other | Assumes sub-agents | Cloud and limited sessions have no spawn tool; the two reviews still both run. |
| Spawns each review as the `reviewer` agent when the project has one, on Sonnet; the Spec review keeps the reviewer's own model when the spec changes an interface or the wiring | Any sub-agent, any model | A review needs no edit tools, and Sonnet is enough except where an interface change makes the Spec review harder. |
