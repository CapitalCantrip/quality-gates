---
status: accepted
date: 2026-11-30
---

# ADR-014: settle the module shape before tickets, and check it during the build

## Context

An 11-ticket build in a consumer project, each ticket built by its own
implementer, needed a six-commit refactor right after it was built: one new
module per ticket, one name format sliced by string surgery in six places,
five single-use modules, and shared mutable state passed through a whole
object. Nobody owned the overall shape, and the CC-8 gate rewards splitting
code. The builder then saw the same failure in this repo: tickets built by
separate subagents produced near-duplicate functions, and refactor rounds
followed. The builder's direction is to prevent it at the front of the
process, not to find it afterwards (quality-gates#202 is closed for that
reason).

This applies ADR-005's goal of well-designed outcomes to multi-ticket builds.
The builder settled the rules in a grilling session on 2026-11-14
(quality-gates#122). The terms are GLOSSARY.md § Shaping a build.

## Decision

**A module map is settled before tickets are cut, and the build is checked
against it while it runs.**

- **The module map is a standing file plus a per-spec comment.** Each project
  keeps one module map file in the repo, `docs/module-map.md` unless the
  project names another. The `module-map` skill reads it with the spec, the
  glossary, the ADRs and the code the spec touches, and posts this build's
  additions and changes as one comment on the spec issue headed **Module map**.
  The comment lists each module (named with a glossary term, what it hides, its
  operations in words), whether it extends a module by path or is new, each
  seam with its adapters (a seam with one adapter is not on the map), the one
  interface the tests drive, and the small pieces that stay as functions
  inside a named module. Its closing **Skeleton ticket** line tells
  `/to-tickets` that the first ticket creates every module on the map with its
  interface in place, the adapters' scripted stand-ins and one end-to-end test
  through the tested interface. The skill updates the file once the builder
  agrees.
- **Outside the map.** The map file has a section listing folders it does not
  govern, each with a one-line reason. An agent may propose an entry; only the
  builder approves one. Agents and shape checks leave those folders alone.
- **When a map is required:** a build of four or more tickets, or any build
  that runs tickets in parallel. A smaller build without a map runs one ticket
  at a time.
- **When tickets may run in parallel:** only when the map is agreed, the
  skeleton ticket is merged, the tickets fill in different modules, and none
  changes an interface or the wiring. A ticket that changes either runs alone,
  and the map is updated before the next ticket starts.
- **Shape checks** run after the skeleton ticket merges, after each parallel
  batch merges (a batch of fewer than four waits until four tickets have
  merged since the last check), and whenever the map changes. The `reviewer`
  agent makes the check: modules not on the map, single-caller modules that
  fail the deletion test, one concept split across modules, tests that reach
  past the interface. New tickets wait until one implementer has fixed the
  drift.
- **Agent rules.** The `implementer` stops and reports when a ticket needs a
  module the map lacks. The `reviewer` reports a module not on the map as a
  **hard** finding. The `debt-payer` splits code into functions inside the same
  module and never adds a file the map does not name.
- **`implement-spec` gains one appended section of ours,** leaving the copied
  steps as they are: it spawns `implementer` and `reviewer`, passes the model
  per ticket (ADR-013), and applies the map rule, the parallel rule and the
  shape checks. It is recorded in `docs/upstream-adaptations.md`.
- **`standards/workflow.md`:** the largest route runs `/module-map` between
  `/to-spec` and `/to-tickets`, with the four-ticket rule.
- **The cost of not preventing is counted.** The checkpoint at "built"
  (ADR-008) states the number of review rounds and the number of rework commits
  after the build was first reported done. Until quality-gates#112 ships
  checkpoints, a closing comment on the spec issue carries the two numbers.
  They are read by the builder and are never a target given to agents.
- **The skill is part of the core component.**
- **This repo's module map is the Code structure page**
  (`docs/adr/code-structure.md`), which ADR-011 backs.

## Consequences

- A build of four or more tickets has one more step before tickets, and one
  builder decision: agreeing the map.
- Implementers fill in modules that already exist rather than invent new ones;
  a ticket that needs a new module stops instead of building it.
- Parallel builds pause at each shape check. The pause costs one review and at
  most one fix, set against a refactor round after the build.
- A consumer gets the skill, the section in `implement-spec` and the agent
  rules by rerunning `qg-skills` at the pin bump.

## Rejected

- **Refactor after the build with `/improve-codebase-architecture`.** It costs
  a second build. The skill stays for modules that resist change later.
- **Put the map inside `/to-spec`.** An upstream edit that has to be redone on
  every vendor update.
- **A midpoint-only check.** The first ticket sets the pattern, so a midpoint
  check comes too late.
- **A gate or finder for duplicate code.** Detection after the fact; the
  builder chose prevention (quality-gates#202).
