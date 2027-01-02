# Skills and commands

This page lists every skill, agent and support command that ships with
quality-gates, and how the working method is built from them. The
[README](../README.md#from-idea-to-release-and-back) shows where to start.

## From idea to release

Quality is built in from the first step, not only checked at the end. Each
stage, from testing the idea through spec, planning, building and review to
release, leaves the builder with a clearer picture of where the project is
going and what each choice trades off. The [gates](gates.md) are the part that needs
no judgement; the direction for the rest is in
[ADR-005](adr/archive/ADR-005-direction-idea-to-release.md).

In a software factory, agents do most of the building and a person decides what
to build and checks that it works. That only holds up when no step depends on
someone reading the code:

- **It judges by numbers, not opinion.** Each gate is a command with a
  threshold and an exit code, so an agent running the line can act on the
  result without a person in the loop.
- **Every project gets the same standard.** Each one pins a tagged version, so
  every project on the line is checked the same way. The standard changes only
  through a written decision and a release, never by drift.
- **Old code doesn't stop the line, and no run makes it worse.** Existing debt
  is recorded once and can only shrink, so the factory can take on a project
  as it is.
- **It fails safe, and says why.** When a check can't tell, for example
  because it can't match test coverage to a file, it fails instead of guessing
  in the code's favour, and names the gap rather than dressing it up as a
  failing score.
- **The line learns once.** A mistake that keeps coming back becomes a check
  or a review rule, and it reaches every project at the next release.
- **People steer without reading code.** When an agent needs a decision, it
  gives the stakes in plain words, two or three options and a recommendation.

## The three layers

The table of layers is in [three
layers](../src/quality_gates/skills/standards/references/three-layers.md). Why it
is shaped this way: [ADR-002](adr/archive/ADR-002-engineering-standards.md).

A fourth layer, **Understanding**, is planned: a project map of the outcome and
the key forks, a plain-words checkpoint at each stage boundary, fixed teaching
material, and a personal learning record kept outside the repo
([ADR-005](adr/archive/ADR-005-direction-idea-to-release.md)).

## Workflow: size decides where to start

The routes by size are in the
[size rule](../src/quality_gates/skills/standards/workflow.md#size-rule).

`/module-map` runs when the build will be four or more tickets or will run
tickets in parallel ([Shaping a build](adr/shaping-a-build.md)).
Every route ends with `/review-against-spec`, then the gates. The size rule and
the *Boundary check: spec agreed* (both in `workflow.md`) and the principles
ship as the `standards` skill, and Matt Pocock's skills for the other steps ship
beside it, so a cloud session has them too
([ADR-003](adr/archive/ADR-003-vendor-pocock-skills.md)). The full list is
under [Skills](#skills).

## Skills

The skills ship inside the Python package, so the pinned install carries the
matching ones, and `qg-skills` copies them into a project. In the *From*
column, **ours** was written here, **Pocock** is a word-for-word copy of Matt
Pocock's skill, and **Pocock, changed** is an adapted skill: ours, started from
his, with how it differs and why in [docs/adapted/](adapted/README.md). **pstack,
changed** is adapted from Lauren Tan's pstack in the same way.

**Set up and standards**

| Skill | From | Does |
|---|---|---|
| `/setup-standards` | ours | Sets up or upgrades a project for all three layers and reports what it did |
| `standards` | ours | The size rule and the *Boundary check: spec agreed*, in `workflow.md`, and the principles, one file each; the agent opens one when its trigger matches |
| `/setup-matt-pocock-skills` | ours | Points to `/setup-standards`, for his skills that ask for his setup |

**Plan: work too big for one session, or touching several parts**

| Skill | From | Does |
|---|---|---|
| `/wayfinder` | Pocock | Maps work too big for one session as decision tickets and settles them one at a time |
| `/grill-with-docs` | Pocock | Questions you about a plan until it is sharp, writing ADRs and the glossary as it goes |
| `grilling` | Pocock | The questioning loop `/grill-with-docs` and `/wayfinder` call: one round of questions at a time, each with a recommended answer |
| `research` | Pocock | Answers a question from primary sources into a Markdown file; `/wayfinder` calls it |
| `prototype` | Pocock | Builds a throwaway prototype to settle a design question; `/wayfinder` calls it |
| `/to-spec` | Pocock | Turns the conversation into a spec on the issue tracker |
| `/module-map` | ours | Proposes a build's modules as a comment on the spec before tickets are cut, for builds of four or more tickets or any build that runs tickets in parallel, and keeps the project's module map file |
| `/to-tickets` | Pocock, changed | Breaks a spec into tickets, each saying what it waits on and which `CODING_STANDARDS.md` rules apply |

**Build**

| Skill | From | Does |
|---|---|---|
| `/implement-spec` | Pocock, changed | Builds all of a spec's tickets, each after the ones it waits on |
| `/implement` | Pocock, changed | Builds one piece of work from a spec or tickets |
| `/tdd` | Pocock, changed | Builds test first: a failing test, then the code that passes it |
| `/diagnosing-bugs` | Pocock | Finds the cause of a hard bug or slowdown before fixing it |

**Check**

| Skill | From | Does |
|---|---|---|
| `/review-against-spec` | Pocock, changed | Checks a change against the project's standards and the issue or spec it came from; his `code-review`, renamed so Claude Code's own `/code-review` still works |
| `/no-comments` | ours | Sets up `comment-debt` in a repo, or pays down one file's debt |
| `/cc-python` | ours | Runs `cc-check` at 8 and proposes refactors |
| `/cc-typescript` | ours | Runs `cc-check --lang typescript` at 8 and proposes refactors |
| `/cc-swift` | ours | Runs SwiftLint and lizard and proposes refactors |
| `/cc-rust` | ours | Runs `cargo clippy`; `setup` scaffolds `clippy.toml` and deny attributes |
| `/crap` | ours | Runs `crap` (Python, Swift, TypeScript) and says whether to add tests or reduce CC |
| `/improve-codebase-architecture` | Pocock | Finds code that resists change and proposes how to reshape it |

**Used by the steps above, or beside them**

| Skill | From | Does |
|---|---|---|
| `codebase-design` | Pocock | Shared terms for designing parts of the code that are simple to use |
| `domain-modeling` | Pocock | Keeps the project's glossary and ADRs |
| `/pr` | Pocock | Writes a pull request description |
| `/triage` | Pocock, changed | Sorts issues and labels them ready for an agent or a person |
| `/retro` | Pocock, changed | Looks back on a session for what to change next time, and files the escapes nobody filed |
| `unslop` | pstack, changed | Cuts AI tells from text people read, such as release notes and the README |
| `writing-for-agents` | Pocock | How to write skills, `CLAUDE.md` and other text an agent reads |
| `/grill-me` | Pocock | Asks to be grilled on a plan; you type it, the agent never starts it |
| `/wait-what` | Pocock | Asks the agent to re-tell its last message plainly, in the glossary's words; you type it |
| `wizard` | Pocock | Writes a step-by-step script that walks you through what only you can do, such as dashboard settings or secrets |
| `/handoff` | Pocock | Writes a summary so another session can pick up the work; it is saved in a temporary folder, which a cloud session loses when it ends |

### Agents

`qg-skills` also copies four agent definitions into `.claude/agents/`, so an
orchestrating session spawns them by name in local and cloud sessions alike
([ADR-013](adr/archive/ADR-013-shipped-agents.md), which also says which
model each runs on). They are part of the core.

- `implementer`: builds one ticket test-first on the branch it is given,
  checks its diff against `CODING_STANDARDS.md`, runs a term search when the
  ticket changes a rule or a definition, on a fix round also checks its own
  fixes against the findings, and commits without pushing.
- `reviewer`: reviews a branch against its spec, the repo's
  `CODING_STANDARDS.md` and the `standards` skill's review checks, read-only,
  with real-run evidence, citing each broken rule by number.
- `debt-payer`: pays down one batch of comment, complexity or coverage debt
  without changing behaviour.
- `diagnoser`: finds a bug's root cause with evidence, without fixing it;
  `/implement-spec` spawns it when an `implementer` stops on a failure it
  cannot explain, or a merger's CI checks fail.

Each agent's frontmatter declares two `PreToolUse` commands for `Bash`; the
first runs the installed `.claude/hooks/no_background.py`, so a subagent cannot
start a command with `run_in_background: true` and end its turn waiting for it
(details in the no-background hook bullet of [Setup details](setup.md#setup-details)).

### Commands that support the skills

Three commands support the skills:

- `qg-agent-docs --tracker github|gitlab|local` writes `docs/agents/` from
  Matt Pocock's setup templates, `.github/pull_request_template.md` from
  the `pr` skill's headings, `CODING_STANDARDS.md` at the root when
  there is none (a heading and the format paragraph of the `standards` skill's
  *review checks* page, for the project's review rules), and, with `--tracker github`,
  `.github/ISSUE_TEMPLATE/escaped.md`, the
  four questions to answer when a problem got past every gate; its fourth
  question lists the gates in `quality-gates.json`. It never overwrites a file
  you edited; it shows the template's own change instead, so you can choose to
  adopt it, except for `CODING_STANDARDS.md`, which is kept and reported in
  one line. A template named `escaped` that it did not write is kept and
  reported.
- `qg-upstream` reports what changed upstream in the shipped files this repo
  copies or adapts from Pocock and pstack: copies under *Replace*, adapted skills
  under *Consider*; see
  [Keeping the copied skills current](releasing.md#keeping-the-copied-skills-current).
  Exit 0: nothing changed. Exit 1: changes, printed as Markdown. Exit 2:
  GitHub unreachable. Exit 3: `upstream.json` is missing or malformed.
  `--compare <skill>` instead prints how an adapted skill differs from the
  newest upstream version, file by file: exit 0, or 4 when it is not an
  adapted skill.
  `--upkeep` instead checks `components.json` for outside sources with no
  release in 12 months that are not marked stable: exit 0 none, exit 1 some,
  exit 3 the manifest is malformed.
- `qg-references` writes the rules the skills cite into each skill's
  `references/` folder, from the tagged rule blocks on the compendium pages
  ([ADR-004](adr/archive/ADR-004-reference-files.md)). `qg-references --check` also
  fails when an ADR amendment and the text it amends do not link to each other.
  `qg-references --check-text <file>` instead checks a draft against the words a
  tagged rule block refuses, and needs no compendium or skills folder: exit 0
  none, exit 1 each match printed with its line, exit 2 the file is missing or
  unreadable. A phrase split by a blockquote marker or a zero-width space is a
  [known miss](../.out-of-scope/split-pointer-phrases.md).
  It runs in this repo at each release; a consumer gets the files through
  `qg-skills`.

## Licence notices

The package carries copies of two other MIT works, each with its own notice:

- [Matt Pocock's skills](https://github.com/mattpocock/skills): the notice is
  `LICENSE-mattpocock` in each copied skill's folder, and
  `src/quality_gates/agent_doc_templates/LICENSE` for his setup templates.
- [Lauren Tan's pstack](https://github.com/cursor/plugins/tree/main/pstack):
  the notice is `LICENSE-pstack` in the `standards` skill's folder.

`qg-skills` copies each notice into the project with its skill.
