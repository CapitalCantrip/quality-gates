# `to-tickets`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/to-tickets/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Each ticket names its *Rules to watch*: the `CODING_STANDARDS.md` rule numbers that apply to what it touches, or "None" (in the breakdown shown to the builder and in both ticket templates) | No such line | The implementer misses less when it knows before building which rules its ticket touches, and the session that cuts the tickets sees what each changes (#229). |
