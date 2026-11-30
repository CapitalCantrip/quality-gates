# Stop and report when a loop runs on

After an hour of work, or three review rounds, without a commit, stop and
report to the builder before continuing.

When two review rounds in a row end with hard findings, commits or not, run
`/retro` before a third round, apply the checks it names (*encode lessons in
structure*), then report.

**Why:** An agent in a loop of fix, review, fix looks busy and productive from
outside. The builder can't tell polish nobody agreed to from progress, and the
loop rarely ends on its own. A fix round always commits, so the commit count
alone never catches a review, fix, review loop.

**The report:**
- what is done;
- what is left, and your estimate of it;
- what you decided along the way that nobody asked for.

Then ask whether to continue, in the form *ask the builder* sets out. A commit
of a working step resets the hour and the three-round count; so does the
builder's answer. A commit does not reset the two-rounds count.

**Enforced by:** nothing yet; a judgement call.

Source: [lessons from use](../references/principles-from-use.md), ADR-002.
