# File an escape

When you fix a problem that a merged change introduced, file an escape before
you close the fix, unless review caught the problem before the merge and no
release has had it.

**Why:** A gate that never hears what it missed cannot improve. The count of
escapes by stage and by gate is the evidence for changing a gate's threshold or the order
of the gates.

**The steps:**
1. Write the issue body with the four headings (on GitHub, in
   `.github/ISSUE_TEMPLATE/escaped.md`): what happened; how it was found (using
   the product, a review, a crash, other); the earliest point it could have
   been stopped (idea, spec, module map, ticket brief, build, review, gate);
   and which gate should have caught it, answered with one of the project's
   gates by name, or `none could`.
2. File it in the project's tracker with the `escaped` label; on GitHub,
   `gh issue create --label escaped --title "<what broke>" --body-file <file>`.
3. Apply only `escaped`; the builder's labels: see *ask the builder*.

Done when the issue exists with the `escaped` label, its stage answer names one
of the seven stages, its gate answer names one gate or `none could`, and the fix's commit message holds its number.
An escape filed at a retro names the fix's commit or pull request instead, and
is closed once it does.

**Enforced by:** nothing yet; a judgement call. `/retro` looks back for the
ones nobody filed.

Source: quality-gates#196, quality-gates#479.

## Look back at a retro

Find the escapes nobody filed. Done when every bug fixed and every change undone
since the last look-back has a verdict, or is reported as `cannot tell`.

1. Every date here is a UTC date. **Start** at the date on the
   `Escape look-back:` line of `docs/agents/issue-tracker.md`. With no line,
   start at the last release, or 30 days back when there is none.
2. **List** the bugs fixed and the changes undone since then, the way that line
   says. With no line, choose a way and try it. The checks below apply either way:
   - **Undone changes, on any tracker:** `<branch>` is `origin/<default branch>`
     after a `git fetch`, or the local default branch when the project has no
     remote. In a shallow clone this list counts as not read.
     ```bash
     git log <branch> --since=<date>T00:00:00Z -E --grep='^Revert "|^This reverts commit' --format='%h %cs %s'
     ```
   - **Bugs on GitHub:** an empty list counts only when
     `gh api "repos/{owner}/{repo}/labels/bug"` finds the label.
     ```bash
     gh api --paginate "repos/{owner}/{repo}/issues?state=closed&labels=bug&since=<date>T00:00:00Z&per_page=100" --jq '.[] | select(.pull_request | not) | select(.closed_at >= "<date>" and .state_reason == "completed") | "#\(.number) closed \(.closed_at[:10]) \(.title)"'
     ```
   - **Bugs in local Markdown, a suggestion:** read the issue files marked as bugs
     and closed since the start. A `Fixed: <date>` line, added when a bug is
     closed, makes them findable.
   - **Bugs on any other tracker:** whatever lists closed bugs by date.
3. **Judge** each one by the rule at the top of this page. Skip one a filed escape
   already covers, and file each other escape by the steps above.
4. **Report** the start date, then each bug and undone change with its verdict and
   reason. A list the records cannot show is `cannot tell`, with what is missing;
   two lists read and empty are `none found`.
5. **Record** `Escape look-back: <way>; done to <date>` on the tracker page. Later
   retros keep the way. The date is today's (`date -u +%F`) when both lists were
   read; otherwise keep the old date, or write the start date on a first
   look-back. With no tracker page, put the line in the report for the builder to
   add.
