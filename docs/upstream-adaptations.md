# Upstream adaptations

Every change we make to a file copied from upstream, with the reason and the
way to redo it. When `qg-upstream` reports a changed file, take the new
upstream version, then redo each change listed here for that file. A change
whose reason no longer holds is removed from this list in the same PR.

Every file not listed is a word-for-word copy: replace it with the new
upstream version. Why the copies exist: [ADR-003](adr/archive/ADR-003-vendor-pocock-skills.md).

## mattpocock/skills

### `code-review` ships as `review-against-spec`

**Why:** a project skill named `code-review` hides Claude Code's own
`/code-review`, a bug hunt, and the builder wants both.

**Files and how to redo:**

| Upstream | Ours | Change |
|---|---|---|
| `skills/engineering/code-review/` | `src/quality_gates/skills/review-against-spec/` | Copy the folder under the new name. |
| `skills/engineering/code-review/SKILL.md` | `src/quality_gates/skills/review-against-spec/SKILL.md` | Frontmatter `name: code-review` becomes `name: review-against-spec`. |
| `skills/engineering/implement/SKILL.md` | `src/quality_gates/skills/implement/SKILL.md` | `/code-review` becomes `/review-against-spec`. |
| `skills/engineering/implement-spec/SKILL.md` | `src/quality_gates/skills/implement-spec/SKILL.md` | `` `code-review` `` becomes `` `review-against-spec` ``; step 7 also runs Claude Code's own `code-review` at `high` (see below). |
| `skills/engineering/tdd/SKILL.md` | `src/quality_gates/skills/tdd/SKILL.md` | `` `code-review` skill `` becomes `` `review-against-spec` skill ``. |

**Check after redoing:** `grep -rn code-review src/quality_gates/skills`
finds only mentions of Claude Code's own command (the `standards` skill and
`implement-spec` step 7), and any new upstream mention is either changed here
or added to this table.

### `implement-spec` also runs Claude Code's `/code-review high`

**Why:** `review-against-spec` checks standards and the spec, not correctness.
On PR #211 it passed code in which `/code-review high` then found five bugs,
and that review only ran once the builder started it after the session. Running
both before the session hands back saves the builder a review round.

**How to redo:** in step 7 of `src/quality_gates/skills/implement-spec/SKILL.md`,
after the `review-against-spec` call, add the call to Claude Code's own
`code-review` with `high`, and have the one implementer subagent fix the
findings of both.

### `implement-spec` names the review checks page in step 7

**Why:** `review-against-spec` reads only the standards sources it is given and
repo documents such as `CODING_STANDARDS.md`; nothing leads a review to the
`standards` skill's checks, such as whether a changed test got weaker (#125).

**How to redo:** in step 7 of `src/quality_gates/skills/implement-spec/SKILL.md`,
after "call the Skill tool with `review-against-spec` on the integration
branch", add "naming the `standards` skill's *review checks* page
(`.claude/skills/standards/review-checks.md`) as a standards source".

### `implement-spec` counts a nits-only re-check as clean

**Why:** on sprint 3b the second and third re-checks found only nits. Each was
a full `code-review high` run, and the third still ended in a question to the
builder, who answered "file an issue" (#297).

**How to redo:** in step 8 of `src/quality_gates/skills/implement-spec/SKILL.md`,
after the sentence about a regression the fixes brought in, add: when every
finding the re-check reports is a nit, file the nits as one issue and treat the
re-check as clean; and end "Done when a re-check reports nothing" with "or only
nits".

### `implement-spec` merges only when CI passes

**Why:** the orchestrator misread the columns of `gh pr checks` and merged #298
before confirming green (it was green).

**How to redo:** in step 5 of `src/quality_gates/skills/implement-spec/SKILL.md`,
the merge command `gh pr merge --merge` becomes
`gh pr checks <n> --watch --fail-fast && gh pr merge <n> --merge`.

### `implement-spec` takes its concurrency from a setting

**Why:** upstream asks for "maximum concurrency"; the builder wants one live
subagent at a time unless a kickoff says otherwise, and a ticket with its own
PR is built on that PR's base, not the integration branch (#278).

**How to redo:** in `src/quality_gates/skills/implement-spec/SKILL.md`, the
paragraph on **implementer subagents** says they run in the background "within
the run's concurrency setting (**Concurrency**, below)", and step 6 kicks off
implementer subagents "as many as the concurrency setting and the parallel rule
allow". The phrase "maximum concurrency" appears nowhere; the setting is the
**Concurrency** rule of our section. In step 4 the implementer "confirms its
worktree is based on its **base branch**" and "merges its base branch tip", and
step 5 merges "to its base branch", where upstream says the integration branch;
the **Review placement** rule says
which branch is the base of a ticket with its own PR.

### `implement-spec` gains a section of ours: agents, the module map and shape checks

**Why:** an 11-ticket build in a consumer project, and builds in this repo,
ended with one module per ticket and near-duplicate code from separate
subagents, then refactor rounds. ADR-014 settles the module shape before
tickets and checks it during the build; `implement-spec` is where the build
runs, so it carries the rules.

**How to redo:** append the section `## Agents, the module map and shape
checks` from our `src/quality_gates/skills/implement-spec/SKILL.md` to the end
of the new upstream file, word for word, with its link to
`references/shaping-a-build.md` (`qg-references` generates that file). It
leaves the copied text as it is except where this list overrides it:

- step 3's "first merge" is the first merge into the integration branch, and
  its draft PR closes only tickets merged there;
- step 4's implementer stops on a wrong base instead of resetting, the
  orchestrator creates every worktree, and a step 7 or 8 fix or a drift fix
  gets a new fix branch cut from the integration branch tip;
- step 5's merger pushes the implementer's branch and opens its PR with `gh pr
  create --base <base branch> --head <ticket or fix branch>` (`--head` because
  the merger does not run from the implementer's worktree), and the fix
  branches merge through step 5 before the next check;
- step 7's review axes run one at a time under `serial`;
- steps 3 and 7 to 9 are skipped when no ticket is merged into the integration
  branch, each ticket resolving when its PR merges (step 9);
- step 5 waits for the per-PR `reviewer` rounds of a ticket with its own PR
  before it pushes;
- the run pauses a ticket on a hard failure after one `diagnoser` hand-off.

It conflicts with an upstream update when
that update adds its own closing section, reworks the frontier or the worktree
and merge handling in steps 4 to 6, or names its own agents or review loop;
then reconcile the section's rules with the new steps.
The **Concurrency**, **Review placement** and **Hard failures** rules go with
the section, word for word: they say how every spawn is limited, that a ticket
with its own PR is reviewed before step 5's merge so steps 7 and 8 cover only
the rest, and that an implementer's failure it cannot explain, or a merger's
failing CI checks, goes to the `diagnoser`.

### `to-tickets` has each ticket name its rules

**Why:** a review checks a diff against every `CODING_STANDARDS.md` rule, and
the implementer misses less when it knows before building which rules its
ticket touches. The session that cuts the tickets sees what each one changes,
so it picks them (#229).

**How to redo:** in `src/quality_gates/skills/to-tickets/SKILL.md`:

- in step 4's list of what to show for each ticket, after **What it
  delivers**, add the bullet "**Rules to watch**: the `CODING_STANDARDS.md`
  rule numbers that apply to what the ticket touches (for example "rules 2, 3
  and 13"); none when the project has no `CODING_STANDARDS.md`";
- in the local ticket template, before **Status:**, add the line "**Rules to
  watch:** the `CODING_STANDARDS.md` rule numbers that apply, or "None".";
- in the issue template, before `## Blocked by`, add a `## Rules to watch`
  section: "The `CODING_STANDARDS.md` rule numbers that apply, or "None".".

### `retro` says who reads and who owns `CODING_STANDARDS.md`

**Why:** upstream's *Implementation vs Review* section says the review agent
"should be responsible for imposing coding standards, not the implementation
agent", and its *Files* list says `CODING_STANDARDS.md` "is read during review,
not implementation". Since #229 the shipped `implementer` reads the rules its
ticket names and checks its whole diff against the file, so both sentences are
false here. The reviewer still judges the diff against the rules.

**How to redo:** in `src/quality_gates/skills/retro/SKILL.md`:

- in *Implementation vs Review*, replace "This means that the review agent
  should be responsible for imposing coding standards, not the implementation
  agent." with "This means that the review agent judges the coding standards;
  the implementation agent checks its own diff against them but does not own
  them.";
- in the *Files* list, replace "this file is read during review, not
  implementation." with "the reviewer reads it whole; the implementer reads the
  rules its ticket names and checks its diff against the whole file."

### `setup-matt-pocock-skills` is a pointer to `/setup-standards`

**Why:** `/setup-standards` writes `docs/agents/` from his templates, so his
setup would duplicate it. A pointer skill keeps the skills that name his setup
word for word.

**Files:** `src/quality_gates/skills/setup-matt-pocock-skills/SKILL.md` is ours,
not a copy, so an upstream change to his setup's `SKILL.md` needs no redo here.
His setup templates are tracked separately, as ADR-002's addendum describes.
