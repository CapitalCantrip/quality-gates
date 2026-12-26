# Triage Labels

The skills speak in terms of five canonical triage roles. This file maps those roles to the actual label strings used in this repo's issue tracker.

| Label in mattpocock/skills | Label in our tracker | Meaning                                  |
| -------------------------- | -------------------- | ---------------------------------------- |
| `needs-triage`             | `needs-triage`       | Maintainer needs to evaluate this issue  |
| `needs-info`               | `needs-info`         | Waiting on reporter for more information |
| `ready-for-agent`          | `ready-for-agent`    | Fully specified, ready for an AFK agent  |
| `ready-for-human`          | `ready-for-human`    | Requires human implementation            |
| `wontfix`                  | `wontfix`            | Will not be actioned                     |

When a skill mentions a role (e.g. "apply the AFK-ready triage label"), use the corresponding label string from this table.

Edit the right-hand column to match whatever vocabulary you actually use.

## Before `ready-for-agent`

The brief has a Done-when, and every command in it, and every claim the brief
makes about how the code behaves, has been run once against `main`, with the
output pasted in the brief.

When a rule from the parent issue or ADR holds only in part until a later
build, the Done-when names the exception and the issue that owns it ("gates
read no flags, except `--format` until #138"), and so does the compendium
page that states the rule.

A brief that changes how several languages are read is cut into one ticket
and one PR per language, after the skeleton ticket that adds the shared
part. A fix to one language's patterns then reverts without taking the
others with it (PR #219 carried four languages, so reverting its round 3
took out every language's fixes).

A brief that changes what a gate counts quotes a real run of the counting
tool (coverage.py, lizard or radon) on the case it changes, with the output
pasted in the brief. A brief that says to ignore a pragma inside a string,
for example, shows what coverage.py does with that pragma (#271: coverage.py
7.10.7 honours it, so following the brief let code hide from `crap` with
nothing recorded).

A brief that borrows a rule from another step or skill says what the rule
leads to here (a draft marked ready, a merge or a stop) whenever that differs
from where it came from (quality-gates#278: a brief borrowed `implement-spec`
step 8's re-check rules for own-PR review, where a clean round merges instead of
marking a draft ready, so the regression rule became a way to merge with a hard
finding open).

A brief that changes a skill's steps, an agent's loop or a hook carries a
scenario table: one row per case with its expected outcome, covering failure
and partial states (a CI failure after a clean round, a revert, a
half-installed state, a stop after round 4) as well as the happy paths. The
reviewer's real runs confirm the table rather than discover it
(quality-gates#278: the reviewer's scratch-repo runs found the design gaps in
rounds 1, 2 and 4).

A brief for code that writes into a project carries one scenario row for each
odd form in the project's rule on writing into a project, giving the exit code
and what is on disk afterwards.
