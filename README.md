# quality-gates

When you build with AI coding agents, you aren't reviewing every diff, whether
because you don't write code by hand or because line-by-line review defeats the
speed of delegating. **quality-gates** keeps your agent honest anyway. It pairs
hard automated checks that block tangled, untested or comment-heavy code with a
structured workflow sized to the job.

It is a guided framework for building software with coding agents, from idea to
release. It aims to keep you informed and in control without making you babysit
every commit. The goals are well-designed code, good use of your usage limits
and fewer wasted tokens
([ADR-005](docs/adr/archive/ADR-005-direction-idea-to-release.md)).

Two things serve the last goal. The size of the job picks the starting step, so
small work skips heavy planning. Each shipped agent runs on a model and effort
chosen for its step ([Agents](docs/skills.md#agents)). Today the package ships
the gates and the working method. An understanding layer is planned next.

## Why it works without line-by-line review

| The gap | What goes wrong | How quality-gates fixes it |
|---|---|---|
| Nobody reviews every diff | Agent shortcuts and tangled code slip through | **Gates:** commands that fail the commit or the build when a number crosses a limit |
| Written rules fade | "Never do X again" sits in a prompt or a notes file, and X happens anyway | A lesson that recurs becomes an automated check, not a paragraph |
| Busy work looks like progress | Hours of polish on a design nobody agreed, or code with no plan where one was needed | The size of the work picks the starting step |
| Questions arrive in jargon | You choose between options you can't weigh | Agents state the stakes in plain words, give two or three options and recommend one |

Agents follow a failing check more reliably than a paragraph of guidance, so
wherever a standard can be a command, it is one. Six properties mean no step
depends on someone reading the code:

- **It judges by numbers.** Each gate has a limit and a pass or fail result.
- **Every project gets the same standard.** Each project pins a tagged release.
  A standard changes only through a written decision and a new release.
- **Old code won't block you, and new code can't make it worse.** Existing debt
  is recorded once. After that it can only shrink, unless you approve more.
- **It fails safe and says why.** If a check can't tell whether a file passes,
  it fails and names the gap. It never guesses in the code's favour.
- **Mistakes are fixed once.** A mistake that keeps coming back becomes a new
  check or review rule, and reaches every project that updates to the next
  release.
- **Decisions stay at your level.** When an agent needs a decision, it states
  the stakes in plain words and recommends one of two or three options, instead
  of handing you raw code.

## The gates

| Gate | Language | Tool | Fails above |
|---|---|---|---|
| No new comments | Python, Rust, TypeScript, JavaScript, Swift, shell | `comment-debt` | the file's baseline |
| Cyclomatic complexity | Python, TypeScript, JavaScript, Swift | `cc-check`, SwiftLint | 8 |
| Cognitive complexity, function length | Rust | `cargo clippy` | 10, 25 lines |
| CRAP | Python, Swift, TypeScript, JavaScript | `crap` | 8 |

Projects can tighten these limits, never loosen them. Why each limit sits
where it does: [complexity standards](docs/adr/counting-complexity.md). Which
gates cover which language: [languages-by-gates](docs/languages-by-gates.md).

**CRAP** is complexity weighted by missing tests: `CC² × (1 − coverage)³ + CC`.
CC is cyclomatic complexity, the number of separate paths through a function.
Complex code passes only if it is well tested, and a function at the highest CC
allowed, 8, needs 100% coverage:

| CC | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|
| Coverage needed | 0% | 18% | 37% | 51% | 62% | 73% | 100% |

**Comments are debt, not documentation.** They go stale, and agents copy them as
permission to write more. Knowledge belongs where it shows when it stops being
true: a test, a named constant, an ADR (a written decision record) or an issue.

**The ratchet** lets a project with old code adopt the gates today. Running
`--baseline` with `--update` records the debt that exists, once. After that, no
function can get worse:

```bash
cc-check src --baseline cc-baseline.json --update   # record today's debt once
cc-check src --baseline cc-baseline.json            # the check CI runs
```

Every rule, flag and exit code: [Gate reference](docs/gates.md).

## The working method

Standards come in three layers. When a rule can be automated, it moves down
this table, from soft guidance to a hard gate:

| Layer | Answers | Relies on |
|---|---|---|
| **Workflow** | What order to work in, for the size of the work | You picking the right starting step |
| **Principles** | How to judge each step, what counts as proof, and how to ask you | The agent reading and applying them |
| **Gates** | What fails, whatever anyone intended | Nothing: enforced automatically |

The size of the work decides where to start:

| If the work... | Start with | Then run |
|---|---|---|
| won't fit in one agent session | `/wayfinder` | `/grill-with-docs`, `/to-spec`, `/module-map`, `/to-tickets`, `/implement-spec` |
| fits in one session but touches several parts | `/grill-with-docs` | `/to-spec`, `/implement` |
| is smaller than that | `/tdd`, or `/diagnosing-bugs` for a defect | |

Every route ends with `/review-against-spec`, then the gates. The workflow
builds on [Matt Pocock's engineering skills](https://github.com/mattpocock/skills),
and many principles come from [Lauren Tan's pstack](https://github.com/cursor/plugins/tree/main/pstack).
Four shipped agents (`implementer`, `reviewer`, `debt-payer`, `diagnoser`) do
the building, reviewing, debt paydown and bug diagnosis. The skills, principles
and agents all ship in this package, so the workflow needs no plugin install
([ADR-003](docs/adr/archive/ADR-003-vendor-pocock-skills.md)).

## Get started

You need `git`, [uv](https://docs.astral.sh/uv/) and Claude Code. In your
project's folder:

1. **Install the commands**, pinned to a release tag:

   ```bash
   uv tool install --with-executables-from coverage "quality-gates[coverage] @ git+https://github.com/CapitalCantrip/quality-gates@v0.17.3"
   ```

2. **Copy the skills into your project:**

   ```bash
   qg-skills
   ```

3. **Open a new Claude Code session** and run `/setup-standards`. It sets up the
   gates, the record of existing debt, the hooks and the CI checks, says in
   plain words what it did, and commits.
4. **Push** your branch.

Do step 2 before step 3: a session loads skills when it starts.

No computer to hand? Claude Code on the web and the mobile app work too:
[setup from a cloud session](docs/setup.md#from-a-cloud-session). Git alone is
enough for the commit hook and the gates. CI, the issue tracker and the planned
route for loosening a standard also need GitHub (local route:
[#150](https://github.com/CapitalCantrip/quality-gates/issues/150)).

**Updating.** Each release in [CHANGELOG.md](CHANGELOG.md) says what to do when
you bump the pin. In general: reinstall with the new tag, run `qg-skills` and
commit, run `/setup-standards`, then push.

## Where to look next

| If you want... | Go to |
|---|---|
| Every skill, agent and command | [Skills and commands](docs/skills.md) |
| Gate rules, flags and exit codes | [Gate reference](docs/gates.md) |
| `quality-gates.json`, `components.json`, `qg status`, `qg setup` | [Setup details](docs/setup.md) |
| What is decided now, and why | [Decisions compendium](docs/adr/README.md) |
| Cutting a release and keeping copied skills current | [Releasing](docs/releasing.md) |
| Contributing to this repo | [CLAUDE.md](CLAUDE.md), then `uv venv && uv pip install -e .` |

## Licence

MIT, in [LICENSE](LICENSE). This package also carries MIT-licensed copies and
adapted versions of parts of [Matt Pocock's skills](https://github.com/mattpocock/skills)
and [Lauren Tan's pstack](https://github.com/cursor/plugins/tree/main/pstack),
each with its own notice. `qg-skills` copies those notices alongside the skills.
