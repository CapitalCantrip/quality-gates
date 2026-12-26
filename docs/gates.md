# Gate reference

This page holds every rule, flag and exit code of the gates: `comment-debt`,
`cc-check` and `crap`, what they score, and how a repo with old debt adopts
them. The [README](../README.md#the-gates) has the short version.

## Standards

Agent-written code is held to these. A project may tighten them, never loosen
them. Why each number is what it is: [complexity
standards](adr/counting-complexity.md).

| Gate | Language | Tool | Fails above | Warns above |
|---|---|---|---|---|
| No new comments | Python, Rust, TypeScript, JavaScript, Swift, shell | `comment-debt` | the file's baseline | — |
| Cyclomatic complexity | Python | `cc-check` (radon) | 8 | — |
| Cyclomatic complexity | TypeScript, JavaScript | `cc-check --lang typescript` (lizard) | 8 | — |
| Cyclomatic complexity | Swift | SwiftLint, `ignores_case_statements: true` | 8 | 6 |
| Cognitive complexity | Rust | `cargo clippy` | 10 | — |
| Function length | Rust | `cargo clippy` | 25 lines | — |
| CRAP | Python, Swift, TypeScript, JavaScript | `crap` | 8 | 5 |

Human-maintained code targets CC 5.

Which gates score each language, and which components install for it:
[the languages-by-gates table](languages-by-gates.md).

## `comment-debt`: no new comments

Code carries no comments, docstrings or strings used as comments; bare pragmas
such as `# noqa` are exempt. A marker that switches off one of our own gates,
Python's `# pragma: no cover` and `# pragma: no branch`, Swift's
`// swiftlint:disable` in every form, TypeScript's `istanbul ignore`,
`c8 ignore` and `v8 ignore` comments, Rust's `#[allow(…)]` of
`clippy::cognitive_complexity` or `clippy::too_many_lines`, and lizard's
`#lizard forgive` in TypeScript, JavaScript and Swift, is a *silencer*: it is
not counted as a comment line, and the gate holds it in `silencer-baseline.json`
as a count per file that only shrinks (`comment-debt --update` records the ones
already there once). Comments drift from the code and agents copy them as
permission. Put the knowledge where it shows when it stops being true: a test,
a named constant, an ADR or an issue. Existing comments are debt, held in
`comment-debt.json` as a line count per file. The gate fails if a file gains a
comment, and also if it loses one without the baseline being lowered, so paid
debt is always recorded. It checks the
[files in scope](../src/quality_gates/skills/crap/references/files-in-scope.md),
untracked files included, less `settings.no-comments.exclude` in the choice
file. A file the gate cannot open, parse or decode as UTF-8 is `UNMEASURED`: the gate
names it and fails, and `--update` keeps any entry it has. What happens to the
baseline entries of a language left unchecked, or of a file that left the
scope, is in [the comment gate's files](../src/quality_gates/skills/no-comments/references/comment-gate-files.md). It checks Python only when `no-comments` is chosen there (with no choice
file, as before), and Rust, TypeScript, Swift or shell only when its
`no-comments-<language>` component is chosen (never with no choice file).
Shell files are those with a `.sh`, `.bash` or `.zsh` suffix, and files with
no suffix whose first line is a shell shebang. In every language each comment
counts, doc comments included, once per line; a comment marker inside a string
or other literal does not. In Rust that covers raw strings and char literals,
and a bare `// @generated` is exempt; with `rust-safety` switched on, a
`// SAFETY:` comment directly above `unsafe` does not count either
([recognised conventions](recognised-conventions.md)). An `#[allow(…)]` or
`#[expect(…)]` attribute, outer or inner and inside `cfg_attr` too, that names
`clippy::cognitive_complexity` (or its old name `clippy::cyclomatic_complexity`)
or `clippy::too_many_lines` switches off the Rust complexity gate, so it is a
silencer, read from the code and counted where the Rust comment row is chosen (a
lint name in a string or comment is not one, nor is `allow` of another lint, and
a comment on its line still counts). In TypeScript and
JavaScript, `//` inside a template literal (however deep its `${}` nests) or a
regex literal does not count, and bare `eslint-disable`/`eslint-enable`,
`@ts-expect-error`, `@ts-ignore` and `prettier-ignore` are exempt, while
`/// <reference … />` counts as a doc comment. A comment that opens with
`istanbul`, `c8` or `v8`, then `ignore` and one of `if`, `else`, `next`,
`file`, `start` or `stop` (`//`, `/* */` or `/** */`, any reason after it) is a
silencer, not a comment line; only the line its marker word sits on is, so the
reason lines of a multi-line marker stay comment lines, and one inside a string,
template or regex literal is neither. A marker outside a comment that a coverage
tool still reads, such as `'v8 ignore start'` in a string, hides code and is
not counted ([ADR-010 addendum](adr/archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-typescripts-istanbul-c8-and-v8-ignore-markers-are-silencers-236)).
A `//` or `/* */` comment that opens with `#lizard forgive` (lower case, any text
after it, white space or a line break before it) is a silencer in TypeScript,
JavaScript and Swift: lizard drops the next function that ends, so `cc-check`
and `crap` never score it. `#lizard forgive global`, `#lizard forgives(metric)`,
`/** */` and `///` forms drop nothing and stay comment lines
([ADR-010 addendum](adr/archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-lizards-lizard-forgive-marker-is-a-silencer-244)). In Swift
`// MARK:` counts, `\( )` interpolation is read as code, a bare
`swiftlint:enable` (any form) is exempt, and a `// swiftlint:disable` line
comment (plain, `:next`, `:this`, `:previous`, with or without rule names) is a
silencer, not a comment line; in a block or doc comment, which SwiftLint
ignores, it is an ordinary comment line. In shell a `#` counts only
where it starts a word, so `$#`, `${#x}`, quotes and heredoc bodies do not;
the shebang on line 1 and a bare `# shellcheck disable=` are exempt.
`comment-debt --report <language>` prints a language's comment debt, chosen or
not: the total, the count by kind (`line`, and `string` for a Python docstring
or bare string) and by area, the files with the most comment lines and the most
rationale lines, the areas with the most rationale lines, and last every file
with comment lines. It counts the
files choosing would record, leaving out what a hook or CI `--exclude` flag
leaves out. It and `--status` name any file they could not read, which the gate
would fail. `qg setup` prints the report of each comment language it offers,
without the list of every file, with the two ways to accept it, before it
asks. *Record as debt*: choosing the
language with `qg setup --go --choose <id>` records its comments in the same
step, in place of any older entries for that language. *Clean first*: the
builder picks a scope to pay down now, and once it no longer shows in the
report the same `--choose` records the rest; the `no-comments` skill's
*Clean first* section has the steps. Either way the gate never
checks a language whose comments are unrecorded. `rust-safety` is off until
the project adds it to `settings.no-comments.conventions` in
`quality-gates.json`; no flag sets it, so `/setup-standards` asks, writes the
file with `qg setup --go`, adds the convention, then chooses Rust, and those
`// SAFETY:` comments are not recorded. `qg explain no-comments` says all
this in plain words.
`--exclude` is removed: it exits non-zero and says to run
`/setup-standards`.
([ADR-010](adr/archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-10-a-component-per-comment-language-and-a-choice-about-existing-debt)).

## `cc-check`: cyclomatic complexity

Counts the independent paths through each Python function: one, plus one for each
`if`, loop, `except`, boolean operator and comprehension clause. It is fast enough
to run after each function is written. It counts with radon, the same counter
CRAP uses, so the two numbers agree. ruff's C901 skips boolean operators and
comprehensions and can score the same function several points lower; don't use
it as the gate. Takes any number of files and directories in one run:
`cc-check src tests`. `--lang typescript` counts `.ts`, `.tsx`, `.js`, `.jsx`,
`.cjs` and `.mjs` with lizard instead. With `--baseline FILE` it fails only on
functions that are new or worse than the baseline; see
[Adopting the ratchet](#adopting-the-ratchet).
A Python file it cannot open, parse or decode as UTF-8 is `UNMEASURED`: the gate
names it and fails, as `comment-debt` and `crap` do. So is a TypeScript or
JavaScript file holding a comment that contains `GENERATED CODE`, where lizard
stops reading: the gate names the file and the line, fails, and still scores the
functions before the comment; move generated files out of the scan with
`exclude` (an entry there grows the tolerated list: ask the builder for the
`tolerated-growth` label), or delete the comment. lizard drops the next
function that ends after a `// #lizard forgive` comment, so the gate never scores
it; with `no-comments-typescript` chosen (otherwise uncounted, #252) `comment-debt`
counts that comment as a silencer,
held in `silencer-baseline.json`, so add none to make the gate pass.

## `crap`: complexity weighted by missing tests

```
CRAP = CC² × (1 − coverage)³ + CC
```

Complex code is acceptable in proportion to how well it is tested. Fully covered,
a function scores its CC; uncovered, CC² + CC. Coverage needed to pass at 8:

| CC | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|
| Coverage | 0% | 18% | 37% | 51% | 62% | 73% | 100% |

It runs once per ticket, after the functions are written and their tests exist.
Python coverage comes from `coverage json`. Swift coverage comes from an Xcode
`.xcresult` bundle (`--xcresult`) or, in a SwiftPM package, from the llvm-cov
export JSON that `swift test --enable-code-coverage` writes, passed as
`--llvm-cov-json "$(swift test --show-codecov-path)"`; that needs no Xcode and
runs on Linux. Both Swift reports record absolute paths and only an exact
resolved path matches, so measure coverage and run `crap` in the same checkout
(ADR-001's addenda "SwiftPM coverage (v0.8.0)" and "xccov matches exact paths
(v0.8.2)"). TypeScript and JavaScript coverage comes
from Istanbul's `coverage-final.json` (`--istanbul-json`), which Vitest and Jest
write. Functions that share a start line are matched to their Istanbul entries
by the [shared start line rule](../src/quality_gates/skills/crap/references/shared-start-line.md). Without
coverage (`--no-coverage`) every function at CC 3 or above fails, so that mode
ranks functions by risk and is never read as pass/fail. `crap` takes
`--baseline FILE` too, and refuses it without coverage (exit 2). A
coverage flag given an empty path exits 2, so a path command that fails inside
`$(...)` fails the build instead of passing as a worst-case ranking.
A coverage report of the wrong shape (a list where an object belongs, an xccov
`path` or `name` that is not text) exits 2 too.
When the report has no usable figure for a function, `crap` grades it `UNMEASURED`: no
CRAP score (`—` in the table, `"crap": null` in `--json`), a failing gate,
and the summary names its file. `--baseline --update` records none and keeps
any entry it already has, so a coverage outage can neither add debt nor drop it
(ADR-001's addendum "unmeasured functions (v0.12.0)").
A Python file `crap` cannot open, parse or decode as UTF-8 is `UNMEASURED` as
well: named, failing, and listed under `"unmeasured"` in `--json`; so is a
TypeScript, JavaScript or Swift file holding a `GENERATED CODE` comment, where
lizard stops reading (`cc-check` above explains it; `cc-check` does not read
Swift, so `crap --lang swift` is the Swift gate that names it). A function
behind `#lizard forgive` is not scored for TypeScript, JavaScript or Swift;
with `no-comments-typescript` or `no-comments-swift` chosen (otherwise uncounted,
#252) `comment-debt` counts the marker as a silencer.
When a report is given and none of the scored functions gets a figure from it,
`crap` prints one line to stderr saying so (ADR-001's addendum "Coverage
readers fail loudly").
`crap` warns when the coverage file is older than the newest source file the
scan read, and `--strict-freshness` makes that exit 2; files under a skipped
folder and files of another language do not count (ADR-001's addendum "the
freshness check reads the scan's files (v0.9.0)").

## What both gates score

Both gates take their functions from one scan, so they always list the same
functions under the same names. A function, method, closure or method of a
nested class is scored on its own; a class is not. A Swift closure is the
exception: its branches count in the function that holds it, and its untested
lines do not lower that function's coverage (#53). Both look only at the
[files in scope](../src/quality_gates/skills/crap/references/files-in-scope.md): the files git would commit, so the
project's own `.gitignore` leaves out generated and installed folders, less the
`exclude` entries in `quality-gates.json` (test fixtures by default). Each file
is scored once, and a symlinked folder is scanned once, by the
[symlink rule](../src/quality_gates/skills/crap/references/symlinked-folders.md). The git repo is the one that
holds the first path given, so `crap --lang python ~/other-repo/src` follows
that repo's `.gitignore` and choice file wherever it runs; a path in no repo
falls back to the repo the command runs in. A path you name that git ignores
is still not scored, and the gate says so in one line on stderr, such as
`Skipped gen/b.py: git ignores it, ...`. Outside any git repo, both stop
with exit 2 and say so. They also stop with exit 2 when `quality-gates.json` is
malformed or cannot be read, with one line naming the problem, such as `cc-check`'s
`ERROR: quality-gates.json: missing field 'languages'`. When it holds a
baseline's text because it is the same file as that baseline, through a link or
a hard link, the line also names the baseline and says to delete both and
restore both from the last commit where they were separate files.

A Python function's line range runs from its `def` line to the end of its last
statement, taken from the syntax tree, so a function whose body ends in a nested
`def` or `class` is measured, and `crap` reads its coverage, over the whole body
(ADR-001's addendum "Python end lines from the AST (v0.9.0)"). CC is still radon's.

## How they fit together

CC is the hard ceiling, checked function by function. CRAP is the sliding scale
below it, checked per ticket: the closer a function is to the ceiling, the more
tests it needs. Because both count CC the same way, they meet at the top: a CC 8
function passes only when fully covered. `comment-debt` is independent and runs
on every commit.

## Adopting the ratchet

A repo with existing debt cannot put `cc-check` or `crap` in CI as plain
pass/fail: every old function over the limit fails the build. `--baseline FILE`
turns either gate into a ratchet, the way `comment-debt` works:

```bash
cc-check src --baseline cc-baseline.json --update      # record today's debt once
cc-check src --baseline cc-baseline.json               # the check CI runs
```

The baseline maps each function to its score, and holds only functions over
the threshold. Each function is named so a baseline can tell it apart from every
other, the same on every machine and in CI. The details are in the
[naming rule](../src/quality_gates/skills/crap/references/function-names.md), the
[repeated-names rule](../src/quality_gates/skills/crap/references/repeated-names.md), the
[baseline key rule](../src/quality_gates/skills/crap/references/baseline-keys.md) and, for Swift initialisers and
`private(set)`, [how lizard reads Swift](../src/quality_gates/skills/crap/references/swift-reading.md).

- A function over the threshold that is not in the baseline fails. A renamed or
  moved function counts as new. So does a `name#2` entry whose number shifted because
  a function of the same name was added above it in the file.
- A baselined function whose score rose fails.
- A baselined function whose score fell, or that dropped to the threshold or
  below, also fails until `--update` records it, so paid debt cannot come back.
- `--update` only lowers scores and removes entries. It never raises a score or
  adds a function; it exits 1 and writes nothing if the tree has either.
- Without the baseline file, the check exits 2; `--update` creates it from the
  current tree, unless the default branch has it committed: then restore it.
- `--rerecord` records the measured entries afresh from the tree, keeping
  unmeasured ones; an unreadable baseline must be deleted first. Use it when
  a release's CHANGELOG says to re-record; the pull request
  then needs the builder's `tolerated-growth` label.

Commit the baseline, then add a test that calls the gate's `main` with it so CI
enforces it:

```python
def test_no_function_is_more_complex_than_the_baseline_allows(self):
    with self.assertRaises(SystemExit) as stop:
        quality_check.main(["src", "--baseline", "cc-baseline.json"])
    self.assertEqual(stop.exception.code, 0)
```

`crap.main([...])` takes the same flags, with a coverage source.

## The languages-by-gates table

[docs/languages-by-gates.md](languages-by-gates.md) is generated from the
language registry and each gate's language table. After changing either, run
`.venv/bin/python -m quality_gates.languages_table`; a test fails while the
table is out of date, and `--check` reports the drift without writing. It exits
1 on drift, 2 when asked to write outside the quality-gates checkout, and 3
when `components.json` is missing or malformed.
