# `retro`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/retro/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| The reviewer judges the coding standards; the implementer checks its own diff against them but does not own them | The reviewer alone imposes the standards; the implementer does not | Since #229 the shipped `implementer` reads the rules its ticket names and checks its whole diff against `CODING_STANDARDS.md`. |
| `CODING_STANDARDS.md` is read whole by the reviewer, and by the implementer for its ticket's rules and its diff | Read during review, not implementation | The same change (#229). |
