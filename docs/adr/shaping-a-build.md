# Shaping a build

Read this before cutting tickets for a build of four or more tickets, before
running tickets in parallel, or when you change the `module-map` skill, the
`implement-spec` section of ours, or the module rules in the shipped agents.
The terms are GLOSSARY.md § Shaping a build.

Source: [ADR-014](archive/ADR-014-module-map-and-shape-checks.md), with its
[addendum of 2026-11-30](archive/ADR-014-module-map-and-shape-checks.md#addendum-2026-11-30-the-comments-layout-drift-fixes-and-the-agents-module-rules);
the concurrency limit in the parallel rule and the own-PR exception in the
final review come from the
[ADR-003 addendum of 2026-11-30](archive/ADR-003-vendor-pocock-skills.md#addendum-2026-11-30-concurrency-per-pr-review-and-the-diagnoser-hand-off-in-implement-spec).

## The module map file

Each project keeps its module map in one file: the file its `CLAUDE.md`,
`AGENTS.md` or decisions index names as its module map, else
`docs/module-map.md`. The `module-map` skill runs after `/to-spec` and before
`/to-tickets`, proposes this build's additions and changes as a comment on the
spec issue headed **Module map**, and updates the file once the builder agrees.
When no file exists, the agreed map becomes its first version, holding this
build's modules and the existing modules they touch, not the whole repo.

This repo's module map is the [Code structure](code-structure.md) page, which
this repo's `CLAUDE.md` names.

## The rules

The `module-map` and `implement-spec` skills link this section as a generated
reference file.

<!-- rule:shaping-a-build -->
### The map comment

The comment on the spec issue is headed `## Module map` and holds these
sections, in this order:

- **Modules:** each module, named with a glossary term, what it hides and its
  operations in words, and whether it extends an existing module (by path) or
  is new. A piece that is not code but that code loads, such as a prompt, a
  plist or a schema, is listed under the module that loads it, never as a
  module of its own.
- **Seams:** each seam with its adapters. A test's scripted stand-in counts as
  an adapter, so a seam with one real adapter and a stand-in is on the map,
  and a seam with a single adapter and no stand-in stays off it.
- **Tested interface:** the one interface the tests drive.
- **Small pieces:** the pieces that stay as functions inside a named module
  rather than becoming files.
- **Choices:** each choice put to the builder, with the answer.
- **Skeleton ticket:** the closing line that tells `/to-tickets` what the first
  ticket builds.

The builder's agreement is a reply on the spec issue saying the map is agreed.
A later change to the map edits the comment, adds a dated line under
**Choices** saying what changed, and gets its own agreeing reply before the map
file changes. The map counts as agreed only when an agreeing reply is dated
after the comment's latest dated **Choices** line.

### When a map is required

A build of four or more tickets, or any build that runs tickets in parallel,
needs an agreed map before its first ticket starts. A smaller build without a
map runs one ticket at a time.

### The walking skeleton

The skeleton ticket comes first. It creates every module on the map with its
interface in place (empty or raising), the adapters' scripted stand-ins, and
one end-to-end test through the tested interface. Every later ticket is a
tracer-bullet ticket that fills in modules the walking skeleton already holds.

### When tickets run in parallel

Only when all of these hold: the map is agreed, the skeleton ticket is merged,
the tickets fill in different modules, none changes an interface or the
wiring, and the run is not limited to one live subagent at a time. A ticket
that changes an interface or the wiring runs alone. When it changes the map,
`/module-map` runs again and the builder agrees the change before the next
ticket starts.

### Shape checks

- **When:** after the skeleton ticket merges; after every four tickets merged
  since the last shape check, whatever the run's concurrency, where a drift
  fix's merge does not count toward the four; and whenever the map changes.
  **Why:** a run is `serial` by default, and under the old batch rule a serial
  run with a map got one shape check after the skeleton and none until the
  final review, so drift built on drift. **Turned down:** a check every three
  tickets, which costs more reviewer spawns; a separate rule for serial runs
  beside the batch rule, which is two rules to tell apart.
- **What the `reviewer` compares:** code in a module the map does not name, or
  in a mapped module other than the one the map names for it (**hard**);
  single-caller modules that fail the deletion test; one concept split across
  modules; tests that reach past the interface. A ticket that ships as its own
  pull request gets the same comparison in its pre-merge review.
- **Then:** new tickets wait. One implementer fixes the drift on a branch of
  its own, merged the way a ticket is merged, with CI passing. Another shape
  check follows, and new tickets start only when one reports no drift. Every
  finding a shape check of the integration branch reports is drift, the module
  findings and the rest alike; the five kinds of review findings sort review
  rounds only.
  **Why:** a structural problem copies itself into each later ticket, so it
  is cheap to fix early and dear to fix late. **Turned down:** filing
  non-module shape findings of the integration branch as kind 5 during a
  build, for that reason.
- **The final review is separate.** Once every ticket is complete and the last
  shape check has reported no drift, the whole build gets its final review. A
  ticket that ships as its own pull request is reviewed by a fresh `reviewer`
  before its merge instead, and the final review leaves it out.

### The agents' module rules

Each agent reads the map from the spec issue's Module map comment, then from
the project's module map file.

- `implementer`: when a ticket needs a module the map lacks, it stops and
  reports what that module would hold, and builds none of it. An adapter is no
  exception: an adapter the ticket needs is on the map or is reported.
- `reviewer`: code in a module the map does not name, or in a mapped module
  other than the one the map names for it, is a **hard** finding.
- `debt-payer`: splits code into functions inside the same module and never
  adds a file the map does not name.

### Outside the map

The map file has a section listing folders it does not govern (an unrelated
side project, a throwaway prototype), each with a one-line reason. An agent
may propose an entry; only the builder approves one. Agents and shape checks
leave those folders alone.
<!-- /rule:shaping-a-build -->

## Concurrency, review placement and hard failures

Source: [ADR-003 addendum 2026-11-30](archive/ADR-003-vendor-pocock-skills.md#addendum-2026-11-30-concurrency-per-pr-review-and-the-diagnoser-hand-off-in-implement-spec).
The rules are in the `implement-spec` section of ours.

- **A run states its concurrency first:** `serial` (one live subagent at a
  time) unless the kickoff sets `at most N`. Every spawn obeys it, and a
  running subagent is left to finish.
- **Review placement follows the ticket.** A ticket that names its own pull
  request gets a fresh `reviewer` before its branch is pushed, round by round
  until no blocking finding remains (the `implement-spec` *Review rounds*
  bullet sorts them); it merges with one open only when the builder
  says so after round 4, and a fix made after a clean round gets another
  round. One that waits on a ticket merged into the integration branch pauses
  for the builder first, who has it retargeted there or waits. A ticket merged
  into the integration branch is covered by the end-of-branch review and its
  re-checks.
- **A hard failure goes to the `diagnoser`.** An `implementer` that still has a
  failing test or gate after one attempted fix, or a merger whose CI checks
  fail, hands the failure to the `diagnoser`; it returns a root cause, and an
  `implementer` fixes it. A failure a `reviewer` finds stays in the review
  rounds. A ticket gets one such hand-off; the run pauses it for the builder
  when the `diagnoser` cannot confirm a cause or the fix fails again.

## Boundary check: spec agreed

Source: quality-gates#353, #380 and #379. The check is written once, in the
`standards` skill's `workflow.md`, as the workflow's first boundary check;
`implement-spec` (step 0) and `implement` (first step) each point to it and
copy none of it.

- **The session that runs the build does the check itself:** the orchestrator
  in `implement-spec`, the session in `implement`, with no subagent. The
  builder's answers go on the issue before the build starts.
  **Why:** nothing checked that an issue was ready before a build started, so
  spec decisions were made inside review rounds: #349 bundled three issues and
  took 7 rounds, its fix commits redefining the rules themselves, and sprint 3c
  (#314) needed three fix-up PRs after it, where single-concern PRs (#332,
  #333, #344) landed in one or two commits. **Turned down:** a spawned
  readiness reviewer, since it adds a round; more rules in *Review rounds*,
  since that rule text is what kept churning; building this inside #310's PR,
  since it is outside that brief and would make it a bundled wording PR; a copy
  of the checks in each skill, since two copies drift; writing the whole route
  document now, since it would delay sprint 4a.
- **A sentence bound for a tagged rule block is checked before it is agreed.**
  When a project keeps tagged rule blocks, the session runs each such sentence
  through `qg-references --check-text`, which uses the generator's own list of
  refused words, and rewords what it flags before the builder agrees it.
  **Why:** on the step (e) build (#378), agreed sentences for a tagged rule
  block named README and CHANGELOG and cited issue numbers; `qg-references`
  refused them only at build time, so the implementer stopped and the builder
  reworded mid-build. **Turned down:** a pointer line in this repo's
  `CLAUDE.md`, since it never reaches consumers; shipping the command with no
  line in the boundary check, since someone would have to remember it.
- **New sentences are agreed in context.** Before the builder agrees new
  sentences for a rule, a skill or other agent-facing prose, the session shows
  where each one sits, each section whole as it will read with the new words
  marked, and every clause the new sentences contradict or leave stale,
  walking the issue's scenario table through the section when it has one. The
  repo-wide search for each changed term runs before agreement, so its
  *changes* / *still true* list is part of what the builder agrees. Sentences
  agreed before the check are shown and agreed again.
  **Why:** on the step (e) build (#378), five of seven hard findings were
  agreed sentences clashing with text beside them, three of them outside the
  edited bullet; the builder had seen each sentence only on its own, and the
  clashes cost two extra review rounds and four questions mid-build.
  **Turned down:** showing only the edited paragraph, since three of the five
  clashes sat outside it; keeping the search after agreement, since a clash it
  finds then sends an agreed sentence back to the builder.

## Acceptance criteria and device checks

Source: quality-gates#410 and #442. The rules are in the `to-tickets` skill
(steps 3 and 4), the *Criteria before a merge* and *Device checks* bullets of the
`implement-spec` section of ours, and the `implementer` and `reviewer` agents.

- **A criterion rests on something real.** `/to-tickets` takes one that only
  invented input could meet to the builder as a question, and an `implementer`
  that still meets one leaves it unbuilt, builds the others and marks it
  *not met*.
  **Why:** on a consumer's 13-ticket build, a criterion about upgrading a
  format version nothing had written made the `implementer` invent the format,
  which a review then withdrew. **Turned down:** stopping the whole ticket for
  it, since the other criteria can still be built.
- **A criterion that is not met, is partly met or has no evidence holds the
  merge.** The orchestrator reads the `implementer`'s criterion list before
  merging its work, sends an unmet one back once, and asks the builder when it
  is still unmet or needs a decision. One the builder drops, as recorded on the
  ticket's issue, is no finding in review.
  **Why:** on the same build, two pull requests merged with a criterion their
  own report left unhandled or unevidenced. **Turned down:** leaving such a
  criterion to the final review, which is where both were found, after the
  merge; sending it back without a limit, since a second miss usually needs a
  decision.
- **A criterion only a real device shows is checked when its work merges.** It
  is tagged `(real device)`; it does not hold the merge once its code is complete,
  other tickets carry on while the builder checks it, and the build is not done
  until the builder has passed it or, asked after review round 4, says merge.
  The builder's pass or failure is recorded on the ticket's issue. A pass lapses
  when a later commit of the build changes the code it checked, and the check is
  asked again; a failure after a clean final review reopens that review. A
  ticket with its own pull request is checked on a build of that pull request's
  base and stays open until the pass, or the builder's acceptance of the fault,
  is recorded.
  **Why:** on the same build, the real-phone check ran after the build was
  reported done, and its one bug cost two more review rounds. A pass on code
  that has since changed shows nothing about the new code. **Turned down:**
  one device check at the end of the build, for that reason; a failed check
  that holds the build even after the builder says merge, since the builder
  already knows of the fault when they decide.

## The cost of not preventing

The checkpoint at "built" states the number of review rounds and the number of
rework commits after the build was first reported done. Until quality-gates#112
ships checkpoints, a closing comment on the spec issue carries the two numbers.
The builder reads them to see whether the map pays off; they are never given
to agents as a target. When the review rounds number more than two, the comment
also suggests the builder run `/retro`.
