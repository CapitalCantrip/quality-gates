# Setup reference

This page holds the detail behind [Get started](../README.md#get-started): what a
project needs, setup on your computer and from a cloud session, keeping up to
date, the two files that record what is installed and chosen, and what each
command does.

## Requirements

The project must be a git repository. Git keeps its history on your computer
and needs no cloud copy, so the commit hook and the gates work in a project
that never leaves your machine. The full feature set also needs GitHub: CI,
the issue tracker, recorded reasons that wait on an issue, and the route for
loosening a standard all run there. A local-only route for each is on the
roadmap ([#150](https://github.com/CapitalCantrip/quality-gates/issues/150)).

## On your computer

You need [uv](https://docs.astral.sh/uv/) and Claude Code. In the project's
folder:

1. Install the commands, pinned to a version, with the line in
   [Get started](../README.md#get-started). This puts `qg-skills`, the gate
   commands and `coverage` on your computer.

2. Run this command to copy the skills into the project:

   ```bash
   qg-skills
   ```

3. Start a new Claude Code session in the project and run `/setup-standards`.
   It sets up the issue tracker docs, the gates, the record of existing debt,
   the hooks and the CI checks, reports in plain words what it did, and
   commits.
4. Push.

Do step 2 before step 3: a session on your computer loads skills when it
starts, so a session started earlier has no `/setup-standards`.

## From a cloud session

Claude Code on the web, or the Code tab of the Claude mobile app:

1. Open a new session on the project.
2. Ask Claude to install quality-gates from GitHub with the install line in
   [Get started](../README.md#get-started), run `qg-skills`, open a pull request and merge it.
3. In the same session, run `/setup-standards`, then ask Claude to open a pull
   request and merge it.

## Use it in a cloud session

Once the project is set up, a cloud session has the skills from the project's
files; it needs no install of its own.

1. Open a session on the project.
2. Send a first message, such as "hi". The session fetches the project only
   when it gets one, so before that the `/` menu lists none of its skills.
3. Use the `/` commands.

## Keeping up to date

Each release in [CHANGELOG.md](../CHANGELOG.md) says what to do for that version,
in an *On bumping the pin* block, or *When you bump the pin* in 0.13.0 and
older, or at the end of an entry. In general, on your computer or by asking
Claude in a cloud session:

1. Install quality-gates again with the new version number in the install line in
   [Get started](../README.md#get-started).
2. Run `qg-skills` and commit.
3. Run `/setup-standards` (on your computer, in a new session). It moves the
   project to the new version and adds anything the release brought.
4. Push, or open a pull request and merge it.

## The component manifest

[components.json](../src/quality_gates/components.json) ships in the package and
lists every component: what it is made of, what it does in one line, and where
it came from. It is readable from an installed copy without network access, and
it is a contract for `qg status`, the planned UI and any tool that reads it. A
test fails when the *From* column of the [skills tables](skills.md#skills) disagrees with it, when a shipped skill
belongs to no component, when a component names a part that does not ship, or
when it disagrees with [upstream.json](../src/quality_gates/upstream.json), the
file-level record `qg-upstream` reads.

- `format_version`: a whole number. A change to the shape below raises it and
  gets a CHANGELOG note; adding a component or a part does not. It is 2; version 2
  added `admissions` and each component's optional `explainer`.
- `admissions`: a list with one record per outside source ([ADR-010](adr/archive/ADR-010-admission-and-recognised-conventions.md)),
  each with `name` (the repo or tool name, as a component's `origin` spells it),
  `kind` (`upstream`, `dependency` or `test-only`), `licence` (an SPDX id: an
  upstream needs MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause or ISC, a
  dependency any OSI-approved licence, a test-only tool any), `practice` (one
  sentence on the author's practice, ending in a full stop), and either
  `last_release` (a date like `2026-10-29`) or `stable` (the reason it needs no
  releases), never both. An entry of `dependencies` in `pyproject.toml` also has
  `minimum_version` and `tested_version`, both the exact version `pyproject.toml`
  pins ([ADR-010 addendum 2026-11-26](adr/archive/ADR-010-admission-and-recognised-conventions.md#addendum-2026-11-26-counting-tools-are-pinned-exactly-198)).
  An admission holds no repo
  or commit: those stay in `upstream.json`, whose `sources` each need an
  `upstream` admission. Loading fails when any is missing or breaks the rule,
  and when an `origin` name or an `adapts` entry has no admission, or an
  `origin` `type` differs from the `kind` of the source it names.
- `components`: a list. Each has `id`, `name`, `description` (one line, plain
  words), `core` (true for the parts every project has and cannot switch off),
  `languages` (empty when the component has none), `origin` and `parts`.
- `origin`: `{"type": "ours"}`, `{"type": "upstream", "name": "<repo>"}` (with
  `"changed": true` when the copy is adapted), or `{"type": "dependency",
  "name": "<tool>"}`. A dependency's version is not repeated in its origin:
  loading fills `version` with `==` and the `minimum_version` its admission
  records. The core component is `ours`, however
  many of its parts come from elsewhere. Another component's origin is the
  one most of its parts have, and `ours` when `ours` ties with another; two
  upstream origins may not tie, and the manifest's own test fails a component
  where they do. A part with a different one carries its own. An
  `ours` part may list `"adapts": ["<repo>"]` for files it takes from an
  upstream.
- `parts`: each has a `kind` and an `id`, unique for its kind within the
  component. The kinds are `skill`, `agent`, `hook`, `command`, `baseline`, `config`,
  `ci_step`, `precommit_step`, `claude_md_line` and `dependency`. A `config` is
  a settings file the gate reads, such as `.swiftlint.yml`, and is present or
  absent like a baseline. A `precommit_step` must have `marker`, the command
  `/setup-standards` puts in `.githooks/pre-commit`. A `ci_step` has `file`, the setup example
  it comes from, and must have `marker`, the text that example puts in a CI workflow; with
  `found_in`, the marker is looked for in that project file instead, such as the
  test file `cc-check` runs inside for Python. A part for only some of its
  component's languages lists them in `languages`; in a project that uses none
  of them the part is *not applicable* and does not count toward the
  component's status.
- `explainer`: optional. The path, relative to `components.json`, of the
  component's explainer, a Markdown file ending in `.md`. Each explainer must
  ship in the package, and [Explainers](#explainers) says what it holds.

## Explainers

Each component ships an explainer: a short Markdown page, versioned with the
release, in [src/quality_gates/explainers](../src/quality_gates/explainers). It
opens with the component's name, and an explainer several components share
opens with the name of the component its file is named after. It has four
sections, in order: what it catches, why it matters to someone who cannot read
the code, what it asks of the builder, and *Want to go deeper?*. That last one
holds one to three outside links. Each link has a line on why it is worth
reading and the date it was checked, and it is free to view and written by
someone with real practice in the subject. The worked example is
[crap.md](../src/quality_gates/explainers/crap.md).

`qg explain <name>` prints a component's explainer from the installed package,
with no network access. It exits 0 when it printed one; 1 for a name that is not
a component, or one with no explainer yet; 2 for a usage error; and 3 when the
manifest or the explainer cannot be read. It reads no project, so it works
outside a git repo too.

The setup skill never writes an explanation of its own. It runs `qg explain`,
reads what it prints and says what that means for this project. Under its
component table it ends with the line *Ask me about any row, or run
`qg explain <name>`.*

The tests check the sections and link lines of every explainer, and that each
explainer a component names ships in the package. A component with no explainer
yet is named on a known-gap list in the tests, which shrinks as each one is
written. The release checklist runs a link check, described under
[Releasing](releasing.md#releasing).

## The choice file

`quality-gates.json` sits at the project root and is committed. It records what
the builder chose ([ADR-007](adr/archive/ADR-007-component-install.md)), and
`qg setup` writes it. It is a contract for `qg status`, setup and the planned
runner. Loading fails, and `qg status` and `qg setup` exit 3 with one line
naming the problem, when the file cannot be read (a folder, a special file and a
link that loops count), or when a field is missing,
has the wrong type or names something quality-gates does not know. The gates (`crap`, `cc-check`) read the
file for `exclude`, so a malformed file stops them with exit 2 and the same
line, like any other tool error.

```json
{
  "format_version": 1,
  "languages": ["python", "shell"],
  "exclude": ["tests/fixtures/"],
  "components": {"chosen": ["crap", "no-comments"], "declined": ["session-helpers"]},
  "commit_time_limit_seconds": 2,
  "settings": {"no-comments": {"exclude": ["gen/"], "conventions": ["rust-safety"]}}
}
```

- `format_version`: a whole number, 1. A change to the shape raises it and
  gets a CHANGELOG note.
- `languages`: the project's languages, each a name the language registry
  knows: `python`, `typescript`, `swift`, `rust` or `shell`. Setup proposes
  them from the files git would commit: test folders count, and only the
  `exclude` entries, fixture folders by default, are left out (ADR-007
  addendum 2026-11-01). It replaces
  detection as the source of truth; `qg status` warns about code in a language
  the list leaves out. A language may be listed before it has code.
- `exclude`: folders and files, each by its path from the repo root, that
  detection and the gates leave out, on top of what `.gitignore` ignores.
  Entries match whole segments, by the
  [files in scope](../src/quality_gates/skills/crap/references/files-in-scope.md)
  rule: `vendor` covers `vendor/` and nothing called `vendored`. An entry
  that starts with `/`, `./` or `../`, or has an empty, `.` or `..` segment,
  makes the file malformed, so it can never silently match nothing. Root marker
  files such as `package.json` count only when they are in scope, so an
  excluded or ignored one adds no language. Setup writes the default
  fixture folders here (every outermost `fixtures`, `fixture`, `__fixtures__`
  or `testdata` folder, in any case, so `Fixtures` too).
- `components`: `chosen` and `declined`, each a list of component ids from
  `components.json`; no id may be in both. A component in neither list has
  not been offered yet, whatever of it is installed: `qg setup` offers it,
  and it is recorded only when `--choose` or `--decline` names it. The core
  is never listed: every project has it.
- `commit_time_limit_seconds`: a number above 0, 2 by default (ADR-006).
- `settings`: per-component settings. Only `no-comments` has any so far:
  `exclude`, path prefixes the comment gate leaves out, and `conventions`, the
  ids of the [recognised conventions](recognised-conventions.md) the
  project has switched on. Both default to empty. `comment-debt` reads
  `exclude`, by whole path segments, and `conventions`.

## Setup details

[Get started](../README.md#get-started) covers the steps. The details behind them:

- Instead of `uv tool install`, you can add the same requirement to the
  project's dev dependencies; `/setup-standards` does this for a Python
  project. lizard, which counts Swift and TypeScript, installs with the package,
  and radon, lizard and coverage.py (7.10.7) are pinned to exact versions: a
  project whose own dependencies need another radon, lizard or coverage gets a
  resolver conflict, and then moves its own requirement or installs with
  `uv tool install`.
- The `coverage` extra installs coverage.py beside the gates, and
  `--with-executables-from coverage` puts its command on your PATH. That
  `coverage` runs tests with the tool's own Python, so it suits a project whose
  tests need only the standard library. A project whose tests import its own
  dependencies installs coverage in the environment the tests run in.
  Child processes the tests start are measured only with
  `[tool.coverage.run] patch = ["subprocess"]` in `pyproject.toml` (coverage
  7.10 or later). Clear old data with `coverage erase`: `rm .coverage*` also
  deletes `.coveragerc`.
- Each command is a Python file in the package, linked to its name in
  [pyproject.toml](../pyproject.toml); installing the package makes the link:

  | Command | Code |
  |---|---|
  | `qg` | [src/quality_gates/qg.py](../src/quality_gates/qg.py), which hands each subcommand to its own file |
  | `qg status` | [src/quality_gates/status.py](../src/quality_gates/status.py) |
  | `qg setup` | [src/quality_gates/setup_choices.py](../src/quality_gates/setup_choices.py) |
  | `qg explain` | [src/quality_gates/explain.py](../src/quality_gates/explain.py) |
  | `qg tolerated` | [src/quality_gates/tolerated.py](../src/quality_gates/tolerated.py) |
  | `qg-skills` | [src/quality_gates/skills_sync.py](../src/quality_gates/skills_sync.py) |
  | `qg-agent-docs` | [src/quality_gates/agent_docs.py](../src/quality_gates/agent_docs.py) |
  | `qg-upstream` | [src/quality_gates/upstream.py](../src/quality_gates/upstream.py) |
  | `qg-references` | [src/quality_gates/references.py](../src/quality_gates/references.py) |
  | `comment-debt` | [src/quality_gates/comment_debt.py](../src/quality_gates/comment_debt.py) |
  | `cc-check` | [src/quality_gates/quality_check.py](../src/quality_gates/quality_check.py) |
  | `crap` | [src/quality_gates/crap.py](../src/quality_gates/crap.py) |

- `qg status` shows what quality-gates has installed in the project you are in.
  It lists every component with one of these words, a line on what it does and
  where it came from: *installed*, *missing*, *different* (a copied file was
  edited, so it no longer matches the release), *partly installed*, *unknown*
  (it could not read something; a hook that is a link that loops is named as
  one, and its component reads *partly installed*), *not applicable* (the component is for a
  language the project does not use), *offered, declined* or *not yet offered*
  (the choice file declines the component, or does not list it). Either stays
  as it is whatever is installed; when some of it is installed, the table
  shows that beside it, such as *offered, declined (partly installed)* or
  *not yet offered (installed)*. Core
  components come first. The project's languages come from the
  [choice file](#the-choice-file); without one, from detection over the files
  git would commit. With a choice file, it warns about code in a language the
  file does not record, naming the files. It also shows
  the version the project pins next to the version installed, or *pin not
  found*. It only reads, works offline and exits 0 whatever it finds, so it
  never blocks a commit; `qg-skills --check` stays the check that fails. It
  exits 3, with one line on stderr naming the problem, only when the
  `components.json` shipped inside quality-gates or the project's
  `quality-gates.json` is malformed or cannot be read, and 2 outside a git repo
  or when a file it reads to detect languages, such as `pyproject.toml`, or
  anything inside a `.claude` folder it has no permission to open, a skill
  folder included, cannot be read (`<path>: cannot be read: <reason>`). `qg status --json`
  prints the same report for an agent, with the component list's format
  version, `languages`, `languages_from` (`choice file` or `detection`),
  `unrecorded_languages` (each with its files), and for each component its id,
  status, `install_status` (what is installed, whatever the choice), parts and
  `needs_attention`. The commands and
  tools quality-gates itself installs, such as `cc-check` or `radon`, have no
  status of their own: they are listed as *provided by quality-gates* and do
  not count toward a component's status, and neither does a part for a language
  the project does not use. *Needs attention* names only the parts that count,
  and shows for the core, a chosen component, or any component with some part
  installed; never for a declined or offered component with nothing installed.
  With no choice file, `no-comments` counts as chosen, since the comment gate
  then checks Python.

  ```text
  $ qg status
  Pin: v0.12.0. Installed quality-gates: 0.12.0 (matches).

  Core components (every project has these)
    core                     installed          upstream: mattpocock/skills
      The workflow from idea to merged change, ...

  Optional components
    crap                     partly installed   ours
      Flags code that is both tangled and untested, ...
      Needs attention: baseline crap-baseline.json: missing
    complexity-python        different          ours
      Flags Python functions that are too tangled to follow, ...
      Needs attention: skill cc-python: different

  Not applicable to this project
    complexity-swift         not applicable     ours
      Flags Swift functions that are too tangled to follow, ...
  ```

- `qg tolerated --against <ref>` compares the
  [tolerated list](../GLOSSARY.md) in the working tree with the list at `<ref>`
  and prints one line: *the tolerated list did not grow*, exit 0, or what
  grew. Growth exits 1 unless `QG_PR_LABELS`, which the CI step fills from
  the pull request's labels, holds `tolerated-growth` or `loosening`; then it
  exits 0 and still prints the line. What counts as growth is in
  [Baselines and loosening](adr/baselines-and-loosening.md). A ref that
  names no commit, an unreadable baseline, a folder outside a git repo, or no
  git on the PATH exits 2 with one line on stderr.

- `qg setup` proposes the project's languages and one row per component, with
  its description, its cost (commit delay, CI time, outside tools) and a tick
  on the recommended set, and lists the files it would change. It writes
  nothing until `--go`, and then only `quality-gates.json`, plus
  `comment-debt.json` and `silencer-baseline.json` when it switches a comment
  language on: that language's comments are recorded in the first as debt,
  replacing its older entries and leaving the others as they were, less any
  entry of zero, and its silencers go into the second the same way (when that
  file does not exist yet, the silencers of every chosen comment language). It never edits a CI
  workflow: when a project with a `.github/workflows/` folder has no workflow
  that runs on pull requests running `qg tolerated` in a step, it prints the
  step to paste at the end of the steps of the job that runs the gates, and a
  project with no such folder gets a plain note to run
  `qg tolerated --against <base branch>` in CI with the request's labels in
  `QG_PR_LABELS`; `--json` lists either under `notes`. Without a choice
  file it records what is installed as chosen, except a new comment language
  such as `no-comments-rust`: the hook, CI step and baseline it shares with
  `no-comments` never make it look installed, so it is switched on only by
  `--choose`, which records its comments, and declining it is not loosening
  until it is chosen. Every other component that
  applies and that the file does not list is *offered*, whatever is
  installed, so a component a release adds stays off after `qg-skills`
  copies its skill: ticked as recommended, and recorded only when `--choose`
  or `--decline` names it. Its last line names the offers not yet answered. A
  choice or decline already recorded is kept while its component does not
  apply, which shows as *not applicable*, and `--choose` and `--decline` work
  on such a component. Change the
  proposal with `--add-language`, `--remove-language`, `--choose` and
  `--decline`, each repeatable. One component given to both `--choose` and
  `--decline` exits 3 with the line a choice file listing it in both gives. It refuses, with exit 1 and nothing written,
  to switch off the core or a gate the project has, or to remove a language
  that still has code: both wait on recorded reasons (#115). A language name
  quality-gates does not know exits 3 with the same line a choice file
  holding it gives, such as `qg setup: --add-language: unknown language
  'Python'; quality-gates knows python, rust, shell, swift, typescript`. It copies the
  `--exclude` prefixes of the `comment-debt` commands in `.githooks/pre-commit`
  and the CI workflows into `settings` › `no-comments` › `exclude`, and leaves
  the flags in place; remove them by hand, because `comment-debt` refuses
  `--exclude`. Only `comment-debt`'s own flags count, not those of a
  command joined to it by `&&`, `||`, `|` or `;`, and a flag on a `\`
  continuation line counts. Run again with every offer answered, it changes
  nothing and says the file is up to date, with or without `--go`. `--json` prints the
  proposal for an agent.

  With `--go` it checks each of its three files that it would change before it
  writes any. It stops with exit 2, names every problem in one line on stderr
  and changes nothing, when one of them:
  - is a link leading outside the project or nowhere;
  - is spelled in another case, on a file system that ignores case;
  - cannot be written, or is missing from a project folder that cannot be
    written;
  - is the same file as another of the three, through a link or a hard link. A
    `quality-gates.json` that holds a baseline's text this way exits 3, as any
    choice file that is not valid does, and the line says which baseline it is
    the same file as and how to part them.

  A link to any other regular file inside the project is written through and
  stays a link. A hard link to a file that is not one of the three, inside or
  outside the project, is written through too. When it switches a comment language on, it stops the same way, also
  without `--go`, on a `comment-debt.json` or `silencer-baseline.json` that is a
  link that loops, a folder or a special file, cannot be read, is not UTF-8
  text or is not a valid baseline.

  When a write by `qg setup --go` fails partway, at a file size limit for
  example, it exits 2 and names the file that was cut off. When that file is a
  link, it names the file the link leads to. Some files may already be written.
  Restore the named file from git, or delete it if it is new, then rerun the
  same command.

- `qg-skills` copies from the installed package, not from GitHub, so the
  version you installed decides which skills a project gets. It writes
  `.claude/skills/` at the top of the git repo, or in the folder `--dest`
  names, which must sit directly in a `.claude` folder, plus the agents in `.claude/agents/`, the stage guard, the
  label guard, the no-background hook and the asking-rule line in `CLAUDE.md`.
  Outside a git repo and without `--dest`, it stops with exit 2 and says so. It touches only the skills it ships; the project's own
  skills are left alone. It records the agents it copied in
  `.claude/agents/.shipped-by-quality-gates` and overwrites or removes only
  those; a project agent with a shipped agent's name, as its filename or its
  frontmatter `name:`, stops it with exit 2
  before anything changes. So does a `--dest` in any other folder, with a line
  that names that folder; `--dest` is judged by its full path, so `--dest .`
  from inside `.claude/skills` runs, and `.CLAUDE/skills` runs on a file system
  that ignores case. So does each of these, all named in one line on stderr:
  - at `.claude`, `.claude/skills`, `.claude/agents`, `.claude/hooks` or a
    shipped skill's folder: a link, or anything that is not a folder;
  - at a hook, a shipped agent, `.claude/settings.json` or
    `.claude/agents/.shipped-by-quality-gates`: a link, wherever it leads, or
    anything that is not a regular file;
  - one of those names, or the instruction file, spelled in another case, on a
    file system that ignores case;
  - a folder or a special file where an agent no longer shipped was;
  - a file or folder there it cannot read, or cannot write when the run would
    change it;
  - a `.claude/settings.json` that is not UTF-8, not valid JSON (one nested too
    deeply to read counts as not valid), or has the wrong layout;
  - an instruction file (`CLAUDE.md`, or `AGENTS.md` when that is the one
    present) that is a link leading outside the project, nowhere or in a loop,
    is not a regular file, cannot be read, is not UTF-8 text, or cannot be
    written when it needs the asking-rule line. A link to a file inside the
    project is written through.

  Five cases go differently from what you might expect:
  - When the installed package's own files are read-only (mode 444), the first
    `qg-skills` copies them as read-only. The second exits 2, naming its copies
    as ones it cannot write.
  - A file of yours inside a shipped skill's folder that is locked with `uchg`
    on macOS stops the run partway. It exits 2 with `File exists`, and some
    files may already be written. So does a shipped skill's folder with an
    access list that denies delete.
  - A hook hard-linked to another file is written through to that file.
  - A hook another user owns that you can write to is not checked yet. Testing
    it needs a second user account.
  - With two links into one locked folder, `qg-skills --check` names only the
    first. Fix that one and rerun it to see the next.

  When a write fails partway, at a file size limit for example, `qg-skills` and
  `qg-agent-docs` exit 2, name the project file they were writing and say that
  some files may already be written. The `qg setup` entry above says what
  `qg setup --go` does then. Run from a folder that was deleted, with no
  `--dest` or a relative one, `qg-skills` exits 2 and says it cannot read the
  current folder. When
  `qg-agent-docs --root` names something that is not a folder, it exits 2, names
  it and writes nothing.

  `qg-agent-docs` stops with exit 2 and writes nothing for the same instruction
  file problems, with its own block in place of the asking-rule line. For a doc
  file with one of these problems it prints `not written; <problem>`, writes
  the other files and exits 0. It does the same for a doc file that is the same
  file as its record in `docs/agents/.base/`, through a link or a hard link, and
  for a doc file whose record is:
  - a link to anything inside the project;
  - the same file as another doc file, another doc's record or the instruction
    file, through a link or a hard link. The run does not change the file they
    share: when it would have, that file's own row says `not written` too.

  A doc file that is a link to a file inside the project is written through and
  stays a link. So is a `docs/agents/.base` that is a link to another folder
  inside the project, and a file of yours there with a record's name, such as
  `domain.md`, is replaced when the run writes that record. A record hard-linked to a file `qg-agent-docs` does not handle, such as
  `README.md`, is written through too. A doc file spelled in another case, such as
  `.github/PULL_REQUEST_TEMPLATE.md`, is one of these on a file system that
  ignores case.
  `qg-skills --check` exits 1 if any copy differs from the installed version,
  and 2 on a path it cannot read or that is a link, a folder or a special
  file where `qg-skills` would refuse one, on a `.claude/settings.json` with
  bad content, or on a `--dest` that `qg-skills` refuses, with the same line; it does not check write permission.
  `/setup-standards` adds a test that runs it, so CI catches a stale copy.
- The stage guard is a hook in `.claude/hooks/`, registered in
  `.claude/settings.json`, that refuses a `Bash` call that stages every changed
  file, with exit 2 and a message that names the command:
  - `git add` or `git stage` with `-A`, `--all`, `-u`, `--update`,
    `--no-ignore-removal`, `.`, `./`, `:/`, `:.` or `*`, or with `-A` or `-u`
    joined to other short options, such as `-Av`;
  - `git commit` with `-a` or `--all`, or with `-a` joined to other short
    options, such as `-am`.

  It reads the command as text and does not run it, so it misses some bulk
  stages. Known misses (#433):
  - `git add .` between two heredocs whose bodies each hold one apostrophe;
  - after a heredoc whose body holds one apostrophe, `git commit -m` with a
    message that spans lines, then `-a`;
  - `git add \`, with the `.` on the next line;
  - a bulk stage in backticks, or in `$(...)` inside double quotes, such as
    `echo "$(git add .)"`;
  - `-a` or `.` after an unquoted argument that holds `$(...)`, `<(...)` or
    nested arithmetic brackets, such as `git commit -m v$(date +%F) -a`,
    `git add <(ls) .` and `git commit -m v$((1+(1))) -a`;
  - `-a` after some quoted `$(...)` that hold a bracket in quotes of their own,
    such as
    `git commit -m "$(git log -1 --format="%s (x)")" -a`;
  - `-a` after a message that is only a separator or a bracket, such as
    `git commit -m ";" -a`, or after `2>&1`.

  Known misses when an earlier word is `git` or ends in `/git` (#443):
  `GIT=/usr/bin/git git add .`, `GIT_EDITOR=vendor/git git commit -a`,
  `env -u git git add .`, `> git git add .`,
  `git submodule foreach git add .` and `git bisect run git add .`.

  It also refuses some calls that stage nothing in bulk:
  - text outside quotes that reads as one of the forms above, such as
    `echo git add .`, a comment, a heredoc line, a command that would not run
    (`false && git add .`) or a dry run (`git add -n .`);
  - a word such as `.`, `*`, `-A` or `-a` in the next command after doubled
    closing brackets, as in `(cd . && (git add a.py)); ls .` (#433). Run the two
    commands separately.
- The label guard is a hook in `.claude/hooks/`, registered in
  `.claude/settings.json`. It refuses a `Bash` command that adds the
  `tolerated-growth` or `loosening` label. It exits 2 with a message that names
  the command and the label, for these forms:
  - `gh pr edit` or `gh issue edit` with `--add-label`;
  - `gh pr create` or `gh pr new` with `--label` or `-l`;
  - `gh api` on `…/issues/N/labels` or `…/issues/N` with a `labels` field given
    by `-f`, `-F`, `--raw-field` or `--field`, when the method is `POST`, `PUT`
    or `PATCH`, or is left out, which `gh` sends as `POST`.

  A label in a comma list, in quotes, in another letter case or in a repeated
  option counts. So does a command that spans lines, follows another command or
  takes the pull request's number from `$(...)`.

  It reads the command as text and does not run it. It does not stop:
  - another tool, such as an MCP server or the GitHub page;
  - `gh api graphql`;
  - a `gh api` call that reads its fields from a file (`--input`, or a value
    that starts with `@`);
  - a workflow that sets `QG_PR_LABELS`;
  - a label held in a variable, and a command inside a quoted string or
    backticks, such as `bash -c '...'`;
  - a `gh api` path in quotes that holds a `$(...)` with brackets of its own;
  - a label after a value that is only a separator or a bracket, such as
    `--title ";"`, or after `2>&1`;
  - a label after a heredoc body that holds both a quoted separator and an
    apostrophe.

  It also refuses text outside quotes that reads as one of the forms above, such
  as `echo gh pr edit 5 --add-label loosening`, a comment, a heredoc line, a
  command that would not run (`false && ...`) or `gh pr create --dry-run`.

  It reads commands with the stage guard's code, so it needs `stage_guard.py`
  beside it. Without that file it exits 1 and the command runs. `qg-skills
  --check` and `qg status` report either script when it is missing, edited or
  not registered.
- Not checked yet (#138): what a gate's `--update` does when its baseline file
  is a link that leads outside the project. `comment-debt --update` writes the
  file the link names.
- The no-background hook is a second script in `.claude/hooks/`, run by the
  four shipped agents from their own frontmatter, not from `.claude/settings.json`,
  so the main session is not affected unless the session itself runs as one of
  these agents (`claude --agent implementer`). Claude Code runs an agent's
  frontmatter hooks only in a project whose folder is trusted; the stage guard,
  registered in `.claude/settings.json`, runs either way. It refuses a `Bash`
  call with `run_in_background: true` (or the string `"true"` in any casing),
  because a subagent that ends its turn does not wake for the command. Each
  agent's frontmatter holds two commands under the `Bash` matcher: the first
  runs the script and is the only one that can refuse; the second never refuses.
  When the script is missing, the first lets the call through and the second
  shows the user a message to run `qg-skills` and commit `.claude/hooks/`.
  `qg-skills` copies the script with the stage guard and the label guard, and
  `qg-skills --check` and `qg status` report it when missing or edited. Like
  every hook, it is overwritten while shipped and never removed.
- The stage guard, the label guard and the no-background hook also refuse a call
  when their input is empty, is not valid JSON or is nested too deeply to read.
  They exit 2 with a line that says the hook cannot read its input and why. Run
  the same command again; if it is blocked again, tell the builder. Valid JSON
  that is not a call they judge, such as `[]`, goes through.
- `/setup-standards` adopts the gates with a baseline each; to do it by hand,
  see `/no-comments` and [Adopting the ratchet](gates.md#adopting-the-ratchet).
- This repo is also a Claude Code plugin, for use outside any one project. A
  cloud session does not install plugins, so committed copies are the route
  that works everywhere. Don't enable the plugin in a project that ran
  `qg-skills`, or every skill is listed twice. The same goes for Matt Pocock's
  plugin: with it installed, his skills appear twice, once under its prefix.
  That is harmless; the unprefixed copies are the pinned ones.
