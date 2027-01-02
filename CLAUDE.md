# quality-gates

This repo is the source of truth for the quality standards every
project that pins it holds agent-written code to. The standards table is in
`docs/gates.md` § Standards (a summary is in `README.md`); what is decided now is in
the compendium, `docs/adr/README.md` and its pages. Read the page your task touches. Open `docs/adr/archive/`
only to learn why something old was decided; it is never a source of rules.

**Asking the builder:** ask when uncertain about anything irreversible, outward-facing or large in scope, and proceed on reversible work with a stated default. Every question gives what is at stake in plain words, two or three options with only the pros and cons the builder would notice, and a recommendation with its reason (`standards` skill, *ask the builder*).

## Rules

- **A standard changes on its compendium page.** Changing a threshold, a
  counting tool or what a gate covers edits the compendium page in place, with
  its *Why* and *Turned down* lines, then the code, the skills, the README and
  the `docs/` pages that state it in the same PR, plus one line in
  `docs/adr/archive/decision-log.md`. None of them may disagree with the
  compendium. When a rule's wording is replaced, add its most distinctive old
  phrase to the retired-wording list (`tests/retired_wording.json`). Write no
  new ADR or addendum. A
  threshold or gate-order change also quotes the escape count by stage and by gate
  (`docs/agents/escape-log.md`).
- **What a consumer receives is released, at most once a day.**
  `docs/releasing.md` says what counts and lists the steps. The `CHANGELOG.md` entry
  says what a consumer must do when they bump the pin; a change under
  `src/quality_gates/` that no consumer sees carries the `no-consumer-change`
  label instead. Consumers pin tags, so
  an unreleased fix reaches nobody.
- **The repo passes its own gates.** `comment-debt` on every commit (the
  pre-commit hook), `cc-check` at 8 and `crap` at 8 on code you change.
- **Skills and agent-facing prose follow `writing-for-agents`.** The checklist
  is in `docs/adr/how-standards-are-made.md` § Writing for agents; review a new or
  changed skill against it.
- **The module map is `docs/adr/code-structure.md`.** `/module-map`, the
  shipped agents and shape checks read it as this repo's module map file.
- **New code goes in the module the module map names.** Project files and the root
  through the project module, languages through the registry, the manifest
  through the manifest module, baselines and reasons through the ratchet,
  coverage pairing through the matcher. When the module you need does not
  exist yet, stop and ask rather than add a second copy.
- **Python 3.9 is the floor.** CI runs 3.9, 3.12, 3.13 and 3.14; the consumers include
  system Python on macOS.

## Run

```bash
uv venv && uv pip install -e .
.venv/bin/python -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAIL|ERROR)'
.venv/bin/python -m unittest discover -s tests -p 'test_x.py'
.venv/bin/comment-debt
```

`unittest` prints its summary on stderr, after lines some tests print, so the
result is grepped rather than tailed. The exit code is grep's: read `OK` or
`FAILED` in the output.

`-p 'test_x.py'` runs one test module; `python -m unittest tests.test_x` fails
because some tests import their neighbours by bare name.

Shell is zsh: an unquoted `$VAR` stays one word, so pass file lists with
`xargs -0`.

## Issues

The build plan is #232: sprints, the between-sprints routine and model tiers.
Its body is the plan and where it stands; its opening paragraph says who may
change it and what goes in comments. #207 is the history from 2026-11-16 to
11-25, and #37 the history before that. The tracker and the five triage
labels: see Agent skills below. Escapes (problems that got past the gates) are
issues labelled `escaped`; how to file and count them: `docs/agents/escape-log.md`.

## Agent skills

### Issue tracker

GitHub Issues on this repo, through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Pull requests

Write every PR body with the `pr` skill: Summary, Evidence, Merge Danger. `.github/pull_request_template.md` holds the same headings.
