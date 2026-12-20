# quality-gates

The engineering standards that projects built with AI coding agents, by people
who are not software engineers, pin and are held to.

## People and projects

**Builder**:
The person who directs coding agents and judges whether the result works, but
does not review the code.
_Avoid_: user, developer, operator

**Consumer**:
A project that pins a tag of this repo and is held to its standards.
_Avoid_: client, downstream project

**Pin**:
The release tag a consumer installs; a fix reaches a consumer only when its pin
is bumped.
_Avoid_: version, dependency

**Upstream**:
A published body of work this repo copies and adapts text from, such as Matt
Pocock's skills or Lauren Tan's pstack; watched for changes: copies are
replaced, adapted skills are reviewed for ideas.
_Avoid_: vendor, source

**Copy**:
An upstream file shipped word for word; replaced when upstream changes.
_Avoid_: verbatim copy, vendored file

**Adapted skill**:
A skill of ours that started from an upstream skill; upstream's later changes
to it are reviewed for ideas to borrow, never redone.
_Avoid_: fork, changed copy, vendored skill

**Dependency**:
An outside tool a component runs but this repo does not copy, such as radon or
lizard; updated by bumping its version.
_Avoid_: upstream, vendor

**Outside source**:
Any upstream or dependency: material this repo did not write, whether copied
in or run.
_Avoid_: third-party code, external, vendor

**Admission**:
The recorded judgement that lets an outside source in: its licence, its
author's practice, whether it is maintained or stable, and any conflict with an
accepted ADR. A source without one does not ship.
_Avoid_: approval, vetting, allowlisting

## Components

**Component**:
One capability a consumer switches on or off as a whole, with all its parts:
for example a gate's command, skill, baseline and CI step together.
_Avoid_: module, plugin, feature, part

**Choice file**:
The committed `quality-gates.json` that records which components a consumer
chose or declined, its languages, the paths the gates leave out, its commit
time limit and the comment gate's settings (ADR-007, ADR-010).
_Avoid_: config, settings, lock file

**Explainer**:
A component's plain-words page, shipped with each release: what it catches, why
it matters, what it asks of the builder, and where to read more.
_Avoid_: help text, docs page

**Core**:
The components every consumer has and cannot switch off: the workflow, the
principles and the asking rule.
_Avoid_: base, defaults

**Run**:
One pass of every chosen component's checks at a set moment: the commit run
before each commit, or the CI run on each push and pull request.
_Avoid_: stage, phase, hook stage

**Could not check**:
A component's verdict for a whole run when it gave no result that can be
trusted: its tool is missing, it crashed, or it returned an empty result it
cannot vouch for. It fails the run and is never read as a pass. It differs from
Unmeasured, which is one file or function inside a gate that did run.
_Avoid_: did not run, skipped, not applicable

## The three layers

**Workflow**:
The order of work, chosen by the size of the work.

**Size rule**:
The table that maps the size of the work to the skill it starts at.
_Avoid_: routing, triage

**Boundary check: spec agreed**:
The checks the session that runs a build makes on its spec and tickets before
the build starts, written once in the `standards` skill's `workflow.md`.
_Avoid_: readiness check, spec-agreed check

**Principle**:
A named, one-rule standard for judging a step, applied by the agent reading it.
_Avoid_: rule, guideline, value

**Fix order**:
The order to try when a function fails CC or CRAP: delete branches, give a
repeated rule one home, check input once, write the missing test, and split
only along a real idea that passes the deletion test.
_Avoid_: refactor recipe

**Review check**:
A judgement a reviewer applies to every diff, listed on the `standards` skill's
review checks page; with the reviewable principles it is the review baseline.
_Avoid_: smell (that is the vendored Fowler list)

**Comment corpus**:
The folder of comment-reader test cases, one file per case, each named with
the comment lines it must produce.
_Avoid_: fixtures (the older pass/fail folders)

**Lesson**:
A correction recorded in one project; it becomes a principle or a gate only
when it has recurred and would recur elsewhere.
_Avoid_: learning, retro item

**Gate**:
A command that fails the commit or the build when a standard is broken, needing
no one's cooperation.
_Avoid_: linter, check, rule

**Function**:
What a complexity gate scores: a function, a method, a closure, or a method of
a nested class, each scored on its own. A class is never scored. In Swift a
closure is the exception: lizard counts its branches in the function that holds
it, and its untested lines do not lower that function's coverage (#53). A Swift
closure that no function holds (file scope, a stored property, a `lazy var`) is
not scored at all.
_Avoid_: block, unit

**Unmeasured**:
A Function the coverage report holds no usable figure for, because the report
never saw its file or cannot place it within one, or a file a gate could not
read, because it could not be opened, does not parse or is not UTF-8, or a
TypeScript, JavaScript or Swift file lizard stopped reading partway, at a
comment containing `GENERATED CODE` (its functions after that comment are not
seen). It is a gap in measuring, not untested code or clean code, and it fails
the gate until it is measured.
_Avoid_: unknown coverage, 0% covered, untested

**Asking rule**:
When and how an agent puts a decision to the builder: plain stakes, two or
three options, a recommendation.

**Reference file**:
A rule copied from the compendium into each skill that cites it, as
`references/<rule>.md`; generated by `qg-references` from a tagged rule
block, never edited by hand.
_Avoid_: rule copy, snippet

**Tagged rule block**:
The text between `<!-- rule:<name> -->` and `<!-- /rule:<name> -->` on a
compendium page; `qg-references` copies it into each skill that cites it and
refuses words in it that point outside it, such as issue numbers, README or
CHANGELOG.
_Avoid_: tagged section, rule tag

**Compendium**:
The pages in `docs/adr/` that state what is decided now, one per question a
reader asks; the only reference for current policy.
_Avoid_: the ADRs, the archive

**Decision log**:
One line per change to the compendium, with its date and pull request;
history, never policy.
_Avoid_: ADR, addendum, changelog

**Stage guard**:
The gate that refuses an agent's bulk staging of changed files.
_Avoid_: git guardrail, commit guard

**No-background hook**:
The hook each shipped agent declares in its own frontmatter that refuses a
`Bash` call asking to run in the background.
_Avoid_: background guard

## Shaping a build

**Module**:
A named part of the code that hides one thing behind a small set of operations.
_Avoid_: component, file, package

**Module map**:
The agreed list of a project's modules, what each hides and how they connect;
new code goes where it says.
_Avoid_: architecture diagram, structure doc, project map

**Walking skeleton**:
The smallest working version of a build: every module on the module map in
place and connected, with one end-to-end test passing. It is permanent and is
filled in, never thrown away.
_Avoid_: scaffold, stub build, prototype

**Skeleton ticket**:
The first ticket of a build, which creates the walking skeleton.
_Avoid_: scaffold ticket, setup ticket, tracer-bullet ticket

**Tracer-bullet ticket**:
Any ticket after the skeleton ticket: one thin, working slice of behaviour
through modules the walking skeleton already holds.
_Avoid_: feature ticket, slice

**Wiring**:
Which module calls which, and the code that connects them, such as the entry
point that builds each module and passes it to the next.
_Avoid_: plumbing, glue, setup

**Shape check**:
A reviewer's comparison of a build in progress against the module map, made
before more tickets start and whenever the map changes.
_Avoid_: checkpoint, shape checkpoint, midpoint review

**Review round**:
One review of a branch or a ticket's pull request: the first review is round 1
and each re-check of fixes adds one. A ticket reviewed on its own pull request
keeps its own count.
_Avoid_: pass, iteration, cycle

**Doc scope**:
The doc sentences a fix may change: those a finding names and those the fix
made false, plus a CHANGELOG line when the fix changes what a consumer sees or
does. `implement-spec` *Fix briefs* states it; the fixer lists any other doc
change in its report, and a re-check reports an edit outside it as kind 1.
_Avoid_: doc-edit limit

**Hard finding**:
A review finding that blocks the merge: something broken now, or an update the
branch missed. The `implement-spec` skill's *Review rounds* bullet sorts every
finding into five kinds and says when a hard finding may be filed instead.
_Avoid_: blocker, must-fix

**Judgement call**:
A review finding that does not block the merge: a stale doc unrelated to the
branch, or a minor error with no real effect. A design point, a code smell and
a split made only to pass a gate count as minor errors. It is always filed as
an issue, never fixed in a fix round; the
`implement-spec` skill's *Review rounds* bullet sorts it.
_Avoid_: suggestion, soft finding, optional finding

**Step-back check**:
The three questions an agent answers in its round report when two review rounds
in a row end with hard findings: where each hard finding came from, whether a
paragraph is being reworked again, and whether a different approach would end
it.
_Avoid_: mid-run retro, loop check

**Implementer**:
The agent that builds one ticket and reports back; never the builder, who is a
person.
_Avoid_: builder, builder agent, coder

## Understanding

**Project map**:
The one document per project that shows the builder its outcome, its shape,
the route through the stages, the choices settled and open, and loose ends.
Each job adds to it in proportion to its size.
_Avoid_: roadmap, plan, overview

**Checkpoint**:
The plain-words note the builder gets at a stage boundary: what was decided,
what it cost and what is next. Its lasting effect is the update it makes to the
project map.
_Avoid_: status report, summary, gate report

**Stage boundary**:
One of the five points where a checkpoint is given: idea settled, spec agreed,
built, proven, released.
_Avoid_: milestone, phase gate

## Debt

**Debt**:
Violations of a gate that existed when the gate was adopted.

**Baseline**:
The committed record of a gate's debt; the gate fails only on what is new or
worse, and on paid debt not yet recorded. A gate has one baseline, shared by
every language it checks; a run judges only its own language's entries and
keeps the rest, including those of a language no longer checked.
_Avoid_: allowlist, ignore file, suppression

**Recorded reason**:
A project's written decision to relax a gate for one case: why, what would let
the case come back, and, where the gate asks, a review date or a trigger. Unlike
debt, it is a choice (ADR-006).
_Avoid_: waiver, ignore entry, exemption

**Loosening**:
A recorded reason that relaxes a standard for the whole project rather than one
case: switching off a gate the project has, raising a limit, or removing a
language that still has code. It needs the builder's explicit yes and always
shows as a warning.
_Avoid_: override, opt-out, exemption

**Tolerated list**:
Everything that lets a gate pass on code it would otherwise fail: the
baselines, the files a project excludes, in-code silencers, and recorded
reasons, loosenings included. It may grow only with the builder's yes.
_Avoid_: allowlist, ignore list, exceptions

**Silencer**:
An in-code marker that switches off one of quality-gates' own gates, such as
Python's `# pragma: no cover`, Swift's `swiftlint:disable`, Rust's
`#[allow(clippy::too_many_lines)]` or lizard's `#lizard forgive`. `comment-debt` finds it at a file and line; it is
held in `silencer-baseline.json`, a count per file that only shrinks, and is
part of the tolerated list. A marker that silences no gate of ours, such as
`# noqa`, is not one.
_Avoid_: pragma, suppression

**Recognised convention**:
A comment form a language's own community requires, such as Rust's `SAFETY:`
above an `unsafe` block, that a project may switch on as an ordinary choice.
Each one is admitted with a written case for and against it, with sources;
anything else a project wants is a loosening.
_Avoid_: exemption, exception, allowed comment

**Finding**:
One thing a gate reports at one place: where it is, how much (a score or a
count) and what kind. A finding becomes a catch only when it stops the gate.
_Avoid_: violation, result, issue

**Catch**:
A problem a gate stopped, counted once and ended as fixed, given a reason, or
accepted as debt. Not a proven bug.
_Avoid_: bug caught, issue caught

**Escape**:
A problem that got past every gate and was found later, by the builder using
the product, by a review or by a crash. Counted by the earliest point it could have
been stopped and by the gate that should have caught it, or as one no gate could. The opposite of a catch.
_Avoid_: miss, leak, bug
