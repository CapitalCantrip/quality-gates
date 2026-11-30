# Adapted skills

An adapted skill is ours: it started from an upstream skill, and we change it
freely. Upstream's later changes are reviewed for ideas to borrow under
*Consider* in the monthly `qg-upstream` issue, never redone by hand. A copy,
by contrast, stays word for word and is replaced when upstream changes.

Each page below sums up how one adapted skill differs from upstream in what it
does, with the reason for each difference, and names the upstream commit it
was last compared against. A pull request that changes an adapted skill
updates its page. For the diff from upstream's newest version to ours, run
`qg-upstream --compare <skill>`.

A copy becomes adapted in the pull request that first edits it: move its files
in `src/quality_gates/upstream.json` to the `adapted` source of its upstream
and add its page here. Every adapted skill keeps its upstream's licence notice.
