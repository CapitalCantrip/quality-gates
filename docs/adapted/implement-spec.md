# `implement-spec`: how ours differs from upstream

Upstream: `mattpocock/skills`, `skills/engineering/implement-spec/`, last compared at `f6abdeb`.

| Ours | Upstream | Why |
|---|---|---|
| Step 7 runs `review-against-spec`, naming the `standards` skill's *review checks* page, then Claude Code's own `code-review` at `high`; one implementer fixes both | Step 7 runs `code-review` only | The rename keeps Claude Code's `/code-review` visible. `review-against-spec` checks standards and the spec, not correctness; on PR #211 `code-review high` then found five bugs it passed (#125). |
| A step 8 re-checks the fix commits with `code-review high` until clean; a re-check with only nits files them as one issue and counts as clean | No re-check | Fixes brought in regressions; nits-only re-checks on sprint 3b each cost a full run and ended in "file an issue" (#297). |
| From review round 3 a fix round fixes hard findings only and files judgement calls, bar a one-sentence wording fix that adds or changes no rule or behaviour; after round 4 with a hard finding open the run asks the builder whether to merge with the findings filed, in a *Review rounds* bullet of ours, replacing step 8's stop after three re-checks | Step 8 stops after three re-checks that still report something; no round-3 rule | On #278 every hard finding in rounds 3 to 6 came from fixing an earlier judgement call (#312). |
| Step 5 merges only after `gh pr checks <n> --watch --fail-fast` passes | Merges with `gh pr merge` | The orchestrator once misread the checks and merged before CI was green (#298). |
| Runs within a concurrency setting, `serial` unless the kickoff says otherwise | "Maximum concurrency" | The builder wants one live subagent at a time unless a kickoff sets a limit (#278). |
| A ticket with its own PR is built on that PR's base, merged there and reviewed before its merge | Every ticket merges into the integration branch | Some tickets ship as their own pull request (#278). |
| Every fix brief (steps 7 and 8, per-PR rounds) asks the implementer for its fix-round report, and the re-check reads it, in a *Fix briefs* bullet of ours | The fix brief asks for no report | On #278 two round-2 hard findings came from round-1 fixes that changed half a sentence or narrowed a moved one (#308). |
| A closing section of ours, *Agents, the module map and shape checks*: the shipped agents, the module map, the parallel rule, shape checks, review placement, the `diagnoser` hand-off and the cost report | None | Builds ended with one module per ticket and near-duplicate code from separate subagents, then refactor rounds; ADR-014 settles the module shape first and checks it during the build (#122). |
