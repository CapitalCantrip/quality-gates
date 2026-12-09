# quality-gates

You can describe what you want and tell whether it works. You can't read a
diff. quality-gates keeps the code your AI agent writes honest anyway: checks
that fail the commit when the code is too tangled, untested or full of
comments, and a working method that fits the size of the job.

It is a guided framework for building software with coding agents, from idea to
release, for people who can't review the code themselves. The goals are
well-designed outcomes, efficient use of resources, and a builder who stays
informed and in control ([ADR-005](docs/adr/archive/ADR-005-direction-idea-to-release.md)).
Today it ships the gates and the working method. The understanding layer is
planned.

## Why it works for someone who can't read code

| The gap | What goes wrong | What this repo does |
|---|---|---|
| Nobody reviews the code | The agent's bad habits ship | Gates: commands that fail the commit or the build, with a result you can read without expertise |
| Written rules fade | "Never do X again" goes in a notes file, and X happens again | A lesson that recurs becomes a check, not a paragraph |
| Good process and busy process look alike | Hours of polish on a design nobody agreed, or no plan where one was needed | The size of the work picks the starting step |
| Questions arrive in jargon | You choose between options you can't weigh | Every question states the stakes plainly, gives two or three options and recommends one |

Agents follow a failing tool more reliably than a paragraph of guidance, so
wherever a standard can be a command that exits non-zero, it is one.

Six properties make the line safe to run unattended:

- **It judges by numbers.** Each gate has a threshold and an exit code.
- **Every project gets the same standard.** Each pins a tagged version; a
  standard changes only through a written decision and a release.
- **Old code doesn't stop the line, and no run makes it worse.** Existing debt
  is recorded once and can only shrink.
- **It fails safe and says why.** A check that can't tell fails and names the
  gap. It never guesses in the code's favour.
- **The line learns once.** A mistake that keeps coming back becomes a check or
  a review rule, and reaches every project at the next release.
- **You steer without reading code.** When an agent needs a decision, it gives the
  stakes in plain words, two or three options and a recommendation.

## The gates

| Gate | Language | Tool | Fails above |
|---|---|---|---|
| No new comments | Python, Rust, TypeScript, JavaScript, Swift, shell | `comment-debt` | the file's baseline |
| Cyclomatic complexity | Python, TypeScript, JavaScript, Swift | `cc-check`, SwiftLint | 8 |
| Cognitive complexity, function length | Rust | `cargo clippy` | 10, 25 lines |
| CRAP | Python, Swift, TypeScript, JavaScript | `crap` | 8 |

A project may tighten these, never loosen them. Why each number is what it is:
[complexity standards](docs/adr/counting-complexity.md). Gates by language:
[languages-by-gates](docs/languages-by-gates.md).

**CRAP** is complexity weighted by missing tests: `CC² × (1 − coverage)³ + CC`.
Tangled code passes in proportion to how well it is tested, and a CC 8
function passes only when fully covered.

| CC | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|
| Coverage needed | 0% | 18% | 37% | 51% | 62% | 73% | 100% |

**Comments** are debt, not documentation. They drift, and agents copy them as
permission. The knowledge goes where it shows when it stops being true: a test,
a named constant, an ADR or an issue.

**The ratchet** lets a repo with old debt adopt the gates today. `--baseline`
with `--update` records current debt once; after that a function may only get better.

```bash
cc-check src --baseline cc-baseline.json --update   # record today's debt once
cc-check src --baseline cc-baseline.json            # the check CI runs
```

Every rule, flag and exit code: [Gate reference](docs/gates.md).

## The working method

Three layers, and a standard moves down this table whenever it can:

| Layer | Answers | Relies on |
|---|---|---|
| Workflow | what order to work in, for the size of the work | you picking the right starting step |
| Principles | how to judge each step, what counts as proof, how to ask you | the agent reading and applying them |
| Gates | what fails, whatever anyone intended | nothing |

Size decides where to start:

| The work... | Start with | Then |
|---|---|---|
| won't fit in one agent session | `/wayfinder` | `/grill-with-docs`, `/to-spec`, `/module-map`, `/to-tickets`, `/implement-spec` |
| fits in one session but touches several parts | `/grill-with-docs` | `/to-spec`, `/implement` |
| is smaller than that | `/tdd`, or `/diagnosing-bugs` for a defect | |

Every route ends with `/review-against-spec`, then the gates. The workflow is
[Matt Pocock's engineering skills](https://github.com/mattpocock/skills), many
principles come from [Lauren Tan's pstack](https://github.com/cursor/plugins/tree/main/pstack),
and four shipped agents (`implementer`, `reviewer`, `debt-payer`, `diagnoser`)
do the building and checking. All of it ships here, so nothing else needs
installing ([ADR-002](docs/adr/archive/ADR-002-engineering-standards.md)).

## Get started

You need git, [uv](https://docs.astral.sh/uv/) and Claude Code. In the
project's folder:

1. Install the commands, pinned to a version:

   ```bash
   uv tool install --with-executables-from coverage "quality-gates[coverage] @ git+https://github.com/CapitalCantrip/quality-gates@v0.17.3"
   ```

2. Copy the skills into the project: `qg-skills`
3. Start a new Claude Code session and run `/setup-standards`. It sets up the
   gates, the record of existing debt, the hooks and the CI checks, says in
   plain words what it did, and commits.
4. Push.

Do step 2 before step 3: a session loads skills when it starts.

No computer to hand? Claude Code on the web and the mobile app work too:
[setup from a cloud session](docs/setup.md#from-a-cloud-session).
Git alone is enough for the commit hook and the gates; CI, the issue tracker
and the route for loosening a standard also need GitHub
(local route: [#150](https://github.com/CapitalCantrip/quality-gates/issues/150)).

**Updating.** Each release in [CHANGELOG.md](CHANGELOG.md) says what to do when
you bump the pin. In general: reinstall with the new tag, run `qg-skills` and
commit, run `/setup-standards`, push.

## Where to look next

| You want | Go to |
|---|---|
| Every skill, agent and command | [Skills and commands](docs/skills.md) |
| Gate rules, flags, exit codes | [Gate reference](docs/gates.md) |
| `quality-gates.json`, `components.json`, `qg status`, `qg setup` | [Setup details](docs/setup.md) |
| What is decided now, and why | [Decisions compendium](docs/adr/README.md) |
| Cutting a release; keeping copied skills current | [Releasing](docs/releasing.md) |
| Hacking on this repo | [CLAUDE.md](CLAUDE.md), `uv venv && uv pip install -e .` |

## Licence

MIT, in [LICENSE](LICENSE). The package also carries MIT copies of
[Matt Pocock's skills](https://github.com/mattpocock/skills) and
[Lauren Tan's pstack](https://github.com/cursor/plugins/tree/main/pstack),
each with its own notice; `qg-skills` copies the notices with their skills.
