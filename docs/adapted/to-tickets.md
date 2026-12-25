# `to-tickets`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/to-tickets/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Each ticket names its *Rules to watch*: the `CODING_STANDARDS.md` rule numbers that apply to what it touches, or "None" (in the breakdown shown to the builder and in both ticket templates) | No such line | The implementer misses less when it knows before building which rules its ticket touches, and the session that cuts the tickets sees what each changes (#229). |
| Each acceptance criterion is written against something that exists or that this ticket or an earlier one builds, and one only a real device shows ends with `(real device)`; the builder is asked about both in the breakdown | No such rule | On a consumer's 13-ticket build a criterion about upgrading a format version nothing had written made the implementer invent the format, which a review then withdrew; the touch criteria were checked on a real phone only after the build was reported done, and that check alone took two more review rounds. |
