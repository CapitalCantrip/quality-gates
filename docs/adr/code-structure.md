# Code structure

Read this before adding a module, a command or a file format, or when you are
unsure which module new code belongs in. `CLAUDE.md`'s rule is: new code goes
in the module this page names, and when that module does not exist yet, stop
and ask rather than add a second copy.

Source: [ADR-011](archive/ADR-011-code-structure.md). Each part landed, or
lands, as a refactor with no behaviour change just before the first build that
needs it.

This page is this repo's module map ([ADR-014](archive/ADR-014-module-map-and-shape-checks.md),
[Shaping a build](shaping-a-build.md)): the `module-map` skill reads it and,
once the builder agrees a build's map, updates it.

## One project module

`project_files` owns finding the root, deciding which files the gates look at
(see [What gets scored](what-gets-scored.md)); the comment gate asks it for the
files of each language, and it applies the choice file, so the gate lists no
files itself. It also owns reading and writing every
file quality-gates keeps in a project: the choice file, baselines, the hook,
CI, the instruction file, `docs/agents/*`, the PR template, the escaped
issue template and, from sprint 3c (quality-gates#229, #303), a scaffolded
`CODING_STANDARDS.md` at the root. `qg setup`'s writes go
through one planned-changes step that setup shows before the builder's "go";
`qg-agent-docs` writes `docs/agents/*`, the PR template, `CODING_STANDARDS.md`
and the escaped issue template itself, each only after checking that its path
and its record stay inside the project. One classifier, `what_is_at`, says what
is at a path (absent, a regular file, a folder, a special file, a link and
where it leads, unreadable or unwritable), and the checks `qg-skills`,
`qg-agent-docs` and `qg setup --go` make before a write use it; a link that
loops is never absent. A write by `qg-skills`, `qg-agent-docs` or
`qg setup --go` that fails partway names the project file it was writing, never
the installed package's copy (quality-gates#428, #460). When that file is a
link, `qg setup --go` names the file the link leads to, which is the one cut
off. `qg-skills` checks
every path it will write before its first write (`check_before_install`),
`qg-skills --check` what it will compare (`check_before_compare`), and
`qg-agent-docs` its instruction file and each doc file (quality-gates#394), and
`qg setup --go` each file its planned changes would alter (`change_problem`,
quality-gates#426). A doc's record that is a link inside the project, or one
file with another file the run handles, is never written through, and neither
are two of setup's three files that are one file (quality-gates#440);
`files_under`, which lists the files of a skill folder and
stops on a folder it cannot open, lives here too (quality-gates#370, #371,
#372).
Setup never edits a CI workflow (quality-gates#234): it checks that a workflow
running on pull requests runs `qg tolerated` in a step, and prints the step to
paste when none does; since sprint 3c (quality-gates#272) it prints the
GitHub step only when the project has a `.github/workflows/` folder, and a
plain note otherwise (run `qg tolerated --against <base branch>` in CI on each
pull or merge request, with the labels in `QG_PR_LABELS`). Decided, not built yet: code edits the hook only between
quality-gates' markers.
Built (quality-gates#234): it reads main's copy of a file, the bytes
committed on the default branch or a plain "absent", a file's bytes at any
ref that names a commit, and the choice file at a ref; no gate or `qg`
command runs git outside the project module. The default branch is the
remote's `HEAD`, then `main`, `master`, `origin/main` and `origin/master`. ([ADR-011 addendum 2026-11-25](archive/ADR-011-code-structure.md#addendum-2026-11-25-mains-copy-of-a-file-and-the-tolerated-module), [addendum 2026-11-26](archive/ADR-011-code-structure.md#addendum-2026-11-26-setup-never-edits-a-ci-workflow))

## The tolerated module

Built (quality-gates#192): `tolerated` adds up the tolerated list (every
baseline, both exclude lists, the silencer baseline, and recorded reasons once
quality-gates#115 lands) for the tree and for a git ref, and returns what grew.
It reads baselines through the ratchet (`stored_baseline`, `baseline_at`) and
files through the project module, and parses nothing itself; each part of the
list is one source in its `SOURCES`, so the reasons file is one more.
`qg tolerated --against <ref>` runs it in CI. Silencer readers are rows in
`comment-debt`'s per-language table, not the registry, with the ratchet asking
for `silencer-baseline.json` by the name the project module knows. The
ratchet's `--update` asks the project module whether the default branch holds
a missing baseline (quality-gates#193). Built (quality-gates#195): Python's
row reads `# pragma: no cover` and `# pragma: no branch` off the physical
source lines, and `comment-debt` judges the silencers against
`silencer-baseline.json` beside the comment lines; Swift's
row reads `swiftlint:disable` in every `//` line comment (quality-gates#235);
TypeScript's reads `istanbul ignore`, `c8 ignore` and `v8 ignore` at the start of a
comment (quality-gates#236); both read lizard's `#lizard forgive` at the start of a
`//` or `/* */` comment too, the two readers combined through `any_of`
(quality-gates#244); Rust's reads the `allow` and `expect` attributes that
name a complexity lint from `reading.blanked`, the code with comments and strings
blanked (quality-gates#237); shell's has no silencer. ([ADR-011 addendum 2026-11-25](archive/ADR-011-code-structure.md#addendum-2026-11-25-mains-copy-of-a-file-and-the-tolerated-module), [ADR-010 addendum 2026-11-26](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-silencers-a-second-kind-of-finding), [TypeScript](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-typescripts-istanbul-c8-and-v8-ignore-markers-are-silencers-236), [Rust](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-rusts-complexity-allow-attributes-are-silencers-237), [lizard](archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-lizards-lizard-forgive-marker-is-a-silencer-244))

## One language registry

`languages` holds what makes a language (name, label, suffixes, project
markers) and nothing about gates. Each gate keeps its own table of what it
supports, keyed by language name; a test fails when a gate names a language
the registry does not know. Every language the choice file can record is
registered. The registry never walks the tree. `languages_table.py` generates
`docs/languages-by-gates.md` from the gate tables; it is a tool for this
repo's docs, not a consumer command.

## One gate interface and one ratchet

Built: `comment-debt`, `cc-check` and `crap` only find, returning findings
with a location, a number and a kind; each turns its flags into one
`ratchet.Asked` and reads no baseline file. Two runs skip judging until
quality-gates#138: for `cc-check --format json` without `--baseline` and for
`comment-debt --status` the gate sets `judged` to false in its `Asked`, and
`ratchet.enforce` then returns no verdicts. Otherwise `ratchet` reads the
baseline, keys each location by its real path from the root only when a
baseline is used, compares, writes the baseline on `--update` and returns a
result with one outcome per location: passed, failed, behind the baseline,
unmeasured or did not run. `ratchet.recorded` is the record step: given what a
gate finds for one comment language and which baseline paths belong to it, it
returns the baseline with that language's entries replaced by its counts now
(no entry for a count of zero), and every nonzero entry outside that language
as it was. A count of zero sets no allowance, so it does not displace the
entry of a file that is also unmeasured (`ratchet.owed_counts`). Setup puts
the result among its planned changes when it switches a comment language on,
so recording and choosing are one step, while `--update` still only lowers.
Both write through one function, `ratchet.surviving`, which decides which
stored entries survive: the counts still owed, an unmeasured file's entries
as stored (with no new entry in that file), and every entry outside the files
the write covers; it drops any entry of zero, so
no write keeps one. A new rule about what a write keeps goes there and nowhere
else. A gate may say which baseline paths it covers: entries outside them are
not judged and `--update` writes them back as they were, less any entry of
zero, which is how `comment-debt` keeps the entries of a language that is not
chosen. A gate that could not run raises `errors.ToolError`, and so does
`ratchet` for a missing, unreadable or malformed baseline; the one place that
catches it is `ratchet.attempt`, reached through `ratchet.run_gate`, which
turns it into *did not run* and exits 2. On a gate's path the one other catch,
in `project_files.root_of_scanned`, is a retry: when the scanned path is not
inside a git repository, it looks for the root from the working folder
instead. Outside the gates, the setup commands and `qg status` catch it to
report their own errors. Decided, not built yet: the one common baseline
format, the line for a language a gate does not support and the runner's
record of *did not run* (quality-gates#138), and recorded reasons
(quality-gates#115). See [Baselines and
loosening](baselines-and-loosening.md).

## One code reader

Built for Rust, TypeScript, Swift and shell (quality-gates#210, #186, #187):
`code_reader` is the one reader of
comments and strings for the non-Python languages. For one file and one
language's syntax it returns each comment (kind, text, start and end line) and
a copy of the source with strings and comments blanked, line numbers kept. It
is a module-level function, not private to `comment-debt`, because the
swallowed-error and escape-hatch gates (quality-gates#132, #133) search that
copy. The TypeScript and Swift comment-syntax rows live beside the reader, as
`code_reader.TYPESCRIPT` and `code_reader.SWIFT`, so the complexity scan can
find comments without depending on the comment gate; `comment-debt`'s table
takes its syntax from there and keeps its own pragmas, conventions and
silencer readers. Rust's and shell's rows are still in `comment-debt`'s table.
No row is a module or part of the registry
([ADR-011 addendum 2026-11-29](archive/ADR-011-code-structure.md#addendum-2026-11-29-typescript-and-swift-comment-syntax-lives-beside-the-code-reader)). A literal
with interpolation, such as TypeScript's `${}` or Swift's `\( )`, names its
bracket pair and the pattern that reads the literal on after the closing
bracket; the reader reads the code between the brackets as code. Since sprint
3c (quality-gates#223, #303), the rest of a heredoc opener's line is read by
the reader's own token scan, so quotes, comments and continuations there are
read as they are anywhere else; there is no second shell reader. Python keeps
its own reader.

## Left to the runner

`comment-debt` reads the choice file for its files and exclusions and has no
`--exclude`; `--update`, `--status`, `--report` and `--baseline` stay.
Decided, not built yet (quality-gates#138): the one common baseline format,
which makes `comment-debt.json` a location in it instead of a count per file, and every
gate flag other than `--exclude` going away.

## Coverage matching in one place

Decided, not built yet: readers only parse into one shared shape; one matcher
pairs scanned functions with report entries. See
[How complexity is counted](counting-complexity.md).

## One manifest module and a thin `qg`

`manifest` reads and validates `components.json` and `upstream.json` on every
load and hands out typed records; no caller reads raw JSON. What a component
installs for and what a gate scores stay separate, and a test fails when they
differ. `qg` is a dispatcher with no logic of its own: every new command is a
`qg` subcommand. Decided, not built yet: the old command names fold into
`qg <name>` (quality-gates#138).

`upstream` is `qg-upstream`: it asks GitHub what changed in the files
`upstream.json` records and sorts them into copies to replace and adapted
skills to consider. It reads the record only through `manifest`, and
`--compare` is the one place it reads an adapted skill's files from this
checkout.

## The rule references

`references` is `qg-references`: it reads the rule blocks tagged on the
compendium pages, writes each one into the skills that link it, and refuses a
block or a draft that points outside its own file.

## Outside the map

No folder is outside the map.
