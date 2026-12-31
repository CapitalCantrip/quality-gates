# `unslop`: how ours differs from upstream

Upstream: `cursor/plugins`, `pstack/skills/unslop/`, last compared at `4e5b1cf`.

| Ours | Upstream | Why |
|---|---|---|
| Started when you say "unslop", or by the agent on release notes, the README and docs pages | Typed only, described as always applying | A release needs the agent to run the pass without being typed, and text only agents read gets `writing-for-agents` instead. |
| Each rule is one short line, without headings or worked examples | Grouped under headings, with examples | Less context each time it runs. |
| A dash stays where a fixed format or an exact quote already has one | Every dash goes | A CHANGELOG version heading and a command's output must stay as they are. |
| A word the repo uses as a term stays | Every listed metaphor noun goes | Replacing a term such as "ratchet" breaks the one-name-per-thing rule. |
