# `triage`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/triage/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| `AGENT-BRIEF.md` ends its *Principles* with a *Scratch projects* subsection: a brief that has the agent build a scratch project with folders it cannot read gives the removal with the literal path, `chmod -R u+rwx /path/to/scratch && rm -rf /path/to/scratch` | No such subsection | Claude Code's safety check refuses `rm -rf` on a variable, so a brief that left the path in one stopped the agent at cleanup (#398). |
