# Changelog

## 0.23.1 — 2027-01-03

**On bumping the pin,** do these in order.

1. Reinstall with the new tag, using the install line in the README.
2. Run `qg-skills` and commit `.claude/`.

- **`cc-check`, `crap` and the other commands find your project root when git exports `GIT_DIR`, as in a commit hook (#191).** This includes a linked worktree and a git directory outside the checkout. Baselined functions pass as they do when you run the command by hand, and `exclude` in `quality-gates.json` applies.

## 0.23.0 — 2027-01-03

**On bumping the pin,** do these in order.

1. Reinstall with the new tag, using the install line in the README.
2. Run `qg-skills` and commit `.claude/`.

- **`/retro` looks back for escapes nobody filed (#479).** An escape is a problem that got past every gate. The retro checks each bug fixed and each change undone since the last look-back, files the escapes among them, and gives a verdict on each. The first look-back starts at your last release, or 30 days back when there is none. The retro records the date it reached, in UTC, on `docs/agents/issue-tracker.md`. From then on `qg-agent-docs` keeps your copy of that page and prints the template's changes for you to adopt or not.

## 0.22.0 — 2027-01-01

**On bumping the pin,** do these in order.

1. Reinstall with the new tag, using the install line in the README.
2. Run `qg-skills` and commit `.claude/`.

- **New skill: `unslop` (#455).** It cuts AI tells from text people read, such as release notes, the README and docs pages.
- **Nine skills are now core:** `codebase-design`, `improve-codebase-architecture`, `domain-modeling`, `handoff`, `retro`, `triage`, `writing-for-agents`, `grill-me` and `wait-what`. The `design-helpers` component is gone, and `session-helpers` holds only `wizard`. A `quality-gates.json` that names `design-helpers` still works, and `qg setup --go` removes the name.

## 0.21.0 — 2026-12-28

**On bumping the pin,** do these in order. One pull request can carry them all.

1. Reinstall with the new tag, using the install line in the README.
2. Run `qg-skills` and commit `.claude/`. It adds and registers a new hook, the label guard.
3. Run `qg-agent-docs --tracker <github|gitlab|local>` and commit the files it updates. If you edited `docs/agents/triage-labels.md`, it keeps your file and prints the template's change for you to adopt or not.

**What changed in the hooks**

- **An agent's command that adds the `tolerated-growth` or `loosening` label is refused (#421).** The label guard exits 2 and tells the agent to ask the builder, who adds the label on the pull request's GitHub page. Commands that only read or remove the labels run. The hook also fires in your own Claude Code session. It is not a lock. The [setup page](docs/setup.md#setup-details) lists the commands it refuses and what it does not stop.
- **A hook that cannot read its input blocks the call (#460).** The stage guard, the label guard and the no-background hook exit 2 when their input is empty, is not valid JSON or is nested too deeply to read. The line ends `Run the same command again; if it is blocked again, tell the builder.`
- **A guard counts as registered only when a hook command runs it (#421).** `qg-skills`, `qg-skills --check` and `qg status` look in `.claude/settings.json` for a command that runs `.claude/hooks/stage_guard.py` or `.claude/hooks/label_guard.py`. A comment or another script with a similar name does not count.
- **A hook's message explains what it refuses (#422).** The `implementer`, the `debt-payer`, `/module-map`, the CI page of `/setup-standards` and the gate skills' *complexity ceiling* page leave it to that message, which says what to do instead. The rule against applying the builder's labels is in *ask the builder*.
- **The stage guard's message covers text inside a script (#422).** It adds: "If this is text inside a script, write it to a file with the Write tool."

**What changed in the skills and agents**

- **The `standards` skill opens with an index by situation (#423).** It links every file in the skill under the moment to read it: starting work, before a build, during a build, reviewing, reporting, asking the builder, or changing the standards.
- **Each stop in a review loop ends with its own question (#401).** After an hour without a commit, the agent asks whether to continue. After review round 4 it asks whether to merge or keep going. After a step-back check it asks which approach to take. When the step-back check says stop, `/implement-spec` lets running subagents finish and starts nothing that depends on the branch or ticket.
- **A resumed `/implement-spec` build merges the current tip of main into its integration branch (#401).** It pauses when the merge conflicts.
- **`/implement` runs the test suite and the gates a second time only when its diff broke a rule (#435).** A diff that breaks none goes straight to the review.
- **From round 2 on, the `reviewer` reports the step-back check (#436).** Its report says which hard findings an earlier fix caused. It has a `step back: yes` or `step back: no` line just before its last line, **merge** or **fix first**. The review `/implement` runs does not use this agent, so it does not report the check.
- **On a fix round, the `implementer` writes the CHANGELOG line itself (#413).** It does so only when the fix changes what a consumer sees or does. Its term search marks a stale sentence outside the fix's scope *proposed*, for the orchestrator to file.
- **In the review rules, README covers the docs pages it links (#405).** A changed sentence on such a page blocks a merge when it is wrong about an exit code, whether files get written, message text or the pin steps, as it does in the README itself.
- **A criterion the builder dropped does not block in review (#450).** The answer must be recorded on the ticket's issue. In `/implement-spec`, *Device checks* is now a list, with the same sentences.
- **A problem that review caught before the merge is not filed as an escape, unless a release has had it (#445).** The `standards` skill says so in its index and in *File an escape*.
- **The triage labels template names its example issue as `quality-gates#278` (#401).** So it cannot be read as an issue of your own project.

**What changed in the commands**

- **`qg-skills` and `qg-agent-docs` name the project file and the remedy when a run fails (#428).** The first four below exit 2. `qg status` exits 0.
  - A write that fails partway: `<the project's file>: <reason>. Some files may already be written; …`.
  - `qg-agent-docs --root nope`: `nope: cannot be read: No such file or directory`.
  - `qg-skills` with no `--dest`, run from a deleted folder: `the current folder: cannot be read: No such file or directory`.
  - `qg-skills` with a `.claude/settings.json` nested too deeply to read: `.claude/settings.json is not valid JSON`.
  - `qg status` on a hook that is a link that loops: `hook stage_guard.py: a link that loops`.

  The [setup page](docs/setup.md#setup-details) says how `qg-skills` treats read-only package files, locked files and hard links.
- **`qg setup --go` says what to do when a write fails partway (#460).** It exits 2 and prints `qg setup: <file>: <reason>. Some files may already be written; restore <file> from git, or delete it if it is new, then rerun the same command.` When the file is a link, it names the file the link leads to.
- **A `quality-gates.json` nested too deeply to read is reported as not valid JSON (#460).** `qg setup`, `qg setup --go`, `qg status` and `qg-agent-docs` exit 3. `comment-debt`, `cc-check`, `crap` and `qg tolerated` exit 2.
- **The commands say when `quality-gates.json` is the same file as a baseline (#448).** When it holds a baseline's text, they print the reason and then how to part the two. `qg setup`, `qg setup --go`, `qg status` and `qg-agent-docs` exit 3. `comment-debt`, `cc-check` and `crap` exit 2. The line after each command's own prefix:

  ```
  quality-gates.json: missing field 'format_version'; quality-gates.json and comment-debt.json are the same file; delete both and restore both from the last commit where they were separate files
  ```
- **Correction to the 0.18.0 entry on `qg-references --check-text` (#402).** It also refuses `(see above)` and `the text below` when whitespace splits them. That whitespace can be a no-break space, a line separator (U+2028) or a blank line between two paragraphs. A phrase split by a blockquote marker or a zero-width space is a known miss.

## 0.20.0 — 2026-12-25

**On bumping the pin,** do these in order. One pull request can carry them all.

1. Reinstall with the new tag, using the install line in the README.
2. If a script of yours passes `--dest` to `qg-skills`, give it a path ending `.claude/skills`.
3. Run `qg-skills` and commit `.claude/`.
4. If you check your project on a real device, say in its CLAUDE.md how a build gets onto it.

**What changed in the skills and agents**

- **Acceptance criteria rest on something real (#410).** `/to-tickets` writes each criterion against something that exists or that this ticket or an earlier one builds. It asks the builder about a criterion that only invented input could meet. The `implementer` leaves such a criterion unbuilt, builds the others, and marks each one *met*, *not met*, *partly met* or *awaiting the device check*.
- **An unmet criterion holds the merge (#410, #442).** So does one that is partly met or has no evidence. `/implement-spec` sends the work back once. It asks the builder when the criterion is still not met or needs a decision.
- **Real-device checks run when their work merges (#410, #442).** `/to-tickets` ends a criterion that only a real device shows with `(real device)`. When that work merges, `/implement-spec` puts the build on the builder's device, asks for the check and carries on with other tickets. It asks again when a later commit changes the code that was checked. The build is not done until the builder passes the check or, asked after review round 4, says merge. The full rules are in the `implement-spec` skill, *Criteria before a merge* and *Device checks*.
- **`/implement` checks its diff against `CODING_STANDARDS.md` before review (#429).** It fixes what breaks a rule, then runs the test suite and the gates again. A project without that file skips the step.
- **The stage guard blocks more bulk stages (#430, #433).** It now blocks `(git status); git add .` and `git commit -m"fix it" -a`, and allows `(git add a.py); ls .`. A heredoc that holds one apostrophe no longer changes what it reads in `git add .; ls` or `git add a.py; ls .`. The [setup page](docs/setup.md#setup-details) lists what it refuses and the bulk stages it is known to miss.

**What changed in the commands**

- **`qg setup --go` checks every file it would change before it writes (#426, #440).** On an unsafe write it exits 2, names every problem in one line and changes nothing. Two of `quality-gates.json`, `comment-debt.json` and `silencer-baseline.json` being one file is such a problem. `qg setup` without `--go` also stops this way when it switches a comment language on and cannot use a baseline.
- **`qg-agent-docs` leaves a doc alone when writing its record could overwrite another file (#426, #440).** This covers a record that is a link inside the project, or that is the same file as its doc or as another file the command handles. The doc's row reads `not written; <problem>`, and the run exits 0.
- **`qg-skills` refuses a `--dest` that is not directly in a `.claude` folder (#426).** `qg-skills` and `qg-skills --check` exit 2, name the folder and change nothing.
- **Every command that reads `quality-gates.json` names it and stops when it is a special file, such as a pipe (#426).** `qg setup`, `qg status` and `qg-agent-docs` exit 3. `comment-debt`, `cc-check` and `crap` exit 2.

The [setup page](docs/setup.md#setup-details) lists every path these commands refuse.

**If `qg setup` stops**

- **It says two files are the same file.** Find the last commit where they were separate. Delete both files, restore both with `git checkout <commit> -- <both files>`, and rerun the command. Do the same when it exits 3 because `quality-gates.json` is one file with a baseline and holds the baseline's text. Ask the builder if there is no such commit, or if `qg tolerated` then stops on a bad baseline because your default branch holds the link.
- **It names anything else.** Fix what it names and rerun the command.

**If `qg-agent-docs` prints `not written` and names a record**

1. Copy the text of the doc, and of every other file the row names, to somewhere outside the project.
2. Delete those files. If the row says the doc and its own record are the same file, and `docs/agents/.base` is a link, delete that link too.
3. If you deleted `CLAUDE.md` or `AGENTS.md`, put its text back now.
4. Rerun `qg-agent-docs`.
5. Put your text back in the docs, not in the records under `docs/agents/.base`.

## 0.19.0 — 2026-12-25

**On bumping the pin,** do these in order; one pull request can carry them all.

1. Reinstall with the new tag (the README's install line).
2. Run `qg-skills` and commit `.claude/`. If it stops on a path it names, remove or rename it, or fix its permissions or encoding, and run it again.
3. Run `qg-agent-docs --tracker <github|gitlab|local>` (`setup-standards` runs it too) and adopt or keep the change it prints for `docs/agents/triage-labels.md`. If it prints `not written` for a file, fix what it names and run it again.
4. If a script of yours matches the lines `qg-skills` or `qg-agent-docs` print when they refuse a path, switch it to the new wording the #394 entry gives.

`qg-skills`, `qg-skills --check` and `qg-agent-docs` refuse more unsafe paths, and name every bad path in one line. `implement-spec` and its agents keep a fix's doc edits to what a finding names or the fix made false. Briefs for code that writes into a project carry a scenario row per odd form.

- **A fixer edits only the docs a finding or its fix touches (#397).** `implement-spec` *Fix briefs* and the `implementer` agent's *Fix rounds* let a fix change a doc sentence only where a finding names it or the fix made it false; the fixer lists any other doc change in its report as a proposed change for the orchestrator to file, and a re-check reports any other doc edit as kind 1, except a CHANGELOG line a fix needs when it changes what a consumer sees or does; the `reviewer` agent from round 2, and step 8's `code-review` through its args, check the fix commits' doc edits against this limit. Its real run also feeds a change that writes into a project a link leading outside it, nowhere or in a loop, a folder or special file where a file is expected, and a path it cannot read or write. Run `qg-skills` and commit `.claude/`.
- **Briefs for code that writes into a project carry a scenario row per odd form (#396).** The *Before `ready-for-agent`* list in the `triage-labels.md` template asks for one row for each odd form in the project's rule on writing into a project, with the exit code and what is on disk afterwards. Run `qg-agent-docs --tracker <github|gitlab|local>` and adopt or keep the change it prints for `docs/agents/triage-labels.md`.
- **`qg-skills` and `qg-agent-docs` refuse the paths 0.18.0 listed as not checked yet, and more (#394).** `qg-skills` stops with exit 2, one line on stderr and no file or folder changed on: a link at `.claude/settings.json`, wherever it leads; a link, a folder or a special file at a shipped agent or at `.claude/agents/.shipped-by-quality-gates`; a link or a file at a shipped skill's folder; a shipped name or the instruction file spelled in another case (`claude.md`), on a file system that ignores case; a folder or a special file where an agent no longer shipped was; a file or folder it cannot read, or cannot write when the run would change it; and an instruction file that is a link that loops. A `.claude/settings.json` that is not valid JSON or has the wrong layout is named in the same line as every other bad path. `qg-skills --check` stops with exit 2 and names the path when it is a link, a folder or a special file where `qg-skills` would refuse one, or cannot be read, and names a bad `.claude/settings.json` in the same line; a link left where an agent no longer shipped was counts as a difference, exit 1, and `qg-skills` removes it. `qg-agent-docs` stops with exit 2 on the same instruction-file problems; for a doc file with one of these problems it prints `not written; <problem>`, writes the other files and exits 0; a doc file spelled in another case, such as `.github/PULL_REQUEST_TEMPLATE.md`, is one of them on a file system that ignores case. With no `--dest`, `qg-skills` installs into the `.claude` at the top of the git repository, also when it runs from inside a `.claude/skills`; `qg-skills --dest .` from inside a `.claude/skills` installs into that `.claude`, and so does `--dest ..` from one skill's folder there. A project path given with `..`, a trailing slash or through a link to the project runs as the plain path, and so does one in another case or another form of an accented letter where the file system treats the two as one. A `quality-gates.json` that is a link that loops is reported as one: `qg status`, `qg setup` and `qg-agent-docs` exit 3, and `comment-debt`, `cc-check` and `crap` exit 2; `qg tolerated` exits 2 on a baseline file that is one. `cc-check` and `crap` say `is a link that loops` when given a path that is one. What `qg setup --go` (#426) and the gates' `--update` (#138) write is not checked yet. On bumping the pin, if `qg-skills` or `qg-agent-docs` stops or prints `not written`, fix what it names and rerun it. A script that matches these lines needs the new wording: where `qg-skills`, `qg-skills --check` or `qg-agent-docs` refuses a path it writes or compares, the line for `<path>: cannot be read: <reason>`, `<path> cannot be read as text` or a bad `.claude/settings.json` starts with the command's name and ends with `Nothing was changed. Remove or rename each one, …, then rerun <command>.`; `qg-agent-docs` names the instruction file from the project folder (`CLAUDE.md`); and `is not a file` and `is not a folder` in a `not written` row read `is a folder, not a regular file` and `is a regular file, not a folder`.
- **`implement-spec` names what the `CODING_STANDARDS.md` rules require, not their numbers (#413).** Step 7 describes what the rules it names require, so they read the same in a project whose `CODING_STANDARDS.md` numbers its rules differently or not at all. On bumping the pin, run `qg-skills` and commit `.claude/`.
- **The fix-round doc scope has one home, and the reviewer and step 8 point at it (#413).** `implement-spec` *Fix briefs* states the doc scope; the `implementer` agent carries its two sentences word for word; step 8's re-check, the `reviewer` agent's step 7 and the kind 1 entry in *Review rounds* name the doc scope in *Fix briefs*. On bumping the pin, run `qg-skills` and commit `.claude/`.

## 0.18.0 — 2026-12-14

**On bumping the pin,** do these in order; one pull request can carry them all.

1. Reinstall with the new tag (the README's install line).
2. Run `qg-skills` and commit `.claude/`. If it stops on a path it names, remove or rename it, or fix its permissions or encoding, and run it again.
3. Run `qg-agent-docs --tracker <github|gitlab|local>` (`setup-standards` runs it too) and adopt or keep the change it prints for `docs/agents/triage-labels.md`.
4. If a script of yours matches `Every reference file matches its tagged ADR section.`, or the `qg-skills` lines about a link or a folder at a hook path or a project agent with a shipped agent's name, switch it to the new wording its entry gives.
5. Run `qg-references --check-text` again on any draft you keep, and reword what it now flags.

`qg-skills` and `qg-agent-docs` check every path they will write before the first write and stop with exit 2 on an unsafe one. `qg-references --check-text` refuses a pointer phrase whatever whitespace splits it. The no-background hook also runs in a `claude --agent` session, and only in a trusted folder. Several skill and template sentences are reworded.

- **`qg-references --check-text` refuses a pointer phrase split by a line break, a tab or several spaces (#383).** `this repo`, `this ADR`, `this note`, `see below`, `see above`, `(see below)`, `the text above`, `see Rejected`, `under Rejected` and a date after `on`, `since` and the like are refused whatever whitespace sits between their words. Each match prints on one line with single spaces, at the line where the phrase starts. On bumping the pin, reword any draft it now flags; there is nothing else to do.

- **`qg status` and `qg-skills --check` stop with exit 2 on a skill folder they cannot open (#371).** With `.claude/skills/<name>` unreadable, both print `<path>: cannot be read: Permission denied` (`qg status: ` or `qg-skills: ` in front) and exit 2. Fix the folder's permissions and rerun; there is nothing to do on bumping the pin.

- **`qg-skills` and `qg-agent-docs` check every path they will write before their first write, and stop with exit 2 when one is unsafe (#370, #371).** `qg-skills` stops on a link (to anywhere, or nowhere) or anything that is not a folder at `.claude`, `.claude/skills`, `.claude/agents` or `.claude/hooks`; on anything but a regular file, spelled as shipped, at a hook path (a link, a folder, a FIFO, or `No_Background.py` for `no_background.py` on a case-insensitive file system); on a folder or special file at `.claude/settings.json` (a link to one included), or a `.claude/settings.json` it has no permission to read (a link there to a regular file, or one that leads nowhere or loops, is not checked yet, #394); and on an instruction file (`CLAUDE.md`, or `AGENTS.md` when that is the one present) that is a link leading outside the project or nowhere, is not a regular file, cannot be read, is not UTF-8 text, or cannot be written when it needs the asking-rule line. `qg-agent-docs` stops on the same instruction-file problems, with "needs the Agent skills block or its pull requests section" in place of the asking-rule line. Each stop is one line on stderr and changes no file or folder. When every bad path can be examined, the line is `qg-skills: <path>: <what was found>; <path>: <what was found>. Nothing was changed. Remove or rename each one, or fix its permissions or encoding, then rerun qg-skills.`, naming every bad path; `qg-agent-docs` prints the same shape with its own name. When a path cannot be reached, because the process has no permission to open `.claude`, `.claude/hooks` or `.claude/agents`, or to read the instruction file with `qg-agent-docs`, the line is only `<command>: <path>: cannot be read: <reason>`, naming the first such path and carrying no "Nothing was changed" sentence; and `qg-agent-docs` on an instruction file that is not UTF-8 text prints `qg-agent-docs: <path> cannot be read as text`. A read-only instruction file that already holds the line or block is not refused. With `.claude` or `.claude/skills` linked to a folder outside the project, `qg-skills` writes nothing beside that folder. On bumping the pin, run `qg-skills` and commit `.claude/`; if it or `qg-agent-docs` stops, remove or rename what it names, or fix its permissions or encoding, and rerun it. A script that matched the old line "a link or a folder stands where quality-gates installs a hook" or the old line "the project's own agent, not one quality-gates installed, has the name of an agent quality-gates ships" needs the new wording: `<path> is a link, not a regular file` (and likewise for a folder or a special file) for a hook path, and `<path> is the project's own agent, with the name of an agent quality-gates ships` for an agent.

- **The no-background hook runs in a `claude --agent` session and only in a trusted folder (#357, #361).** The four shipped agents' frontmatter hook also refuses a background `Bash` call when the session itself runs as one of them (`claude --agent implementer`), with the same message. Claude Code runs it only in a project whose folder is trusted; in an untrusted folder a background call goes through. It refuses `run_in_background` as `true` or as the string `"true"` in any casing. `qg status` lists the core component's origin as `ours`. Nothing to do on bumping the pin.

- **`qg-references --check` prints `Every reference file matches its rule block.` on success (#384),** and its help says `--check-text` writes nothing, runs anywhere and ignores `--adr-dir` and `--skills`. On bumping the pin, a script that matched `Every reference file matches its tagged ADR section.` needs the new line.

- **Shipped wording changes in the templates and skills (#355, #366, #386, #388, #398).** The triage-labels template names `quality-gates#278` and `implement-spec` in its example. `setup-standards` step 4 also proves the no-background script refuses a background call, and its Done-when says so. The `standards` skill's `workflow.md` is headed `# Workflow`, and the *Boundary check: spec agreed* has one name in the skill, its description and its index line; it asks for a drafted sentence to be saved outside the working tree, shows sentences agreed earlier again, and the description lists *before a build starts* as a trigger. The step-back stop leaves the pull request in draft (or the ticket paused), like the round-4 stop, and its second question covers a function reworked for the second time as well as a paragraph. `implement-spec` step 3 reuses the integration branch on a resume from step 0, a re-cut after a map stop runs the boundary check again and waits for the builder's go, and *Review rounds* points at the step-back check. `triage/AGENT-BRIEF.md` gains a *Scratch projects* subsection and the `triage` skill is now an adapted copy, so the monthly upstream check lists its files under *Consider*. On bumping the pin, run `qg-skills` and commit `.claude/`; run `qg-agent-docs --tracker <github|gitlab|local>` and adopt or keep the triage-labels change.

## 0.17.3 — 2026-12-08

**On bumping the pin,** do these in order; one pull request can carry them all.

1. Reinstall with the new tag (the README's install line).
2. Run `qg-agent-docs --tracker <github|gitlab|local>` (`setup-standards` runs it too) and adopt or keep the change it prints for `docs/agents/triage-labels.md`.
3. Run `qg-skills` and commit `.claude/`. If it stops on a link or a folder at a hook path, remove or rename what it names and run it again.
4. If a script of yours matches the `[Errno 13]` wording, switch it to "cannot be read". On Python 3.14, if an earlier `qg-agent-docs` run wrote the Agent skills block into `AGENTS.md` or created a `CLAUDE.md` because your own file sat in a folder it could not open, move or delete that block.

Reviews block on a CHANGELOG, README or compendium sentence only when it would mislead you, and two hard review rounds in a row now trigger a step-back check instead of `/retro`. `qg-references --check-text` checks a draft against a rule block's refused words. `qg-skills` refuses a link or a folder where it installs a hook, and an unreadable path is reported as unreadable on every Python.

- **Two hard review rounds in a row now trigger a step-back check, not `/retro` (#381).** The agent answers three questions in its round report (where each hard finding came from, whether a paragraph is being reworked again, whether a different approach would end it) and stops to ask you only when most hard findings came from earlier fixes or a spec gap, or a paragraph is reworked again. The round-4 stop is unchanged. `/implement-spec`'s closing comment suggests you run `/retro` when the build took more than two review rounds. On bumping the pin, run `qg-skills` and commit `.claude/`.

- **The spec-agreed boundary check shows each new sentence in its section before the builder agrees it (#379).** The `standards` skill's *Boundary check: spec agreed* now shows, for new sentences in a rule, a skill or other agent-facing prose, where each sits, each section whole with the new words marked, and every clause it contradicts or leaves stale, with the issue's scenario table walked through the section. The repo-wide term search and its *changes* / *still true* list now come before agreement. On bumping the pin, run `qg-skills` and commit `.claude/`.

- **`qg-references --check-text <file>` checks a draft against the words a tagged rule block refuses (#380).** Exit 0 when nothing matches; exit 1 with one line per match (file, line number, matched text); exit 2 when the file is missing or unreadable. It needs no compendium or skills folder. The `standards` skill's *Boundary check: spec agreed* now says to run each sentence bound for a tagged rule block through it before the builder agrees it. On bumping the pin, run `qg-skills` and commit `.claude/`.

- **A path quality-gates cannot reach is reported as "cannot be read" on every Python, not as absent (#343).** On Python 3.14, a file or folder inside a folder you have no permission to open no longer reads as missing. `qg status` in a project whose `.claude` folder cannot be opened now stops with exit 2 and one line, `qg status: <path>: cannot be read: Permission denied`, instead of listing every skill, agent and hook as missing (3.14) or printing a traceback (3.9 to 3.13). When only `CLAUDE.md`, a hook or `.claude/settings.json` cannot be reached, `qg status` shows the rest of its report and marks that row *unknown*, where 3.14 called it missing. When `CLAUDE.md` cannot be reached, `qg-skills` stops with the same kind of line before writing anything, instead of writing the asking-rule line into `AGENTS.md`. Every such message now reads `<path>: cannot be read: <reason>`: a gate's baseline that cannot be read says `locked/b.json: cannot be read: Permission denied` instead of `[Errno 13] Permission denied: 'locked/b.json'`, and `qg-agent-docs` says `<file>: cannot be read: Permission denied` where it said "cannot be read", "cannot be read as text" or "cannot be resolved" for a path it had no permission to read (it still says "cannot be read as text" for a file that is not UTF-8 text). `qg-agent-docs` now reads the instruction file (`CLAUDE.md`, or `AGENTS.md` when there is no `CLAUDE.md`) before it writes anything: when that file cannot be reached or read, or is not UTF-8 text, it exits 2 with one line, `qg-agent-docs: <path>: cannot be read: Permission denied` or `qg-agent-docs: <path> cannot be read as text`, and writes nothing. Another file it scans for a clash at the top of the repo or in `.github/ISSUE_TEMPLATE` that cannot be reached now stops it the same way, on every Python. Before, it printed a traceback or, on 3.14, could carry on as if the file were absent. When `CODING_STANDARDS.md` or the escaped template itself cannot be reached, that row now says `not written; <path>: cannot be read: Permission denied` and the rest is written. On bumping the pin: a script that matched the old `[Errno 13]` wording needs the new one, and on Python 3.14, if an earlier `qg-agent-docs` run put the Agent skills block into `AGENTS.md` or created a `CLAUDE.md` because your own `CLAUDE.md` or `AGENTS.md` sat in a folder it could not open, move or delete that block.

- **`qg-skills` refuses a link or a folder where it installs a hook, before it writes anything (#356).** A symlink at `.claude/hooks/stage_guard.py` or `.claude/hooks/no_background.py`, whether it points inside the project, outside it or nowhere, used to be followed: the file it pointed to was overwritten with the hook, or created when the link was dangling and its folder existed. A folder there crashed `qg-skills` with an `IsADirectoryError` traceback, and a folder at `stage_guard.py` crashed it after `no_background.py` was already written. Now `qg-skills` exits 2 with one line, `qg-skills: <path>: a link or a folder stands where quality-gates installs a hook. Nothing was changed. Remove it, or rename it, then rerun qg-skills.`, naming every such path, and writes no skill, agent, hook, `settings.json` or `CLAUDE.md` change. When `.claude/hooks` cannot be opened, it says `qg-skills: <path>: cannot be read: Permission denied` instead of a traceback. Nothing to do on bumping the pin unless `qg-skills` stops with this line: then remove or rename the link or folder it names and rerun `qg-skills`.

- **`/implement-spec` review rounds block on a CHANGELOG, README or compendium sentence only when it would mislead a consumer (#374).** Such a sentence the branch adds or changes blocks when it is wrong, or has no `file:line` behind it, about an exit code, whether files get written, message text a script may match, or the steps on bumping the pin. Any other wrong or imprecise one is a kind 5 finding, filed and not fixed in the branch. A skill, agent, `CODING_STANDARDS.md` or GLOSSARY sentence that still states an old rule blocks as a missed update, and one the branch adds or changes with no `file:line` behind it blocks as broken now. The orchestrator tells the builder in one line what each wording finding would mislead and whether it blocks or is filed, and a fix round changes the CHANGELOG only when a fix changes what a consumer sees or does. The `reviewer` agent's step 6 names the line behind each sentence the branch adds or changes in those files, CHANGELOG, README and the compendium, and sorts them the same way. `CODING_STANDARDS.md` rule 1 says an entry gives what a consumer sees now and what to do on bumping the pin, and names old behaviour only inside a step that needs it. On bumping the pin, run `qg-skills` and commit `.claude/`.

- **`/implement-spec` reverts only the fix commits behind a regression (#362).** When a re-check finds a regression a fix brought in, only the fix commits that brought it are reverted. The regression is filed as an issue, and the hard finding the fix chased goes to the next round, so a build or PR cannot merge with it open. The other fixes stay. When that finding was a kind 3 the builder answered, the builder chooses between fixing the regression in the branch now and reverting those commits; either way the chased finding goes to the next round. When reverting a fix commit conflicts with a later one, both are reverted, the regression is filed and both chased findings go to the next round. Each re-check is given every finding still open, chased findings carried over from an earlier round included, and the draft PR is marked ready only when the latest re-check is clean and no finding is open. A kind 3 question weighs fixing in the branch against filing, so one answer settles both. The `implementer` agent commits each finding's fix on its own. On bumping the pin, run `qg-skills` and commit `.claude/`.

- **The `implementer` runs a term search on every ticket that changes a rule or a definition, and a fix brief hands over each finding's problem (#346).** The implementer lists each hit as *changed* or *still true* in its report, with or without review findings. An `/implement-spec` fix brief gives each finding as its problem and failure scenario, with any wording the reviewer suggested marked as a hint, and the fixer fixes the problem. For a finding about an absolute claim ("must", "only", "blocks until"), the fixer also searches the claim's action words (merge, file, fix). On bumping the pin, run `qg-skills` and commit `.claude/`.

- **A brief that changes a skill's steps, an agent's loop or a hook carries a scenario table (#365).** The triage-labels template's *Before `ready-for-agent`* section asks for one row per case with its expected outcome, covering failure and partial states as well as the happy paths. On bumping the pin, run `qg-agent-docs --tracker <github|gitlab|local>` (`setup-standards` runs it too): a `docs/agents/triage-labels.md` you never edited gets the paragraph written; an edited one is kept, and the run prints the template's change for you to adopt or not.

## 0.17.2 — 2026-12-06

**On bumping the pin,** do these in order; one pull request can carry them all.

1. Reinstall with the new tag (the README's install line).
2. Run `qg-agent-docs` (`setup-standards` runs it too) and adopt or keep the change it prints for `docs/agents/triage-labels.md`.
3. Run `qg-skills` and commit `.claude/` (the skills, `.claude/agents/` and `.claude/hooks/no_background.py`).

`/implement-spec` and `/implement` now check that the spec and tickets are ready before the build starts, so spec decisions are made on the issue and not inside review rounds. The shipped agents refuse a background `Bash` command, and a brief that borrows a rule says where the rule now leads.

- **`/implement-spec` and `/implement` check the spec and tickets are ready before the build starts (#353).** The `standards` skill's `workflow.md` gains a *Boundary check: spec agreed*, the route's first boundary check: every acceptance criterion can be judged pass or fail, every term the work brings in is defined, new sentences in a rule, skill or other agent-facing prose are written in the issue and agreed by the builder, each ticket holds one concern, and a change to a standard names the page it edits (the decisions compendium when the project has one, else its ADRs). Once the builder has agreed the new sentences, the session searches the repo for every other place that states the same rule or uses the same term, puts the list on the issue, and the build starts when the builder says go. `/implement-spec` has a step 0 and `/implement` a first step that point to the check and copy none of it; the build's own session does the check, with no subagent. On bumping the pin, run `qg-skills` and commit `.claude/`.

- **The shipped agents refuse a background `Bash` command (#340).** `implementer`, `debt-payer`, `diagnoser` and `reviewer` each declare, in their own frontmatter, a `PreToolUse` hook for `Bash` that runs `.claude/hooks/no_background.py` and refuses a call with `run_in_background: true` (or the string `"true"`, which Claude Code reads as true), saying: "run it in the foreground with a longer timeout; a subagent that ends its turn does not wake for it". A subagent that ends its turn does not wake for a background command, so it never reported (#304). The main session is never affected, and a project's own agents are not touched. Each agent declares two hooks under the `Bash` matcher: one runs the script and is the only one that can refuse, the other only prints the missing-script message and never refuses, so a refusal carries only the foreground message. The script is a second hook beside the stage guard, copied by `qg-skills`. On bumping the pin, run `qg-skills` and commit `.claude/` (the agents and `.claude/hooks/no_background.py`); until the script is in `.claude/hooks/`, a subagent's `Bash` calls go through unchecked and Claude Code shows the user a message saying `.claude/hooks/no_background.py` is missing and to run `qg-skills` and commit `.claude/hooks/`, so commit the agents and the script together.

- **A brief that borrows a rule says where the rule now leads (#310).** The triage-labels template gains a section, *Before `ready-for-agent`*, whose sentence tells a brief that borrows a rule from another step or skill to say what the rule leads to here (a draft marked ready, a merge or a stop) when that differs from where it came from. On bumping the pin, re-run `qg-agent-docs` (`setup-standards` runs it too): a project that never edited `docs/agents/triage-labels.md` gets the section written; an edited file is kept and the run prints the template's change for you to adopt or not.

## 0.17.1 — 2026-12-04

**On bumping the pin,** do these in order; one pull request can carry them all.

1. Reinstall with the new tag (the README's install line).
2. Run `qg-skills` and commit `.claude/` (the skills and `.claude/agents/`).

`/implement-spec` review runs now sort findings by their effect into five kinds. Only something broken now, or an update the branch missed, is fixed during the review. Minor and unrelated items are filed for a later fix-up, and after round 4 the run asks the builder whether to merge or keep going, so a review no longer loops on wording.

- **Files you cannot reach are reported, not treated as absent, on Python 3.14 (#285).** `comment-debt` lists such a source file as unmeasured and keeps its baseline entry; `qg status` shows such a baseline or config file as *unknown*; an unreadable `quality-gates.json` stops `qg setup`, `qg status` and the gates with "cannot be read"; a language marker such as `pyproject.toml` that cannot be read stops `qg setup` and `qg status` with "cannot be read" instead of being skipped; `cc-check` and `crap` say a path cannot be reached instead of "path not found"; `qg-agent-docs` leaves the PR and escaped-issue templates unwritten. Nothing to do on bumping the pin.
- **`/implement-spec`: a review finding's effect decides whether it blocks; every fix round fixes hard findings only; after round 4 the run asks the builder (#312).** A *review round* is counted from the first review (round 1), each re-check of fixes adding one; steps 7 and 8 are one count for the branch, and a ticket on its own PR keeps its own. In every round the orchestrator sorts each finding by its effect, not by the label `code-review` gave it or where it sits, into the five kinds of the skill's *Review rounds* bullet, the one place they are written: something broken now (a weakened test included, and a doc sentence without a `file:line` only when the branch adds or changes it), or an update the branch missed, is a hard finding and is fixed in the branch; a doc-and-code disagreement with no clear right side goes to the builder at once when the choice changes the branch and is then fixed in the branch to match the answer, and is filed otherwise; a stale doc unrelated to the branch and a minor error with no real effect (design points, code smells and splits made only to pass a gate included) are judgement calls, filed without blocking. The `reviewer` agent labels each finding by those kinds, reports a kind 3 as a question for the builder, and never ends **fix first** for a kind 4 or 5; step 8 and the per-PR rounds treat a round with no blocking finding as clean once its findings are filed. In every round, judgement calls are filed as issues for a fix-up session after the merge, never fixed in a fix round; a round in which a fix was made is re-checked like any fix. After round 4 with a hard finding still open, the run stops and asks the builder whether to merge with the remaining findings filed (listed in the PR body) or keep going, with what the open findings risk and a recommendation; a ticket on its own PR then merges on the builder's word, and on keep going the open hard findings are fixed in the next round. This one rule replaces step 8's stop after three re-checks and the per-PR review's three-re-check pause; the `standards` principle *Stop and report when a loop runs on* says the same. Run `qg-skills` and commit `.claude/`.
- **Shape checks run after every four merged tickets in every run, serial included (#307).** The rule was "after each parallel batch", so a `serial` run (the default since #278) got one shape check after the skeleton ticket and none until the end-of-branch review. It is now one rule: after the skeleton ticket merges, after every four tickets merged since the last check (a drift fix's merge does not count), and whenever the map changes. `/implement-spec`, `/module-map` and `standards` carry the new reference. Every finding a shape check of the integration branch reports is drift and is fixed before new tickets start; the `reviewer` reports it with no kind, and the five review-finding kinds sort review rounds only. Covered by the `qg-skills` run above.
- **The `implementer` checks every sentence a review finding touches (#308).** When a brief hands it review findings, it searches every term each finding names across the changed files and every doc that repeats it (the decisions compendium or ADRs, skills, glossary, README and changelog), marks each hit *changed* or *still true*, compares each sentence it moves or restructures clause by clause, and reports both, after its build and before it runs the suite and gates, and again for any sentence a step 6 or step 8 fix changes; the fix-round lists do not count against the report's 350-word cap. `/implement-spec`'s fix brief (steps 7 and 8, and per-PR rounds) asks for that report and gives it to the re-check. Covered by the `qg-skills` run above.

## 0.17.0 — 2026-11-30

**On bumping the pin,** do these in order; one pull request can carry them all.

1. Reinstall with the new tag (the README's install line).
2. Run `qg-skills` and commit `.claude/` (the skills, including the new
   `/module-map`, and `.claude/agents/`).
3. Run `setup-standards` (or `qg-agent-docs`) so a `CODING_STANDARDS.md`
   scaffold is written where none exists (#304, #305); an edited one is kept.

- **Edited upstream skills are now adapted skills: ours, watched for ideas (#325).** `implement`, `implement-spec`, `tdd`, `review-against-spec`, `to-tickets`, `retro` and `setup-standards`, and the pstack principles, are no longer redone by hand on each upstream update. `qg-upstream` reports copies to replace under *Replace* and upstream changes to adapted skills under *Consider*, and `qg-upstream --compare <skill>` prints how an adapted skill differs from the newest upstream version. `setup-standards` now carries `LICENSE-mattpocock`. Run `qg-skills` and commit `.claude/`.
- **The `reviewer` reads a project's current-policy docs, not its archived ADRs (#329).** It reads the page of the project's decisions compendium that the change touches, or its ADRs when it has no compendium, treats archived ADRs and a decision log as history, and reports docs that disagree with the current-policy docs or the code. The `implementer` records a change to a standard there instead of writing an ADR addendum. Run `qg-skills` and commit `.claude/agents/`.
- **A new core skill, `/module-map`, settles a build's modules before tickets are cut (#122, ADR-014).** It runs after `/to-spec` and before `/to-tickets` on a build of four or more tickets, or one that runs tickets in parallel. It posts the build's map as a `## Module map` comment on the spec issue, in sections (Modules, Seams, Tested interface, Small pieces, Choices) closing with the **Skeleton ticket** line, records the builder's agreement as a reply on the issue, and then updates the project's module map file (the one its `CLAUDE.md`, `AGENTS.md` or decisions index names, else `docs/module-map.md`) and `GLOSSARY.md`. The file has an **Outside the map** section for folders it does not govern. `/to-tickets` picks the map up when it is given the spec issue's number. The size rule's largest route now names it. Run `qg-skills` and commit `.claude/`.
- **`implement-spec` ends with a section of ours: agents, the module map and shape checks (#122).** It spawns the `implementer` agent in a worktree the orchestrator creates on its base branch (the integration branch), has the merger push each ticket branch and open its PR, and passes Opus at medium effort for the skeleton ticket and any ticket that changes an interface or the wiring. When a build of four or more tickets, or one that runs tickets in parallel, has no module map, it stops before building and asks for `/module-map` and a re-cut with `/to-tickets`; it stops the same way when no reply agreeing the map is dated after the comment's latest dated Choices line. When the user is back, the orchestrator closes the replaced tickets and resumes from step 1. A ticket that needs a module the map lacks is paused, its worktree and branch removed or the branch rebased on its base branch, until the map is agreed again. It runs tickets in parallel only when the map is agreed, the skeleton ticket is merged, the tickets fill in different modules and none changes an interface or the wiring, and pauses the frontier for a `reviewer` shape check after the skeleton ticket, after each parallel batch (at least four tickets) and when the map changes; a drift fix goes through its own branch and the CI-gated merge, and another shape check follows. At the end it posts the review rounds and rework commits on the spec issue for the builder. The copied steps are unchanged except where the #278 entries below say. Run `qg-skills` and commit `.claude/`; an orchestration prompt for a build of four or more tickets now needs `/module-map` first.
- **The shipped agents carry the module-map rules (#122).** Each finds the map in the spec's Module map comment, then the project's module map file. `implementer` stops and reports when a ticket needs a module the map lacks, adapters included, and confirms that a deliberate break changed the file before it reads the failing test. `reviewer` reports code in a module the map does not name, or in the wrong mapped module, as **hard**, names the round a **shape check**, and in its real run feeds a change that writes, overwrites or deletes project files odd and hostile inputs (case-only name differences, a separator or `..` in a path, unreadable bytes, valid syntax in the wrong layout, a symlink, an absolute path, a trailing slash, a Unicode-normalisation variant). `debt-payer` splits code into functions inside the same module and never adds a file the map does not name. Models and effort are unchanged. Run `qg-skills` and commit `.claude/agents/`.
- **`/implement-spec` takes a concurrency setting and runs serially unless the kickoff sets a limit (#278).** The run states the setting in its first message: `serial` (one live subagent at a time) or `at most N`. Exploration, implementers, mergers, shape checks, reviewers and diagnosers all obey it, a running subagent is left to finish, and under `serial` step 7's `review-against-spec` axes run one at a time, each in a fresh subagent, in place of its parallel spawn. Upstream's "maximum concurrency" lines are gone; the reference on running tickets in parallel adds the setting to its conditions. Run `qg-skills` and commit `.claude/`; `/implement-spec` runs serially unless the kickoff sets a limit.
- **`/implement-spec` reviews each ticket that has its own pull request before merging it (#278).** A ticket whose brief says it ships as its own PR is built on that PR's base and gets a fresh `reviewer` before step 5 pushes its branch, with rounds until no hard finding remains and step 8's re-check rules (a reverted regression sends the finding it chased to a new round; every re-check counts toward three, after which remaining judgement calls are filed and the ticket pauses for the builder if a hard finding is still open); every round fixes or files each judgement call, a fix made after a clean round gets another round, and the ticket never merges with a hard finding open. An own-PR ticket's shape check is its per-PR review, and the merger opens the PR against the ticket's base. Tickets merged into the integration branch keep the end-of-branch review and re-checks. The implementers for step 7 and 8 fixes now work in a worktree on a fix branch cut from the integration branch tip, merged by step 5 before the re-check, because git allows one worktree per branch. An own-PR ticket that waits on a ticket merged into the integration branch pauses and asks the builder whether to retarget its PR or wait. A fix round is reverted through its merge commit (`git revert -m 1`) on a new fix branch, or for a per-PR round through its fix commits on the ticket branch, never the base-tip merge. Run `qg-skills` and commit `.claude/`; `/implement-spec` reviews each own-PR item before merging.
- **A failure the `implementer` cannot explain goes to the `diagnoser` (#278).** The `implementer` agent stops after one attempted fix that leaves a test or gate failing and reports the symptom, the reproduction, the fix it tried (left uncommitted), its worktree path, its branch and the last commit before the attempt; `/implement-spec` spawns the `diagnoser` under the concurrency setting (also for a failure the merger's CI checks found; a failure a reviewer's real run finds stays a review finding), gives a confirmed cause to an `implementer` on a recreated worktree with the base branch's tip merged in (the merger's failure is read from `gh run view <run> --log-failed`), and pauses the ticket for the builder when the `diagnoser` cannot confirm a cause or the fix fails again (one hand-off per ticket, and per implementer that has no ticket). The `diagnoser`'s description names the hand-off. Routine red-green failures stay in the `implementer`'s own loop. Run `qg-skills` and commit `.claude/agents/`.
- **The gate skills point at one fix order and no longer advise extracting helpers (#228, #201).** A function that fails `cc-check` or `crap` is fixed in this order, written once in the `standards` principle *fix order*: delete branches, give a repeated rule one home, check input once where it enters, write the missing test for CRAP, and split only along a real idea by the deletion test. `crap`, `cc-python`, `cc-typescript`, `cc-swift` and `cc-rust` link it, and the `debt-payer` agent points at it instead of advising extracting functions along seams. Run `qg-skills` and commit `.claude/`.
- **_Stop and report_ has a second trigger (#183).** Two review rounds in a row that end with hard findings call for `/retro` before a third round, commits or not. No action beyond the `qg-skills` run above.
- **Reviews now check for weakened tests and gate-dodging splits (#125, #228).** The `standards` skill has a *review checks* page whose first two checks are whether a changed test checks less than before (including each accepted planted bug whose reason does not hold), and whether a function was split only to pass `cc-check` or `crap`; the #229 entry below adds the reviewable principles and the project's rules, four checks in all. The `reviewer` agent and `/implement-spec` step 7 name the page as a standards source, and the review's report carries one output line per check. Run `qg-skills` and commit `.claude/`.
- **Reviews work from `CODING_STANDARDS.md` and one cited baseline (#229).** The `standards` skill's *review checks* page now holds the whole review baseline: the reviewable principles and the `CODING_STANDARDS.md` format (short numbered judgement rules, each with its reason and source; a rule a script can check is a gate and leaves the file). The `reviewer` agent reads `CODING_STANDARDS.md` and `GLOSSARY.md`, cites rule numbers in its findings and uses `CLAUDE.md` for navigation only; the `implementer` reads the rules its ticket names first, checks its whole diff against the file before committing, and checks the merged diff again after merging the base branch; the `retro` skill now says who reads and who owns `CODING_STANDARDS.md` (the implementer reads it and the reviewer judges it, not that it is read in review only); `/to-tickets` gives each ticket a *Rules to watch* line. The README's skills table marks `/to-tickets` and `/retro` "Pocock, changed". Run `qg-skills` and commit `.claude/`.
- **`CODING_STANDARDS.md` is scaffolded from the review checks page's format, and an edited one is never overwritten (#304, #305).** `qg-agent-docs` and `setup-standards` write it at the project root when none exists: a heading and the format paragraph (short numbered rules, each with **Reason** and **Source**; a rule a script can check leaves the file). A scaffold you have not edited is updated when the page's format changes; a project's own file is kept byte for byte and reported in one line. Nothing is written for a link leading outside the project, a folder, a file that is not text, or a root file that differs only in letter case. Run `setup-standards`; a `CODING_STANDARDS.md` is scaffolded; move review-only rules out of `CLAUDE.md` into it.
- **The `crap` skill's coverage install line works on Homebrew Python (#103).** It installs the pinned coverage (`uv pip install coverage==7.10.7`, or `.venv/bin/pip install coverage==7.10.7` without uv) into the project's environment, since the PATH copy from the install line cannot import the project under test; a test keeps the version equal to the `coverage` extra's pin. No action beyond the `qg-skills` run above.
- **A shell comment after a heredoc opener ending in `\` is counted correctly, and an unterminated `<<''` body no longer counts as comments (#223).** The opener line is read with the reader's own quote and comment tracking, so a `\` ending a comment no longer joins the next line, and an empty quoted delimiter (`<<''`, `<<""`) opens a heredoc that ends at the first empty line or the end of the file (a last line with no final newline included), as bash reads it. No action.
- **`qg setup` no longer prints a GitHub step to projects without GitHub workflows (#272).** A project with no `.github/workflows/` folder (no CI, or another CI such as GitLab) gets a plain note instead: run `qg tolerated --against <base branch>` in CI on each pull or merge request, with the request's labels in `QG_PR_LABELS`. A project with a workflows folder still gets the step to paste. No action beyond the `qg-skills` run above.

## 0.16.0 — 2026-11-30

**On bumping the pin,** do these in order; each step applies only to a project
that uses what it names, and one pull request can carry them all. The lines
below say why each step is needed.

1. Reinstall with the new tag through the `coverage` extra (the README's
   install line); the `coverage` on your PATH becomes 7.10.7 (#266).
2. Run `qg-skills` and commit `.claude/` (the skills and `.claude/agents/`).
3. With one baseline file shared by two languages, or split files you want to
   share, follow the #263 line below; it replaces 0.15.0's step 6.
4. Run `comment-debt`. Delete a new comment it reports (Python string-plus-comment
   lines, #271; comments inside Swift raw-string interpolation, #277); for a
   TypeScript silencer that is really there, `comment-debt --rerecord` and ask the
   builder for the `tolerated-growth` label (#260).
5. Run `cc-check` and `crap` as the project's hook and CI do, for each
   language. For each TypeScript, JavaScript or Swift file named `UNMEASURED`,
   exclude it (generated) or delete the `GENERATED CODE` comment (hand-written),
   then fix or `--rerecord` what appears (#276, #277).

- **`implement-spec` step 8 treats a re-check whose every finding is a nit as clean: it files the nits as one issue and goes on, instead of fixing and re-checking again (#299).** Before, any finding sent the run round another `code-review high`, and the third round could end in a question to the builder. Run `qg-skills` and commit `.claude/`.
- **`implement-spec` step 5 merges a ticket's PR only when CI passes: `gh pr checks <n> --watch --fail-fast && gh pr merge <n> --merge` (#299).** Before, the merger could merge on a misread `gh pr checks` table before CI had finished. Run `qg-skills` and commit `.claude/`.
- **A real comment on a Python line whose string holds `# pragma: no cover` or `# pragma: no branch` now counts as comment debt (#271).** The silencer reader matched the pragma on the whole line and the comment reader then dropped every comment on a silencer line, so with the silencer recorded in `silencer-baseline.json`, `s = "# pragma: no cover"  # a real comment` passed the comment gate. The pragma in the string still counts as a silencer, because coverage.py honours it there: it excludes that line and its statement from the report (every string form: single, double, triple-quoted, f-string). Now only a comment that itself holds the pragma is left out of the comment count, so a docstring or bare-string line holding the pragma (`"""Excluded."""  # pragma: no cover`, or a docstring that mentions it) now counts as a string comment line too. On the bump, run `comment-debt`: a string-plus-comment line or such a docstring line prints `FAIL <file>: <n> comment lines, baseline allows <m>`, so delete that comment or docstring, as for any new comment. Silencer counts do not change. Run `qg-skills` and commit `.claude/` (the `no-comments` skill now says this).
- **The TypeScript and JavaScript comment reader now reads a `/` after `of` used as a name, after `await` used as a name and after a generic's closing `>` as division, so a trailing `// #lizard forgive` there is counted as a silencer, as is any other comment (#260).** `return of / 2; // #lizard forgive`, `const y = await / 2; // #lizard forgive` and `const y = a.b<c> / 2; // #lizard forgive` were read as the start of a regex, so the marker went uncounted and the function lizard dropped after it passed every gate; the same read dropped ordinary comment debt on such a line, and a `// GENERATED CODE` comment there went unseen by the `UNMEASURED` rule (#276). A real regex after `of` in a `for` loop, after `await` with no space after the `/`, and after a spaced `>` or `=>` is still read as a regex. On the bump, a consumer with `no-comments-typescript` chosen may see new comment debt or new silencers on lines that divide after `of`, `await` or a generic: run `comment-debt`, and for a marker or comment that is really there, record it once with `comment-debt --rerecord` (the pull request then needs the builder's `tolerated-growth` label; an agent never applies it). Delete a `#lizard forgive` that hides a function over the limit and fix the function.
- **coverage.py is pinned to `7.10.7` in the `coverage` and `dev` extras, and the tests workflow installs it through the extra (#266).** It was `coverage>=7.10`, so a fresh install took the newest release (7.17.5 on 2026-11-27); 7.10.7 is the last release that installs on Python 3.9, so it is the one exact pin that works on every supported Python. The repo's own CRAP scores did not change: 600 functions compared under 7.17.5 and 7.10.7, 0 differ. On the bump, reinstall with the pin (the install line in the README, `uv tool install --with-executables-from coverage "quality-gates[coverage] @ git+https://github.com/CapitalCantrip/quality-gates@<new tag>"`); the `coverage` it puts on your PATH is now 7.10.7, which may be older than the one you had. A project that adds quality-gates to its dev dependencies and needs another coverage gets a resolver conflict: move its own requirement or install with `uv tool install`. If your CI runs `pip install coverage` on its own, that is your install and is not changed; if you want the same coverage as the gates, pin it `coverage==7.10.7`.
- **A Swift file holding a comment that contains `GENERATED CODE` is now `UNMEASURED` in `crap --lang swift`, and the run fails (#277, #261).** lizard stops reading a file at such a comment, so every function after it passed unseen (a CC-10 function after `// GENERATED CODE` scored nothing, and alone in a run the file gave `no functions analysed`, exit 2). The gate now names the file and the comment's line, still scores the functions before it, keeps its baseline entries and records none for it, and `crap --json` lists it under `"unmeasured"`. A function the comment sits inside is not scored at all. `cc-check` does not read Swift and SwiftLint's own check is unchanged. On the bump, run the Swift checks: for each file named `UNMEASURED`, move it out of the scan with `exclude` in `quality-gates.json` (generated files), or delete the comment (hand-written files); an `exclude` entry grows the tolerated list, so `qg tolerated` fails until the builder adds the `tolerated-growth` label to that pull request (ask the builder; an agent never applies it). While the comment stays, a listed function over the threshold in that file blocks `--update`, and `--rerecord` writes the baseline but exits 1 with a `FAIL <file>::<function>: <number>, new` line naming it. Once a comment is deleted, the functions it hid appear, and one over the threshold is new, or worse than its entry: `--update` refuses it, so fix it, or `--rerecord` and ask the builder for the label. The same words in a string, in lower case, with two spaces, or as `// @generated` change nothing. The rule also names a file where lizard reads on, for an unclosed block comment at the end of the file or a comment after or inside an extended regex literal (`#/ab/#`). The Swift comment reader now follows a raw string's interpolation (`#"a \#(x)"#`, with the string's own number of `#`, however many: #290), so `comment-debt` now counts a comment written inside one, where it counted none before: with `no-comments-swift` chosen, a Swift file with such a comment fails as new comment debt, so delete the comment (the same step as for any new comment). Run `qg-skills` and commit `.claude/` (the `cc-swift` skill now says this).
- **A TypeScript or JavaScript file holding a comment that contains `GENERATED CODE` is now `UNMEASURED` in `cc-check` and `crap`, and the run fails (#276, #261).** lizard stops reading a file at such a comment, so every function after it passed unseen (a CC-10 function after `// GENERATED CODE` gave `Clean. Exit 0`). Both gates now name the file and the comment's line, still score the functions before it, keep its baseline entries and record none for it, and `crap --json` lists it under `"unmeasured"`. On the bump, run the TypeScript checks: for each file named `UNMEASURED`, move it out of the scan with `exclude` in `quality-gates.json` (generated files), or delete the comment (hand-written files); an `exclude` entry grows the tolerated list, so `qg tolerated` fails until the builder adds the `tolerated-growth` label to that pull request (ask the builder; an agent never applies it). While the comment stays, a listed function over the threshold in that file blocks `--update`, and `--rerecord` writes the baseline but exits 1 with a `FAIL <file>::<function>: <number>, new` line naming it. Once a comment is deleted, the functions it hid appear, and one over the threshold is new, or worse than its entry (a function the comment sat inside): `--update` refuses it, so fix it, or `--rerecord` and ask the builder for the label. The same words in a string, in lower case, with two spaces, or as `// @generated` change nothing. A function the comment sits inside is scored only up to it. The rule also names a file where lizard reads on, for a comment inside a template literal's `${ }`, an unclosed block comment, or JSX text in a TSX or JSX file (#288). Run `qg-skills` and commit `.claude/`. Swift has its own line above (#277).
- **`cc-check` and `crap` judge only their own `--lang` entries in a shared baseline and keep the rest, so two languages share `cc-baseline.json` and `crap-baseline.json` (#263).** A check of one language no longer reports the other's entries as PAID, and `--update` or `--rerecord` no longer drops them; entries of a language no run checks stay. On the bump, this replaces 0.15.0's step 6 "stop and ask the builder (#263)": (a) with one shared file, run each language's check (`cc-check --lang <lang> <source dirs> --baseline cc-baseline.json`, and `crap` the same way with its coverage flag) and `--update` where it reports PAID; to add a second language's entries to a file that holds the first's, run that language's command with `--rerecord`, for example `cc-check --lang typescript <source dirs> --baseline cc-baseline.json --rerecord`, since `--update` refuses a new function, and ask the builder for the `tolerated-growth` label when main already has the file; (b) with a split file (any baseline of another name), copy its entries into `cc-baseline.json` or `crap-baseline.json`, delete it, point the hook and CI at the shared name, run each language's check, and ask the builder for the `tolerated-growth` label on that pull request, since `qg tolerated` reports the merged entries as new (an agent never applies it). Run `qg-skills` and commit `.claude/`.
- **The gates give the same exit codes and messages on Python 3.13 and 3.14 as on 3.9 to 3.12 (#269).** A symlink loop is `cannot resolve path …`, exit 2, and a baseline in a folder that cannot be searched is `Permission denied`, exit 2, where 3.13 keyed the loop under a wrong path and 3.14 printed a traceback or "No baseline". Nothing to do on the bump; consumers whose `python3` is Homebrew's get the right result.
- **`review-against-spec` spawns its two reviews as the `reviewer` agent type on Sonnet, with the Spec review on the reviewer's own model when the spec changes an interface or the wiring.** Run `qg-skills` and commit `.claude/`.
- **`review-against-spec` runs both axes in turn when it cannot spawn sub-agents; `implement-spec` merges and then deletes the branch, and points fix briefs at `CODING_STANDARDS.md` rules 11 to 13.** Run `qg-skills` and commit `.claude/`.
- **The `implementer`, `reviewer`, `diagnoser` and `debt-payer` agents' descriptions carry only their triggers (197 words down to 143), so every session loads less.** Run `qg-skills` and commit `.claude/agents/`.
- **The complexity references say how a TypeScript, JavaScript or Swift file lizard stops reading will be reported (`UNMEASURED`, failing), and that `cc-check --format json` without `--baseline` only reports, until #138 (#275, #270).** No gate result changes in this step: the TypeScript and JavaScript rule is the #276 line, and Swift's is the #277 line. Run `qg-skills` and commit `.claude/`.

## 0.15.0 — 2026-11-27

**On bumping the pin,** do these in order; each step applies only to a project
that uses what it names, and one pull request can carry them all.

1. Run `qg-skills` and commit `.claude/` (the skills and `.claude/agents/`).
2. Run `qg-agent-docs --tracker <github|gitlab|local>` (or `/setup-standards`),
   and on a GitHub tracker `gh label create escaped`; commit
   `.github/ISSUE_TEMPLATE/` and `docs/agents/.base/escaped.md`.
3. Paste the step from the `setup-standards` skill's `ci-tolerated.md` at the
   end of the steps of the job that runs the gates, in a workflow that runs on
   pull requests, add `types: [opened, synchronize, reopened, labeled,
   unlabeled]` to that workflow's `pull_request` trigger, and commit it.
4. Run `comment-debt --update` once and commit `silencer-baseline.json` and
   `comment-debt.json`: it records every language's silencers at once (Python's
   pragmas; Swift's disable lines, TypeScript's ignore markers, Rust's allow
   attributes and lizard's forgive marker, for each comment row the project
   chose). Where main already has `silencer-baseline.json`, `--update` records
   no new silencer: run `comment-debt --rerecord` instead, check that `git diff
   comment-debt.json` shows no count that grew, and ask the builder for the
   `tolerated-growth` label on that pull request (an agent never applies it).
5. Run `cc-check` and `crap` as the project's hook and CI do. A Python file
   that does not parse or is not UTF-8 now fails as `UNMEASURED` (#212), as does
   any file a gate cannot read: fix it or exclude it.
6. First, if two languages share a baseline file, stop and ask the builder
   (#263): a check of one language reports the other's entries as PAID, either
   language's `--update` or `--rerecord` drops them, and a file of another name
   is not read by `qg tolerated`, so do not split it either. Otherwise, for
   TypeScript and JavaScript, run `cc-check --lang typescript <source dirs>
   --baseline <file>` and `crap --lang typescript <source dirs> <coverage flag>
   --baseline <file>`; for Swift, `crap --lang swift <source dirs> <coverage
   flag> --baseline <file>`. Entries reported as PAID take `--update`; a
   function reported as new or worse takes `--rerecord` and the builder's
   `tolerated-growth` label. Commit each baseline file.
7. Where an entry of an earlier release says to delete a baseline and run
   `--update`, run `--rerecord` on `cc-check`, `crap` or `comment-debt` instead
   and ask the builder for the `tolerated-growth` label on that pull request.

- **An escape log: an `escaped` label and a four-question issue template
  (#196).** An escape is a problem that got past every gate and was found
  later. `/setup-standards` now creates the `escaped` label, and
  on a GitHub tracker `qg-agent-docs` writes `.github/ISSUE_TEMPLATE/escaped.md`: what happened,
  how it was found, the earliest point it could have been stopped (idea, spec,
  module map, ticket brief, build, review, gate), and which gate should have
  caught it, the fourth question listing the gates in `quality-gates.json` plus
  "none could". `docs/agents/escape-log.md` counts escapes by stage and by gate,
  each with `unanswered`. A template named
  `escaped` that it did not write is kept and reported, with no second one
  written; a path that leads outside the project, or a template it cannot read,
  is reported and left alone; a GitLab or local tracker gets no GitHub issue
  template. `qg-agent-docs` now exits 3 on a malformed `quality-gates.json`.
  If `docs/agents` is a link outside the repo, `qg-agent-docs` now updates none
  of its files nor the PR template; replace the link with a folder to get
  updates. The `standards` skill gains *file an escape*: an agent files one when
  it fixes a problem a merged change introduced, and never applies
  `tolerated-growth` or `loosening`. No score, threshold or scanned file
  changes.
- **radon and lizard are pinned to exact versions, and TypeScript and Swift
  counts move (#198, #123, #173).** The package asks for `radon==6.0.1` and
  `lizard==1.26.1`, so the date of an install no longer chooses the counter; it
  used to ask for `radon>=6` and `lizard>=1.24.2`. lizard 1.25.0 to 1.26.1 split
  TypeScript functions that 1.24.x had merged with their neighbour, count the
  `?` of a ternary between comparisons, and stop counting words in JSX text.
  They also count `guard` and `if` condition-list commas and string
  interpolation in Swift, and report computed properties as functions, so some
  functions appear that no baseline holds, some disappear, and some score higher
  or lower. On a public Swift project, rows above CC 8 went from 73 to 96. This
  is the last time a counter moves without a release saying so. A project that
  adds quality-gates to its dev dependencies and needs another radon or lizard
  now gets a resolver conflict: move its own requirement, or install with
  `uv tool install`.
- **A file the complexity gates cannot read now fails as unmeasured (#212).**
  `cc-check` and `crap` used to pass a Python file that did not parse or was
  not UTF-8 as clean; each now names it as `UNMEASURED` in the ratchet's
  wording and exits 1, with no traceback, and `crap --json` lists it under
  `"unmeasured"`. A baselined function in such a file keeps its entry.
  lizard still scores malformed TypeScript and Swift leniently.
- **Four agents ship (ADR-013):** `implementer`, `reviewer`, `debt-payer` and
  `diagnoser`. `qg-skills` copies them into `.claude/agents/` and
  `qg-skills --check` fails on a stale copy. If the project already has its own
  agent with one of those names, as its filename or the `name:` in its
  frontmatter, `qg-skills` stops, changes nothing and names
  the file: rename or remove it, then rerun. An orchestration prompt that
  names the `builder` agent now names `implementer`. No score, threshold or
  scanned file changes.
- **`qg status` lists each agent under the core** as installed, missing or
  different, and `components.json` gains the part kind `agent`.
- **`/setup-standards` asks you** whether to rename or remove a project agent
  that has a shipped agent's name.
- **`qg-skills` reads `.claude/settings.json` before copying anything.** A
  broken or wrongly shaped one used to stop it after the skills were already
  overwritten; now nothing changes until you fix it.
- **A `qg tolerated` CI step fails a pull request that grows the tolerated
  list without the builder's label** (ADR-011 addenda 2026-11-25 and
  2026-11-26, ADR-009 addendum 2026-11-26). Growth is a baseline entry that is
  new or higher, or a new or wider prefix in `exclude` or
  `settings.no-comments.exclude`; adopting a gate with no baseline on the
  base is not growth. The step prints one line saying what grew; the builder
  applies `tolerated-growth` (or `loosening` on a loosening pull request) to
  say yes, and an agent never applies either. `qg setup` never
  edits a workflow: when no such workflow runs `qg tolerated`, it prints the
  step to paste, and when the step does not pass `QG_PR_LABELS` or the
  trigger lacks those types, it says what to add; `qg setup --json` lists the
  same under `notes`. No score, threshold or scanned file changes.
- **`--update` will not recreate a baseline that main has; `--rerecord`
  records one afresh** (`cc-check`, `crap`, `comment-debt`; ADR-009 addendum
  2026-11-26). Deleting a committed baseline and running `--update` used to
  record every new and worse function; now it exits 2 and says to restore the
  file with `git checkout <branch> -- <file>`, or to run `--rerecord`. A first
  baseline, where the default branch has none, is recorded as before.
  `--rerecord` records measured entries afresh and keeps unmeasured ones; in
  `comment-debt` it records the silencer baseline too. An unreadable baseline
  stops it: delete the file first. Only `comment-debt` keeps the entries of a
  language it did not choose; `cc-check` and `crap` drop the entries of a file
  outside their scan, so a baseline file two languages share loses the other
  language's entries, on `--update` as well as `--rerecord` (#263).
- **Python's `# pragma: no cover` and `# pragma: no branch` are silencers
  (ADR-010 addendum 2026-11-26).** `comment-debt` now reports a marker that
  switches off one of our own gates as its own finding, held in
  `silencer-baseline.json` (a count per file that only shrinks) and no longer
  counted as a comment line. A function over the limit could pass `crap` by
  hiding its untested branches under the pragma; now each pragma fails the
  gate unless it is recorded. The pragma counts wherever it sits on a line, a
  string or docstring included, as coverage.py reads the line. `# noqa`, `# type: ignore` and `# fmt:` are
  neither comment lines nor silencers. Until `silencer-baseline.json` exists
  `comment-debt` exits 2. Your comment-debt count drops by any pragma that
  carried prose. `qg setup` now records `silencer-baseline.json` beside
  `comment-debt.json` when it switches a comment language on.
- **Swift's `// swiftlint:disable` is a silencer (ADR-010 addendum 2026-11-26,
  #235).** `swiftlint:disable` switches off SwiftLint's `cyclomatic_complexity`,
  and the comment gate used to exempt it, so a failing function passed with one
  above it. With `no-comments-swift` chosen, `comment-debt` now reports it at
  its file and line, in every form (plain, `:next`, `:this` and `:previous`,
  with or without rule names, whatever rule it names), held in
  `silencer-baseline.json` and no longer exempt. Only a `//` line comment
  counts: SwiftLint ignores a disable in a block or doc comment, so there it
  stays an ordinary comment line. `swiftlint:enable` in every form stays
  exempt; a `swiftlint:disable` in a string literal is neither a silencer nor
  comment debt. A disable that carried prose used to count as a comment line and
  no longer does. `/cc-swift` and `/setup-standards` now say to record the
  disable lines they tell a consumer to add.
- **TypeScript's `istanbul ignore`, `c8 ignore` and `v8 ignore` comments are
  silencers (ADR-010 addendum 2026-11-26, #236).** They take lines and branches
  out of the coverage report `crap --lang typescript` reads, and the comment
  gate counted each as an ordinary comment line, so a function over the limit
  passed with its untested branches hidden. With `no-comments-typescript`
  chosen, `comment-debt` now reports a `//`, `/* */` or `/** */` comment that
  opens with `istanbul`, `c8` or `v8`, then `ignore` and `if`, `else`, `next`,
  `file`, `start` or `stop` (a reason or a count after it), at its file and
  line, held in `silencer-baseline.json` and no longer a comment line. It counts
  a form any one of the coverage tools reads (nyc and `istanbul-lib-instrument`,
  `c8`, Vitest's `v8` provider), checked against the real tools. A multi-line
  marker is a silencer on the line its marker word sits on, and no other: its
  reason lines stay comment debt. A marker in a string, template or regex
  literal is neither a silencer nor comment debt, though a coverage tool may
  still read it there: `c8` matches `/* c8 ignore start */` anywhere on a line,
  Vitest's `v8` provider matches `istanbul`, `c8` or `v8` then `ignore start`
  or `stop` on any raw source line, and its `istanbul` provider matches
  `istanbul ignore start` or `stop` the same way, so `const s = 'v8 ignore start';`
  hides the code below it and the gate counts it nowhere (a known gap, ADR-010 addendum); `eslint-disable`, `@ts-expect-error`, `@ts-ignore` and
  `prettier-ignore` stay exempt. A TypeScript consumer's comment debt falls and
  its silencer baseline records the markers, by the same lines. `/no-comments`
  and `/setup-standards` now say so.
- **Rust's complexity `allow` attributes are silencers (ADR-010 addendum
  2026-11-26, #237).** `#[allow(clippy::cognitive_complexity)]` and
  `#[allow(clippy::too_many_lines)]` switch off the two lints `cc-rust` denies,
  and nothing counted them, so a failing function passed with one above it. With
  `no-comments-rust` chosen, `comment-debt` now reports each at its file and
  line, held in `silencer-baseline.json`. Outer and inner attributes count, each
  lint alone or in a longer list (`allow(dead_code, clippy::too_many_lines)`),
  inside `cfg_attr` too, and `#[expect(…)]` of either lint counts as `allow`
  does, since clippy stops reporting under it; so does the old name
  `clippy::cyclomatic_complexity`. An `allow` inside another macro's attribute
  (`#[my_macro(allow(…))]`) does not. The attribute is code, so a comment on its
  line still counts as a comment line. An attribute split over several
  lines is found at its first line; one attribute naming both lints is one
  silencer. The attributes are read from the code, so a lint name in a string,
  raw string or comment is not a silencer, nor is `allow` of any other lint or
  `deny` of these two. Under `cc-rust setup`'s deny attributes, clippy also stops
  reporting under `#[allow(clippy::pedantic)]` and `#[allow(clippy::restriction)]`,
  a per-function `#[clippy::cognitive_complexity = "N"]` and a raised threshold in
  `clippy.toml`; `#[warn(clippy::cognitive_complexity)]` (or `too_many_lines`)
  downgrades the deny to a warning, so plain `cargo clippy --all-targets` exits 0
  (checked with clippy 0.1.98). None is counted yet (#255), and a Rust consumer without
  `no-comments-rust` still has its allow attributes uncounted. `/cc-rust` and
  `/setup-standards` now say to record the attributes they tell a consumer to
  add.
- **lizard's `#lizard forgive` comment is a silencer (ADR-010 addendum
  2026-11-26, #244).** lizard drops the next function that ends, so `cc-check
  --lang typescript` and `crap` for TypeScript, JavaScript and Swift never scored
  that function, and `comment-debt` counted the comment as an ordinary comment
  line. With `no-comments-typescript` or `no-comments-swift` chosen,
  `comment-debt` now reports a `//` or `/* */` comment that opens with
  `#lizard forgive` (lower case; white space or a line break may come before it;
  any text may follow) at its file and line, held in `silencer-baseline.json` and
  no longer a comment line. It counts what lizard 1.26.1 honours, checked
  against the real tool: `#lizard forgive global`, `#lizard forgives(metric)`,
  `/** */` and `///` forms drop no function and stay comment lines. The function
  stays unscored, as before: the marker is how it is counted, and `qg
  tolerated` counts growth. TypeScript's `istanbul`, `c8` and `v8 ignore`
  markers and Swift's `swiftlint:disable` count as before, with the forgive
  marker beside them. This replaces the one criterion #212 left open (scoring a
  forgiven function): it is not scored. Two reader limits are filed:
  a `/` after `of`, `await` or a generic's `>` is taken for a regex start, so a
  trailing forgive there is not counted though lizard honours it (#260), and a
  forgive in JSX text, a template literal's `${ }`, after `//` and U+2028, U+2029
  or a lone carriage return, in a Swift extended regex, or above an expression
  lizard abandons is counted though lizard ignores it. lizard stops reading a
  file at any comment containing `GENERATED CODE`, so no function after it is
  scored (#261). A TypeScript, JavaScript or Swift consumer with the comment row
  chosen and a `#lizard forgive` in its code sees its comment debt fall and its
  silencer baseline record the markers, by the same lines. `/no-comments`,
  `/setup-standards`, `/cc-swift` and `/cc-typescript` now say so.

## 0.14.2 — 2026-11-26

- **Three more principles in `standards` (ADR-002 addendum 2026-11-26):**
  *fix root causes*, *guard the context window* and *sequence verifiable
  units*, adapted from Lauren Tan's pstack. No score, threshold or scanned
  file changes. On bumping the pin, run `qg-skills`.

## 0.14.1 — 2026-11-25

Six more of Matt Pocock's skills ship. No score, threshold or scanned file
changes. On bumping the pin, run `qg-skills`.

- **`grilling`, `research` and `prototype` ship (ADR-003 addendum
  2026-11-25).** `grill-with-docs`, `wayfinder`, `triage` and
  `improve-codebase-architecture` call them by name; without the copies those
  calls failed in cloud sessions and wherever Pocock's plugin was not
  installed. On bumping the pin, run `qg-skills`. A project that kept his
  plugin only for these three can turn it off.
- **`grill-me`, `wait-what` and `wizard` ship.** The first two run only when
  you type them, so they add nothing to a session's context. `wizard` writes a
  script that walks you through steps only a person can do. With these, a
  project that used his plugin for the skills quality-gates did not copy can
  check whether it still needs it.

## 0.14.0 — 2026-11-24

The comment gate reads Rust fully and now TypeScript, Swift and shell, and
setup shows each language's debt before offering to record it or clean it
first (#185 to #189, #210, #213 to #215). On bumping the pin, run
`qg-skills`, then `/setup-standards`: it moves any `--exclude` patterns from
the pre-commit hook into the choice file (`comment-debt` now refuses
`--exclude`) and offers the comment languages your project uses. The gate
now also checks untracked files, and one it cannot read fails as
`UNMEASURED`. Commit the smaller baseline if `--update` drops zero entries.

- **Clean first is built (#189).** A comment language can now be accepted by
  paying down a scope you pick before the rest is recorded as debt; the
  `no-comments` skill's *Clean first* section has the steps, and an issue for
  what is left opens only if you ask. `comment-debt --report <language>` ends
  with every file that has comment lines, so that issue names them all.
  `/setup-standards` asks whether to switch on `rust-safety` when Rust code
  has `// SAFETY:` lines, and if you say yes it writes `quality-gates.json`,
  adds the convention, then chooses Rust. `qg explain no-comments` explains
  the gate. On bumping the pin, run `qg-skills`, then `/setup-standards` and
  accept the comment languages you want. As the #185 entry says,
  `comment-debt --exclude` is gone.
- **`comment-debt --report` counts what `qg setup` counts.** It now leaves out
  what a hook or CI `--exclude` flag leaves out, as setup's report and
  choosing already did. Nothing to do on bumping the pin.
- **No write keeps a zero baseline entry.** The first `--update` with no
  baseline file no longer writes `0` for a file both counted zero and
  unmeasured, and the next `--update`, or `qg setup --go` switching a comment
  language on, removes any stored entry of `0`, including one for a language
  not chosen. A zero entry allowed nothing, so the gate's verdicts do not
  change; commit the smaller baseline.
- **`comment-debt --status` lists an area's files with the most comment lines
  first** among those with equal rationale lines, then by path, so "pick the
  top file" picks the biggest, and lists areas with equal totals by name.
  Nothing to do on bumping the pin.
- **`qg status` with no choice file lists `no-comments`' missing parts under
  "Needs attention".** With no choice file the comment gate checks Python, so
  a missing hook, CI step or baseline is a real gap. The exit code is
  unchanged. Nothing to do on bumping the pin.
- **`comment-debt` reads TypeScript, Swift and shell (#187).** Three new
  components, `no-comments-typescript`, `no-comments-swift` and
  `no-comments-shell`, are offered by the next `/setup-standards` run to a
  project with that language. Each is off until chosen; choosing it with
  `qg setup --go --choose <id>` records that language's comments as debt, so
  only new ones fail. A comment marker inside a string, template literal,
  regex literal, interpolation or heredoc does not count; bare tool pragmas
  (`eslint-disable`, `eslint-enable`, `@ts-expect-error`, `@ts-ignore`,
  `prettier-ignore`, `swiftlint:disable`, `swiftlint:enable`,
  `# shellcheck disable=`) and a shell shebang on line 1 are exempt, and
  `/// <reference … />` counts as a doc comment. Shell covers `.sh`, `.bash`
  and `.zsh` files and files with no suffix whose first line is a shell
  shebang. Nothing to do on the bump unless you choose one; run
  `comment-debt --report <language>` first to see what choosing it records.
  A project that chooses one of them without `no-comments` reruns
  `/setup-standards`, which adds `comment-debt` to the pre-commit hook and CI
  when either lacks it.
  A file whose whole name is a suffix, such as `scripts/.sh` or `pkg/.py`,
  now counts as that language when `qg setup` and `qg status` find the
  languages a project uses, and in the comment gate for every language, as
  it already did there for Python.
- **`comment-debt` reads Rust fully (#186).** With `no-comments-rust`
  chosen, every Rust comment counts once per line: block comments and doc
  comments (`///`, `//!`, `/** */`) as well as `//` lines. A `//` inside a
  string, raw string or char literal no longer counts, and a bare
  `// @generated` is exempt. `rust-safety` in
  `settings.no-comments.conventions` now takes effect: `// SAFETY:` and the
  `//` lines after it, directly above an `unsafe` block or `unsafe impl`, do
  not count. A Rust project with `// SAFETY:` comments adds `rust-safety` to
  the choice file before it chooses `no-comments-rust`, so those comments are
  not recorded as debt.
- **`comment-debt` reads its exclusions from the choice file (#185, #210).**
  It now checks untracked files as well as tracked ones, reads
  `settings.no-comments.exclude` from `quality-gates.json`, and refuses
  `--exclude`. A project whose pre-commit hook passes `--exclude` must run
  `/setup-standards` on the bump, which moves the patterns into the choice
  file.
- **An untracked file the comment gate cannot read fails as `UNMEASURED`
  (#210).** Make the file readable, or list it in
  `settings.no-comments.exclude`.
- **`/implement-spec` re-checks its review fixes before it marks the PR
  ready.** A new step 8 runs `/code-review high` over only the fix commits,
  checking that every finding from both reviews is resolved and that the
  fixes brought in nothing new. It repeats until a re-check is clean; after
  three that are not, it asks the builder and leaves the PR in draft. When a
  re-check finds a regression the fixes themselves brought in, it reverts
  that fix round and files an issue for the finding instead of fixing
  forward. Nothing to do beyond the pin bump and `qg-skills`.
- **`qg setup` shows a comment language's debt before it asks (#188).**
  For each comment language it offers, setup prints that language's report:
  the total, the count by kind and by area, and the five files with the most
  comment lines and the most rationale lines (workaround, deliberately, for
  now, TODO ...), and the areas with the most rationale lines. The report
  counts the files choosing would record. It comes with the two ways to
  accept: record as debt, or clean first by paying comments down with the
  `no-comments` skill and then choosing. Python docstrings and bare strings
  count as kind `string`. `comment-debt --report <language>` prints the same
  report, and
  `qg setup --json` carries it under `debt_reports`. Nothing to do beyond the
  pin bump and `qg-skills`.
- **The report and `--status` name the files they could not read (#214).**
  `comment-debt --report` and `comment-debt --status` add one line, for
  example `# 1 file could not be read: scratch.py`, so the builder sees a
  file before choosing that the gate would fail as `UNMEASURED`. Their totals
  are unchanged. Rationale lines are now found on the right line in a file
  with a form feed or a Unicode line separator. Nothing to do on bumping the
  pin.
- **`qg status` no longer calls a comment language installed that was never
  chosen (#213).** The hook, CI step and baseline that `no-comments-rust`
  shares with `no-comments` used to show it as installed or partly installed
  with no choice file. Status now shows it as missing until the choice file
  chooses it, the same rule setup uses. Nothing to do on bumping the pin.
- **`/implement-spec` also runs Claude Code's `/code-review high` before it
  hands back.** Step 7 now runs `review-against-spec` and then the built-in
  correctness review, and one implementer fixes the findings of both. A sprint
  takes longer, and the builder starts fewer review rounds after it. Nothing
  to do beyond the pin bump and `qg-skills`.
- **Decisions are a compendium over an archive (ADR-012).** The numbered ADRs
  moved to `docs/adr/archive/`; `docs/adr/` now holds one page per question,
  which is where the current rules live. Every generated reference file's
  second line now names its compendium page instead of an ADR. Nothing to do
  beyond the pin bump.
- **A broken baseline no longer crashes a gate (#174).** A baseline that is
  not valid JSON, is not an object, holds a value that is not a number, or
  cannot be reached, read or written now makes `comment-debt`, `cc-check` and
  `crap` exit 2 with one line naming the file, instead of a traceback or, for
  a `null` or `NaN` value, a wrong verdict. `comment-debt` no longer crashes when the
  terminal's encoding is plain ASCII. Nothing to do on bumping the pin.

## 0.13.0 — 2026-11-04

The choice file, explainers and admission records (#137, #139, #114). The gates
now score only the files git would commit, each once, and stop outside a git
repo (#87, #120). Baselines may show `PAID` after the bump; the steps below say
what to do.

- **Admission records (#114, ADR-010).** `components.json` is now
  `format_version` 2. A new top-level `admissions` list records each outside
  source once: radon, lizard, `mattpocock/skills`, `cursor/plugins`, and the
  test-only ruff, ESLint and SwiftLint. Each has a name, a kind (`upstream`,
  `dependency` or `test-only`), a licence, one sentence on the author's
  practice, and either a last release date or a `stable` reason; radon and
  lizard also keep the minimum version and the version CI tested. Loading
  fails, on every run, when a record lacks a field, when an upstream is not
  MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause or ISC, when a dependency's
  licence is not OSI-approved, when an `origin` or `adapts` entry names a
  source with no admission, or when a source in `upstream.json` has none.
- **Quiet sources are flagged (#114).** `qg-upstream --upkeep` reports any
  source whose recorded `last_release` is over 12 months old and that is not
  marked stable, and the monthly `upstream` workflow opens or updates one issue
  for them. It reads the recorded date and never asks the source, so renewing
  means looking up the real newest release and updating `last_release`.
- **If you read `components.json`:** accept `format_version` 2 and read
  `admissions` and each component's optional `explainer` (README § The component
  manifest). A dependency part's `origin` no longer carries `version`: take it
  from its admission's `minimum_version`, as `>=` that version. Read through
  quality-gates, the origin still has `version`, so `qg status` prints the same
  origins.
- **If you read `qg status --json`:** `format_version` is 2; the report adds
  `languages`, `languages_from` and `unrecorded_languages`; a component's
  `status` may now be `offered, declined` or `not yet offered` (below); and
  each component adds `install_status`, what is installed whatever the choice,
  and `needs_attention`, the part lines the table prints.
- **`qg explain <name>` prints a component's explainer (#139, ADR-007).**
  `qg explain crap` prints the plain-words page for the `crap` gate from the
  installed package, offline (README § Explainers). A component names its
  explainer in `components.json`. Exit 0 when it printed one; 1 for a name that
  is not a component, or a component with no explainer yet; 2 for a usage error;
  3 when the manifest or the explainer cannot be read. Nothing to do beyond the
  pin bump steps below.
- **The choice file (#137, ADR-007, ADR-010).** A committed
  `quality-gates.json` at the project root records the languages, the chosen
  and declined components, the excluded paths, the commit time limit
  (2 seconds) and the comment gate's `exclude` and `conventions`
  (README § The choice file). The new `qg setup` proposes them in one table
  (component, description, cost) and writes the file on `--go`, and nothing
  else. It refuses to switch off the core or a gate the project has, or to
  remove a language that still has code, until recorded reasons ship (#115).
  Without a choice file, `--go` records what is installed as chosen; a gate
  whose only part present is the skill `qg-skills` copied does not count as
  installed, so it is offered and can be declined freely. Every
  other component that applies and that the file does not list is offered,
  whatever is installed, such as one whose skill `qg-skills` copied: an offer
  is recorded only when `--choose` or `--decline` names it, and setup names
  the offers not yet answered. With nothing to record and no offer open, it
  says the file is up to date. A recorded choice or decline is kept
  while its component does not apply. One id given to both `--choose` and
  `--decline` exits 3.
  It copies `--exclude` prefixes from the `comment-debt` commands of the hook
  and CI into the file and leaves the flags; a command chained to it with
  `&&`, `||`, `|` or `;` keeps its own flags, and a `\` continuation line
  counts. A language name it does not know,
  given to `--add-language` or `--remove-language` or written in the file,
  exits 3 with one line listing the names it knows. Test folders count toward
  the proposed languages; fixture folders do not (ADR-007 addendum
  2026-11-01).
- **`qg status` reads the choice file.** Languages come from the file, with a
  warning naming the files in any language it does not record; without the
  file, from detection. A component the file declines shows *offered,
  declined*, and one it does not list shows *not yet offered*; either has
  what is installed beside it when anything is, such as *offered, declined
  (partly installed)*. *Needs attention* shows for the core, a chosen component or one with
  some part installed, never for a declined or offered one with nothing
  installed. `--json` adds `languages`, `languages_from` and
  `unrecorded_languages`, and each component's `install_status` and
  `needs_attention`. A malformed choice file exits 3.
- **Shell and Rust are detected from files** (#137, ADR-010): `.sh`, `.bash`,
  `.zsh` and a shell first line such as `#!/bin/sh`, and `.rs`. Detection
  leaves out the skills, hooks and pre-commit hook quality-gates keeps.
- **The gates look at the files git would commit (#87, #120, ADR-011,
  ADR-001 addendum 2026-11-01).** Tracked files plus untracked files the
  `.gitignore` does not ignore; the skip list is gone. Each file is scored
  once, even when named twice or reached through a link. Fixture folders
  (`fixtures`, `fixture`, `__fixtures__`, `testdata`, in any case) are excluded by default,
  and setup writes that default into the choice file. Outside a git repo every
  command that looks for the project's root exits 2 with one line saying so,
  instead of using the current folder: the gates, `comment-debt`, `qg status`,
  `qg setup`, `qg-agent-docs` without `--root`, and `qg-skills` without
  `--dest`, which now writes `.claude/skills` at the top of the git repo even
  when run from a subfolder. `qg explain`, `qg-upstream` and `qg-references`
  read no project and run anywhere. A malformed `quality-gates.json` stops the
  gates with exit 2 and one line naming the problem. The gates take the repo
  from the first path given, so scanning another repo's folder follows that
  repo's `.gitignore` and `quality-gates.json`, and `--baseline` keys are
  written relative to that repo too. Outside the repo, through a link or a
  scanned path in no repo, `node_modules`, `.venv`, `build`, `.git` and the
  other dependency and build folders are still never walked. A path named on the command
  line that git ignores is not scored, and the gate names it in one line on
  stderr; `--json` output stays valid and exit codes are unchanged. On a
  case-insensitive filesystem, as on macOS, a path typed in another case, such
  as `SRC` for `src`, is scanned under the spelling on disk. A git submodule
  is scanned from inside it, by its own git: a scan from the superproject
  scores none of its files and names it on the *Skipped* line, marked
  `(a submodule: scan it from inside)`. Before this release its files were
  scored with the superproject's.
- **`exclude` entries match whole path segments.** `build` leaves out the
  folder or file `build`, never `buildscripts/` or `build_utils.py`; a
  trailing `/` changes nothing. Each entry is a path from the repo root: one
  starting with `/`, `./` or `../`, or with an empty, `.` or `..` segment,
  makes `quality-gates.json` malformed (exit 2 from the gates, 3 from
  `qg setup`). Root marker files such as `package.json` go
  through the same scope, so an excluded or git-ignored one adds no language.
  `comment-debt --exclude` keeps matching plain prefixes.
- **The `qg` entry point moved** from `quality_gates.status:main` to
  `quality_gates.qg:main` (sprint 1, ADR-011).
- **Manifests are validated on load** (sprint 1, ADR-011): a malformed
  `components.json` or `upstream.json` stops `qg status` and `qg-upstream`
  with one plain line and a non-zero exit, never a traceback.
- **When you bump the pin:**
  1. Reinstall the commands with `uv tool install --force` and the new install
     line, so `qg` points at its new entry point.
  2. Run `/setup-standards`. Its new step shows the table; say "go" and it
     writes `quality-gates.json` from what is installed. Commit it. From
     this release on, a component a release adds stays off after the bump,
     even when `qg-skills` copied its skill: `/setup-standards` offers it,
     and "go" or a decline records your answer.
  3. Run the gates. A file that was scored twice or a fixture folder that was
     scanned now shows `PAID`: lower the baseline with `--update` and commit
     it. A build or vendored folder that git would commit is now scored: add
     it to `.gitignore` or to `exclude` in `quality-gates.json`.
  4. Run the gates inside the git repo; outside one they stop with exit 2.

## 0.12.0 — 2026-10-25

No threshold or scanned file changes. `crap` now grades a function with no
coverage figure `UNMEASURED` instead of scoring it worst case, and the install
ships coverage (#104, #118, #75, #76, #77, #78, #81, #85, #105; ADR-005 addendum
2026-10-25, ADR-001 addendum 2026-10-25).

- **`UNMEASURED` grade (#81, #105).** A function the coverage report holds no
  usable figure for (a file the report never saw, a null xccov figure, a
  SwiftPM function sharing a line with another's opening) gets no CRAP score:
  `—` in the table, `"crap": null` and `"grade": "UNMEASURED"` in `--json`. It
  fails the gate (exit 1). The table lists it after the FAIL rows and `--top`
  never hides it; the summary adds "N unmeasured in F file(s): …"; `--json`
  adds a top-level `"unmeasured"` file list and sets `"pass"` to false.
  `--no-coverage` and `cc-check` are unchanged.
- **The baseline never records or loses an unmeasured function.** `--update`
  lowers and removes measured entries as before, adds none for an unmeasured
  function and keeps an existing entry as it is, writes the file, then exits 1
  listing `UNMEASURED` keys. A check run does not report a baselined unmeasured
  function as `PAID`. A report made in another checkout can no longer put every
  function into the baseline as accepted debt.
- **A coverage report of the wrong shape exits 2** in the coverage.py,
  Istanbul and xccov readers, as llvm-cov already did, naming the reader's
  input, never a traceback (#75).
- **xccov output is read as UTF-8 whatever the locale,** and output that is not
  UTF-8 exits 2 (#76). A report key that cannot be resolved (a NUL byte, a
  symlink loop, a path the locale cannot encode) exits 2 (#85, tests only).
- **`crap` and `cc-check` write UTF-8 whatever the locale,** so the table
  prints under `LC_ALL=C` (#78).
- **An empty or whitespace-only `--baseline` exits 2 naming the flag** in
  `crap`, `cc-check` and `comment-debt` (#77).
- **New extra: `quality-gates[coverage]`.** The install line adds it and
  `--with-executables-from coverage`, so `coverage` is on PATH beside the gates.
  README § Setup details says when to install coverage in the project's own
  environment instead, how to measure child processes
  (`[tool.coverage.run] patch = ["subprocess"]`) and why to clear data with
  `coverage erase`.

- **New contract: `components.json`.** The package ships a component manifest,
  `format_version` 1: every component, its parts (down to each gate's settings
  file, CI step and pre-commit step), a one-line description, its languages and
  its origin (ours, an upstream or a dependency). A tool that
  reads it should check `format_version`; a change of shape raises it and gets
  a note here. README § The component manifest documents the fields. Tests
  keep it in step with the shipped skills, `upstream.json` and the README's
  *From* column.
- **New command: `qg status`.** Run in a project, it prints each component as
  installed, missing, different, partly installed, unknown or not applicable,
  with what it does and where it came from, and the project's pin beside the
  installed version (or *pin not found*). `qg status --json` gives the same
  report for agents. It only reads, works offline and always exits 0;
  `qg-skills --check` stays the gate.

**When you bump the pin:**

1. Reinstall with the new line:
   `uv tool install --with-executables-from coverage "quality-gates[coverage] @ git+https://github.com/CapitalCantrip/quality-gates@v0.12.0"`.
   A project that pins `quality-gates` in its dev dependencies needs no extra;
   its own `coverage` stays.
2. Run `qg-skills`.
3. Run the CRAP gate. A function that used to score worst case for want of a
   figure now shows `UNMEASURED` and fails, even if the baseline holds it. Fix
   the measuring (run the tests and `crap` in the same checkout, coverage in
   the tests' environment) or take the file out of the scan. A Swift function
   under `#if os(macOS)` or `canImport(UIKit)` has no figure on Linux, so a
   Linux CRAP job now fails on it: run that job on macOS, or leave the file out
   of the Linux scan. Do not re-record
   the baseline for this: its entries stay while the function is unmeasured and
   are lowered or removed once it is measured.
4. A tool that reads `crap --json` must accept `"crap": null`, the
   `UNMEASURED` grade and the new `"unmeasured"` list.

`qg status` is there when you want to see what the project has.

## 0.11.1 — 2026-10-22

No score, threshold or scanned file changes.

- The install line lives only in `/setup-standards`. `/crap`, `/cc-python`,
  `/cc-swift`, `/cc-typescript` and `/no-comments` point to it instead of each
  carrying a pinned copy, and a test checks that every pin in the shipped
  skills matches the package version.
- `/crap` no longer has a Rust section. It told agents to run `crap --lang
  rust`, which `crap` has never accepted; Rust has no CRAP score, and `/crap`
  now says to use `/cc-rust`. `/cc-rust` has one threshold table (cognitive
  complexity over 10 fails, a function over 25 lines fails), dropping a second
  table whose warning band the deny attributes never allowed.

**When you bump the pin:** run `qg-skills`. In a Rust project, use `/cc-rust`
where you used `/crap`. Nothing else.

## 0.11.0 — 2026-10-22

lizard 1.24.2 is the new floor, and it changes some scores (#108; ADR-001
addendum "lizard 1.24.2 is the floor and the Swift workaround is gone
(v0.11.0)"). Fresh installs of earlier versions already pick up 1.24.2, so
this release makes every install count the same way.

- **Swift:** lizard 1.24.2 fixes terryyin/lizard#516, so the Swift workaround
  is deleted and Swift scans run plain `lizard` (closes #71 and #89). 1.24.2
  also gets right what the workaround missed: a `.init(set)`, `self.init(set)`,
  `super.init(set)` or `Foo.init(set)` call, or a bare `set` word such as
  `max(set, 1)`, no longer swallows the function after it into an `init` or
  `set` row. Macros such as `#Preview`, raw and multi-line strings and nested
  block comments are read correctly too.
- **TypeScript and JavaScript:** `??` and `??=` now count one path each, not
  two (the known miscount is gone). Each default parameter, and each default
  in a destructuring pattern, now counts one path: `function f(a = 1, b = 2)`
  is CC 3. An unnamed function in an array literal is named `(anonymous)`, not
  after the variable that holds the array.
- **Python:** unchanged; radon counts it.
- The `lizard` workflow now watches for any lizard release after 1.24.2 and
  asks for its score changes to be checked, since #516 is fixed.
- The `/cc-swift` and `/crap` skills link a new reference, *how lizard reads
  Swift*, in place of the workaround's. `/cc-typescript` drops the
  known-miscount reference.
- The stage guard's refusal now lists the changed files the blocked command
  would have staged: only those under the folders it named, or every changed
  file for a whole-tree add or `commit -a`, cut at 30 with a count of the rest.
  It reads the repo the command would have run in, following an earlier `cd`
  in the same command and `git -C`.
  Agents in a consuming project retried the same folder-wide add in five
  sessions; with the list in front of them, the next attempt names files.

**When you bump the pin:** reinstall quality-gates so lizard 1.24.2 or newer
is installed, then run `qg-skills`, which also copies the new
`.claude/hooks/stage_guard.py`. Rerun the Swift and TypeScript gates and
re-record their baselines (`--update`). Expect TypeScript scores to go down
where `??` is used and up where default values are used; a function that now
fails the gate needs a split or a baseline entry. A Swift baseline may gain
rows for functions that were swallowed before, and lose `init` or `set` rows
that held them. Python baselines do not change.

## 0.10.1 — 2026-10-12

No score, threshold or scanned file changes.

- A `lizard` workflow checks PyPI every Monday and opens an issue when a lizard
  release newer than 1.24.1 appears, so the wait on terryyin/lizard#516 (#71,
  #89) no longer depends on someone remembering at release time.
- `/setup-standards` now reports CRAP as not done for a project in any language
  with no tests, with the reason and what it takes, instead of getting stuck at
  the CRAP step (#94; ADR-002 addendum "a project with no tests (v0.10.1)").
- The GLOSSARY and `/cc-swift` say that a Swift closure no function holds (file
  scope, a stored property, a `lazy var`) is not scored at all (#95; ADR-001
  addendum "a closure outside any function is not scored (v0.10.1)").
- The README prose had a light pass for readability. No rule, number, command or
  link changed.

**When you bump the pin:** run `qg-skills`. The skills' install lines now name
`v0.10.1`, and `/setup-standards` and `/cc-swift` have new text. Nothing else.

## 0.10.0 — 2026-10-12

The rules the skills cite now ship inside the skills, as generated reference
files (#62; ADR-004), and the README links them instead of restating them
(#63). No threshold, counting tool or gate coverage changes.

- Each gate skill and the `standards` skill has a `references/` folder holding
  the rules it cites: the complexity ceiling, the skip list, symlinked folders,
  baseline keys, the baseline ratchet, how Functions are named, repeated names,
  TypeScript counting, TypeScript's known miscount, functions that share a
  start line, the lizard Swift
  workaround, the three layers, the principles from use, the promotion path,
  the asking rule and the vendored skills. A skill no longer points at an ADR
  file a consumer does not have.
- The ADRs keep their history as accepted. Each cited rule is restated in full
  in a dated section at the end of its ADR, and every addendum links the text it
  amends, and back.
- `qg-references` (this repo only) writes the reference files from those
  sections, and `qg-references --check` fails on drift, on tagged text that
  points outside its file, and on an amendment that does not link both ways.

**When you bump the pin:** run `qg-skills` and commit the new `references/`
folders under `.claude/skills/`. Until you do, `qg-skills --check` fails, so
CI catches a project that bumped without rerunning it. Nothing else changes.

## 0.9.1 — 2026-10-12

The Swift scan's `(set)` workaround no longer depends on the word before `(set)`
(#89; ADR-001 addendum "the `(set)` rule no longer depends on the word before
it, except `init` (v0.9.1)"). No threshold changes.

- `package(set)`, a comment between a modifier and `(set)`
  (`private /* why */ (set)`), and a line break inside the parens
  (`private(\n set)`) no longer create a Function named `set` that takes the
  next declaration's body. That declaration, such as `init() {}`, is scored
  under its own name.
- A local or parameter named `set` passed to a call, `foo(set)`, no longer
  opens a `set` Function that takes `{...}` and moves the enclosing function's
  `if`s into it; the function is scored whole, as lizard master does.
- Line numbers after a wrapped `private(\n set)` are unchanged: only the three
  tokens `(`, `set`, `)` are dropped, and the newlines stay. Function names,
  start and end lines and CCN match lizard master 9a63062 on these cases.
- `.init(set)`, `self.init(set)` and `super.init(set)` keep their tokens, as
  before, and match lizard master.
- Not covered: a bare `set` word that is not inside `(set)`, such as a local,
  parameter or property named `set` in `max(set, 1)` or `set.count`, or a label
  `g(set: 1)`; it still makes a `set` Function that takes the enclosing
  function's CC. It waits for #71. Also `.init(set)`, `self.init(set)`,
  `super.init(set)` and `Foo.init(set)` in a function body, where the next
  function scores as part of an `init` row; lizard master does the same.

**When you bump the pin:** run `qg-skills`. These Swift projects see rows move
in `crap --lang swift`: one that wrote `package(set)`, one that put a comment or
line break before or inside `(set)`, and one that passes a local or parameter
named `set` to a call (`foo(set)`, or `foo(\n set\n)`). A `set` row goes away
and the code after it is scored under its own name, as lizard master does. If
your crap baseline holds such a `set` entry, or fails after the bump, delete
`crap-baseline.json` and re-record it with `crap --lang swift <source dirs>
<coverage flag> --baseline crap-baseline.json --update`. Explain or fix every
row that shows `?` in the coverage column before you commit it. Python and
TypeScript scores are unchanged.

## 0.9.0 — 2026-10-12

What the scan covers (#54, #58, #51, #59; ADR-001 addenda "skip SwiftPM's
.build (v0.9.0)", "follow symlinked folders (v0.9.0)", "the freshness check
reads the scan's files (v0.9.0)", "Python end lines from the AST (v0.9.0)" and
"baseline keys use the real path (v0.9.0)"). No threshold changes.

- `.build`, SwiftPM's build folder, joins the skip list of both gates in every
  language and is named on the *Skipped N folder(s)* line (#54). A scan of a
  package root no longer returns functions from `.build/debug` or from
  checked-out dependencies under `.build/checkouts`.
- The shared walk follows symlinked folders (#58). A function in
  `Sources/Shop -> ../shared/Shop` is now scanned by both gates; before, the
  linked folder was left out without a word. The same real folder is walked once
  per scan: a link to an ancestor (a loop), a second link to one folder, and a
  folder reached from two scanned paths each give their repeat a place on the
  *Skipped* line, marked `(already scanned)` because its files were scanned once
  and are not lost. Two links that spell one folder in different case on a
  case-insensitive volume count as one folder, since folders are told apart by
  device and inode, not by path text. File names in the report keep the link path
  as scanned, but a baseline key is the file's real path, as before 0.9.0: a file behind `src/Shop -> ../shared/Shop` is keyed
  `shared/Shop/shop.py::f`, and one file gets one key whatever spelling or
  argument order reached it (`crap src/app src` and `crap src` agree). A link to
  a folder outside the repo gives a `../` key that depends on where that folder
  sits relative to the repo on each machine (ADR-001's addendum "baseline keys
  use the real path"). A link named on the
  skip list is still skipped, a dangling link is ignored. The skip list checks a
  link's own name, not its target, so a link into `node_modules` or `.build`, or
  to a parent folder, widens the scan: name it on the skip list or remove it.
  Scanned folders that overlap (`src src/pkg`) now list the inner folder's
  functions once, where they were listed twice, the second numbered `#2`. Only
  folders are deduplicated, not files named twice.
- `crap`'s coverage freshness check reads the files the scan reads (#51). A
  newer file under a skipped folder (`node_modules`, `.git`, `.venv`, build
  output) or of another language no longer makes the report stale, with or
  without `--strict-freshness`; a newer source file of the chosen language still
  does. The check uses the scan's own file list, so a symlinked folder counts. It
  runs after the walk and before the count, so a missing path is reported first
  and a stale report under `--strict-freshness` exits 2 without paying for the
  counting run. No score changes.
- A Python function's end line comes from the AST (#59). A function ending in a
  nested `def`, a method ending in a nested `class`, or a closure ending in a
  nested `def` is now measured over its whole body; before, the range stopped
  before the nested definition and `crap` read coverage from the `def` line
  alone, which always runs. Python `crap` scores can rise for these functions
  and a new failure can appear. Start lines, CC and `cc-check` are unchanged.
- On a case-insensitive macOS volume, the real path takes the case stored on
  disk. `pa/x -> ../shared/Shop` and `pb/x -> ../shared/shop` now key one file
  one way whatever the argument order, and the coverage.json and Istanbul readers
  find its figures through either link, as the llvm-cov and xccov readers
  already did. Elsewhere the real path is the resolved path.
- Internal: `complexity_scan.find_sources` walks and `count_functions` counts; `scan` does
  both, and `Scan.sources` is gone. Folders in the walk are compared by device and
  inode.

**When you bump the pin:** run `qg-skills`. Re-record the baselines whose scan
changed, once: delete the baseline file, then run the gate with `--update`.

- `cc-check` baseline (`cc-check <dirs> --baseline cc-baseline.json --update`),
  for Python and TypeScript, if you scan a SwiftPM package root, a folder that
  contains a symlinked source folder, or overlapping folders (`src src/pkg`):
  functions under `.build` drop out, functions behind a link come in under their
  real path, and an inner folder's functions are listed once, where they were
  listed twice with the second numbered `#2`. Swift is not a `cc-check`
  language, so a SwiftPM-only project has no `cc-check` baseline to re-record.
- `crap` baseline (`crap --lang <lang> <dirs> <coverage flag> --baseline
  crap-baseline.json --update`), for every language, under the same conditions
  (a SwiftPM package root, a symlinked source folder, or overlapping folders).
  A Python project also re-records it when a function ends in a nested `def` or
  `class`: its CRAP score can rise.
- A project with none of these has nothing to re-record.

Before you commit a re-recorded baseline, explain or fix every row that shows `?`
in the coverage column: each is a worst-case score the baseline will exempt
(#81); a function that now comes in through a symlinked folder shows `?` when
the coverage report has no figure for it. If you stopped passing
`--strict-freshness` because a newer file under `node_modules`, `.venv` or build
output raised a false stale warning, you can pass it again.

A baseline recorded before 0.9.0 holds real-path keys for ordinary files, and
0.9.0 keys them the same way, with one exception. On macOS, if you ran a gate
with a path typed in a different case from the one on disk (`crap SRC` for a
folder named `src`), 0.9.0 gives true-case keys, so that baseline shows every
function as new: delete it and record it once more with `--update`. A symlinked
source folder whose target lies outside the repo gives `../` keys, so record
that baseline on a checkout laid out as CI's is.

## 0.8.4 — 2026-10-11

Skills and docs only: no score, threshold or scanned file changes (#67, #70).

`/setup-standards` now finishes for a SwiftPM package with no test target.
Before, its CRAP steps assumed `swift test --enable-code-coverage` succeeds, so
such a package had no way through. Now it sets up no CRAP baseline or CI step
for it and reports CRAP as **not done**, with the reason (no test target, so no
coverage) and what it takes (add a test target with tests, then rerun the
skill). A project on `node --test`, which the skill already told to report CRAP
as not done, can now finish setup too. ADR-002 addendum "a SwiftPM package with
no test target (v0.8.4)".

`cc-swift` has a review rule: a new or changed Swift closure (including a
trailing closure or a nested `func`) that contains a branch has a test that
runs it. It is a judgement call in review, not a gate. A closure needs it
because the CRAP gate does not count a closure's lines against the function
that holds it (#53). A nested `func` is scored on its own, but a small one can
pass the gate untested. ADR-001 addendum "a review rule covers the closure gap
(v0.8.4)".

**When you bump the pin:** run `qg-skills`. A SwiftPM package with no test
target removes the CRAP CI step that 0.8.0 told it to add, because
`swift test --enable-code-coverage` finds no tests there, and reports CRAP as
not done. A SwiftPM package with tests and an Xcode project see no difference.

## 0.8.3 — 2026-10-11

The Swift scan works around two lizard Swift bugs (#69; ADR-001 addendum "a
workaround for two lizard Swift bugs (v0.8.3)"). No threshold changes.

- A failable initialiser, `init?(...)` or `init!(...)`, is now scored as a
  Function named `init` with its own CC and lines. lizard 1.24.1 did not report
  it, so it was never scored.
- `private(set)`, `fileprivate(set)`, `internal(set)` and `public(set)` no
  longer create a Function named `set` that takes the next declaration's body.
  That declaration, such as `init() {}`, is scored under its own name.
- A property's own `get`, `set`, `willSet` and `didSet` blocks are scored as
  before, and line numbers and file paths are unchanged.
- Swift projects may see new `init` Functions and fewer `set` ones in `crap
  --lang swift`, with either coverage flag. `cc-check` does not count Swift, so
  it is unaffected; Python and TypeScript scores are unchanged.
- `package(set)`, and a comment or line break between a modifier and `(set)`,
  are not covered and still make a `set` Function.
- A lizard run that fails, such as a crash in the workaround, now stops `crap`
  and `cc-check` with lizard's error output. Before, an exit of 1 was taken as
  lizard's warning exit, but lizard's CSV output never gives one, so only a
  crash exited 1 and it read as a scan that found no functions.
- The bugs are reported upstream as terryyin/lizard#516. The workaround is
  removed once the lizard floor reaches a release that fixes them (#71).

**When you bump the pin:** run `qg-skills`. Re-record the crap baseline of
every Swift project: delete `crap-baseline.json`, then run `crap --lang swift
<source dirs> <coverage flag> --baseline crap-baseline.json --update`. Before
you commit it, explain or fix every row that shows `?` in the coverage column:
each is a worst-case score the baseline will exempt (#81). There is no Swift
`cc-check` baseline to re-record, since `cc-check` does not count Swift; cc and
crap baselines of Python and TypeScript projects are unaffected.

## 0.8.2 — 2026-10-11

`--xcresult` matches exact paths (#49; ADR-001 addendum "xccov matches exact
paths (v0.8.2)"). No threshold changes.

- The xccov reader matches a scanned file to a report file only when both
  resolve to the same real path, as `--llvm-cov-json` has since 0.8.0. It no
  longer falls back to the file name or stem, which let two files with the same
  name in different folders share the first one's coverage and let an untested
  function pass. Swift `--xcresult` scores can change: a function that took
  another file's figure by name now gets its own, or scores worst case.
- A `.xcresult` bundle made in another checkout or container now gives every
  function unknown coverage (`?`, `null` in JSON), scored worst case, and
  `crap` prints the line about no scored function getting a figure. A report
  file with no `path` is not matched. A scanned or report path that cannot be
  resolved (a symlink loop, a NUL byte) exits 2, as `--llvm-cov-json` does.
- Matching within one file (`(name, line)`, then the bare name) is unchanged.
- Internal: the llvm-cov and xccov readers share one path resolver.

**When you bump the pin:** run `qg-skills`. In a Swift project that uses
`--xcresult`, run the tests in the checkout where `crap` runs. Re-record the
crap baseline of every such project: delete `crap-baseline.json`, then run
`crap --lang swift <source dirs> --xcresult <bundle> --baseline
crap-baseline.json --update`. Before you commit it, check that `crap` did not
print the line about no scored function getting a figure, and explain or fix
every row that shows `?` in the coverage column: each is a worst-case score the
baseline will exempt (#81). Baselines of
Python, TypeScript and SwiftPM (`--llvm-cov-json`) projects are unaffected.

## 0.8.1 — 2026-10-11

Coverage readers fail loudly (#50, #55, #56, #65, #66; ADR-001 addendum
"Coverage readers fail loudly (v0.8.1)"). No threshold changes, and a report
that works scores as before.

- A coverage flag given an empty or whitespace-only path, such as
  `--llvm-cov-json "$(swift test --show-codecov-path)"` when the path command
  fails (a broken `Package.swift`, or no package in the directory), now exits 2
  with `[crap] --llvm-cov-json was given an empty path`. Before, it printed the
  worst-case note and exited 0 or 1 by score, so a CI step could pass without
  coverage. Failing tests do not empty the path, since `--show-codecov-path`
  runs no tests; the `swift test --enable-code-coverage` step must fail the
  job.
- A coverage file that is not UTF-8 now exits 2 with the reader's "bad ...
  JSON" message, in the coverage.py and Istanbul readers as in the llvm-cov
  one. Before, they crashed with a traceback and exit 1. The coverage.py reader
  opens its file as UTF-8 whatever the locale.
- An xccov function with a null, missing or non-numeric `lineCoverage` has
  unknown coverage (`?`, `null` in JSON) and scores worst case. Before, null
  crashed the run and a missing figure counted as 0% covered. A same-named
  entry is no longer borrowed for it.
- When a coverage report was given and no scored function got a figure from
  it, `crap` prints `[crap] no scored function got a figure from the coverage
  report; it may have been made elsewhere or hold no figures for the scanned
  files` to stderr, in `--json` mode too. Scores and exit codes are unchanged.
- Internal: the three JSON coverage readers share one loader, and the llvm-cov
  reader names its region fields.

**When you bump the pin:** run `qg-skills`. A CI step that builds a coverage
flag with `$(...)` now fails the build when the path command inside `$(...)`
fails or prints nothing, where it used to pass as a worst-case ranking; fix
that path command, not the flag, and make sure the step that runs the tests
fails the job. If the new stderr line appears, the report was made somewhere
else (another checkout or a container), or holds no figures for the scanned
files: measure coverage in the checkout where `crap` runs, for the files it
scans. No baseline needs re-recording.

## 0.8.0 — 2026-10-10

`crap --lang swift` reads SwiftPM coverage (#6, ADR-001 addendum "SwiftPM
coverage (v0.8.0)"). The new `--llvm-cov-json FILE` takes the llvm-cov export
JSON that `swift test --enable-code-coverage` writes, so a SwiftPM package with
tests gets a Swift CRAP gate instead of worst-case scores. It needs neither
Xcode nor `xcrun`, so it runs on Linux too. A function's coverage is the line
figure `llvm-cov report --show-functions` prints for it. A report file matches
only lizard's exact path, so coverage must be measured in the same checkout
where `crap` runs; a report made in another checkout or container gives unknown
coverage. A function whose lines hold the opening of another function's body
gets unknown coverage rather than borrow it: two functions on one line both do,
and so does a function that ends on the line where the next one opens, while
that next one keeps its own figure. A closure or autoclosure default argument
on the line of the function's `{` gives unknown coverage too; move it to a line
above the `{`. `--xcresult` is unchanged. Giving another language's
coverage flag now names both Swift flags in the error.

**When you bump the pin:** run `qg-skills`. In a SwiftPM package, replace
`--no-coverage` in CI with these two commands, run in the same checkout:

```bash
swift test --enable-code-coverage
crap --lang swift Sources/ --llvm-cov-json "$(swift test --show-codecov-path)" --baseline crap-baseline.json
```

Record the baseline once by running the same two commands with `--update`
added, on the platform CI runs on, and commit `crap-baseline.json`. An Xcode
project needs to do nothing else.

## 0.7.4 — 2026-10-10

Housekeeping: no score, threshold or scanned file changes (#47, #48).

The two `--help` texts, the README and the skills listed four TypeScript and
JavaScript suffixes, but `.cjs` and `.mjs` have been counted since 0.7.0. The
help is now generated from the language records, and all of them name the six.
ADR-001 has a 2026-10-10 addendum for the list. Internally, the two gates share
one error wrapper, and crap's two strict-or-print checks share one helper.

**When you bump the pin:** run `qg-skills`, because the skill text changed. Other
projects: nothing else.

## 0.7.3 — 2026-10-10

`crap --lang typescript` now scores each function that shares a start line with
another over its own lines (#41, ADR-001 addendum of 2026-10-10). lizard gives
no column, so in `const f = () => xs.map(x => x ? 1 : 2)` both functions start
on line 1, and the first Istanbul entry on that line was taken for both: a
callback on the first line of a multi-line function was scored over the whole
function. Each lizard function now takes the entry that ends where it ends,
else the narrowest entry that contains its end, else the one that ends
last. TypeScript and JavaScript CRAP scores may change for functions that
share a start line with another, up or down; a function that is the only one
starting on its line scores as in 0.7.2. Coverage is still counted by line, so
a callback sharing a line with its holder still counts that line's branches
and statements. `cc-check` and Python and Swift scores do not change.

**When you bump the pin:** run `qg-skills`. A project with a TypeScript or
JavaScript `crap-baseline.json`: on the bump commit, with the gates passing on
the commit before, collect coverage as your CI does, delete
`crap-baseline.json`, run `crap` with `--update` exactly as your hook and CI
call it, and commit. Review the diff in the pull request: an entry that rose
or is new is a callback, or a function declared after another on the same line,
that was scored over a range with fewer or better tested branches than its
own. `--update` only lowers scores, so do not run it
against the old baseline. Other projects: nothing else.

## 0.7.2 — 2026-10-10

A method of a class defined inside a function is now scored on its own (#44).
radon drops a class defined in a function body, so neither `cc-check` nor `crap`
ever listed its methods. They are now listed under the dotted name `f.K.m`, at
any depth: a class in a method of a class in a function, a nested class in that
class, and closures inside such a method. The enclosing function's own score is
unchanged and nothing is counted twice. In a rare case a newly scored method
takes a name an existing function had; the existing function, if it comes
later in the file, is then keyed `#2`. This is a bug fix: ADR-001 already says
every method is scored.

**When you bump the pin:** run `qg-skills`. Then, on the bump commit, with the
gates passing on the commit before, delete `cc-baseline.json` and
`crap-baseline.json`, run each gate with `--update` exactly as your hook and
CI call it, and commit. Review the new entries in the pull request diff: they
are methods of classes defined inside functions that were over the limit all
along. Python reports may gain functions that were never scored before.

## 0.7.1 — 2026-10-10

One coverage seam in `crap` (#46, architecture review change 2; the review is
now in `docs/reviews/`). Each language is one record that both gates read: its
counting tool, its coverage flag and reader, and its "nothing found" message.
Every coverage reader answers the same question, the coverage of one function,
and `crap` scores every language through one path. No behaviour changes: the
output of `crap` and `cc-check`, text and JSON, is the same as in 0.7.0.

**When you bump the pin:** run `qg-skills`. Nothing else.

## 0.7.0 — 2026-10-09

One complexity scan for both gates (#43, ADR-001 addendum of 2026-10-09).
`cc-check` and `crap` now take their functions from one module, so they always
list the same functions under the same names.

- Classes are no longer scored by `cc-check`; `crap` never scored them.
- Python closures and methods of nested classes are scored on their own, named
  `outer.inner` and `K.Inner.deep`. A Python name that repeats in a file gets
  `#2`, `#3`, as TypeScript and Swift names already did.
- One skip list for both gates and every language: `.git`, `.venv`, `venv`,
  `.direnv`, `node_modules`, `__pycache__`, `backups`, `build`, `dist`, `.tox`,
  `.mypy_cache`, `.pytest_cache`, `.worktrees`, `.claude/worktrees`. `crap` now
  skips `venv` and scans hidden folders such as `.claude/hooks`; `cc-check` now
  skips `build`, `dist` and the tool caches.
- Both gates end their report with `Skipped N folder(s): ...` naming every
  skipped folder found inside the scanned paths. `crap --json` has it as a
  `skipped` list; `cc-check --format json` writes the line to stderr. When
  every file was skipped, the line comes before the "nothing found" error.
- TypeScript and Swift scans read only the files under the given paths, so a
  `build` or `dist` folder above the scanned path no longer hides the whole
  project. A scan of `.` reports `src/a.ts`, not `./src/a.ts`.
- `cc-check` drops the A–F letter. Its JSON loses `rank`, and `name` now holds
  the full name (`K.m`), the same as `fullname`.
- Error messages from radon and lizard now carry the tag of the gate that
  printed them (`ERROR:` in `cc-check`, `[crap]` in `crap`) instead of
  `[lizard]`. A missing radon reads the same in both gates. Exit codes are
  unchanged.

**When you bump the pin:** run `qg-skills`. Then, on the bump commit, with the
gates passing on the commit before, delete `cc-baseline.json` and
`crap-baseline.json`, run each gate with `--update` exactly as your hook and
CI call it, and commit. Review the new entries in the pull request diff: they
are closures, nested-class methods and functions in hidden folders that were
over the limit all along. Anything that reads `cc-check --format json` must
stop reading `rank`, and gets the full name (`K.m`) from `name`.

## 0.6.0 — 2026-10-08

CC and CRAP gates for TypeScript and JavaScript (#21, ADR-001 addendum of
2026-10-07, now accepted).

- `cc-check --lang typescript PATHS` counts `.ts`, `.tsx`, `.js` and `.jsx`
  with lizard and fails above 8, with `--baseline` as for Python. `--lang`
  defaults to `python`, so existing calls are unchanged.
- `crap --lang typescript PATHS --istanbul-json coverage/coverage-final.json`
  takes per-function coverage from Istanbul's JSON report (Vitest, Jest).
  `--no-coverage` and `--baseline` work as for the other languages.
- A new `/cc-typescript` skill; `/crap` and `/setup-standards` cover
  TypeScript, and `/setup-standards` has CI steps for it.
- Baseline keys: a function name that repeats in a file is keyed with its
  order, `path::(anonymous)#2`. This also applies to Swift.
- lizard is now a core dependency; the `[swift]` extra is gone.

**When you bump the pin:** run `qg-skills`. If you installed
`quality-gates[swift]`, drop `[swift]`. A Swift project with a
`crap-baseline.json` whose functions share a name in one file: run its
`crap --lang swift ... --update` once, as the second and later of those
entries are now keyed `name#2`, `#3`. A TypeScript or JavaScript project:
run `/setup-standards` to add the gates.

## 0.5.3 — 2026-10-07

Documentation only: the README's *Releasing* section says to push the release
tag from a local session, because a cloud session's GitHub proxy refuses tag
pushes.

**When you bump the pin:** nothing to do beyond `qg-skills`.

## 0.5.2 — 2026-10-07

Moving freely between local and cloud sessions.

- The stage guard refuses `git add :.`, which stages the whole tree like
  `git add .` (#16).
- `/setup-standards` writes a pre-commit hook that puts `.venv/bin` on PATH
  when the project has a `.venv`, so a commit from VS Code or a cloud shell
  finds `comment-debt` and `cc-check` (#33).
- The issue-tracker template has an *In a cloud session* section: there
  `gh issue`, `gh pr` and `gh label` fail with HTTP 403, so use the GitHub MCP
  tools or `gh api` REST calls (#35).
- PR bodies go through the `pr` skill. `qg-agent-docs` now writes
  `.github/pull_request_template.md` with its Summary / Evidence / Merge
  Danger headings, and adds a *Pull requests* section to the Agent skills
  block in `CLAUDE.md`, even when the block is already there. Before this,
  nothing pointed an agent at the skill, so PR bodies came out freehand.
- This repo only: a SessionStart hook installs `.venv` in cloud sessions (#36),
  and its own pre-commit hook finds `.venv/bin` (#33).

**When you bump the pin:** run `qg-skills` to get the new stage guard, and
`qg-agent-docs --tracker <yours>` (or `/setup-standards`) for the PR template
and the *Pull requests* section; if you already have a PR template, it is kept
and the tool shows the difference. If your
`.githooks/pre-commit` calls the gates by bare name and you use a `.venv`, add
`[ -d .venv/bin ] && PATH="$PWD/.venv/bin:$PATH"` after its shebang. If you
copied the issue-tracker doc from the template, add its *In a cloud session*
section.

## 0.5.1 — 2026-10-07

Documentation only: the README describes the package as it is since 0.5.0.

- A *Get started* section near the top gives the steps to set up a project
  on your computer or from a cloud session, to use it in a cloud session,
  and to keep it up to date.
  The older *Use it in a project* section becomes *Setup details*.
- The skills table lists every shipped skill, grouped by the step it serves,
  and says which are ours, which are Matt Pocock's word for word, and which
  are his with changes.
- The workflow table gives each route's later steps, as the size rule does.
- A fresh cloud session lists the project's skills only after its first
  message; *Get started* says so.
- A new maintainer section, *Keeping the copied skills current*, gives the
  monthly upstream routine.
- The licence section names the two upstream MIT works and where their
  notices are.
- The plugin manifests describe all three layers, not only the gates.

**When you bump the pin:** nothing to do beyond `qg-skills`.

## 0.5.0 — 2026-10-07

Matt Pocock's workflow skills ship with the package, so cloud sessions have
them ([ADR-003](docs/adr/archive/ADR-003-vendor-pocock-skills.md)).

- `qg-skills` now also copies 17 of his skills: `wayfinder`,
  `grill-with-docs`, `to-spec`, `to-tickets`, `implement`, `implement-spec`,
  `tdd`, `diagnosing-bugs`, `improve-codebase-architecture`,
  `codebase-design`, `domain-modeling`, `pr`, `triage`, `retro`,
  `writing-for-agents`, `handoff`, and his `code-review` as
  `/review-against-spec`, so it no longer hides Claude Code's `/code-review`.
- `setup-matt-pocock-skills` is a pointer to `/setup-standards`.
- The size rule ends every route with `/review-against-spec`, and the largest
  route builds its tickets with `/implement-spec`.
- Every change to a copied file is listed, with how to redo it, in
  `docs/upstream-adaptations.md`; `qg-upstream` points there.

**When you bump the pin:** run `qg-skills`, commit the new skill folders, and
start a new session. If his plugin is installed, his skills appear twice; the
unprefixed ones are the pinned copies. If your project has its own skill with
one of the names above, `qg-skills` replaces it: rename yours first.

## 0.4.1 — 2026-10-06

Fixes from the first run of `/setup-standards` on a real project (localbar).

- `/setup-standards` writes `CLAUDE.md` pointers that say what the file they
  name holds, not just its path, and on a re-run rewrites existing pointers
  that only name a file.
- The README says how to start: run `qg-skills` before the first Claude Code
  session, because a session loads skills only when it starts.

**When you bump the pin:** run `qg-skills`, start a new session, run
`/setup-standards`, and commit what changes.

## 0.4.0 — 2026-10-06

The workflow and principles layers of ADR-002, now accepted.

- New skill `standards`: the size rule and 13 principles, one file each, with
  an index the agent reads to pick the one that applies.
- New skill `/setup-standards`: sets up or upgrades a project for all three
  layers (agent docs, glossary, gates, baselines, hooks, CI, asking rule) and
  ends with a plain report.
- `qg-skills` also installs the stage guard (a Claude Code hook refusing
  `git add -A`, `git add .`, `git commit -a`) and the asking-rule line in
  `CLAUDE.md`. `qg-skills --check` fails when either is missing or stale, and
  exits 2 when `.claude/settings.json` is not valid JSON.
- New command `qg-agent-docs`: writes `docs/agents/` from Matt Pocock's setup
  templates without overwriting your edits.
- New command `qg-upstream`, run monthly by a workflow in this repo: reports
  upstream changes to the files copied from Pocock and pstack.

**When you bump the pin:** run `/setup-standards`, or at least `qg-skills`, and
commit what it writes (`.claude/skills/`, `.claude/hooks/`,
`.claude/settings.json`, `CLAUDE.md`). Until you do, a test calling
`skills_sync.main(["--check"])` fails.

## 0.3.2 — 2026-10-04

No comment debt left in the repo (#1).

- `crap --help` is rewritten: the epilog came from the module docstring and
  named a `../crap.py` path and a SwiftLint install that no longer apply. It
  now lists the languages, examples, exit codes and dependencies. Defaults and
  flags are unchanged.
- `crap` has its own test suite covering the formula, coverage parsing for both
  languages, the `--top` cap and every tool-error exit.

**When you bump the pin:** run `qg-skills` and commit `.claude/skills/`; nothing
else changes.

## 0.3.1 — 2026-10-04

Skills for cloud sessions. A cloud session doesn't install plugins a repo
enables in `.claude/settings.json`, so the skills never loaded there.

- The skills ship inside the Python package (`src/quality_gates/skills/`); the
  plugin manifest points there.
- New command `qg-skills` copies them into `.claude/skills/`; `--check` exits 1
  when the copies differ from the installed version.

**When you bump the pin:** run `qg-skills`, commit `.claude/skills/`, add a test
calling `skills_sync.main(["--check"])`, and remove the `quality-gates` entries
from `extraKnownMarketplaces` and `enabledPlugins` so skills aren't listed twice.

## 0.3.0 — 2026-10-04

A baseline ratchet for `cc-check` and `crap`, so a repo with existing debt can
put them in CI.

- `cc-check` and `crap` take `--baseline FILE` and `--update`. The baseline maps
  `path::function` to its score for functions over the threshold. The check
  fails on a new or worse function, and on a lowered score until `--update`
  records it. `--update` never raises a score or adds an entry. A missing
  baseline file is an error (exit 2) except with `--update`, which creates it.
- `crap --baseline` needs coverage: it exits 2 with `--no-coverage` or with no
  coverage source.
- `cc-check` takes several paths in one run: `cc-check src tests`.
- `cc-check --format json` rows carry `fullname` (`Class.method` for methods).
- `crap` names methods `Class.method` (was `method`).
- `cc-check` and `crap` `main` take an `argv` list, so a test can call them.
- `cc-check`'s `main` and `comment-debt`'s `status` are split to CC 8 or below.

**When you bump the pin:** nothing breaks. To gate CI on CC or CRAP in a repo
with existing debt, run the gate once with `--baseline <file> --update`, commit
the file, and add a test that calls `main` with `--baseline <file>`. Scripts
that ran `cc-check` once per directory can pass all the paths at once.

## 0.2.0 — 2026-10-04

One complexity standard across languages. See ADR-001.

- `cc-check` defaults to `--threshold 8`, the agent ceiling (was 5).
- The Python CC gate is `cc-check` (radon), not `ruff --select C901`: radon is
  the counter `crap` uses, ruff scores the same function lower.
- Swift: SwiftLint `cyclomatic_complexity` warns above 6 and fails above 8, with
  `ignores_case_statements: true`.
- `crap --no-coverage` is documented as a ranking, not a gate.
- MIT licence.

**When you bump the pin:** replace any `ruff --select C901` gate with
`cc-check <path>`, and expect it to flag more existing functions than ruff did;
remove a `[tool.ruff.lint.mccabe]` block that disagrees with 8; set
`ignores_case_statements: true` in `.swiftlint.yml`.

## 0.1.0 — 2026-09-28

First release: `comment-debt`, `cc-check`, `crap`, and the skills
`/no-comments`, `/cc-python`, `/cc-rust`, `/cc-swift`, `/crap`.
