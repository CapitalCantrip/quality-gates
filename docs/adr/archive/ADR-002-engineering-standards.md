---
status: accepted
date: 2026-10-06
---

# ADR-002: Engineering standards in three layers: workflow, principles, gates

## Context

This repo was written for people who build software with AI coding agents but
are not software engineers themselves. That builder can describe what they want
and judge whether the result works for them. They usually cannot read a diff
and spot a design flaw, an untested path or a silent failure. Four problems
follow from that.

1. **Nobody reviews the code.** An engineer catches an agent's bad habits in
   review. Without one, the habits ship. The only reviewer that never gets
   tired and needs no expertise is a check that fails.
2. **Written rules fade.** An agent reads a long instruction file with uneven
   attention, and nothing happens when it skips a rule. A typical project
   collects a lessons file of the form "never do X again". Then X happens again.
   The commonest case: an agent commits every changed file at once, sweeping in
   a build artefact or another session's half-finished work. The lesson gets
   written down, and the same mistake recurs weeks later.
3. **The builder can't tell good process from busy process.** An agent can
   spend hours polishing a design nobody agreed to, or skip planning on work
   that needed it. The builder sees activity either way.
4. **Questions arrive in engineering terms.** An agent that asks "should this
   be a sidecar command or a shared module?" hands the decision to the one
   person least equipped to make it. One that never asks makes irreversible
   choices alone.

Until now this repo has addressed only the first problem, with gates: commands
that exit non-zero. Two published bodies of work address the others.

- **Lauren Tan's pstack** (MIT, github.com/cursor/plugins/tree/main/pstack)
  has 24 one-rule principles, such as *prove it works* and *subtract before you
  add*. Their names work as shorthand for steering an agent. It also has
  `/correct`, which turns a repeated correction into a check. It is built for
  Cursor and deliberately leaves out planning.
- **Matt Pocock's engineering skills** (MIT, github.com/mattpocock/skills) give
  a workflow from a vague idea to merged code: `/wayfinder`,
  `/grill-with-docs`, `/to-spec`, `/to-tickets`, `/implement`, `/tdd`,
  `/code-review` and `/retro`, plus `/improve-codebase-architecture` as a
  periodic audit.

The two overlap very little. Pocock says what order to work in, and Tan says
how to judge each step and what counts as proof. Pocock's `/retro` stops at
suggestions, and pstack has no planning. Neither one assumes the builder can't
review code.

## Decision

Amended by: [Current rule, restated 2026-10-12: the three layers](#current-rule-restated-2026-10-12-the-three-layers)

**This repo holds engineering standards in three layers.** It keeps the name
`quality-gates`; see Rejected.

| Layer | Answers | Solves | Source | Form |
|---|---|---|---|---|
| Workflow | what order to work in, for the size of the work | 3 | Matt Pocock | a size rule plus his skills |
| Principles | how to judge each step, and how to ask | 2, 4 | pstack, plus lessons from use | one skill: an index and one file per principle |
| Gates | what fails without anyone's cooperation | 1, 2 | this repo | commands that exit non-zero (ADR-001) |

The layers are ordered by how much they rely on the agent's cooperation. Gates
need none. Principles need the agent to read and apply them. The workflow
needs the builder to start at the right step. Where a standard can move down
that table, it does.

### Workflow: size decides the entry point

Amended by: [Addendum 2026-10-06: building the two skills (v0.4.0)](#addendum-2026-10-06-building-the-two-skills-v040)

| The work... | Starts at | Then |
|---|---|---|
| will not fit in one agent session | `/wayfinder` | `/grill-with-docs`, `/to-spec`, `/to-tickets`, `/implement` per ticket |
| fits in one session but changes more than one module | `/grill-with-docs` | `/to-spec`, `/implement` |
| is smaller than that | `/tdd`, or `/diagnosing-bugs` for a defect | |

Every route ends with `/code-review`, then the project's gates. Run
`/improve-codebase-architecture` when a module starts resisting change, not on
a schedule.

The builder only has to judge one thing, the size of the work, and the table
does the rest.

**The project glossary file is `CONTEXT.md`.** Pocock's newer skills write
`GLOSSARY.md`. Projects that adopted his earlier convention use `CONTEXT.md`,
and a rename would change nothing about how they work.

### Principles: a vocabulary with a promotion path

Amended by: [Addendum 2026-10-06: building the two skills (v0.4.0)](#addendum-2026-10-06-building-the-two-skills-v040), [Current rule, restated 2026-10-12: principles from use](#current-rule-restated-2026-10-12-principles-from-use), [Current rule, restated 2026-10-12: the promotion path](#current-rule-restated-2026-10-12-the-promotion-path), [Addendum 2026-11-26: three more pstack principles](#addendum-2026-11-26-three-more-pstack-principles), [Addendum 2026-11-26: the escape log (#196)](#addendum-2026-11-26-the-escape-log-196), [Addendum 2026-11-30: the fix order and the review checks (#201, #228, #183, #125, #229)](#addendum-2026-11-30-the-fix-order-and-the-review-checks-201-228-183-125-229)

The principles ship as one skill, `standards`, through `qg-skills` like the
gates' skills. Its `SKILL.md` is an index of one line per principle, saying
when it applies. Each principle has its own file, which an agent reads only
when it applies that principle. One skill keeps the space it takes in every
session's skill list to one line, where 24 separate skills would take 24.

The first set:

- From pstack: *prove it works*, *explain the number*, *build the lever*,
  *test behaviour not implementation*, *subtract before you add*, *boundary
  discipline*, *make operations idempotent*, *minimise reader load*, *attack
  the premise*, *encode lessons in structure*.
- From use: *date every "this can't be done"*. A negative finding ("this API
  can't be interrupted") records when and on what version it was observed, so
  it is re-tested instead of inherited. Also *stop and report when a loop runs
  on*: after a fixed time or number of review rounds without a commit, the
  agent reports what is done, what is left, and what it decided that nobody
  asked for.

**A principle that can become a check, does.** When a class of mistake
recurs, the fix goes in the strongest place available. Architecture comes
first, then a gate in this repo, then a behaviour test, and prose comes last.
The principle file then names the gate that replaced it. A principle with
nothing enforcing it is either a judgement call or a gate that hasn't been
built yet.

**A lesson becomes a standard when it has happened at least twice and would
recur in another project.** One-off and project-specific lessons stay in their
project.

### Asking the builder

Amended by: [Current rule, restated 2026-10-12: asking the builder](#current-rule-restated-2026-10-12-asking-the-builder)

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

### Setting up a project: one command

Amended by: [Addendum 2026-10-06: building the two skills (v0.4.0)](#addendum-2026-10-06-building-the-two-skills-v040), [Addendum 2026-11-26: the escape log (#196)](#addendum-2026-11-26-the-escape-log-196)

**A `/setup-standards` skill prepares a new or existing project for all three
layers.** A builder can't be expected to know that a project needs a
baseline file, a pre-commit hook and a test that makes CI enforce them, any
more than they can review the code. Pocock's `setup-matt-pocock-skills` does
this for his workflow. This skill calls it, then adds what is not his:

1. Runs Pocock's setup: the issue tracker, triage labels, `CONTEXT.md` and
   `docs/adr/`.
2. Detects the languages in the repo and installs the matching gates at the
   current pin, through `qg-skills`.
3. Records today's debt as baselines, so the gates fail only on new problems.
4. Installs the pre-commit hook and the hook that refuses bulk staging.
5. Adds the tests that make CI run the gates and `qg-skills --check`.
6. Adds the asking-rule pointer to the project's `CLAUDE.md`.
7. Ends with a plain report that accounts for every step above as done,
   already in place, or not done with the reason.

It asks only where a choice is the builder's, such as which issue tracker to
use, and in the asking-rule format. Run again on a set-up project, it changes
nothing that is already correct, so it doubles as the upgrade after a pin
bump.

### Writing for agents

Amended by: [Addendum 2026-10-12: skills link generated reference files (v0.10.0)](#addendum-2026-10-12-skills-link-generated-reference-files-v0100)

Every skill, `CLAUDE.md` line and principle file in this repo follows Pocock's
`writing-for-agents`:

- **Principle names are leading words.** *Prove it works* or *subtract before
  you add* is a token the agent thinks with, so the file repeats the name
  rather than restating the rule in new words.
- **Index lines are context pointers.** Each line of the `standards` index
  leads with the principle's name and names the cases that should make the
  agent open its file, one trigger per case.
- **Steps end on a completion criterion** the agent can check, such as "every
  step accounted for", rather than "set up the project".
- **Rules are stated as the behaviour wanted.** A prohibition appears only as a
  hard guardrail, paired with what to do instead.
- **Each meaning has one home.** A skill points at the ADR or the gate's
  `--help` rather than copying them.

A new or changed skill is reviewed against that list before release.

### Attribution

Text adapted from pstack or from Pocock's skills keeps its MIT notice. Each
principle file names its source.

## Consequences

- The README leads with who this repo is for and the problems above. The
  standards table stays the gates table.
- A new gate needs no new ADR when it enforces an existing principle. A new
  principle, or a change to the size rule, does.
- Pocock's workflow needs his plugin, and cloud sessions don't install plugins,
  so it is unavailable there. Vendoring his skills through `qg-skills` would
  fix that, at the cost of tracking his upstream. That is a separate decision.
- Candidate gates that grew out of real repeated mistakes:
  - a hook that refuses bulk staging (`git add -A`, `git add .`,
    `git commit -a`);
  - one source of truth for version pins;
  - a smoke test that runs every command-line entry point once;
  - a test that no module shadows a standard-library name;
  - a ratchet against swallowed exceptions.

  Each is built in a consuming project first, and moves here once it has
  caught a real mistake.
- The five existing gate skills predate the writing checklist and are
  reviewed against it in their own release.
- Consumers bump their pin and rerun `qg-skills` to get the `standards` skill
  and the `CLAUDE.md` check.

## Rejected

Amended by: [Addendum 2026-10-06: building the two skills (v0.4.0)](#addendum-2026-10-06-building-the-two-skills-v040)

- **Installing pstack whole.** It is Cursor-specific: its plugin format, the
  `Task` tool and model slugs. Its 23 playbooks would run beside each project's
  own process and contradict it, and it rejects planning outright.
- **pstack's *never block on the human*.** It assumes an operator who can
  review any decision after the fact and cheaply reverse it. A builder who
  can't read the code can't do either. The asking rule keeps the decision with
  them and keeps the cost of the question low.
- **The principles in a separate skills repo.** The name would fit better, but
  `qg-skills` already reaches every project and every cloud session. A second
  repo would need its own distribution.
- **Renaming this repo to `engineering-standards`.** Every consumer would have
  to update its pin for a label. Revisit once the principles layer is bigger
  than the gates layer.
- **One skill per principle, as pstack ships them.** Each skill costs a line in
  every session's skill list. One index costs one line.
- **`GLOSSARY.md`.** See Workflow.

## Addendum 2026-10-06: building the two skills (v0.4.0)

Amends: [Workflow: size decides the entry point](#workflow-size-decides-the-entry-point), [Principles: a vocabulary with a promotion path](#principles-a-vocabulary-with-a-promotion-path), [Setting up a project: one command](#setting-up-a-project-one-command), [Rejected](#rejected)

Amended by: [Addendum 2026-10-10: a CRAP gate for SwiftPM packages (#6)](#addendum-2026-10-10-a-crap-gate-for-swiftpm-packages-6), [Current rule, restated 2026-10-12: principles from use](#current-rule-restated-2026-10-12-principles-from-use)

The three layers, the size rule, the principles and the asking rule are
unchanged. Building `standards` and `/setup-standards` changed five details of
the decision above; where this addendum and the text above disagree, this
addendum holds.

- **Pocock's setup templates are copied, not called.** His
  `setup-matt-pocock-skills` sets `disable-model-invocation`, so another skill
  cannot run it. `qg-agent-docs` writes `docs/agents/` from copies of his
  templates, with his MIT notice, and never overwrites a file the project
  edited: it shows the template's own change instead, so the builder can adopt
  it. `upstream.json` records the upstream commit every copied or adapted file
  came from, Pocock's and pstack's; `qg-upstream` reports what changed since,
  and a monthly workflow opens a `needs-triage` issue when it does. Adopting a
  change is a release like any other.
- **The glossary file is `GLOSSARY.md`.** This reverses the decision above and
  the last item under Rejected. Pocock's current skills read and write
  `GLOSSARY.md`, and a project on `CONTEXT.md` would have its glossary ignored
  by them. `/setup-standards` renames an existing `CONTEXT.md` and writes a
  starter glossary where there is none.
- **The stage guard ships now,** not after a consuming project. It was built
  and caught real mistakes in the project this ADR was written from, before
  that project's details were removed. `qg-skills` installs it as a Claude Code
  `PreToolUse` hook and registers it in `.claude/settings.json`; it refuses
  `git add -A`, `git add .`, `git add -u`, `git stage` with those, and
  `git commit -a`, and says to stage files by name.
- **`qg-skills` installs and checks the asking-rule line,** as well as the
  skills and the stage guard. `qg-skills --check` fails when any of them is
  missing or out of date.
- **Gate placement:** `cc-check` runs in the pre-commit hook and in CI; `crap`
  runs in CI only, because it needs coverage from the whole suite.
  `/setup-standards` covers Python, Swift and Rust. A SwiftPM-only package gets
  no CRAP gate until issue #6 is fixed, and the report says so.

*Stop and report when a loop runs on* uses an hour, or three review rounds,
without a commit. Those numbers are a starting point, to be revised from use.

## Addendum 2026-10-10: a CRAP gate for SwiftPM packages (#6)

Amends: [Addendum 2026-10-06: building the two skills (v0.4.0)](#addendum-2026-10-06-building-the-two-skills-v040)

Amended by: [Addendum 2026-10-11: a SwiftPM package with no test target (v0.8.4)](#addendum-2026-10-11-a-swiftpm-package-with-no-test-target-v084)

The gate placement above still holds. `crap --lang swift` now reads a SwiftPM
package's coverage from the llvm-cov export JSON that
`swift test --enable-code-coverage` writes, through `--llvm-cov-json`. The
sentence above about SwiftPM getting no CRAP gate until issue #6 no longer
holds: `/setup-standards` gives a SwiftPM-only package a CRAP gate and a
baseline. Its CRAP step runs on Linux or macOS; put it on the one the
baseline was recorded on, because a function under `#if os(macOS)` or
`canImport(UIKit)` has no coverage record on Linux and scores worst case
there. The step measures coverage and runs `crap` in the same checkout, since
a report file counts only at `crap`'s exact path. ADR-001's "Addendum
2026-10-10: SwiftPM coverage (v0.8.0)" records how a Function's figure is
worked out and matched.

## Addendum 2026-10-11: a SwiftPM package with no test target (v0.8.4)

Amends: [Addendum 2026-10-10: a CRAP gate for SwiftPM packages (#6)](#addendum-2026-10-10-a-crap-gate-for-swiftpm-packages-6)

Amended by: [Addendum 2026-10-12: a project with no tests (v0.10.1)](#addendum-2026-10-12-a-project-with-no-tests-v0101)

The addendum above holds for a SwiftPM package with a test target. A package
with no test target has no coverage to measure: `swift test
--enable-code-coverage` reports no tests found and `crap` exits 2. For such a
package `/setup-standards` sets up no CRAP baseline or CI step, still sets up
SwiftLint, Swift's complexity gate, and reports CRAP as not done, with the
reason and what it takes: add a test target with tests, then rerun the skill.
No threshold, counting tool or gate scope changes.

## Addendum 2026-10-12: skills link generated reference files (v0.10.0)

Amends: [Writing for agents](#writing-for-agents)

ADR-004 amends one line of *Writing for agents*. *Each meaning has one home*
now reads: the home is the ADR or the gate's `--help`; a skill links the
reference file `qg-references` generates from the tagged ADR section, rather
than pointing at an ADR file a consumer does not have. The other lines of the
checklist are unchanged.

## Addendum 2026-10-12: a project with no tests (v0.10.1)

Amends: [Addendum 2026-10-11: a SwiftPM package with no test target (v0.8.4)](#addendum-2026-10-11-a-swiftpm-package-with-no-test-target-v084)

The rule above is not only Swift's. A project in any language with no tests has
no coverage for `crap` to read, so `/setup-standards` sets up no CRAP baseline
or CI step for it and reports CRAP as not done, with the reason (no tests, so
no coverage) and what it takes: write tests, then rerun the skill. Its other
gates are set up as usual. No threshold, counting tool or gate scope changes.


## Current rule, restated 2026-10-12: the three layers

Amends: [Decision](#decision)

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

## Current rule, restated 2026-10-12: principles from use

Amends: [Principles: a vocabulary with a promotion path](#principles-a-vocabulary-with-a-promotion-path), [Addendum 2026-10-06: building the two skills (v0.4.0)](#addendum-2026-10-06-building-the-two-skills-v040)

Two principles come from use rather than from pstack.

- *Date every "this can't be done"*. A negative finding ("this API can't be
  interrupted") records when and on what version it was observed, so it is
  re-tested instead of inherited.
- *Stop and report when a loop runs on*. After an hour, or three review rounds,
  without a commit, the agent reports what is done, what is left, and what it
  decided that nobody asked for. Those numbers are a starting point, to be
  revised from use.

## Current rule, restated 2026-10-12: the promotion path

Amends: [Principles: a vocabulary with a promotion path](#principles-a-vocabulary-with-a-promotion-path)

Amended by: [Addendum 2026-11-30: the fix order and the review checks (#201, #228, #183, #125, #229)](#addendum-2026-11-30-the-fix-order-and-the-review-checks-201-228-183-125-229)

**A principle that can become a check, does.** When a class of mistake
recurs, the fix goes in the strongest place available. Architecture comes
first, then a gate in quality-gates, then a behaviour test, and prose comes last.
The principle file then names the gate that replaced it. A principle with
nothing enforcing it is either a judgement call or a gate that hasn't been
built yet.

**A lesson becomes a standard when it has happened at least twice and would
recur in another project.** One-off and project-specific lessons stay in their
project.

## Current rule, restated 2026-10-12: asking the builder

Amends: [Asking the builder](#asking-the-builder)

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

## Addendum 2026-11-26: three more pstack principles

Amends: [Principles: a vocabulary with a promotion path](#principles-a-vocabulary-with-a-promotion-path)

Three more pstack principles join the first set, adapted like the others:
*fix root causes*, *guard the context window* and *sequence verifiable
units*. They cover debugging, usage and step-by-step delivery, which the first
set left to the workflow alone. They live in the one `standards` skill, so
they add nothing to a session's skill list.

*Guard the context window* drops pstack's advice to route bulk output to
subagents by default: a subagent costs more usage than a narrow read, and some
projects allow subagents only on request. The rest of pstack's principles and
all its skills stay out. *Never block on the human* conflicts with asking the
builder; the others repeat a principle or skill already shipped, are specific
to one language, or are too general to change what an agent does.

## Addendum 2026-11-26: the escape log (#196)

Amends: [Principles: a vocabulary with a promotion path](#principles-a-vocabulary-with-a-promotion-path) and [Setting up a project: one command](#setting-up-a-project-one-command)

An **escape** is a problem that got past every gate and was found later (see
`GLOSSARY.md`). The escape log is the count of them by the earliest point each
could have been stopped and by the gate that should have caught it, so a change
to a gate rests on what happened rather than on a guess.

- **Setup gives every GitHub project the log.** `/setup-standards` creates an
  `escaped` label, the way it creates the triage labels: the agent runs
  `gh label create` for the one `gh label list` lacks, so a second run changes
  nothing. `qg-agent-docs` writes `.github/ISSUE_TEMPLATE/escaped.md`, a file
  quality-gates owns: it asks four things (what happened; how it was
  found; the earliest point it could have been stopped, one of idea, spec,
  module map, ticket brief, build, review, gate; which gate should have caught
  it), and the fourth lists the gates in the project's choice file plus "none
  could". The stage list is fixed text. It follows the same rules as the
  other files `qg-agent-docs` writes: an unedited template follows the gate
  list as it changes, an edited one is kept and its diff shown, and a template
  named `escaped` that quality-gates did not write (by file name in any case,
  or by the `name:` in its header) is kept and reported, with no second one
  written. A file whose path, or whose record under `docs/agents/.base/`, is a
  link leading outside the project or nowhere, and a template that cannot be
  read, is reported and not written. A GitLab or local tracker gets no GitHub
  issue template, and the plan for it leaves the template out. `qg setup` writes none of this: it creates only files it owns in
  its own list, and the label belongs to the skill.
- **An escape has two kinds: the stage named in the third answer and the gate
  named in the fourth.** The between-sprints routine's retro step prints the
  count by stage and by gate, each with `unanswered`, with the command in
  `docs/agents/escape-log.md`, which reads `gh issue list --label escaped`. An
  escape filed before the stage question existed counts as `unanswered` by
  stage.
- **An agent files an escape when it fixes a problem a merged change
  introduced.** It is a principle in the `standards` skill, *file an escape*.
  An agent never applies `tolerated-growth` or `loosening`; those labels are
  the builder's.
- **A threshold, or the order of the gates, changes only with the escape count
  cited.** This is a rule on the compendium page *How standards are made*.

**Decided by the builder, 2026-11-26: the template asks both.** The 2026-11-14
amendment on the issue asked for the earliest point the problem could have been
stopped in place of the gate; the brief that moved the work into sprint 3a kept
the gate question. The builder chose both (#196, #232): knowing which gate would
have caught it and at what stage it could have been stopped are each useful, so
the template has four questions, not "exactly three", and the count reports by
stage and by gate.

**Why `qg tolerated` is not in the gate list.** The list comes from the
components in the project's choice file, and `qg tolerated` is a command a CI
workflow runs, not a component: setup prints its step and never edits a
workflow, so the choice file does not say whether a project runs it. An escape
that `qg tolerated` should have caught is answered in the fourth answer's free
text, `qg tolerated`, and the count shows it as its own gate line. Offering it
in the list would need the choice file to record the step; that is a separate
change.

## Addendum 2026-11-30: the fix order and the review checks (#201, #228, #183, #125, #229)

Amends: [Principles: a vocabulary with a promotion path](#principles-a-vocabulary-with-a-promotion-path), [Current rule, restated 2026-10-12: the promotion path](#current-rule-restated-2026-10-12-the-promotion-path)

Built in sprint 3c (#303): each bullet below says what its ticket built, and
in which page of the `standards` skill.

- **#228: a function that fails `cc-check` or `crap` is fixed in a set
  order,** on the *fix order* page; a split names a real idea, or the fix is a
  test or fewer branches. Built: the page gives five steps (delete branches,
  one rule one home, check input once, write the missing test for CRAP, split
  only along a real idea by the deletion test) and the signs of a split made to
  pass a gate.
- **#201: the `crap` skill stops offering a split as the cheap fix for an
  untested function,** and points at the fix order. Built, with the same
  change in `cc-python`, `cc-typescript`, `cc-swift` and `cc-rust`: each points
  at the fix order, none tells an agent to extract helpers in advance or as the
  first fix, and the advice that is not a split stays.
- **#183: *stop and report* also fires when two review rounds in a row end
  with hard findings,** commits or not. Built: the agent runs `/retro` and
  applies the checks it names before a third round, then reports; a commit
  does not reset that count. *Encode lessons in structure* keeps "the same
  correction a second time", since two rounds can find two different
  problems.
- **#125: every review checks whether a changed test got weaker,** on the
  *review checks* page. Built: the page's first two checks are *a test got weaker*
  (each changed test compared with its previous version, and each accepted
  planted bug whose reason does not hold; output line "no test got weaker", or
  which did and why) and *split to pass a gate* (a new function with one
  caller, added in the change that cleared a CC or CRAP failure, tested with
  the fix order's deletion test; a judgement call, never hard). The checks live
  in `standards`, the shipped `reviewer` agent's step 2 and `implement-spec`
  step 7 name the page as a standards source when they run
  `review-against-spec`, and `review-against-spec` is not edited, since its
  Standards sub-agent reads the sources it is given.
- **#229: a project's review rules live in `CODING_STANDARDS.md`,** numbered,
  each with its reason and its source, and a review cites them by number.
  Built: the *review checks* page is the whole review baseline. It gains
  two sections, *the reviewable principles* (test behaviour, not
  implementation; boundary discipline; subtract before you add; explain the
  number; make operations idempotent; minimise reader load) and *the project's
  rules*, which states the file's format once: short numbered judgement rules,
  each with its **Reason** and **Source**, a rule keeping its number so a
  citation stays true, and a rule a script can check leaving the file as a
  gate. Each section has its output line. The shipped `reviewer` reads
  `CODING_STANDARDS.md`, GLOSSARY.md and the page; CLAUDE.md is not a rule
  source for it, and it opens an ADR only when a finding turns on one or it is the
  ADR a changed sentence in a doc, skill, README or CHANGELOG names or whose decision it restates, no longer every ADR the issues touch. The `implementer` reads the rules its
  ticket names before it builds, and after the suite and gates pass checks its
  whole diff against the full file before it commits, and again on the
  merged diff after it merges the base branch's tip (the 2026-11-30 line
  below), naming the rules in its report. `to-tickets` has each ticket name its *Rules to watch*, none
  when the project has no `CODING_STANDARDS.md` (ADR-003's addendum of the
  same date records the change to the copied skill).

  **Re-check after the merge, 2026-11-30.** The `implementer` repeats the
  check of its diff against `CODING_STANDARDS.md` once more after it merges the
  base branch's tip, because the merged diff holds code the first check did not
  see, and commits any fix it makes then, as before. This is the only repeat:
  the check before the first commit stays a single read of the whole file.

  **Decided by the builder, 2026-11-30.** The baseline is the review checks and
  the reviewable principles; outside sources (Google's review guide, "parse,
  don't validate", OWASP, Twelve-Factor) join only by the promotion path, a
  finding seen twice. CLAUDE.md holds what an author needs while working
  (navigation, run commands, rules that shape the work); a rule used only to
  judge a finished diff lives in `CODING_STANDARDS.md`. This repo's CLAUDE.md
  was checked rule by rule and holds none: each of its rules shapes the work.
  The promotion path gains its review steps: a review finding seen twice
  becomes a project rule, a project rule seen in two projects moves to the
  baseline, and a rule a script can check becomes a gate and leaves the file.

  **The check after sprint 3c.** For each review of a 3c ticket, the
  between-sprints retro lists the rule numbers the review's findings cite
  and the rule numbers the ticket's *Rules to watch* line names, and counts
  the citations of a rule the ticket did not name. When that count stays
  high, the `implementer` reads the whole file at the start instead of only
  the named rules.
- **#305: a consumer gets a `CODING_STANDARDS.md` when it has none, and what it
  edited is never overwritten.** Built: `qg-agent-docs` writes the file at the
  project root from a template of a heading and a `{format}` placeholder, and
  fills the placeholder from the first paragraph of the *review checks* page's
  *project's rules* section, with its links turned into plain text, so the
  format has one home, the page, and the file cannot drift from it. An
  unedited file follows the page when it changes. A project's own file is
  kept byte for byte and reported in one line, with no diff against the
  template. Nothing is written when the file or its record is a link leading
  outside the project or nowhere, is a folder, cannot be read as text, or
  another file in the root has the same name in other letter case.
  `/setup-standards` tells the builder once, in the run that reports
  `CODING_STANDARDS.md: created`, to move the rules only a review checks out of
  `CLAUDE.md` into the file; it moves none itself and writes none.
