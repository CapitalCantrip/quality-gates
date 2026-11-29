# Shaping a build

Read this before cutting tickets for a build of four or more tickets, before
running tickets in parallel, or when you change the `module-map` skill, the
`implement-spec` section of ours, or the module rules in the shipped agents.
The terms are GLOSSARY.md § Shaping a build.

Source: [ADR-014](archive/ADR-014-module-map-and-shape-checks.md).

## The module map

- **One standing file plus one comment per spec.** Each project keeps its
  module map in one file, `docs/module-map.md` unless the project names
  another. The `module-map` skill runs after `/to-spec` and before
  `/to-tickets`, proposes this build's additions and changes as a comment on
  the spec issue headed **Module map**, and updates the file once the builder
  agrees.
- **What the comment lists:** each module, named with a glossary term, what it
  hides and its operations in words; whether it extends a module (by path) or
  is new; each seam and its adapters (a seam with one adapter is not on the
  map); the one interface the tests drive; the small pieces that stay as
  functions inside a named module. It closes with a **Skeleton ticket** line
  for `/to-tickets`.
- **Required** for a build of four or more tickets, or any build that runs
  tickets in parallel. A smaller build without a map runs one ticket at a time.
- **This repo's module map** is the [Code structure](code-structure.md) page.

## The walking skeleton

The skeleton ticket comes first. It creates every module on the map with its
interface in place (empty or raising), the adapters' scripted stand-ins, and
one end-to-end test through the tested interface. Every later ticket is a
tracer-bullet ticket that fills in modules the walking skeleton already holds.

## When tickets run in parallel

Only when all of these hold: the map is agreed, the skeleton ticket is merged,
the tickets fill in different modules, and none changes an interface or the
wiring. A ticket that changes either runs alone, and the map is updated before
the next ticket starts.

## Shape checks

- **When:** after the skeleton ticket merges; after each parallel batch merges,
  where a batch of fewer than four waits until four tickets have merged since
  the last check; and whenever the map changes.
- **What the `reviewer` compares:** modules not on the map (**hard**),
  single-caller modules that fail the deletion test, one concept split across
  modules, tests that reach past the interface.
- **Then:** new tickets wait until one implementer has fixed the drift.

## The agents' module rules

- `implementer`: when a ticket needs a module the map lacks, it stops and
  reports what that module would hold.
- `reviewer`: a module not on the map is a **hard** finding.
- `debt-payer`: splits code into functions inside the same module and never
  adds a file the map does not name.

## Outside the map

The map file has a section listing folders it does not govern (an unrelated
side project, a throwaway prototype), each with a one-line reason. An agent
may propose an entry; only the builder approves one. Agents and shape checks
leave those folders alone.

## The cost of not preventing

The checkpoint at "built" states the number of review rounds and the number of
rework commits after the build was first reported done. Until quality-gates#112
ships checkpoints, a closing comment on the spec issue carries the two numbers.
The builder reads them to see whether the map pays off; they are never a target
given to agents.
