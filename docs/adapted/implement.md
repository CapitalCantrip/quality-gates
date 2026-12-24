# `implement`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/implement/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Ends with `/review-against-spec` | Ends with `/code-review` | Upstream's `code-review` ships here as `review-against-spec`, so it does not hide Claude Code's own `/code-review`. |
| A first step checks the issue or issues against the `standards` skill's *Boundary check: spec agreed* before the first test | Starts building at once | Spec decisions were being made inside review rounds; #349 took 7 rounds (#353). |
| A step after the full test suite checks the whole diff against `CODING_STANDARDS.md`, when the project has one, before the review | Goes straight to the review | #427 was built with `/implement`, and its review rounds had 12 blocking findings (#429). |
