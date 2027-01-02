---
name: standards
description: >
  Engineering principles, the size rule and the *Boundary check: spec agreed*
  for agent-written code. Use when choosing where to start a piece of work,
  before a build starts, before declaring work done, before putting a question
  to the builder, when a correction recurs, or when a principle is named (prove
  it works, subtract before you add, ...).
---

# Standards

Each principle is one rule with a name. The name is the shorthand: when the
builder or a review says *prove it works*, open that file and apply it. Find
your situation below, and read only the files whose trigger matches.

## Starting work

- **[Size rule](workflow.md#size-rule)**: at the start of any piece of work, to
  pick the step it begins at.
- **[Subtract before you add](principles/subtract-before-you-add.md)**: when
  planning an addition, refactor or rewrite.
- **[Sequence verifiable units](principles/sequence-verifiable-units.md)**:
  when work runs to several steps, edits or commits.
- **[Build the lever](principles/build-the-lever.md)**: when work is more than
  a couple of obvious edits.

## Before a build

- **[Boundary check: spec agreed](workflow.md#boundary-check-spec-agreed)**: to
  check the spec and tickets are ready.
- **[Shaping a build](references/shaping-a-build.md)**: when writing or reading
  a module map, or splitting a spec into tickets.

## During a build

- **[Test behaviour, not
  implementation](principles/test-behaviour-not-implementation.md)**: when
  writing, changing or keeping a test.
- **[Boundary discipline](principles/boundary-discipline.md)**: when placing
  validation or error handling.
- **[Make operations idempotent](principles/make-operations-idempotent.md)**:
  when writing a command, migration or setup step that may run twice or be
  interrupted.
- **[Minimise reader load](principles/minimise-reader-load.md)**: when code is
  hard to trace, or before adding a layer or a piece of state.
- **[Fix order](principles/fix-order.md)**: when a function fails `cc-check` or
  `crap`.
- **[Fix root causes](principles/fix-root-causes.md)**: when debugging a
  failure, crash or wrong result.
- **[Attack the premise](principles/attack-the-premise.md)**: when a second fix
  resting on the same assumption has failed.
- **[Guard the context window](principles/guard-the-context-window.md)**:
  before a read or command that could return a lot of text, or when the session
  is long.
- **[File an escape](principles/file-an-escape.md)**: when you fix a problem
  that a merged change introduced, unless review caught it before the merge and
  no release has had it; and at a retro, to look back for the ones nobody
  filed.
- **[Stop and report when a loop runs on](principles/stop-and-report.md)**:
  when an hour has passed without a commit.

## Reviewing

- **[Review checks](review-checks.md)**: when reviewing a change.
- **[Stop and report when a loop runs on](principles/stop-and-report.md)**: in
  every review round.

## Reporting

- **[Prove it works](principles/prove-it-works.md)**: before saying a task is
  done.
- **[Explain the number](principles/explain-the-number.md)**: before reporting
  or acting on a measured number.
- **[Date every "this can't be done"](principles/date-every-cant-be-done.md)**:
  when recording or relying on a finding that something is impossible or
  unsupported.

## Asking the builder

- **[Ask the builder](principles/ask-the-builder.md)**: before a decision that
  is irreversible, outward-facing or large in scope; whenever you write a
  question to the builder.

## Changing the standards

- **[Encode lessons in structure](principles/encode-lessons-in-structure.md)**:
  when the same correction arrives a second time; the [promotion
  path](references/promotion-path.md) says where the fix goes.
- When asked why a rule is as it is, or before changing it: [three
  layers](references/three-layers.md), [asking the
  builder](references/asking-the-builder.md), [principles from
  use](references/principles-from-use.md), [vendored
  skills](references/vendored-skills.md).

Principles adapted from Lauren Tan's pstack keep its MIT notice in
[LICENSE-pstack](LICENSE-pstack).
