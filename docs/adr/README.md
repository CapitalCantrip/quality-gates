# Decisions

This folder holds two things.

- **The compendium**, the pages below: what is decided and true now, one page
  per question a reader asks. Read these. Each rule has exactly one home, and
  other pages point to it rather than repeating it.
- **[The archive](archive/)**: the numbered ADRs, frozen, and the
  [decision log](archive/decision-log.md). Neither is a source of rules. Open
  an ADR only to answer *why* something old was decided.

| Page | Read this when |
|---|---|
| [What gets scored](what-gets-scored.md) | a gate scores a file you did not expect, or you change `exclude`, symlink, submodule or out-of-repo handling |
| [How complexity is counted](counting-complexity.md) | you change a limit, a counter, function naming, or how `crap` reads coverage |
| [Baselines and loosening](baselines-and-loosening.md) | a gate says `PAID`, `new` or `worse`, or a project wants to relax a standard |
| [Components and setup](components-and-setup.md) | you touch a component, `qg setup`, `qg status`, `qg explain`, `/setup-standards`, the shipped skills or agents, or an outside source |
| [How standards are made](how-standards-are-made.md) | you add or change a standard, principle or skill wording, plan a new gate, or ask the builder something |
| [Code structure](code-structure.md), this repo's module map | you add a module, command or file format, or wonder where new code goes |
| [Shaping a build](shaping-a-build.md) | you check a spec and its tickets before a build starts, cut tickets for a build of four or more, run tickets in parallel or with a concurrency limit, review a ticket that has its own pull request, hand a hard failure to the diagnoser, write or check acceptance criteria or a real-device check, or touch the module map, shape checks or the agents' module rules |

## Changing a decision

A change edits its compendium page in place and adds a line to the decision
log, in one pull request that says why. No new ADR or addendum is written.
([How a decision is recorded](how-standards-are-made.md#how-a-decision-is-recorded))
