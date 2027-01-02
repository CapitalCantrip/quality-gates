# Components and setup

Read this when you add, change or ship a component, touch `qg setup`,
`qg status`, `qg explain`, `/setup-standards`, the choice file, `qg-skills`, the shipped agents,
or admit an outside tool or skill.

## Core and components

- **A small core is always on:** the working method, proving that work works,
  the asking rule, the project map and the checkpoints. Everything else is an
  optional **component**: one capability with all its parts (command, skill,
  CI step, baseline, explainer), switched on or off together.
  ([ADR-005](archive/ADR-005-direction-idea-to-release.md#core-and-components))
- **`components.json` says what a consumer can install;** `upstream.json`
  records which upstream commit each shipped copy came from. The manifest is a
  contract with a format version; a shape change needs a new version and a
  CHANGELOG note. ([ADR-005 addendum 2026-10-25](archive/ADR-005-direction-idea-to-release.md#addendum-2026-10-25-the-component-manifest-and-qg-status))
- **`qg status` is a report, not a gate:** read-only, offline, exit 0, except
  exit 3 when the shipped manifest itself is broken. Its *Needs attention*
  line treats `no-comments` as chosen when there is no choice file, since the
  comment gate then checks Python.
  ([ADR-005 addenda](archive/ADR-005-direction-idea-to-release.md#addendum-2026-11-01-qg-status-when-the-shipped-manifest-is-broken))

- **The design and session helpers are core, except `wizard`.** **Why:** the
  builder wants them in every project without choosing them. **Turned down:**
  keeping them optional, which offers a choice that changes nothing, since
  `qg-skills` copies every skill; making `wizard` core too.
- **The core is ours, however many of its parts come from elsewhere.** **Why:**
  the working method and its gates are this repo's, and a count of skills says
  nothing about that. **Turned down:** naming the core after the origin most of
  its parts have.

## Choosing components

Built in 0.13.0 unless marked otherwise. Source: [ADR-007](archive/ADR-007-component-install.md).

- **Setup shows one table:** each component, its description and its cost
  (commit delay, CI time, tools fetched), the recommended set ticked. The
  builder says "go" or names changes.
- **Explainers:** each component ships a short plain-words page with up to
  three checked outside links; `qg explain <name>` prints it. The agent reads
  it rather than writing an explanation fresh.
- **The choice file,** `quality-gates.json`, records the languages, the chosen
  and declined components, `exclude`, the commit time limit and the comment
  gate's settings. Languages are confirmed by the builder and then the file,
  not detection, is the source of truth.
  `comment-debt` reads it: Python is checked only when `no-comments` is chosen
  (with no choice file, as before), over the
  [files in scope](what-gets-scored.md), less the comment gate's own `exclude`
  setting, which matches whole path segments. `--exclude` is removed;
  `comment-debt --exclude x` exits non-zero and says to run `/setup-standards`,
  which moves the prefixes into the file.
- **Pin bumps:** a component a release adds is off until accepted. Setup
  offers it, and an offer is recorded only when the builder chooses or
  declines it. A gate whose only part present is the skill `qg-skills` copied
  does not count as installed.
- **Each comment language is its own component:** `no-comments` is Python's,
  and `no-comments-rust`, `no-comments-typescript`, `no-comments-swift` and
  `no-comments-shell` are offered like any component a release adds. Before the
  builder chooses one, setup shows that language's debt report (total, count by
  kind and by area, top culprits by comment lines and by rationale lines), then
  asks *record as debt* or *clean first*. Clean first pays down a scope the
  builder picks, optionally opens an issue for the rest, and records what
  remains; the language is switched on only once its comments are recorded.
  The comment gate checks a language only when its component is chosen, and
  with no choice file only Python. Built: `no-comments-rust`,
  `no-comments-typescript`, `no-comments-swift` and `no-comments-shell` are
  offered; `comment-debt --report <language>` prints the full
  report, ending with every file that has comment lines, and names any file it
  could not read, as `--status` does; `qg setup`
  prints it without that last list, then the two choices, for each offered
  comment language before
  asking; and `qg setup --go --choose no-comments-<language>` records as debt:
  in one step it records that language's comments, in place of its older
  entries, then records the choice, so no state has a language's entries
  recorded while the language is off. Clean first has no flag of its own:
  `/setup-standards` hands it to the `no-comments` skill's *Clean first*
  section, which pays down the scope the builder picks, opens a remainder
  issue only when asked, then chooses the row. A recognised convention such
  as `rust-safety` is set by hand in the choice file, so setup writes the file
  with `qg setup --go` first, adds the convention, then chooses the row, and
  those comments are not recorded.
  The report, from setup or from `--report`, counts the files that choosing
  would record, after the `--exclude` flags setup moves from the hook and CI
  into the choice file. Neither setup nor `qg status`
  infers a new comment language's component as installed: the hook, CI step
  and baseline it shares with `no-comments` say nothing about which languages
  were switched on, so status shows one the choice file does not choose as
  missing, not yet offered or declined, never installed. Only the choice file
  or `--choose` switches it on, and
  `--choose` is the step that records its comments. Declining one that was
  never chosen is not loosening (ADR-007 § Pin bumps: a component a release
  adds is off until accepted).
  ([ADR-010 addendum 2026-11-10](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-10-a-component-per-comment-language-and-a-choice-about-existing-debt))
- **Switching off** never applies to the core. Switching off a gate the
  project has is loosening (see [Baselines and loosening](baselines-and-loosening.md));
  helpers and components for unused languages switch off freely.
- **Decided, not built yet:** the runner (`qg run commit` / `qg run ci`, which
  runs the chosen components' steps), the 2-second commit time limit that
  warns but never fails, "could not check" for a missing tool, the track
  record of catches (`qg tally`), and the *Can't run here* setup block
  (quality-gates#138, #141).

## Shipped skills

<!-- rule:vendored-skills -->
`qg-skills` ships 23 of Matt Pocock's skills beside the standards skills, taken
from `mattpocock/skills` at one pinned commit:

- every step the size rule names: `wayfinder`, `grill-with-docs`, `to-spec`,
  `to-tickets`, `implement`, `implement-spec`, `tdd`, `diagnosing-bugs`,
  `improve-codebase-architecture`, and his `code-review` as
  `review-against-spec`;
- what those steps call or the builder uses beside them: `codebase-design`,
  `domain-modeling`, `grilling`, `research`, `prototype`, `pr`, `triage`,
  `retro`, `writing-for-agents`, `handoff`, `grill-me`, `wait-what`, `wizard`.

Each of them, and `setup-standards`, which adapts his setup skill, carries his
MIT notice as `LICENSE-mattpocock`.

`qg-skills` also ships `unslop`, adapted from pstack, with its notice as
`LICENSE-pstack`.

**Each skill is a copy or an adapted skill.** A copy stays word for word and is
replaced when upstream changes. An adapted skill is ours: it started from his
skill and changes freely. Its upstream's later changes are reviewed for ideas
to borrow, never redone, and a short page says how it differs from upstream
and why. A copy becomes adapted in the pull request that first edits it, whole
skill folder at once. The pstack principles are adapted the same way.

**`code-review` ships as `review-against-spec`.** As a project skill named
`code-review` it would hide Claude Code's own `/code-review`, which does a
different job: it hunts for bugs, where Pocock's checks the change against the
project's written standards and the issue or spec it came from. The builder
wants both. The three skills that call it by name are changed to match.

**`setup-matt-pocock-skills` is replaced by a pointer skill** of the same name
that sends the builder to `/setup-standards`. Six of the copied skills tell the
builder to run his setup when the project's agent docs are missing;
`/setup-standards` already writes them from his templates. A pointer keeps those
six skills word for word.

**An update is a release.** A monthly check opens an issue when a watched
upstream file changes: copies to replace, and changes to adapted skills to
consider. The builder decides, change by change, what to borrow. Adopting
means replacing the copies, borrowing what was agreed, moving the pinned
commit, and releasing.
Consumers get it by bumping their pin; their `qg-skills --check` test fails
until they rerun `qg-skills`, so a stale copy cannot pass CI.
<!-- /rule:vendored-skills -->

- **The `standards` skill opens with an index by situation.** It links every
  file in the skill with the moment to read it, and a test names any file that
  is missing. **Why:** a file with no trigger goes unread. **Turned down:** an
  index in a separate file, which is one more file to open. (quality-gates#423)
- **Copies and adapted skills.** `src/quality_gates/upstream.json` records each
  upstream file under a `copy` or an `adapted` source. The adapted skills are
  `implement`, `implement-spec`, `tdd`, `review-against-spec`, `to-tickets`,
  `triage`, `retro`, `setup-standards` and `unslop`, and the pstack principles in
  `standards`;
  each has a page in [docs/adapted/](../adapted/README.md) naming the upstream
  commit it was last compared against, and `qg-upstream --compare <skill>`
  prints the diff from upstream's newest version to ours. `qg-upstream` reports copies under
  *Replace* and adapted skills under *Consider*, where an agent proposes
  *borrow* or *skip* for each upstream change and the builder decides.
  **Why:** redoing every edit by hand on each upstream update cost more than
  it gave once these skills changed often, but upstream's improvements are
  still worth seeing. **Turned down:** cutting adapted skills loose with no
  watching (loses upstream's ideas); tracking the unedited files inside an
  edited skill (half-tracked folders); storing the full side-by-side diff (goes
  stale); a check that copies still match upstream (review caught the one slip;
  prevention first). (quality-gates#325)
- **`implement-spec` ends with a section of ours,** appended after his
  steps: the shipped agents, the module map, the parallel rule, shape checks,
  the concurrency setting (`serial` unless the kickoff says otherwise),
  criteria before a merge, device checks, review before merge for a ticket with
  its own pull request, and the `diagnoser` hand-off for a failure the
  `implementer` cannot explain
  ([Shaping a build](shaping-a-build.md)). An update re-appends it.
  ([ADR-003 addendum 2026-11-30](archive/ADR-003-vendor-pocock-skills.md#addendum-2026-11-30-a-section-of-ours-in-implement-spec),
  [second addendum 2026-11-30](archive/ADR-003-vendor-pocock-skills.md#addendum-2026-11-30-concurrency-per-pr-review-and-the-diagnoser-hand-off-in-implement-spec))
- **`/setup-standards` sets up a project for all three layers** and, run
  again, is the upgrade after a pin bump: it changes nothing already correct
  and ends with a report accounting for every step.
  ([ADR-002](archive/ADR-002-engineering-standards.md#setting-up-a-project-one-command))
- **It also gives a project a `CODING_STANDARDS.md`** at the root when it has
  none, written by `qg-agent-docs` from a heading and the format paragraph of
  the `standards` skill's *review checks* page. A file the project edited is
  kept byte for byte, and `qg setup` writes none. When the file is created, the
  skill tells the builder once to move the rules only a review checks out of
  `CLAUDE.md` into it.
  ([ADR-002 addendum 2026-11-30](archive/ADR-002-engineering-standards.md#addendum-2026-11-30-the-fix-order-and-the-review-checks-201-228-183-125-229))
- **On GitHub it also gives a project the escape log:** the `escaped` label, created by
  the skill with `gh label create` when missing, and
  `.github/ISSUE_TEMPLATE/escaped.md`, written by `qg-agent-docs` with the
  project's chosen gates in its fourth question. `qg setup` writes neither.
  ([ADR-002 addendum 2026-11-26](archive/ADR-002-engineering-standards.md#addendum-2026-11-26-the-escape-log-196))

## Shipped agents

Source: [ADR-013](archive/ADR-013-shipped-agents.md#decision).

- **Four agents ship, and `qg-skills` copies them** into `.claude/agents/`:
  `implementer`, `reviewer`, `debt-payer` and `diagnoser`. They belong to the
  core component, so a consumer cannot switch them off. `skill-vetter` stays
  in the builder's user-level folder.
- **The implementer stops after one failed fix** it cannot explain and reports
  the symptom, the reproduction, the fix it tried (left uncommitted), its
  worktree path, its branch and the last commit before the attempt; the `diagnoser` agent then looks for the root cause, read-only
  ([ADR-003 addendum 2026-11-30](archive/ADR-003-vendor-pocock-skills.md#addendum-2026-11-30-concurrency-per-pr-review-and-the-diagnoser-hand-off-in-implement-spec)).
- **The reviewer makes the `standards` review checks.** Its review step names
  the *review checks* page as a standards source for `review-against-spec`, and
  its report carries each check's output line. It reads `CODING_STANDARDS.md`,
  GLOSSARY.md and that page, takes no rules from CLAUDE.md, opens an ADR only
  when a finding turns on it or it is the ADR a changed sentence in a doc,
  skill, README or CHANGELOG names or whose decision it restates, and cites a
  broken rule by its number.
- **The reviewer reports the step-back check.** From round 2 on, the reviewer's
  report ends with a `step back: yes` or `step back: no` line before its merge
  line. `/implement` reviews without this agent, so nothing reports the check
  there. **Why:** the check was skipped after round 2 of PR #434, where it
  would have stopped the build. **Turned down:** copying the check's questions
  into the agent file, since they would then have two homes.
  (quality-gates#436)
- **The implementer reads the rules its ticket names** before it builds, and
  once the suite and gates pass, checks its whole diff against the full
  `CODING_STANDARDS.md` before it commits, and again on the merged diff after it
  merges the base branch's tip, naming the rules in its report.
  ([ADR-002 addendum 2026-11-30](archive/ADR-002-engineering-standards.md#addendum-2026-11-30-the-fix-order-and-the-review-checks-201-228-183-125-229))
- **The implementer checks its own fixes on a fix round, and edits only the
  docs a finding names or its fix made false.** It searches every term a
  finding names, marking a stale hit outside the doc scope *proposed*, and
  compares each sentence it moves clause by clause. It reports both;
  `/implement-spec`'s fix brief asks for that report and gives it to the
  re-check. A fix's **doc scope** is the doc sentences a finding names and the
  ones the fix made false. The fixer lists any other doc change it thinks is
  needed in its report as a proposed change, and the orchestrator files it as an
  issue. A CHANGELOG line joins the doc scope only when a fix changes what a
  consumer sees or does. The agent making the fix writes that line, since it
  knows what changed. A ticket that changes a rule or a definition runs the same
  term search. **Why:** on #278 two round-2 hard findings came from round-1
  fixes that changed half a sentence or narrowed a moved one;
  #312's two round-1 hard findings were sentences that still stated the changed
  rule and held its term (#346). On #393, round 2's only hard finding came from
  a doc rewrite no finding asked for (commit c9be231). The two doc scope
  sentences sit word for word here, in `implement-spec`'s *Fix briefs* and in
  `implementer.md`, and the proposed-change sentence sits word for word here
  and in *Fix briefs*; a test fails when any copy differs, because a shipped
  agent follows no link into this page (#413). **Turned down:** leaving
  it to review alone, which found these only a round later (#308); letting the
  fixer improve nearby docs while it is there, which is how that #393 finding
  got in.
- **One implementer, model passed per spawn.** It runs on Sonnet 5.5 at high
  effort; the orchestrator passes Opus 5.5 at medium effort for a skeleton
  ticket and for a ticket that changes an interface or the wiring. The
  reviewer runs on Opus 5.5 at high effort.
- **The copier touches only what it shipped,** listed in
  `.claude/agents/.shipped-by-quality-gates`. It overwrites and removes only
  agents on that list and never touches another file there. A project's own
  agent with a shipped name, as its filename or its frontmatter `name:`, stops
  `qg-skills` with exit 2 before anything
  changes, and `/setup-standards` puts the choice to the builder.
- **The shipped agents refuse a background `Bash` command.** Each declares, in
  its own frontmatter, a `PreToolUse` hook that runs
  `.claude/hooks/no_background.py`, which refuses a call whose
  `run_in_background` is true; `qg-skills` copies the script beside the stage
  guard. Claude Code runs a frontmatter hook only while that agent runs, as a
  subagent or as the session itself (`claude --agent`), and only in a trusted
  project folder. **Why:** a subagent that ends its turn does not wake for a
  background command, so it never reported (#304, #340). **Turned down:** a
  line in each agent file, which an agent can skip; a hook in
  `.claude/settings.json`, which would refuse the main session too.
- **A hook that cannot read its input fails closed.** The stage guard, the
  label guard and the no-background hook block the call with exit 2 when their
  input is empty, is not valid JSON or is nested too deeply to read. They let
  through valid JSON that is not a call they judge. **Why:** Claude Code runs
  the command on any exit code but 2, so a call the hook could not read ran
  unchecked. **Turned down:** raising Python's recursion limit to read deeper
  input, since no real call nests that deeply. (quality-gates#460)
- **`qg-skills --check` fails** on a shipped agent that is missing or differs,
  on one the release no longer ships, and on a project agent with a shipped
  name.
- **Agents name skills as quality-gates ships them** and follow ADR-002's
  *Writing for agents*.

## Admitting outside sources

Source: [ADR-010](archive/ADR-010-admission-and-recognised-conventions.md#admitting-an-outside-source).

- **Licence:** copied material needs MIT, Apache-2.0, BSD or ISC; a dependency,
  never copied, may have any OSI-approved licence.
- **Record:** each source is recorded once in `components.json` with its
  licence, a sentence on its author's practice, and a last release date or a
  "stable" reason. The date is the source's newest release, which can be newer
  than the version pinned: coverage.py's is 7.17.5's, 2026-11-23, while the pin
  is 7.10.7. A source with no admission does not ship. The monthly
  upstream workflow flags a source with no release in 12 months.
- **Pinning:** a downloaded tool gets an exact, checksum-verified version; an
  entry of `dependencies` in `pyproject.toml`, and an entry of the `coverage` and
  `dev` extras, is a counting tool and gets an exact version, with the
  admission record's `minimum_version` and `tested_version` both naming it
  (coverage.py is `7.10.7`, the last release that installs on Python 3.9); a
  tool setup installs into a project gets an exact version moved by a pin bump.
  A test fails when an entry of `dependencies` or of any extra is not `==` or
  disagrees with its admission.
  Moving a counting tool is a release: read its changelog, run the suite,
  record each counting change on
  [How complexity is counted](counting-complexity.md), set `LAST_SEEN` in the `lizard`
  workflow for lizard, and write the consumer's re-key steps in the CHANGELOG.
  ([ADR-010 addendum 2026-11-26](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-counting-tools-are-pinned-exactly-198), [addendum 2026-11-29](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-29-coveragepy-is-pinned-exactly-266))
- **A conflict with a decision here** is resolved by making the copied text
  an adapted skill and changing it, or by a new decision for a dependency.
