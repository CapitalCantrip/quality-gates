---
status: accepted
date: 2026-11-01
---

# ADR-010: Admission of outside sources, and the comment gate's new languages

## Context

ADR-005 § Outside material admits an outside tool, skill or reference only with
an open licence that allows adapting it, an author with real practice behind
it, upkeep or stability, and no conflict with an accepted ADR, recorded in the
origin manifest. It left open how each test is judged and recorded, and what
"pinned version" means for each kind of dependency. The manifest now exists
(`components.json` with `upstream.json`, quality-gates#104) and already says
whether each part is ours, copied from an upstream, or a dependency; it records
no licence and no judgement. The secret, dependency and mutation gates and the
TypeScript part of the swallowed-error gate wait on this (ADR-006).

ADR-006 grows `comment-debt` from Python to Rust, TypeScript, Swift and shell
(#3), with one shared code reader generalised from LocalBar's
`scripts/check-no-comments`, which the swallowed-error and escape-hatch gates
reuse. Decided on #3 (2026-10-31): extend `comment-debt` rather than add a
command; documentation comments count in every language; bare tool pragmas stay
exempt; a repo's own documented exceptions are declared by the project, not
built in.

Both questions share one idea: nothing comes in, whether an outside source or
an allowed comment form, without a written case that a reviewer can check. The
builder settled them together in a grilling session on 2026-11-01
(quality-gates#114, #3).

## Decision

### Admitting an outside source

Amended by: [Addendum 2026-11-26: counting tools are pinned exactly (#198)](#addendum-2026-11-26-counting-tools-are-pinned-exactly-198)

**Licence.** Material copied in needs a permissive licence (MIT, Apache-2.0,
BSD, ISC), because adapting it ships it under ours. A dependency, which runs as
a separate tool and is never copied, may have any OSI-approved licence.

**The record.** Each outside source is recorded once in the manifest with its
licence, one sentence on its author's practice, and either the date of its last
release or a "stable" verdict with its reason. A test fails when a source lacks
any of them. A source with no admission does not ship.

**Upkeep.** The monthly upstream workflow also flags a source with no release
in 12 months, unless its record says stable.

**Pinning, by kind.**

| Kind | Pinned as |
|---|---|
| A tool this repo downloads, such as gitleaks or osv-scanner | an exact version, verified against its published checksum |
| A Python package this package installs, such as radon or lizard | a minimum version, with the version CI tested recorded beside it |
| A tool setup installs into the consumer's project, such as mutmut, StrykerJS or typescript-eslint | an exact version written by setup and moved by a pin bump |

An exact pin on a package this package installs would clash with the
consumer's own installs.

**Conflict with an accepted ADR.** A conflict in text we copy is resolved by an
entry in `docs/upstream-adaptations.md`. A dependency whose behaviour conflicts
needs a new ADR or stays out.

**Sources already in use** (radon, lizard, `mattpocock/skills`,
`cursor/plugins`, pstack) are admitted with full records in the change that
builds this. Tools used only by this repo's tests (ruff, ESLint, SwiftLint in
the calibration test) get a licence check and a "test only" mark, since they
never reach a consumer.

### The comment gate in more languages

Amended by: [Addendum 2026-11-10: a component per comment language, and a choice about existing debt](#addendum-2026-11-10-a-component-per-comment-language-and-a-choice-about-existing-debt), [Addendum 2026-11-23: where `SAFETY:` applies, which pragmas are bare, and triple-slash references](#addendum-2026-11-23-where-safety-applies-which-pragmas-are-bare-and-triple-slash-references), [Addendum 2026-11-26: silencers, a second kind of finding](#addendum-2026-11-26-silencers-a-second-kind-of-finding), [Addendum 2026-11-26: Swift's `swiftlint:disable` is a silencer (#235)](#addendum-2026-11-26-swifts-swiftlintdisable-is-a-silencer-235), [Addendum 2026-11-26: TypeScript's `istanbul`, `c8` and `v8 ignore` markers are silencers (#236)](#addendum-2026-11-26-typescripts-istanbul-c8-and-v8-ignore-markers-are-silencers-236), [Addendum 2026-11-26: Rust's complexity `allow` attributes are silencers (#237)](#addendum-2026-11-26-rusts-complexity-allow-attributes-are-silencers-237), [Addendum 2026-11-26: lizard's `#lizard forgive` marker is a silencer (#244)](#addendum-2026-11-26-lizards-lizard-forgive-marker-is-a-silencer-244)

**Languages.** Rust, TypeScript (including `.tsx`, `.js`, `.jsx`, `.mjs` and
`.cjs`), Swift and shell join Python. Shell becomes a language in the choice
file (ADR-007): setup proposes it when the repo tracks `.sh`, `.bash` or `.zsh`
files, or files whose first line is a shell shebang.

**What counts.** Every comment, documentation comments included. A comment
over several lines counts once per line, as in Python. Swift's `// MARK:`
counts; an extension or a separate file does its job. Strings used as comments
count in Python only. Bare tool pragmas stay exempt, such as
`eslint-disable`, `@ts-expect-error`, `swiftlint:disable` and
`shellcheck disable=`; the escape-hatch gate counts the warning silencers among
them (ADR-006).

**The code reader.** Python keeps its own reader. The other languages share
one, which returns each comment with its kind, text and lines, and a copy of
the code with strings and comments blanked out, line numbers kept. The
swallowed-error and escape-hatch gates search that copy.

**One baseline,** `comment-debt.json`, for every language.

**On a pin bump,** each new language a project uses is offered by the next
`/setup-standards` run, as a component a release adds (ADR-007 § Pin bumps).
Accepting it records the comments already there as debt (ADR-006), paid down
through #42; only new comments fail.

**Exclusions move to the choice file,** so the hook, CI and `qg status` read
one list. `--exclude` is removed; setup moves a project's existing flags into
the choice file.

### Recognised conventions

Amended by: [Addendum 2026-11-23: where `SAFETY:` applies, which pragmas are bare, and triple-slash references](#addendum-2026-11-23-where-safety-applies-which-pragmas-are-bare-and-triple-slash-references)

A **recognised convention** is a comment form a language's own community
requires, which a project may switch on in its choice file as an ordinary
choice: off by default, listed by `qg status` among the project's choices, and
not a warning. Any other comment form a project wants is a loosening
(ADR-009).

Each one is recorded in `docs/recognised-conventions.md` with its full case:
what it is for, the arguments for and against, its impact on a project, its
sources, and the exact form the gate allows. A test fails when the gate allows
a form the file does not record, or the file records one the gate does not
allow.

The bar is set here once. Adding a convention is a pull request that adds its
case to the file and the form to the gate, reviewed against this bar and
released with a CHANGELOG line; it needs no addendum here.

The first is Rust's `// SAFETY:` directly above an `unsafe` block or
`unsafe impl`. The case is in the file.

### Release order

#3 ships in a release of its own, ahead of the other gates in ADR-006, but now
after the choice file (#137), which holds its exclusions, its conventions and
the shell language. #114's build ships before the first gate that needs an
outside tool.

## Consequences

- ADR-006's "every gate except #3" no longer frees #3 from component install:
  it waits on #137, though not on the runner or the explainers.
- Projects that pass `--exclude` break on the bump until setup has moved the
  flags; the CHANGELOG entry says so.
- A Rust project with `unsafe` code switches `SAFETY:` on once and sees no
  warning for it.
- Every outside source costs a short written record, and an old one is flagged
  each month until renewed or marked stable.
- The manifest's format version changes when it gains admission records; tools
  that read it are told in the CHANGELOG.

## Rejected

Amended by: [Addendum 2026-11-26: counting tools are pinned exactly (#198)](#addendum-2026-11-26-counting-tools-are-pinned-exactly-198)

- **Every allowed comment form as a loosening.** A Rust project with `unsafe`
  code would carry a permanent warning for what its community requires, and the
  builder would learn to ignore warnings.
- **Exclusions as hook and CI flags.** The two lists drift apart.
- **Shell always checked, outside the choice file.** The choice file would stop
  being the source of truth for languages.
- **New languages switched on by the bump.** A project that missed the
  record-the-debt step would have every commit blocked, which an agent routes
  around.
- **Permissive licences only, for dependencies too.** It would shut out a
  copyleft tool that never touches a project's code.
- **Exact pins for every dependency.** It breaks consumers' installs.
- **The admission judgement noted only in the pull request.** Tools cannot read
  it, and it is lost after the merge.
- **Each convention's case inside this ADR.** Each addition would need an
  addendum, and the case would sit in two places.
- **A separate ADR for each issue.** One rule, a written case before anything
  comes in, would be split in two.

## Addendum 2026-11-10: a component per comment language, and a choice about existing debt

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages)

The builder decided this on #3 (2026-11-10), when the brief was re-checked
against `main` after the choice file (#137) and the shared ratchet (#178) landed.

**Each new comment language is its own component.** `no-comments-rust`,
`no-comments-typescript`, `no-comments-swift` and `no-comments-shell` are
offered, chosen or declined like any other component, as a release adds them
(ADR-007 § Pin bumps). `no-comments` stays Python's, so its id does not change.
A language is checked only when its component is chosen in the choice file.
Python follows the same rule: it is checked only when `no-comments` is chosen,
and a project with no choice file is checked as before.

**Existing comments are the builder's choice, made after seeing them.** This
replaces "accepting it records the comments already there as debt". Before the
builder chooses, setup shows that language's debt report, computed by the
gate's own finder:

- the total, and the count by kind (line, block, doc) and by area;
- the top culprits: the files and folders with the most comment lines, and
  those with the most rationale lines (workaround, for now, TODO and the like).

The builder then chooses one of two:

- **Record as debt.** Every existing comment of that language goes into
  `comment-debt.json`; only new ones fail.
- **Clean first.** The builder picks a scope from the report (an area, a file
  or a kind), and may ask for an issue for the rest. The scope is paid down,
  whatever remains is recorded as debt, and the language is switched on once
  the paydown is done.

The gate never switches a language on with its comments unrecorded, so the
reason for rejecting "new languages switched on by the bump" stands.

**The comment gate checks the files in scope.** It takes them from the project
module, as `cc-check` and `crap` do (*What gets scored*): the files git would
commit, less the choice file's `exclude` and, without a choice file, the
default fixture folders. `settings.no-comments.exclude` applies on top and
matches whole path segments (ADR-001 addendum 2026-11-01), so `build` skips
`build/` and never `buildscripts/`. An untracked file that git would commit is
checked; before, only tracked files were. A file the gate cannot read, an
one it may not open, an unfinished one that does not parse or one that is
not UTF-8, is unmeasured, as
in the CRAP gate (ADR-001 addendum 2026-10-25): the gate names it and fails,
and the baseline keeps any entry it has and records none for it. Entries for
a language the gate does not check are not judged and `--update` keeps them,
so declining a language, or a choice file that does not choose `no-comments`,
never empties its recorded debt.

**`--exclude` is refused.** `comment-debt --exclude x` exits non-zero with a
message that says to run `/setup-standards`, which moves the prefixes into
`settings.no-comments.exclude`. A hook or CI line that still passes the flag
fails until setup has moved it.

**Left to a later build.** The one common baseline format and the gate flags
other than `--exclude` wait for the runner (#138): `comment-debt.json` stays a
per-file count, and `--update`, `--status` and `--baseline` stay. The shared
code reader is a module of its own, `code_reader` (#210 puts it in place);
the swallowed-error and escape-hatch gates (#132, #133) reuse it.

Rejected:

- **One component for all four languages.** A project that wants Rust but not
  Swift would take both, or neither.
- **Recording existing debt with no choice.** The builder would not see what
  the gate swallowed, and could not choose to pay a folder down first.
- **Cleaning first with the gate already on.** Every commit would fail until
  the paydown finished, which an agent routes around.
- **Counting only tracked files.** A new file could carry comments until its
  first commit, unlike every other gate.

## Addendum 2026-11-23: where `SAFETY:` applies, which pragmas are bare, and triple-slash references

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages), [Recognised conventions](#recognised-conventions)

Settled in review of the Rust, TypeScript, Swift and shell readers (#186,
#187, PR #219).

**The `unsafe` block under a `// SAFETY:` run may sit anywhere on the next
line,** as in `let ev = unsafe { event.as_ref() };`. Rust code takes the
result of an `unsafe` block in an assignment as often as it opens one on a
line of its own, and the reasoning belongs to that block either way.
`unsafe impl` still starts its line. `docs/recognised-conventions.md` gives
the form.

**These comments are bare tool pragmas, and exempt:** Rust's
`// @generated`; TypeScript's `eslint-disable`, `eslint-disable-line`,
`eslint-disable-next-line` and `eslint-enable`, each with or without rule
names, `@ts-expect-error`, `@ts-ignore` and `prettier-ignore`; Swift's
`swiftlint:enable`, with or without `:next`, `:this` or `:previous` and rule
names (its `swiftlint:disable` became a silencer, [addendum 2026-11-26,
Swift](#addendum-2026-11-26-swifts-swiftlintdisable-is-a-silencer-235)); shell's `# shellcheck disable=` with its
codes. A tool reads each of them and none can move into a name or a test; an
`enable` only closes what a `disable` opened. Any of them followed by prose
counts.

**`/// <reference … />` in TypeScript counts, as a doc comment.** An
`import` or the `types` list in `tsconfig.json` does its job, so it is not
a pragma a project has to keep; the report files it under kind `doc`
because it describes the file to the compiler.

## Addendum 2026-11-26: silencers, a second kind of finding

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages)

Amended by: [Addendum 2026-11-29: a Python silencer counts where coverage.py honours it, and a comment beside it still counts (#271)](#addendum-2026-11-29-a-python-silencer-counts-where-coveragepy-honours-it-and-a-comment-beside-it-still-counts-271)

Settled at the 3a ticket cut (#195, plan #232) after the review of 2026-11-25
showed a function at CC 8 with six untested branches under `# pragma: no cover`
passing `crap`: the pragma took those lines out of the coverage report and the
comment gate exempted the pragma as a bare tool pragma.

**A silencer is an in-code marker that switches off one of quality-gates' own
gates.** `comment-debt` finds it at a file and line, as a finding of kind
`silencer` beside the comment lines. Silencers are not comment debt: a line
that holds a silencer is not also counted as a comment line, whatever prose
follows it. A tool still reads it, so prose does not take it out of the kind.

**The readers live in the comment gate's per-language table,** one per
language beside its comment syntax, and not in the language registry
(ADR-011 § 2). A reader is a function given the language's reading and the
source, and returns the lines that hold a silencer, so a language can look
at its comments or, as Rust's will, at the code with strings and comments
blanked out. Python's reads the physical source lines, as coverage.py matches
them: `# pragma: no cover` and `# pragma: no branch` are silencers wherever
they sit on a line, a string or a docstring included, since coverage.py
excludes that line all the same. The match is the word `pragma` after a `#`,
with or without the colon and spaces, in either case, then `no` and `cover`
or `branch`, with anything after. `# noqa`, `# type: ignore` and
`# fmt: on|off|skip` stay bare pragmas and exempt: they switch off no gate of
ours. Another tool's pragma,
such as `# pragma: no mutate`, is an ordinary comment line. The gate reads no
coverage configuration, so a project's own `exclude_lines` patterns are not
silencers.

**Silencers have their own baseline,** `silencer-baseline.json` at the repo
root under that fixed name, a count per file that only shrinks. It goes
through the same ratchet as every baseline: `new` and `worse` fail, a lower
count is `PAID` until `--update`, and a file that cannot be read is unmeasured
and keeps its entry. `--update` records every silencer when the file does not
exist yet, and only lowers it after that. A missing silencer baseline stops
the check with exit 2, as a missing `comment-debt.json` does. `--baseline`
moves the comment baseline only. The check reads the silencer baseline before
it judges or writes the comment baseline, so a broken one stops the run with
exit 2 and nothing written. `qg setup` records both baselines when it switches
a comment language on; when `silencer-baseline.json` does not exist yet it
records the silencers of every chosen comment language, not only the new
one, so `comment-debt` passes straight after. The silencer baseline is part of the tolerated
list (GLOSSARY); #192's `tolerated` module counts its growth (ADR-011 addendum
2026-11-25).

**Other languages follow in their own tickets:** TypeScript's `istanbul ignore`,
`c8 ignore` and `v8 ignore` (#236), Swift's `swiftlint:disable` in every form
(#235) and Rust's `#[allow(clippy::cognitive_complexity)]` and
`#[allow(clippy::too_many_lines)]`, which are code and not comments (#237).
Until each lands, its row matches nothing.

### Rejected

- **Keeping the pragma exempt but recording it in `comment-debt.json`.** Debt
  and silencers answer different questions: debt is paid by deleting a
  comment, a silencer by testing the code it hides.
- **Finding silencers only in the comment list.** coverage.py matches the raw
  line, so a pragma in a string or a docstring hides code from `crap` just as
  a comment does.
- **Counting only a bare `# pragma: no cover`.** coverage.py honours the
  pragma with prose after it, so a counted-only-when-bare rule lets a reason
  hide the silencer.

## Addendum 2026-11-26: Swift's `swiftlint:disable` is a silencer (#235)

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages)

Settled at the 3a ticket cut (#235, plan #232); it is the Swift row the silencers
addendum left to its own ticket, and with Rust's (#237) it closes #204.
`swiftlint:disable` switches off SwiftLint's `cyclomatic_complexity`, the Swift
complexity gate, and until now the comment gate exempted it as a bare tool pragma, so
adding one was how a failing function got to pass.

**Every `swiftlint:disable` is a silencer, and no longer a bare pragma.** The
forms are plain, `:next`, `:this` and `:previous`, with or without rule names and
whatever rule they name: the literal reading. A list of complexity rule names
would have to guess which names SwiftLint ties to complexity, and one miss lets
a failing function pass. The match is the word `swiftlint:disable` in a `//`
line comment, with anything after it. A block comment (`/* … */`) or a doc
comment (`///`, `/** … */`) is not read: SwiftLint 0.65.1 does not honour a
disable there, so it hides nothing and stays an ordinary comment line. A
silencer is not also a comment line, so a disable that carries prose is a
silencer and not comment debt. The reader looks only at comments, so a
`swiftlint:disable` inside a string literal is neither a silencer nor debt.

**`swiftlint:enable` stays a bare tool pragma, exempt,** in its plain, `:next`,
`:this` and `:previous` forms, with or without rule names. It only closes what
a `disable` opened and switches nothing off. Prose after it counts as before.

**The silencers are read only when `no-comments-swift` is chosen,** as the
comment gate reads nothing else of a language. Without it the disable lines go
uncounted.

**The silencer baseline holds the Swift ones** exactly as it holds Python's:
count per file, only shrinking, `--update` recording them when the file does
not exist yet. A consumer who records existing debt with a disable line (the
setup step for Swift) runs `comment-debt`. That step comes after `qg setup` has
written `silencer-baseline.json`, and `--update` records a silencer only when
the file does not exist, so where the default branch holds none the step
deletes the file and runs `--update`; otherwise it runs `--rerecord`, which
records the comment baseline afresh too and needs the builder's
`tolerated-growth` label. `/setup-standards` says so and `/cc-swift` points
there.

## Addendum 2026-11-26: Rust's complexity `allow` attributes are silencers (#237)

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages)

Settled at the 3a ticket cut (#237, plan #232); it is the Rust row the silencers
addendum left to its own ticket, and with Swift's (#235) it closes #204.
`#[allow(clippy::cognitive_complexity)]` and `#[allow(clippy::too_many_lines)]`
switch off the two lints `cc-rust` denies, and nothing counted them, so adding
one was how a failing function got to pass. Unlike Python's pragma and Swift's
disable line, they are code, not comments.

**An attribute that switches off either lint is a silencer.** The row reads the
code text the comment reader already separates from comments and strings
(`reading.blanked`), finds each attribute (`#[…]` outer, `#![…]` inner, with or
without space between `#`, `!` and `[`), and counts it when an `allow(…)` or
`expect(…)` inside it names `clippy::cognitive_complexity` (or its old name
`clippy::cyclomatic_complexity`, which clippy 0.1.98 applies to the same lint
with only a rename warning) or `clippy::too_many_lines`, alone or in a longer
list, with a trailing comma or a `reason = "…"`, spaced around `::` or not. The
`allow` or `expect` must be the attribute itself or an argument of `cfg_attr`
after its condition, nested `cfg_attr` included: `#[my_macro(allow(…))]` is not
a silencer, as another macro decides what its argument means. An attribute with
no closing bracket is read to the end of the file as one attribute, so it
cannot count the attributes after it a second time. It is found at the line of the
attribute's `#`, so one split over several lines is at its first line. One
attribute naming both lints is one silencer; two attributes on one line are two.
A lint name in a string, a raw string, a comment (nested block comments
included) or the string argument of another attribute is not a silencer, because
those are blanked before the reader looks. `#[allow(…)]` for any other lint, and
`deny` and `forbid` of these two (what `cc-rust setup` writes), are not.
`#[warn(…)]` of these two is not counted either, but it is not harmless: see *Not
counted, and known*.

**A Rust silencer is code, so a comment on its line still counts.** Python's
pragma and Swift's disable are comments, and the silencer swallows the comment
line it sits in. Rust's attribute is not a comment, so
`#[allow(clippy::too_many_lines)] // TODO` is one silencer and one comment line,
held in `silencer-baseline.json` and `comment-debt.json` each. The language row
says which kind its silencer is (`comment_borne`).

**`expect` counts, and so does `cfg_attr`.** `#[expect(…)]` (stable from Rust
1.81) is an `allow` that also warns when the lint would not have fired. It
switches the lint off, and clippy 0.1.98 (rustc 1.98.1) reported nothing for a
function over the limit under it, so it hides a failing function as `allow`
does. `#[cfg_attr(condition, allow(…))]` counts whatever the condition, because
the gate does not evaluate `cfg`: a condition that is off today is on in another
build, and clippy 0.1.98 honoured the always-true form.

**Not counted, and known.** The lint names are read literally, as #237 asks.
Under the in-source `#![deny(…)]` that `cc-rust setup` writes, clippy 0.1.98 also
stops reporting `too_many_lines` under `#[allow(clippy::pedantic)]` and
`cognitive_complexity` under `#[allow(clippy::restriction)]`, and
`cognitive_complexity` under a per-function `#[clippy::cognitive_complexity =
"99"]` or a raised threshold in `clippy.toml`. None of them is a silencer yet.
`#[allow(clippy::all)]`, `clippy::complexity`, `clippy::nursery` and
`clippy::style` stop neither lint, and neither does `#[allow(warnings)]`. A
`[lints.clippy]` allow in `Cargo.toml` does nothing against the deny attributes;
it matters only to a project without them.

`#[warn(clippy::cognitive_complexity)]` and `#[warn(clippy::too_many_lines)]`,
also inside `cfg_attr`, are not counted and also switch the gate off: they
downgrade the crate's `deny` to a warning, and the CI step `/setup-standards`
asks for is plain `cargo clippy --all-targets`, with no `-D warnings`. A real run
(clippy 0.1.98, `clippy.toml` threshold 3, `#![deny(clippy::cognitive_complexity)]`)
printed `warning: the function has a cognitive complexity of (8/3)` and exited 0
with the attribute above the function; without it, `error: the function has a
cognitive complexity of (8/3)` and exit 101. The two ways to close it, counting
`warn` as a silencer or adding `-D warnings` to the setup step, change what the
gate covers and wait for the builder (#255).

**The silencers are read only when `no-comments-rust` is chosen,** as the
comment gate reads nothing else of a language. A Rust consumer with `cc-rust`
and without the Rust comment row can still add an allow uncounted. Widening
the scope to any chosen gate a silencer switches off is #252's decision, shared
with Swift, and not made here.

**The silencer baseline holds the Rust ones** exactly as it holds Python's and
Swift's: count per file, only shrinking, `--update` recording them when the file
does not exist yet. A consumer who records existing debt with an allow attribute
(the setup step for Rust) runs `comment-debt` after adding them. `qg setup`
writes `silencer-baseline.json` before those attributes exist, and `--update`
records a silencer only when the file does not exist, so where the default branch
holds none the step deletes the file and runs `--update`; otherwise it runs
`--rerecord`, which records the comment baseline afresh too and needs the
builder's `tolerated-growth` label. `/setup-standards` says so and `/cc-rust`
points there.

## Addendum 2026-11-26: counting tools are pinned exactly (#198)

Amends: [Admitting an outside source](#admitting-an-outside-source), [Rejected](#rejected)

Amended by: [Addendum 2026-11-29: coverage.py is pinned exactly (#266)](#addendum-2026-11-29-coveragepy-is-pinned-exactly-266)

Settled in the build plan (#232, 2026-11-25) and written up in #198. It closes
#173 and #123.

**Before this,** a Python package this package installs carried a minimum
version, with the version CI tested recorded beside it, and the *Rejected* list
turned down exact pins because they "break consumers' installs". The minimum
left the date of the install to choose which lizard counted. lizard 1.25.0 split
TypeScript functions that 1.24.x had merged, so a consumer's baseline failed on
an unchanged tag the day an install resolved the new release (#173).

**Now, a counting tool is pinned to an exact version.** radon 6.0.1 and lizard
1.26.1 are the only two entries of `dependencies`, and both count code, so
`pyproject.toml` asks for `radon==6.0.1` and `lizard==1.26.1`. The admission
record's `minimum_version` and `tested_version` both name that same version, and
a test fails when the requirement is not `==`, or when either field disagrees
with it. The test holds every entry of `dependencies` to this rule, so a package
that counts nothing needs the rule and the test changed first. The optional
`coverage` extra (`coverage>=7.10`) is not in `dependencies`, so the rule does
not hold it.

**Moving a counting tool is a release.** The change that moves it:

- reads the tool's changelog for counting changes, and runs the full suite
  against the new version;
- records every counting change in ADR-001, and moves the admission record and
  `pyproject.toml` together;
- sets `LAST_SEEN` in `.github/workflows/lizard.yml`, for lizard;
- says in its CHANGELOG entry what a consumer re-keys after bumping the pin.

**radon is pinned at 6.0.1,** the version CI tests today: the workflows run
`pip install -e .`, which took the newest radon the old floor of 6 allowed, and
6.0.1 is the latest on PyPI and the admission record's `tested_version`. Pinning
it changes no score.

**Why the *Rejected* reason no longer holds for these two.** A consumer who
installs quality-gates with `uv tool install` gets its own environment, so the
pins touch nothing else. A project that adds quality-gates to its dev
dependencies can see a resolver conflict if its own requirements need another
radon or lizard; it then moves its own requirement or installs with
`uv tool install`. That cost is smaller than a score that changes with the day
of the install. Every other kind in the pinning table is unchanged.

## Addendum 2026-11-26: TypeScript's `istanbul`, `c8` and `v8 ignore` markers are silencers (#236)

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages)

Settled at the 3a ticket cut (#236, plan #232); it is the TypeScript row the
silencers addendum left to its own ticket. `/* istanbul ignore next */` and its
`c8` and `v8` forms take lines and branches out of the coverage report, and
`crap --lang typescript` reads that report, so a function over the limit passes
with its untested branches hidden. Until now each marker counted as one comment
line like any comment.

**What the tools honour,** run on 2026-11-26 against real reports, as #235 did
for SwiftLint. Each form was measured by whether the uncovered lines or branches
of the marked code left the Istanbul JSON.

| Tool (versions run) | Reads |
|---|---|
| `istanbul-lib-instrument` 6.0.3 (nyc, babel-plugin-istanbul, Jest's default) | the word `istanbul` only. `//` and `/* */`, where the comment text opens with `istanbul ignore` and `if`, `else`, `next` or `file`, with any whitespace. Not `/** */`. No `start` or `stop`. Whatever follows the hint is ignored |
| `v8-to-istanbul` 9.3.0 under `c8` 12.0.0 (Jest's `v8` provider) | the words `c8` and `v8`, line by line. `/* c8 ignore next [N]` with exactly one space after `/*`, and `start` and `stop`. Not `//`, not `/*c8`, not `/**`. No `if`, `else` or `file` |
| `ast-v8-to-istanbul` 1.0.8 under Vitest 5.1.2's `v8` provider | all three words, each hint (`if`, `else`, `next`, `file`, `start`, `stop`) and each form (`//`, `/* */`, `/** */`), with any whitespace; 54 of 54 combinations hid code or dropped the file |
| `@vitest/istanbul-lib-instrument` 2.1.1 under Vitest 5.1.2's `istanbul` provider | what `istanbul-lib-instrument` reads, and also `istanbul ignore start` or `stop` on any raw source line (it runs with `ignoreLines: true`), with no comment opener |

**The gate cannot tell which tool made the report,** since `crap` reads one
Istanbul JSON whatever wrote it. So the silencer is what any of the three reads,
under one pattern: a `//`, `/* */` or `/** */` comment whose text opens with
`istanbul`, `c8` or `v8`, then `ignore`, then one of `if`, `else`, `next`,
`file`, `start` or `stop` ending at a word boundary, with any whitespace between
the words. Whatever follows the hint, a reason or a count (`next 3`), is part of
the silencer. The three words are lower case, as the tools read them. A marker
that only one tool reads is counted: a marker no tool reads costs the consumer
one baseline entry, and a form that a tool reads and the gate does not count
lets code through.

**A comment that only looks like a marker is not a silencer** and stays an
ordinary comment line: `ignore` with no hint, `ignore nextx`, `ignore-next`,
capitals, a `@preserve` or other word before the marker, `nyc ignore next`, and
`/// istanbul ignore next`, which no tool reads. A marker that comes after other
text in its comment (`// why: c8 ignore next`, `/* why c8 ignore next */`, or a
later line of a block comment that opens with prose) is not read:
`istanbul-lib-instrument` and `v8-to-istanbul` do not honour it there. White
space, a line break included, may sit between the comment opener and the marker
and between its words (`/*\n   istanbul ignore next */`, `/* istanbul\n
ignore next */`): `istanbul-lib-instrument` and Vitest's `v8` provider honour
both, so both are read, and the silencer is reported on the line the marker
word `istanbul`, `c8` or `v8` sits on. The reader looks only at comments, so a
marker inside a string, template literal or regex literal is neither a silencer
nor comment debt.

**A silencer is the one line its marker word sits on, and no more.** In
`/* istanbul ignore next -- the reason\n continues */`, line 1 is the silencer
and the continuation lines stay comment debt; where the marker starts on the
second line, line 2 is the silencer and line 1 stays comment debt, as `#249` item 1 left to this
ticket. The alternative, taking the whole block into the silencer, would let any
length of reason leave the comment count by sitting under a marker, and the
reason is the prose the comment gate exists to count: agents copy a comment
that excuses a shortcut as permission to take it again. Counting the marker line
only keeps the silencer baseline a count of markers and the comment baseline a
count of prose, and the cost to a consumer is that each reason line stays debt
until deleted. It is also what a Python docstring holding a pragma does (the
other lines stay debt), so the two languages agree. A marker with its reason on
one line leaves no comment line.

**Known gaps, left open: a marker outside a comment hides code, and the gate
counts it nowhere.** The reader looks only at comments, as the ticket says, and
the tools read raw source lines, so each of these hides coverage from `crap`
and is neither a silencer nor comment debt (each run on 2026-11-26):

- `v8-to-istanbul` under `c8` matches `/* c8 ignore start */` anywhere on a
  line, a string or template literal included: `const s = '/* c8 ignore start */';`
  hides every line after it up to a `stop` or the end of the file. `/* c8
  ignore next */` in a string hides its own line.
- Vitest's `v8` provider matches `istanbul`, `c8` or `v8` then `ignore start`
  or `stop` on any raw source line, with no comment opener: `const s = 'v8
  ignore start';` hides the code below it to a `stop` or the end of the file.
- Vitest's `istanbul` provider matches `istanbul ignore start` or `stop` on any
  raw source line: `const s = "istanbul ignore start";` hides the code below it
  the same way.
- Vitest's `start` and `stop` are also read on any line of a block comment, where
  the gate reads only the line the marker opens.
- `node:coverage ignore next`, `disable` and `enable`, which Node's runner,
  `v8-to-istanbul` and Vitest read, are a fourth marker word this ticket does not
  name.

Two smaller points. A multi-line `c8 ignore next` hides only its own
continuation line under `c8` (the code below stays in the report) and is
counted all the same. Where a marker stands is not checked: one the tool cannot
attach to a node, such as a trailing `// istanbul ignore next` after a
statement's last token, hides nothing and is counted.

**`eslint-disable`, `@ts-expect-error`, `@ts-ignore` and `prettier-ignore` stay
bare tool pragmas, exempt,** since they switch off no gate of ours.

**The silencers are read only when `no-comments-typescript` is chosen,** as the
comment gate reads nothing else of a language: without it the markers go
uncounted. JavaScript files (`.js`, `.jsx`, `.mjs`, `.cjs`) read the same way.

**The silencer baseline holds them** exactly as it holds Python's and Swift's:
count per file, only shrinking, `--update` recording them when the file does not
exist yet. A consumer's comment debt falls and their silencer count rises by the
same lines, so they record once. Where `silencer-baseline.json` is not there yet
(a bump from before silencers), `comment-debt --update` writes it. Where it is,
`--update` records no new silencer, so the consumer runs `comment-debt
--rerecord` and asks the builder for the `tolerated-growth` label, as Swift's
step does.

**Rejected.**

- **Counting only `istanbul`.** `c8` and `v8` hide the same lines from the same
  report, and a project on Vitest or `c8` has no `istanbul` marker to count.
- **Counting only what every tool reads.** Almost nothing is read by all three,
  so a consumer would pick the form their tool alone reads.
- **The whole block comment as the silencer.** See above.

## Addendum 2026-11-26: lizard's `#lizard forgive` marker is a silencer (#244)

Amends: [The comment gate in more languages](#the-comment-gate-in-more-languages)

Amended by: [Addendum 2026-11-29: a file lizard stops reading is unmeasured (#261, #275)](#addendum-2026-11-29-a-file-lizard-stops-reading-is-unmeasured-261-275)

Settled by the builder on #244 (2026-11-26): "A lizard `#lizard forgive` marker
counts as a silencer, recorded in `silencer-baseline.json` like Python's pragmas
(only shrinks)." The other choice, scoring the function anyway, was built in
#212 and backed out of it, as that ticket's brief did not cover a change to what
the gates cover. This is the gate-scope change that decision needs. It replaces
the one criterion #212 left open, that a function behind `#lizard forgive` is
scored like any other: **it is not, and the function stays out of `cc-check` and
`crap` as before.** What changes is that the marker that hides it is counted.

**Why it is a silencer.** lizard reads the TypeScript, JavaScript and Swift
files `cc-check` and `crap` score. A `#lizard forgive` comment makes it drop the
function from its results, so the function never reaches either gate. That is
one more way to make a failing function pass, and until now the comment counted
as one comment line like any other, and nothing said a gate had stopped looking.

**What lizard honours,** run on 2026-11-26 against lizard 1.26.1, the pinned
version, with the CSV scan `cc-check` and `crap` run (`-i -1 --csv`), in `.ts`,
`.tsx`, `.js`, `.jsx`, `.mjs` and `.cjs` files and in Swift. Each form was
measured by whether the function behind it left the result.

| Form | lizard 1.26.1 |
|---|---|
| a `//` or `/* */` comment whose text, after the opener and any white space (a line break included), opens with `#lizard forgive` | drops the next function that ends: the one after it, or the one it sits in when none ends first. An inner function that ends first takes it instead, and a marker above an expression lizard abandons is spent there. Anything may follow: `forgives`, `forgiveness`, `forgive(x)`, `forgives (x)`, `forgive  global` (two spaces), a reason |
| `#lizard forgive global` (one space; also `globally`) | drops nothing. It forgives the file's top-level pseudo function, which no TypeScript, JavaScript or Swift scan lists |
| `#lizard forgives(metric)`, closed or not | drops nothing. It forgives a metric in lizard's own warning filter, and the scan reads every function from the CSV, which has none |
| `/** */` or `///` comment | not read: lizard takes the text after the first two characters, which starts with `*` or `/` |
| capitals, `# lizard`, `lizard forgive` with no `#`, two spaces inside, or other text before the marker | not read |
| a marker in a string, template, regex or Swift raw or multi-line string | not read |
| a Swift block comment that holds a nested one before the marker (`/* a /* b */ #lizard forgive */`) | not read: lizard ends the comment at the first `*/` |

**The silencer is what lizard honours, and no more.** A `//` or `/* */` comment
that opens with `#lizard forgive`, not followed by ` global` (one space) or
`s(`, with any text after it, in the TypeScript row (every file kind it reads)
and the Swift row. Lower case, as lizard reads it. A form lizard drops nothing
for (`forgive global`, `forgives(metric)`, `/** */`, `///`, text before the
marker, capitals) stays an ordinary comment line: counting it would cost the
consumer a baseline entry for a comment that hides nothing. A
test runs real lizard over every form listed and fails when the reader and
lizard disagree about which function is dropped, apart from the known
differences below.

**Where a marker stands is not checked,** as for the coverage markers. lizard
holds the forgiveness until the next function ends, so a marker above a function,
inside its body, above a method or an arrow function, or after the last function
in a file (where it drops the next function a later edit adds) is a silencer in
each case.

**One line, as every comment silencer:** the line the marker sits on, so the
reason lines of a multi-line block stay comment debt, and a marker with its
reason on the same line leaves no comment line. A line that holds a marker of
two kinds (`/* istanbul ignore next */ /* #lizard forgive */`) is one silencer.

**Combined with the row's own silencers, not in place of them.** TypeScript's row
now reads `istanbul`, `c8` and `v8 ignore` and `#lizard forgive`; Swift's reads
`swiftlint:disable` in `//` line comments and `#lizard forgive` in `//` and
`/* */` comments, since lizard honours both and SwiftLint only the first.

**Python, Rust and shell are not read.** Python's scan is radon, Rust's is
clippy, and shell has no complexity gate; none runs lizard, so a
`#lizard forgive` in one of them is an ordinary comment line (tested for each).

**The silencers are read only when the language's comment row is chosen,**
`no-comments-typescript` or `no-comments-swift`, as the comment gate reads
nothing else of a language. With neither chosen the markers go uncounted; that
wider gap is #252's.

**The silencer baseline holds them** as it holds the others: count per file,
only shrinking, `qg tolerated` counting growth. A consumer's comment debt falls
and the silencer count rises by the same lines, so they record once, with the
step `/setup-standards` step 3 already gives for Swift and TypeScript.

**A `/` after `of`, `await` or a generic's `>` is read as division where it
divides (#260).** The TypeScript reader used to take that `/` for the start of a
regex (`return of / 2;`, `await / 2`, `a.b<c> / 2`), so it read a trailing
`// #lizard forgive` as regex text and counted nothing, where lizard honours it
and drops the next function. It now reads division there, and the marker is a
silencer (a test runs real lizard over the three lines in every TypeScript and
JavaScript file kind and asserts both agree:
`test_a_forgive_after_a_division_following_of_await_or_a_generic_is_a_silencer_where_lizard_honours_it_in_every_typescript_and_javascript_file_kind`;
a plain `// note` after each is comment debt:
`test_a_plain_comment_after_a_division_following_of_await_or_a_generic_is_comment_debt`;
the gate fails with `1 silencers, baseline allows 0` in a `.ts` and a `.js` file:
`test_a_forgive_after_a_division_following_of_await_or_a_generic_fails_the_comment_gate_in_a_ts_and_a_js_file`).
A real regex after each still opens one (`for (const x of /re/g.exec(s))`,
`await /re/.test(s)` in an async function, `x > /re/.exec(s).length`), each
with its own test. The reader has no parser, so it picks one reading where the
line is ambiguous, and
`test_where_a_slash_after_a_closing_angle_bracket_or_await_is_ambiguous_the_reader_picks_division_for_a_generic_and_a_regex_for_await_with_no_space_after_the_slash`
names the choices: `of` opens a regex after a binding (`x of /re/`) and not
after a keyword that takes an expression (`return of / 2`); `await` opens a
regex when the `/` is not followed by white space (lizard 1.26.1's own scan,
`js_style_regex_forward_scan.py`, opens one only inside an async function); a
`>` closes a generic, and the `/` after it divides, when a name or a closing
bracket stands right before it (`c> / 2`, `x>/2`), and opens a regex after a
spaced comparison (`x > /re/`) or an arrow (`=>`). The `GENERATED CODE` rule reads comments with the same reader, so it
now sees `// GENERATED CODE` after those divisions too (`DROPPING_FORMS` in
`tests/test_typescript_generated_code.py`).

**Known differences from lizard.** The one below only over-counts; none lets a
function through.

- **Markers counted that hide nothing,** each costing a consumer one baseline
  entry. A `//` or `/* */` inside JSX text (`<p>// #lizard forgive</p>`); a `//`
  or `/* */` inside a template literal's `${ }`, where lizard reads the template
  whole; `//` followed by U+2028, U+2029 or a lone carriage return before the
  marker, which the reader counts as white space and lizard's comment ends at;
  a Swift extended regex literal (`#/a// #lizard forgive/#`); and a marker above
  an expression lizard abandons (`// #lizard forgive` then `const g = (a, b);`),
  where lizard spends it on the abandoned expression and drops nothing. A test
  lists each. The JSX ones are the comment reader's own limit and affect comment
  debt the same way.

A related escape that is not about the marker: lizard stops reading a file at
any comment containing `GENERATED CODE`, wherever it stands, so no function
after it reaches either gate and there is no marker to count. #261 reports
such a file as unmeasured instead (addendum 2026-11-29 below); the TypeScript
and JavaScript rule is in (#276), with known gaps where it names a file lizard
reads on (a template literal's placeholder, an unclosed block comment, JSX text:
#288), and so is Swift's (#277), whose known gaps are an unclosed block comment
at the end of a file and a comment after or inside an extended regex literal
(`#/ab/#`), both where it names a file lizard reads on. A raw string with six
or more `#` was a third gap until #290: the reader now takes the number of `#`
from the string's opener, so it follows the interpolation of a raw string with
any number.

**Rejected.**

- **Scoring the function anyway** (the same-length rewrite of the marker before
  handing lizard the file). Strictest, and built in #212, but it re-baselines
  every forgiven function the consumer has and changes what the complexity gates
  cover; the builder chose the count.
- **Counting `forgive global` and `forgives(metric)` as well.** They drop no
  function from either gate in lizard 1.26.1. A later lizard that gives them an
  effect moves the pin, which is a release that re-reads this list (the #198
  addendum).
- **Telling a marker that hides a function from one that hides nothing.** It
  would mean running lizard per file in the comment gate; the form is the
  decision, as it is for the coverage markers.

## Addendum 2026-11-29: a file lizard stops reading is unmeasured (#261, #275)

Amends: [Addendum 2026-11-26: lizard's `#lizard forgive` marker is a silencer (#244)](#addendum-2026-11-26-lizards-lizard-forgive-marker-is-a-silencer-244)

Settled by the builder on #261 (2026-11-27): "report a file lizard stopped
reading at a `GENERATED CODE` comment as UNMEASURED in `cc-check` and `crap`, as
#212 does for unreadable files." This is the gate-scope change that decision
needs. lizard 1.26.1 stops reading a TypeScript, JavaScript or Swift file at any
comment containing `GENERATED CODE`, so no function after it reaches either gate
(the runs in #261's brief, 2026-11-27); alone in a run such a file looked empty,
beside any other file it passed.

**A lizard-read file is unmeasured when its language's rule says lizard stopped
in it.** `cc-check` and `crap` name it `UNMEASURED <file>: <where lizard stops>,
so its functions from there on were not counted`, the wording of the
unreadable-Python line with the rule's cause, and fail (exit 1). Alone in a run
it is named rather than reported as no functions found. With a baseline they
keep any entry its functions have and record none for the file, on the plain
check, `--update` and `--rerecord`. `crap --json` lists it under
`"unmeasured"`. Functions lizard did list for it are scored as before.

**A stopped file's entries are frozen.** While the file is unmeasured, every
write (`--update`, `--rerecord`, and a first write with no baseline file) keeps
each entry its functions already have at its stored number and records no new
one, even for a function lizard listed and scored over the threshold: lizard
did not read the whole file, so no number from it is the file's own. The rule
lives in `ratchet.surviving`, the one place that decides what a write keeps; a
Python file that cannot be read has no listed functions, so nothing changes for
it. A listed function over the threshold in a stopped file therefore fails the
plain check and blocks `--update` until the file is taken out of the scan or
the comment that stops lizard is deleted. The advice printed under a file lizard
stopped reading says so. A file the stop rule could not read is held the same
way, and its advice says only that taking the file out of the scan unblocks
`--update`, since no comment may be the cause; a Python file radon cannot parse
gets neither sentence, since no listed function of its can block anything. A `--rerecord`
writes the baseline and still exits 1 for such a function, and names it in a
`FAIL <file>::<function>: <number>, new` line after the `baseline:` line.

**Each language brings its own rule.** The complexity scan holds one rule per
lizard language for where lizard stops, keyed by registry name. #275 builds the
path with no rule in it, so no language changes there; the TypeScript and
JavaScript rule (#276) and the Swift rule (#277) each recognise the comment in
the language's comment syntax, read through the shared code reader (ADR-011
addendum 2026-11-29). The scan reads each file through lizard's own
`auto_read` (`lizard_ext.auto_open`, the reader `lizard.py` 1.26.1 imports), so
the rule sees the text lizard reads: a UTF-8 byte-order mark dropped, and bytes
that are not UTF-8 skipped rather than failing the read. A file the rule cannot open is left to lizard as before. A file
the rule opens but cannot read (the errors that make a Python file unreadable)
is unmeasured with its own reason, `the stop rule could not read it, so its
functions may not all have been counted`: lizard did read it, and its listed
functions are scored as usual.

**Rejected.**

- **Counting the comment as a silencer,** like `#lizard forgive`. It would hold
  the hidden functions in `silencer-baseline.json` and let them stay hidden
  once recorded; a generated file is not a function a project chose to forgive.
- **Refusing the file** (a tool error, exit 2). The run would read as a gate
  that did not run rather than a finding about the code, and judge none of the
  other files; `UNMEASURED` fails the same run, judges the rest and says why, as
  #212 does for a file that does not parse.

## Addendum 2026-11-29: coverage.py is pinned exactly (#266)

Amends: [Addendum 2026-11-26: counting tools are pinned exactly (#198)](#addendum-2026-11-26-counting-tools-are-pinned-exactly-198)

Decided by the builder on #266 (2026-11-27): pin coverage.py exactly, at
`7.10.7`, in both extras. coverage.py supplies the line and branch coverage
that the Python CRAP score reads, so it counts for the gate as radon and lizard
do. The #198 addendum left the optional `coverage` extra (`coverage>=7.10`) out
of the rule because it is not in `dependencies`, and CI installed coverage
unpinned, so the day of the install chose the version (a fresh install on
2026-11-27 resolved 7.17.5).

**Now, every requirement of the package is pinned exactly:** the entries of
`dependencies` and of every list under `[project.optional-dependencies]`.
`pyproject.toml` asks for `coverage==7.10.7` in both the `coverage` and the
`dev` extras, and the admission record for coverage names `7.10.7` as
`minimum_version` and `tested_version`. The tests
`test_every_python_requirement_of_the_package_is_written_as_a_name_double_equals_and_a_version_and_nothing_else`
and
`test_every_python_requirement_of_the_package_has_a_dependency_admission_naming_the_same_version_as_minimum_and_tested`
read the extras as well as `dependencies` (the reader's own tests are in
`ExactPinRule`); a ranged or disagreeing extra fails them, run on this branch
with `dev = ["coverage>=7"]` and with `dev = ["coverage==7.10.6"]`.
`test_the_tests_workflow_installs_coverage_through_the_extra_and_never_by_name`
holds the tests workflow to `pip install -e ".[coverage]"`.

**Why 7.10.7.** CLAUDE.md sets Python 3.9 as the floor, and one exact pin has to
install on every supported Python. On PyPI on 2026-11-27, 7.10.7 (2025-09-21)
is the last release that declares `requires_python >=3.9`: 7.11.0 to 7.16.2 need
3.10 or later and 7.17.0 to 7.17.5 need 3.11 or later. 7.10.7 ships wheels for
cp39 to cp314, and `pip install coverage==7.10.7` followed by `coverage
--version` printed `Coverage.py, version 7.10.7 with C extension` on Python
3.9, 3.12, 3.13 and 3.14 on 2026-11-29. An environment-marker pin per Python is
not an exact pin (`test_an_entry_with_an_environment_marker_is_not_an_exact_pin`).

**No score on this repo moves.** The full suite ran under `coverage run` with
7.17.5 and with 7.10.7, and `crap --lang python src --coverage-json … --baseline
crap-baseline.json --json` compared the two reports on this branch on 2026-11-29: 600 functions under each,
0 CRAP scores differ (CC, coverage and score each compared), and total
coverage is 99.356% under both. Both runs measured line coverage only, as the
workflow does.

**Moving coverage.py is a release,** like moving radon or lizard: read its
changelog, run the suite under both versions and compare the CRAP scores, move
the admission record and `pyproject.toml` together, and say in the CHANGELOG
what a consumer sees. No workflow watches coverage.py's releases, as
`.github/workflows/lizard.yml` does for lizard: the pin is exact, so a new
release changes nothing until someone moves it, and the floor is a builder
decision (dropping Python 3.9 would allow a newer coverage; it is not made
here).

**A consumer's own coverage is its own.** `uv tool install --with-executables-from
coverage "quality-gates[coverage] @ …"` gets 7.10.7 in the tool's own
environment. A project that adds quality-gates to its dev dependencies, or
installs coverage next to it, can see a resolver conflict if its own
requirements need another coverage; it then moves its own requirement or
installs with `uv tool install`. `pip install coverage` in a consumer's own CI
(the `setup-standards` CI templates) is the consumer's own install and is not
changed here.

## Addendum 2026-11-29: a Python silencer counts where coverage.py honours it, and a comment beside it still counts (#271)

Amends: [Addendum 2026-11-26: silencers, a second kind of finding](#addendum-2026-11-26-silencers-a-second-kind-of-finding)

Settled in the brief of #271 (plan #232, sprint 3b) and its review fix round.
The first silencers addendum read Python's silencers from the physical source
lines "as coverage.py matches them", and took every comment-debt line that held
one out of the comment count. So a pragma in a string counted as a silencer and
hid a real comment beside it: with `silencer-baseline.json` at
`{"pkg/a.py": 1}`, `s = "# pragma: no cover"  # a real comment` read as one
silencer and no comment line, and the new comment passed (run 2026-11-27 on
`main` at 02d7b42, in #271).

**A Python silencer is `# pragma: no cover` or `# pragma: no branch` anywhere on
a physical line, a string included.** coverage.py 7.10.7 matches its exclusion
pattern against the raw source line, so a pragma inside a string excludes that
line and the statement it belongs to from the report, and the code it marks is
hidden from `crap` as surely as by a comment. Counting it keeps that hidden
code on the silencer baseline. This holds for every string form: single,
double, triple-quoted, f-string, byte and raw, and an inner line of a
multi-line string.

**A real comment on that line still counts as comment debt.** The comment
reader drops only a comment token that itself holds the pragma; every other
comment token on the line is counted, whatever the line's string holds. A
docstring line holding the pragma is both a silencer and a string comment line.
The pattern and the set of pragmas that count are unchanged.

**What a consumer sees.** Silencer counts are as in the last release. A line
that held a string with the pragma and a real comment now fails as
`comment lines`, as any new comment does, and so does a docstring or
bare-string line holding the pragma, which the last release left out (a
docstring line holding the pragma is both a silencer and a comment line).

**Evidence.** The real run of coverage.py 7.10.7 on a function whose untaken
branch held `a = "# pragma: no cover"`, `b = 'x # pragma: no cover'`, a
triple-quoted string with the pragma on its inner line, and
`d = f"{x} # pragma: no cover"`, then `return a, b, c, d`, reported 5
statements, 1 missed, line 9 only: all four string lines were excluded
(2026-11-29). `tests/test_silencers.py`
`test_a_pragma_inside_a_single_double_triple_or_f_string_is_a_silencer_because_coverage_py_excludes_its_line`
and
`test_a_string_holding_a_pragma_beside_a_real_comment_is_a_silencer_and_that_comment_is_still_a_comment_line`
pin both halves. The runs in a fresh git project with `pyproject.toml` and both
baselines at `{}`, 2026-11-29: `s = "# pragma: no cover"` prints
`FAIL pkg/a.py: 1 silencers, baseline allows 0 — lines 2`, exit 1;
`s = "# pragma: no cover"  # a real comment` prints that line and
`FAIL pkg/a.py: 1 comment lines, baseline allows 0 — lines 2`, exit 1; with
the silencer baseline at `{"pkg/a.py": 1}` it prints the comment-lines `FAIL`
and `silencers: 1 in 1 files, none new`, exit 1.
