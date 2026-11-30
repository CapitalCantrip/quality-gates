# `standards` principles: how ours differ from upstream

Upstream: `cursor/plugins`, `pstack/skills/principle-*/SKILL.md`, last compared at `4e5b1cf`.

| Ours | Upstream | Why |
|---|---|---|
| Thirteen principle pages inside the `standards` skill, opened when their trigger matches | Thirteen separate skills, each with its own frontmatter | One skill with an index costs less context than thirteen skill descriptions loaded every session. |
| Rewritten in plain words, each rule a bold leading phrase | pstack's wording | The builder is not a software engineer, and agents follow a named rule more reliably (`writing-for-agents`). |
| Each page has an **Enforced by** line (the gate or skill that applies it, or a judgement call); four add a **Stop** line saying when the work is done | No such lines | A reader can see which rules a gate backs, and a step ends on a checkable completion criterion (`writing-for-agents`). |
| Each page credits its source and points to `LICENSE-pstack` | Licensed in the pstack repo | MIT asks for the notice with every substantial copy. |
