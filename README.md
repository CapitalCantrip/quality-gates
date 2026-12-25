# quality-gates

You build with AI coding agents, and you aren't reading every diff. Maybe you
don't write code. Maybe line-by-line review would cancel the speed you got by
delegating. Either way, something has to keep the agent honest.

**quality-gates** does it across the whole job, from first idea to release and
the lessons after:

- **Prevent first.** The size of the job decides where work starts, so a big
  build is planned before anyone writes code and a small fix isn't buried in
  process. When an agent needs a decision from you, it gives the stakes in plain
  words, two or three options and a recommendation.
- **Check what slips through.** Automated gates fail the commit or the build
  when code is too tangled (cyclomatic complexity), risky and untested (CRAP
  score), or padded with comments. Agents obey a failing check far more reliably
  than a paragraph of advice.
- **Improve itself.** Problems that get past the checks are logged and counted.
  A mistake that keeps coming back becomes a new check or review rule, and
  reaches every project at the next release.

It is built to waste less, too. Work is sized before it starts, each agent runs
on the model and effort its step needs, and a review fixes what is broken and
files the nitpicks for later, so it doesn't keep creating its own next round.
Review rounds on a change used to run to seven. Recent ones take two to four.

## From idea to release and back

| Stage | What happens | Start with |
|---|---|---|
| Ideate | Is it worth building, and what is it? *(Dedicated ideation tooling is planned)* | your own thinking |
| Design | Questions sharpen the idea into decisions. Work too big or too uncertain to settle in one go starts by mapping the open decisions | `/wayfinder`, `/grill-with-docs` |
| Plan | Decisions become a written spec, a module map you agree on (for builds of four or more tickets, or tickets that run in parallel), and tickets. With a map, ticket one is a walking skeleton: every module in place but empty, plus one end-to-end test | `/to-spec`, `/module-map`, `/to-tickets` |
| Build | Agents build test first, one ticket at a time, or in parallel once a module map allows it | `/implement-spec`, `/implement`, `/tdd` |
| Check | A fresh reviewer checks the change for spec compliance, coding standards, and bugs. Then the automated gates run. | `/review-against-spec`, `/code-review` |
| Release | A version, and a changelog entry that says what to do | [Releasing](docs/releasing.md) |
| Learn | Escapes are logged; a lesson becomes a check or a rule | `/retro` |

Multi-part work that fits in one session starts at `/grill-with-docs`. A small
fix or a bug starts at `/tdd` or `/diagnosing-bugs`, skipping the module map and
walking skeleton that only large builds need.

`/triage` runs alongside the loop whenever there is something to sort: a new
issue, a bug report, an escaped defect, or an outside pull request. It labels
each ticket `needs-info`, `ready-for-agent`, `ready-for-human` or `wontfix` (new
ones start as `needs-triage`), and each item that comes out starts its own small
loop.

## If you don't write code

You don't need to read Python, Swift, or TypeScript to keep an agent on the
rails. You steer at the decision points in plain language, the gates act as an
automated building inspector that catches silent structural rot before it
compounds, and a new explanation layer is planned to help you inspect what was
built without opening a source file.

Together, the workflow and the gates let you delegate at full speed without
trusting the agent blindly.

## The gates

The gates are automated checks that fail a commit or a build. They catch three
things: new comments, code that is too tangled, and code that is risky and
untested.

| Gate | Language | Tool | Fails above |
|---|---|---|---|
| No new comments | Python, Rust, TypeScript, JavaScript, Swift, shell | `comment-debt` | the file's baseline |
| Cyclomatic complexity | Python, TypeScript, JavaScript, Swift | `cc-check`, SwiftLint | 8 |
| Cognitive complexity, function length | Rust | `cargo clippy` | 10, 25 lines |
| CRAP | Python, Swift, TypeScript, JavaScript | `crap` | 8 |

A project can tighten these limits, never loosen them.

- Why each limit sits where it does: [complexity
  standards](docs/adr/counting-complexity.md)
- Which gates cover which language:
  [languages-by-gates](docs/languages-by-gates.md)

**Comments.** Comments go stale. When the code changes, the comment stays and
quietly becomes wrong. Agents also copy the comments they find as permission to
write more. So a file's comment count can only go down. What a comment would
have said goes to a test, a named constant, a decision record or an issue, where
it fails loudly when it stops being true. The rule follows Lauren Tan's talk
"All Code Is Slop (Except Mine)".

**Cyclomatic complexity** counts the separate paths through a function. Agents
keep exact short-term memory, so they can handle more branching than a person.
The limit is 8, against the 5 that human-maintained code aims for. Rust uses
Clippy's cognitive complexity limit of 10 and a 25-line cap instead.

**CRAP** scores a function on how tangled it is and how little of it is tested.
The more tangled it gets, the more of it must be covered, and a function at the
limit of 8 needs full coverage. Both limits follow Robert C. Martin's interview
with Matt Pocock.

A project with old code can adopt the gates today. Setting up with
`/setup-standards` records the debt that exists in comments, complexity and CRAP
scores, and after that nothing it recorded can get worse. A check that cannot
tell whether a file passes fails and says why. It never guesses in the code's
favour. Full rules, flags and exit codes: [Gate reference](docs/gates.md).

## Get started

You need `git`, [uv](https://docs.astral.sh/uv/) and Claude Code. In your
project's folder:

1. Install the commands. The release tag pins the version, so nothing changes
   under you until you choose to move it.

   ```bash
   uv tool install --with-executables-from coverage "quality-gates[coverage] @ git+https://github.com/CapitalCantrip/quality-gates@v0.20.0"
   ```

2. Copy the skills into your project:

   ```bash
   qg-skills
   ```

3. Open a new Claude Code session and run `/setup-standards`. It sets up the
   gates, the record of existing debt, the hooks and the CI checks, says in
   plain words what it did, and commits.
4. Push your branch.

Do step 2 before step 3: a session loads skills when it starts.

Without a computer, Claude Code on the web and the mobile app work too: [setup
from a cloud session](docs/setup.md#from-a-cloud-session). Git alone is enough
for the commit hook and the gates. CI, the issue tracker and the planned route
for loosening a standard also need GitHub (local route:
[#150](https://github.com/CapitalCantrip/quality-gates/issues/150)).

**Updating.** Each release in [CHANGELOG.md](CHANGELOG.md) says what to do when
you bump the pin. In general: reinstall with the new tag, run `qg-skills` and
commit, run `/setup-standards` (on your computer, in a new session), then push.

## Where to look next

| If you want... | Go to |
|---|---|
| Every skill, agent and command | [Skills and commands](docs/skills.md) |
| Gate rules, flags and exit codes | [Gate reference](docs/gates.md) |
| `quality-gates.json`, `components.json`, `qg status`, `qg setup` | [Setup details](docs/setup.md) |
| What is decided now, and why | [Decisions compendium](docs/adr/README.md) |
| Cutting a release and keeping copied skills current | [Releasing](docs/releasing.md) |
| Contributing to this repo | [CLAUDE.md](CLAUDE.md), then `uv venv && uv pip install -e .` |

Where the ideas come from: comments as debt, Lauren Tan; the complexity ceiling
and CRAP, Robert C. Martin in his interview with Matt Pocock; the workflow
skills, Matt Pocock; attention to scaffolding, Carlos Kelkboom. Licences for
copied material are under Licence below.

## Licence

MIT, in [LICENSE](LICENSE). This package also carries MIT-licensed copies and
adapted versions of parts of [Matt Pocock's
skills](https://github.com/mattpocock/skills) and [Lauren Tan's
pstack](https://github.com/cursor/plugins/tree/main/pstack), each with its own
notice. `qg-skills` copies those notices alongside the skills.
