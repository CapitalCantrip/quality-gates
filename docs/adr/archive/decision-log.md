# Decision log

One line per change to the [compendium](../README.md): the date, the page, a
few words and the pull request. History, never policy: no rule is read from
this file and no review checks against it.

- 2026-11-30 · [How standards are made](../how-standards-are-made.md#how-a-decision-is-recorded) · the compendium is the only reference; no new ADRs or addenda; this log starts · quality-gates#329
- 2026-11-30 · [Components and setup](../components-and-setup.md#shipped-skills) · edited upstream skills become adapted skills: ours, watched for ideas, not redone · quality-gates#325
- 2026-12-01 · [How standards are made](../how-standards-are-made.md#principles-from-use) · a review finding's effect, not its `code-review` label, decides whether it blocks (five kinds, written once in the `implement-spec` *Review rounds* bullet); every fix round fixes hard findings only and files judgement calls, since small discrepancies that cause no breakage are often not from the current branch and are reconciled more easily together in one fix-up session, and fixing them in a round gives the next round new text to fault (5 of round 2's 8 findings on this build came from fixing round 1's judgement calls); after round 4 ask the builder whether to merge with findings filed; in every round a round with no blocking finding is clean once each finding is filed · quality-gates#312
- 2026-12-01 · [Shaping a build](../shaping-a-build.md#shape-checks) · a shape check after the skeleton, after every four merged tickets in any run (drift fixes not counted) and on a map change; the parallel-batch wording goes; every finding a shape check of the integration branch reports is drift, fixed before new tickets start, not filed as a review round's kind 5, because a structural problem copies itself into each later ticket · quality-gates#307
- 2026-12-01 · [Components and setup](../components-and-setup.md#shipped-agents) · on a fix round the implementer searches every term a finding names and compares each moved sentence clause by clause, and reports both; the fix brief asks for the report · quality-gates#308
