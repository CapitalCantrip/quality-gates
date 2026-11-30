---
status: accepted
date: 2026-10-07
---

# ADR-003: Ship Matt Pocock's workflow skills through `qg-skills`

## Context

ADR-002's workflow layer is Matt Pocock's skills: the size rule names
`/wayfinder`, `/grill-with-docs`, `/to-spec`, `/tdd` and the rest. Those reach a
session only through his Claude Code plugin, and a cloud session (Claude Code on
the web, including the Code tab of the Claude mobile app) does not install
plugins. ADR-002 left this open under Consequences: vendoring would fix it, at
the cost of tracking his upstream.

The builder works from a phone often enough that the workflow layer missing in
those sessions is the common case, not the edge. Tested 2026-10-07: a fresh
cloud session from the iOS app had none of Pocock's skills.

## Decision

Amended by: [Current rule, restated 2026-10-12: the vendored skills](#current-rule-restated-2026-10-12-the-vendored-skills)

`qg-skills` ships 17 of Pocock's skills beside the standards skills, copied from
`mattpocock/skills` at the commit `upstream.json` records:

- every step the size rule names: `wayfinder`, `grill-with-docs`, `to-spec`,
  `to-tickets`, `implement`, `implement-spec`, `tdd`, `diagnosing-bugs`,
  `improve-codebase-architecture`, and his `code-review` as
  `review-against-spec`;
- what those steps call or the builder uses beside them: `codebase-design`,
  `domain-modeling`, `pr`, `triage`, `retro`, `writing-for-agents`, `handoff`.

Each copied skill carries his MIT notice as `LICENSE-mattpocock`.

**Copied word for word, except where a change is listed.** Every change is an
entry in `docs/upstream-adaptations.md`: what changed, why, and how to redo it
on a newer upstream file. `upstream.json` records the copied files under one
source and the changed ones under a second, so `qg-upstream` labels each
reported diff as one to replace or one to redo by hand.

**`code-review` ships as `review-against-spec`.** As a project skill named
`code-review` it would hide Claude Code's own `/code-review`, which does a
different job: it hunts for bugs, where Pocock's checks the change against the
project's written standards and the issue or spec it came from. The builder
wants both. The three skills that call it by name are changed to match.

**`setup-matt-pocock-skills` is replaced by a pointer skill** of the same name
that sends the builder to `/setup-standards`. Six of the copied skills tell the
builder to run his setup when `docs/agents/` is missing; `/setup-standards`
already writes those files from his templates (ADR-002 addendum). A pointer
keeps those skills word for word.

**The size rule's largest route ends in `/implement-spec`** rather than
`/implement` per ticket. It is Pocock's step for building a spec's tickets as a
task graph, and it is what his `/to-tickets` hands to.

**An update is a release.** The monthly upstream workflow opens an issue when a
watched file changes. Adopting it means replacing the word-for-word copies,
redoing each listed change, moving `commit`, and releasing. Consumers get it by
bumping their pin; their `qg-skills --check` test fails until they rerun
`qg-skills`, so a stale copy cannot pass CI.

## Consequences

- Every project on quality-gates gets the whole workflow layer in every
  session, local or cloud, at the pinned version.
- Pocock's updates reach a project only through a quality-gates release. A fix
  he ships waits for that release; in exchange, no project's workflow changes
  under it without a pin bump.
- A builder with Pocock's plugin installed sees his skills twice, once under
  the plugin's prefix. Skills that call another by name get the pinned copy.
- `handoff` writes to the machine's temporary folder, which a cloud session
  discards when it ends. A handoff that survives the session is a separate
  skill, built in the builder's public skills repo and shipped here as a second
  upstream source once it exists.
- His other skills (`grill-me`, `prototype`, `teach` and the rest) stay
  plugin-only. Adding one is an entry in this ADR's list, not a new ADR.

## Rejected

- **Copying the skills into each project by hand.** Nothing would report his
  updates, and each project would drift on its own schedule.
- **Leaving his `code-review` out.** Claude Code's `/code-review` does not check
  the change against the spec or the project's standards.
- **Editing the six skills that name his setup.** Six changes to redo on every
  update, where one pointer skill needs none.

## Current rule, restated 2026-10-12: the vendored skills

Amends: [Decision](#decision)
Amended by: [Addendum 2026-11-25](#addendum-2026-11-25-the-skills-the-copied-ones-call), [Addendum 2026-11-30](#addendum-2026-11-30-a-section-of-ours-in-implement-spec), [Addendum 2026-11-30: concurrency, per-PR review and the diagnoser hand-off](#addendum-2026-11-30-concurrency-per-pr-review-and-the-diagnoser-hand-off-in-implement-spec), [Addendum 2026-11-30: each ticket names its rules in `to-tickets`](#addendum-2026-11-30-each-ticket-names-its-rules-in-to-tickets)

`qg-skills` ships 17 of Matt Pocock's skills beside the standards skills, copied
from `mattpocock/skills` at one pinned commit:

- every step the size rule names: `wayfinder`, `grill-with-docs`, `to-spec`,
  `to-tickets`, `implement`, `implement-spec`, `tdd`, `diagnosing-bugs`,
  `improve-codebase-architecture`, and his `code-review` as
  `review-against-spec`;
- what those steps call or the builder uses beside them: `codebase-design`,
  `domain-modeling`, `pr`, `triage`, `retro`, `writing-for-agents`, `handoff`.

Each copied skill carries his MIT notice as `LICENSE-mattpocock`.

**Copied word for word, except for a listed set of changes.** Each change is
recorded with what changed, why, and how to redo it on a newer upstream file.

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
upstream file changes. Adopting the change means replacing the word-for-word
copies, redoing each listed change, moving the pinned commit, and releasing.
Consumers get it by bumping their pin; their `qg-skills --check` test fails
until they rerun `qg-skills`, so a stale copy cannot pass CI.

## Addendum 2026-11-25: the skills the copied ones call

Amends: [Current rule, restated 2026-10-12](#current-rule-restated-2026-10-12-the-vendored-skills)

`grilling`, `research` and `prototype` now ship too, word for word, making 20.
`grill-with-docs`, `wayfinder`, `triage` and `improve-codebase-architecture`
call `grilling` by name, and `wayfinder` calls `research` and `prototype`. A
cloud session ignores plugins, so without the copies those calls failed there,
and locally they worked only where his plugin happened to be installed. The
rule this adds: a copied skill that calls another of his skills by name ships
that skill as well.

Three more ship on their own merits, making 23: `grill-me` and `wait-what`,
which the builder types and the agent cannot start, so they cost no context,
and `wizard`, which writes a script that walks the builder through steps only
a person can do.

## Addendum 2026-11-30: a section of ours in `implement-spec`

Amends: [Current rule, restated 2026-10-12](#current-rule-restated-2026-10-12-the-vendored-skills)

`implement-spec` ends with a section of ours, `## Agents, the module map and
shape checks`, which changes how a build runs: it spawns the shipped
`implementer` and `reviewer` agents, needs a module map for a build of four or
more tickets, runs tickets in parallel only under ADR-014's rule, and pauses
the frontier for shape checks. It is appended rather than woven into his
steps, so an upstream update keeps his text word for word and the section is
re-appended. `docs/upstream-adaptations.md` lists it with how to redo it.
([ADR-014](ADR-014-module-map-and-shape-checks.md))

## Addendum 2026-11-30: concurrency, per-PR review and the diagnoser hand-off in `implement-spec`

Amends: [Current rule, restated 2026-10-12: the vendored skills](#current-rule-restated-2026-10-12-the-vendored-skills), and ADR-014's [Decision](ADR-014-module-map-and-shape-checks.md#decision)

`implement-spec` changes in three more ways. His line 17 and step 6 asked for
"maximum concurrency"; they now point at a setting the run states first:
`serial` (one live subagent at a time) unless the kickoff sets `at most N`,
which every spawn obeys. His step 7 reviews the whole integration branch once;
that stays for tickets merged into it, and a ticket that names its own pull
request is built on its PR's base and gets a fresh `reviewer` before its
branch is pushed instead, under step 8's re-check rules, except that one
waiting on a ticket merged into the integration branch pauses for the builder
first; the skill's **Review placement** rule is the full list of where it
differs from step 8. A failure
the `implementer` cannot explain after one attempted fix, or a merger's failing
CI checks, goes to the shipped `diagnoser`, once per ticket, and the run
pauses the ticket for the builder when it cannot confirm a cause or the fix
fails again. Copied lines change in line 17, step 6, step 4 and step 5 and the rest is
added to our section, so an update redoes those lines and re-appends the
section.
`docs/upstream-adaptations.md` lists both with how to redo them.

## Addendum 2026-11-30: each ticket names its rules in `to-tickets`

Amends: [Current rule, restated 2026-10-12: the vendored skills](#current-rule-restated-2026-10-12-the-vendored-skills)

`to-tickets` has each ticket name the `CODING_STANDARDS.md` rule numbers that
apply to what it touches, its *Rules to watch*: a bullet in the breakdown
step 4 shows the builder, and a line in both ticket templates. A ticket in a
project with no `CODING_STANDARDS.md` names none. The session that cuts the
tickets picks the rules, since it sees what each ticket changes, and the
shipped `implementer` reads them before it builds (ADR-002's addendum of the
same date). Copied lines change in step 4 and the two templates, so an update
redoes those three. `docs/upstream-adaptations.md` lists it with how to redo
it.
