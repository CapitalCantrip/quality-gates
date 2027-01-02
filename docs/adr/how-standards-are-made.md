# How standards are made

Read this when you add or change a standard, a principle, a skill's wording
or a gate on the roadmap, when you write a question for the builder, or when
you need to know what quality-gates is for and what is out of its scope.

## What quality-gates is for

- **A guided framework that takes a non-technical builder from idea to
  release.** Success means first that the builder stays in control, then that
  the outcome is well designed. The scarcest resource is the builder's
  attention, then money, then time. ([ADR-005](archive/ADR-005-direction-idea-to-release.md#goal))
- **The repo is public and self-sufficient:** nothing in it assumes a private
  project. Claude Code comes first, but gates stay plain commands with exit
  codes and documents stay plain Markdown. Scheduling periodic jobs is out of
  scope; quality-gates only needs them runnable as commands.
  ([ADR-005](archive/ADR-005-direction-idea-to-release.md#audience-and-boundary))
- **Stages one to six are in scope** (ideation, spec, planning, building,
  review and proof, release); production monitoring comes later as optional
  components. Ideation always raises the strongest objections and simpler
  alternatives, then the builder decides. ([ADR-005](archive/ADR-005-direction-idea-to-release.md#stages))

## The three layers

<!-- rule:three-layers -->
**Engineering standards come in three layers: Workflow, Principles and Gates.**

| Layer | Answers | Source | Form |
|---|---|---|---|
| Workflow | what order to work in, for the size of the work | Matt Pocock | a size rule plus his skills |
| Principles | how to judge each step, and how to ask | pstack, plus lessons from use | one skill: an index and one file per principle |
| Gates | what fails without anyone's cooperation | quality-gates | commands that exit non-zero |

The layers are ordered by how much they rely on the agent's cooperation. Gates
need none. Principles need the agent to read and apply them. The workflow
needs the builder to start at the right step. Where a standard can move from
the workflow toward the gates, it does.
<!-- /rule:three-layers -->

- **Decided, not built yet: a fourth layer, Understanding** — a project map,
  a checkpoint at each stage boundary, fixed teaching material and a per-user
  learning record. Teaching never goes into the code.
  ([ADR-005](archive/ADR-005-direction-idea-to-release.md#four-layers))
- **Decided, not built yet: the project map and checkpoints.** One
  `PROJECT-MAP.md` per project with five fixed headings (Outcome, Shape, Route,
  Choices, Loose ends), and five checkpoints (idea settled, spec agreed,
  built, proven, released). The "proven" checkpoint is built by a command from
  the gates' recorded results, so a gate that did not run never reads as a
  pass. ([ADR-008](archive/ADR-008-project-map-and-checkpoints.md))

## Principles from use

<!-- rule:principles-from-use -->
Two principles come from use rather than from pstack.

- *Date every "this can't be done"*. A negative finding ("this API can't be
  interrupted") records when and on what version it was observed, so it is
  re-tested instead of inherited.
- *Stop and report when a loop runs on*. After an hour without a commit, the
  agent reports what is done, what is left, and what it decided that nobody
  asked for. That number is a starting point, to be revised from use. The
  first review is round 1 and each re-check of fixes adds one. In every round a
  finding's effect, not its `code-review` label, decides whether it blocks:
  something broken now or an update the branch missed is a hard finding, and
  a changelog, readme or compendium sentence the branch adds or changes blocks
  only when it is wrong about an exit code, whether files get written, message
  text a script may match or the pin steps, while skill, agent, standards and
  glossary text that still states an old rule blocks as a missed update, and a
  skill, agent, standards or glossary sentence the branch adds or changes with
  no `file:line` behind it blocks as broken now; a
  disagreement with no clear right side waits on the builder only when it
  changes the branch, and is fixed or filed as the builder answers; anything
  else, a stale doc unrelated to the branch included, is filed; the five kinds
  are written once, in the `implement-spec` skill's *Review rounds* bullet. In
  every round, a fix round fixes hard findings only and files each judgement
  call as an issue for a fix-up session after the merge. In every round, a
  round with no blocking finding is clean once each of its findings is
  filed. After round 4, with a hard finding still
  open, the run stops, leaves the pull request in draft (or the ticket paused)
  and asks the builder to merge with the remaining findings filed and listed
  in the pull request body, or to keep going, saying what the open findings
  risk and which it recommends. When two review rounds in a row end with hard findings, a
  commit or not, the agent runs the step-back check in its round report: where
  each hard finding came from (the original change, a fix made in an earlier
  round, or a gap in the agreed spec); whether any paragraph, or in code any
  function, is being reworked for the second time; and whether a different
  approach would end it, such as going back to the agreed sentence, splitting
  off part of the change or asking the builder about the spec. When most hard
  findings came from earlier fixes or a spec gap, or a paragraph or function is
  being reworked again, the agent stops, leaves the pull request in draft (or
  the ticket paused) and asks the builder, recommending one of those
  approaches; otherwise it carries on without waiting. A commit does not reset
  that count, and the round-4 stop still applies. `/retro` is the builder's to start after the
  pull request, never a step in the loop.
  **Why:** on one build every hard finding in rounds 3 to 6 came from fixing an
  earlier judgement call, and rounds 5 to 7 cost about 4% of the weekly budget
  for narrow edge cases. The sort was then written out in six places, each
  fix round reworded one, and by round 4 the copies disagreed so far that they
  would have let an unrelated stale doc labelled hard block a per-PR merge. A
  newly added skill sentence that no code made true had no kind to block it.
  Small discrepancies that cause no breakage are often not from the current
  branch; collected together, they are resolved in one fix-up session, where
  several wording issues found over time are easier to reconcile in one go.
  Fixing them in a round also gives the next round new text to fault: on the
  build that wrote this rule, 5 of round 2's 8 findings came from fixing round
  1's judgement calls. One build's rounds 3 and 4 went on one changelog
  paragraph no consumer would act on differently. On one build a whole-round
  revert would have undone three good fixes along with the one that caused the
  regression. The check used to send the agent to `/retro` instead, which an
  agent cannot start; on one build the loop ran on after a retro until the
  builder stepped in, and two hard rounds in a row happen on most builds, so
  the questions are ones the agent answers from its own round reports.
  **Turned down:** fix or file
  every round, which is what that build showed; letting rounds 1 and 2 fix
  judgement calls, for the same reason: those fixes fed round 2's findings, and
  the wording work is done better in one fix-up session; reverting the whole
  fix round (it undoes good fixes with the bad one); a separate stop rule
  for step 8 and for per-ticket review (one rule now covers both); sorting by
  the label `code-review` gives, or by a list of hard labels with filing exceptions,
  which grew an exception each round; blocking on every wording error (spends
  rounds on prose); letting skill and agent text through too (agents would run
  on a stale rule); asking the builder to run `/retro` at two hard rounds and
  waiting (unattended runs would stall on most builds); letting agents start
  `/retro` themselves (it costs usage mid-run and did not stop a loop before).
<!-- /rule:principles-from-use -->

## The promotion path

<!-- rule:promotion-path -->
**A principle that can become a check, does.** When a class of mistake
recurs, the fix goes in the strongest place available. Architecture comes
first, then a gate in quality-gates, then a behaviour test, and prose comes last.
The principle file then names the gate that replaced it. A principle with
nothing enforcing it is either a judgement call or a gate that hasn't been
built yet.

**A lesson becomes a standard when it has happened at least twice and would
recur in another project.** One-off and project-specific lessons stay in their
project.

**A review finding seen twice becomes a project rule.** It goes into the
project's `CODING_STANDARDS.md`, numbered, with its reason and its source. A
project rule seen in two projects moves to the review baseline, the
`standards` skill's *review checks* page. A rule a script can check becomes a
gate and leaves the file.
<!-- /rule:promotion-path -->

- **The fix order.** A function that fails `cc-check` or `crap` gets its
  fixes in a set order, on a page of the `standards` skill: delete branches,
  give a repeated rule one home, check input once, write the missing test (for
  CRAP), and split only along a real idea that passes the deletion test. The
  five gate skills point at it and no longer advise extracting helpers.
- **The review checks.** Every review makes each check on a page of the
  `standards` skill. The first two: whether a changed test got weaker, and
  whether a split was made to pass a gate; the next entry adds the reviewable
  principles and the project's rules. The shipped `reviewer` agent and `implement-spec`
  step 7 name the page as a standards source when they run
  `review-against-spec`, which is not edited. Each check ends in an output line
  the report carries.
- **A project's review rules live in `CODING_STANDARDS.md`.** The *review
  checks* page is the whole review baseline: its four checks (a test got
  weaker, a split to pass a gate, six reviewable principles, and the project's
  rules), where the last states the file's format (numbered, each with its
  reason and source; a rule keeps its number; a rule a script can check is a
  gate and leaves the file). The shipped `reviewer` reads
  `CODING_STANDARDS.md`, GLOSSARY.md and the page, takes no rules from
  CLAUDE.md, opens an ADR only when a finding turns on it or it is the ADR a
  changed sentence in a doc, skill, README or CHANGELOG names or whose
  decision it restates, and cites a broken rule by number. Each ticket `/to-tickets` cuts names the rules that apply to
  it, the `implementer` reads those first, checks its whole diff against
  the full file before it commits, and checks the merged diff once more after
  it merges the base branch's tip. `/implement` checks its whole diff against
  the full file too, after the full test suite and before
  `/review-against-spec`, and skips the check when the project has no such
  file. The suite and the gates run a second time only when it fixed a broken
  rule. **Why:** #427 was built with `/implement`, which had no such step, and
  its review rounds had 12 blocking findings. CLAUDE.md keeps what an author
  needs while working; a rule used only to judge a finished diff lives in
  `CODING_STANDARDS.md`, never in both. Outside sources join the baseline only
  by the promotion path.
  ([ADR-002 addendum 2026-11-30](archive/ADR-002-engineering-standards.md#addendum-2026-11-30-the-fix-order-and-the-review-checks-201-228-183-125-229))
- **In the review rules, README means the README and the docs pages in the repo
  it links,** compendium pages and ADRs aside. `implement-spec` *Review rounds*
  says so for its kinds, and this repo's `CODING_STANDARDS.md` names its four
  pages. **Why:** the exit codes and flags a review checks sit mostly on those
  pages. **Turned down:** the file `README.md` alone, which leaves a wrong exit
  code on a docs page unable to block. (quality-gates#405)
- **A changed verdict is explained by a real run.** This repo's
  `CODING_STANDARDS.md`, rule 16, covers a change to code that allows or
  refuses something. **Why:** before round 2 of PR #434 a comparison showed
  commands the stage guard newly allowed, and reading a sample of them missed
  three real misses. **Turned down:** reading a sample of the changed verdicts.
  (quality-gates#436)

## The escape log

**A threshold, or the order of the gates, changes only with the escape count
cited.** An escape is a problem that got past every gate and was found later.
Each project on a GitHub tracker has an `escaped` label and an issue template that asks what
happened, how it was found, the earliest point it could have been stopped (idea,
spec, module map, ticket brief, build, review, gate) and which gate should have
caught it (or "none could"); an agent files one when it fixes a problem a merged change introduced,
unless review caught it before the merge and no release has had it,
and never applies the builder's labels (`tolerated-growth`, `loosening`). The
count by stage and by gate comes from `docs/agents/escape-log.md`, which the between-sprints
retro step runs, and the ADR that changes a threshold or the order of the gates
quotes it, even when it is zero. **Why the exception:** a problem review caught
did not get past every gate, and until a release has it no consumer meets it.
**Turned down:** filing #433's false blocks, which review found in PR #434
before the merge. (quality-gates#445)
([ADR-002 addendum 2026-11-26](archive/ADR-002-engineering-standards.md#addendum-2026-11-26-the-escape-log-196))

**`/retro` looks back for the escapes nobody filed, in every project.** It
judges each bug fixed and each change undone since the last look-back, as *Look
back at a retro* in the `standards` skill's *File an escape* page says. The
project's issue tracker page keeps the way to list them and the date reached,
in UTC. **Why:** an agent files an escape only when it remembers to, and a count
with some missing looks the same as a complete one; GitHub's dates are UTC, so a
local date could skip part of a day. **Turned down:** a workflow that opens a
draft issue for each fixed bug, since it needs GitHub and someone still has to
judge each draft; a local date with one extra day read, since the padding hides
that two clocks are compared. (quality-gates#479)

## Asking the builder

<!-- rule:asking-the-builder -->
**Ask when uncertain about anything irreversible, outward-facing or large in
scope. Proceed on reversible work with a stated default.** Every question
carries:

- what is at stake, in plain words;
- two or three options, with only the pros and cons the builder would notice:
  cost, risk, time, what changes for them;
- a recommendation and the reason for it.

The decision stays with the builder, and the analysis stays with the agent.

This is a principle in the `standards` skill. Each consuming project's
`CLAUDE.md` also carries a one-line pointer to it, because skills load only
when invoked and this rule must apply to every turn. `qg-skills --check` fails
when that line is missing.
<!-- /rule:asking-the-builder -->

## Writing for agents

Every skill, `CLAUDE.md` line and principle file follows Pocock's
`writing-for-agents`: principle names are leading words, index lines are
context pointers, steps end on a checkable completion criterion, rules are
stated as the behaviour wanted, and each meaning has one home. Adapted text
keeps its MIT notice. ([ADR-002](archive/ADR-002-engineering-standards.md#writing-for-agents))

Which text gets which pass is rule 17 of
[`CODING_STANDARDS.md`](../../CODING_STANDARDS.md); a release note gets both
before the tag, as [the releasing page](../releasing.md#releasing) says.
`unslop` ships to every project with the other skills, and the rule about
which text gets which pass stays this repo's own. **Why:** two passes cut the
0.20.0 note from 1,210 words to 750, after its release (PR #453), and the
builder wants the skill in their other projects. **Turned down:** `unslop` on
text only agents read, since it edits for people; a pass on each Unreleased
line, since the release pass covers them; `unslop` as a component a project can
decline, since it changes nothing until it is used; shipping the pass rule now,
since not every project has a `CODING_STANDARDS.md`, a CHANGELOG or releases
(quality-gates#455).

A change that adds to a skill, an agent, `CODING_STANDARDS.md` or a compendium
page also gets one `writing-for-agents` review of the whole file, as rule 17
says. **Why:** a pass on new text never looks at what that text repeats or
makes unnecessary, so files mostly grow: from 2026-12-01 to 2027-01-01, 16
merges made the shipped skills and agents longer and three made them shorter.
**Turned down:** a word count that passes or fails, since it rewards cutting
words, not clearer files (quality-gates#482).

Rules 12, 13 and 14 of `CODING_STANDARDS.md` link a page of wording pairs:
sentences reviews rejected, each beside the accepted one. This repo only. A pair
is added only when a review finding of a new kind has been seen twice. The page
holds ten at most; an eleventh replaces one. **Why:** the rules described good
wording, and no page showed a rejected sentence beside its accepted version.
**Turned down:** more review rules, since each is one more description with no
example (quality-gates#481).

## Where a rule lives

- **This compendium is the home of every current rule.** A rule a skill
  depends on is tagged on its page, and `qg-references` writes it into each
  skill that links it, so a consumer gets the rule with the skill.
  ([ADR-012](archive/ADR-012-decisions-compendium.md),
  [ADR-004](archive/ADR-004-reference-files.md) for the tagging, the
  refused words and link checks, which are unchanged except where the next
  rule says)
- **A refused phrase is refused whatever whitespace splits it.**
  `qg-references` and `qg-references --check-text` read each space in a
  refused phrase as any run of whitespace, a no-break space, a line separator
  (U+2028) and a blank line between two paragraphs included, and print the
  phrase with single spaces; `--check-text` gives the line where the phrase
  starts, and `qg-references` the line where its rule block opens. **Why:** a
  refused phrase split across two lines passed both, so a sentence that passed
  `--check-text` on one line could carry that phrase once wrapped in a tagged
  rule block (quality-gates#383). **Turned down:** checking each sentence as
  one unwrapped line, since the generator would still pass a wrapped phrase;
  refusing a line break but not a run of spaces, since a double space hides a
  phrase the same way.
- **A rule needed in several shipped files has one home.** A rule needed in
  several skills is tagged on its compendium page and linked from each, and
  `qg-references` writes the block. An agent points at the skill's sentence by
  path, as the reviewer does for *Review rounds*. A skill or agent that must
  hold the rule in its own file, and the compendium page that records it,
  carry the sentence word for word, and a test names every holder. **Why:** a
  limit stated in four places had a missing or stale sibling in three of four
  review rounds on #412 (#413). **Turned down:** inline markers around copies,
  which agents would read on every load; a second copy checker; extending
  `qg-references` to agents, since a test naming the files does that job.
- **A retired phrase fails the tests wherever it is left in live text.** This
  repo only. `tests/retired_wording.json` lists each phrase with what replaced
  it, its issue and the files that may still hold it, each with a reason;
  `CLAUDE.md` says when to add one. Live text is every tracked Markdown and
  workflow file except the CHANGELOG, the archive, the out-of-scope notes and
  the tests. **Why:** after #405 corrected some pages that sent counting changes
  to an archived ADR, two others still did. **Turned down:** replacing the
  agents' term search, since the check misses a reworded rule and a phrase
  nobody listed, and other projects do not have it. (quality-gates#480)
- **The README and the pages it links link reference files instead of
  restating rules.** A test fails when a paragraph of the README,
  `docs/gates.md`, `docs/skills.md`, `docs/setup.md` or `docs/releasing.md`
  shares eight words in a row with a tagged rule block.
- **A rule a mechanism enforces is written in its refusal message, not in
  prose.** The message says what to do instead. Prose keeps two things: for a
  gate that runs at commit time, one line naming the command to run first; and
  a rule that can also be broken with a tool the mechanism never sees, on one
  skill page besides this compendium. **Why:** each copy is text agents read
  and a place for the rule to go stale. **Turned down:** a pointer kept
  everywhere, which costs the same reading as the rule. (quality-gates#422)

## How a decision is recorded

- **The compendium is the only reference for current policy.** A decision
  edits its page in place, in a pull request that says why. The rule carries
  a one-line *Why* and, where options were turned down, a *Turned down* list.
  Git keeps the history; no new numbered ADR or dated addendum is written.
  (quality-gates#329)
- **Reviews check a change against the compendium page it touches and against
  the code,** never against the archive.
- **Each change adds one line to the
  [decision log](archive/decision-log.md):** the date, the page, a few words
  and the pull request. The log is history: no rule is read from it and no
  review checks against it.
- **The numbered ADRs in the archive are frozen** until quality-gates#330 folds
  what is worth keeping into these pages and retires them.

## The gates beyond complexity

Source: [ADR-006](archive/ADR-006-gates-beyond-complexity.md) and
[ADR-010](archive/ADR-010-admission-and-recognised-conventions.md). Only the
comment gate ships today, in Python, Rust, TypeScript, Swift and shell.

- **Planned, in this order:** the secret check, right after the runner and
  ahead of the "proven" checkpoint (the only gate that skips it, because a
  pushed key cannot be undone); then the dependency check, test weakening,
  swallowed errors, escape hatches and mutation testing, in an order decided at
  the end of foundations with the count of problems that got past the gates
  (quality-gates#197). The secret check waits on the runner and recorded
  loosening; every other gate also waits on the "proven" checkpoint. The
  comment gate in more languages ships first, after the choice file.
  ([ADR-006 addendum 2026-11-16](archive/ADR-006-gates-beyond-complexity.md#addendum-2026-11-16-the-secret-check-ships-right-after-the-runner))
- **The comment gate in more languages** (quality-gates#3): Rust, TypeScript,
  Swift and shell join Python, with one baseline, `comment-debt.json`. Every
  comment counts, documentation comments included; bare tool pragmas stay
  exempt. A **recognised convention**, such as Rust's `// SAFETY:` above an
  `unsafe` block, is a comment form a language's community requires; a project
  may switch it on in its choice file, and each one is argued in
  `docs/recognised-conventions.md`.
  - **What counts, settled per language.** The `unsafe` block under a
    `// SAFETY:` run may sit anywhere on the next line
    (`let ev = unsafe { … };`), since Rust takes a block's result in an
    assignment as often as it opens one alone. Bare tool pragmas are exempt
    and include Rust's `// @generated`, `eslint-disable`, `eslint-enable` and
    `swiftlint:enable`: a tool reads each one, and prose after one counts. TypeScript's `/// <reference … />` counts, as a
    doc comment, because an `import` or `tsconfig.json` does its job.
    ([ADR-010 addendum 2026-11-23](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-23-where-safety-applies-which-pragmas-are-bare-and-triple-slash-references))
  - **A silencer is a second kind of finding.** A marker that switches off one
    of our own gates, such as Python's `# pragma: no cover` and
    `# pragma: no branch` (anywhere on the line, a string included, as coverage.py reads it; a real comment beside it, or a docstring or bare string holding it, still counts as a comment line), is reported by `comment-debt` at its file and line,
    held in `silencer-baseline.json` as a count per file that only shrinks, and
    not counted as a comment line. `# noqa`, `# type: ignore` and `# fmt:` stay
    exempt: they silence no gate of ours. Swift's `// swiftlint:disable` is one, in
    every form (plain, `:next`, `:this`, `:previous`, with or without rule
    names, whatever rule it names), read only when `no-comments-swift` is
    chosen; `swiftlint:enable` stays exempt, a `swiftlint:disable` in a string
    literal is neither, and one in a block or doc comment, which SwiftLint
    ignores, stays a comment line. TypeScript's are the `istanbul ignore`,
    `c8 ignore` and `v8 ignore` markers (hints `if`, `else`, `next`, `file`,
    `start`, `stop`, with a reason after), in a `//`, `/* */` or `/** */`
    comment that they open, read only when `no-comments-typescript` is chosen;
    `eslint-disable`, `@ts-expect-error`, `@ts-ignore` and `prettier-ignore`
    stay exempt, a marker in a string, template or regex literal is neither,
    and only the line the marker word sits on is the silencer, so the reason
    lines of a multi-line marker stay comment debt. A marker outside a comment
    that a coverage tool still reads (`'v8 ignore start'` in a string) hides
    code and is counted nowhere: a known gap. Rust's `#[allow(…)]` or `#[expect(…)]`
    naming `clippy::cognitive_complexity` (or its old name
    `clippy::cyclomatic_complexity`) or `clippy::too_many_lines`, outer or
    inner, alone or in a longer list, inside `cfg_attr` too, is one, read from
    the code and not the comments (so a comment on its line still counts), and
    only when `no-comments-rust` is chosen: a lint name in a string, raw string
    or comment is not one, nor is `allow` of any other lint or `deny` of these
    two. In TypeScript, JavaScript and
    Swift, lizard's `#lizard forgive` is one too, in a `//` or `/* */` comment
    that opens with it (`#lizard forgive global`, `#lizard forgives(metric)`,
    `/** */` and `///` forms drop nothing and stay comment lines): lizard drops
    the next function that ends from `cc-check` and `crap`, so the marker is how
    it is counted, in the rows `no-comments-typescript` and `no-comments-swift`
    switch on. Counting a silencer whenever the gate it switches off is
    chosen is quality-gates#252.
    ([ADR-010 addendum 2026-11-26](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-silencers-a-second-kind-of-finding), [addendum 2026-11-26, Swift](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-swifts-swiftlintdisable-is-a-silencer-235), [addendum 2026-11-26, TypeScript](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-typescripts-istanbul-c8-and-v8-ignore-markers-are-silencers-236), [addendum 2026-11-26, Rust](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-rusts-complexity-allow-attributes-are-silencers-237), [addendum 2026-11-26, lizard](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-lizards-lizard-forgive-marker-is-a-silencer-244), [addendum 2026-11-29, Python's in strings and the comment beside it](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-29-a-python-silencer-counts-where-coveragepy-honours-it-and-a-comment-beside-it-still-counts-271))
  - **Each new language is its own component** (`no-comments-rust`,
    `no-comments-typescript`, `no-comments-swift`, `no-comments-shell`);
    `no-comments` stays Python's. A language is checked only when its
    component is chosen.
  - **The builder decides what happens to the comments already there, after
    seeing them.** Setup first shows that language's debt report: the total,
    the count by kind and by area, and the top culprits by comment lines and
    by rationale lines. The builder then chooses *record as debt* (all of it
    goes into `comment-debt.json`) or *clean first* (pay down a scope the
    builder picks, optionally open an issue for the rest, record what
    remains). The language is never switched on with its comments unrecorded.
    ([ADR-010 addendum 2026-11-10](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-10-a-component-per-comment-language-and-a-choice-about-existing-debt))
- **All commit-time gates together stay under about 2 seconds;** slower checks
  run at ticket end and in CI. An agent routes around a slow hook.
