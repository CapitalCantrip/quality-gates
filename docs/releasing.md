# Releasing and developing

This page is for the maintainer: how to cut a release, how to keep the copied
skills current, and how to work on this repo.

## Releasing

Bump `version` in `pyproject.toml`, `.claude-plugin/plugin.json` and
`.claude-plugin/marketplace.json` together, add a `CHANGELOG.md` entry, update
the pinned tag in the skills' install lines, run the reference generator
(`.venv/bin/qg-references`, then `.venv/bin/qg-skills` to refresh
`.claude/skills`), run the explainer link check below, give the CHANGELOG
section its writing passes, tag `vX.Y.Z`, then bump the pin in each consuming
project.

The explainer link check follows every link in the explainers and prints the
status of each. It needs network access. Every line it prints must begin with
`200`. Replace a link that does not, then set the `Checked` date on every link
to the day of the check:

```sh
grep -rhoE 'https://[^)[:space:]]+' src/quality_gates/explainers | sort -u | xargs -n1 curl -s -o /dev/null -L -w '%{http_code} %{url_effective}\n'
```

Before you tag, read the version's CHANGELOG section as one text and give it a
`writing-for-agents` pass, then an `unslop` pass. State the pin steps once, at
the top, and link to detail another page holds. The release page uses the same
text, with full links. If a tag went out without the passes, leave the tag and
correct the CHANGELOG on `main` and the release page.

Push the tag from a local session: a Claude Code cloud session's GitHub proxy
refuses tag pushes and the API call that creates a tag. Then create the release
page from that version's CHANGELOG section: `gh release create vX.Y.Z
--verify-tag --title vX.Y.Z --notes-file <that section, with full links, saved
to a file> --latest`. `gh release list` must then show the new version as
Latest.

What a consumer receives is released: code, commands, skills, templates and
reference files. A change only this repo sees (the README and the docs pages it
links, ADRs, CLAUDE.md, tests, or a refactor with no change in behaviour) waits for the next release.
Release at most once a day: tag that day's merged changes together.

The `changelog` workflow fails a pull request that changes
`src/quality_gates/` without touching `CHANGELOG.md`, so each change a
consumer receives gets its line under Unreleased when it merges, not at
release time. Label the pull request `no-consumer-change` when the change
reaches no consumer, such as a refactor with no change in behaviour.

radon and lizard are pinned to exact versions in `pyproject.toml`, so moving
one is a release. The `lizard` workflow checks PyPI every Monday and opens an
issue when it finds a lizard release newer than the last one checked. A lizard
release can change scores, so read its changelog for Swift and TypeScript
changes, run the tests against it, and record any counting change in
[counting complexity](adr/counting-complexity.md) before moving the pin. Move the pin in `pyproject.toml` and the admission
record in `components.json` together, set `LAST_SEEN` in
`.github/workflows/lizard.yml`, and write in the CHANGELOG entry what a consumer
re-keys.

## Keeping the copied skills current

The Pocock skills and the pstack principles are copies or adapted skills, so
their authors' updates reach a project only through a release here
([components and setup](adr/components-and-setup.md#shipped-skills)).

1. On the 1st of each month the `upstream` workflow runs `qg-upstream` and, if
   a copied file changed upstream, opens an issue with the changes. It also
   runs `qg-upstream --upkeep`, which opens or updates one issue naming every
   outside source in `components.json` whose recorded `last_release` is over
   12 months old and that is not marked `stable`. It reads the recorded date
   and never asks the source, so it flags a record not renewed in 12 months.
   Renewing means looking up the source's real newest release and setting
   `last_release` to it, or marking the source stable with the reason.
2. Under *Replace*, replace each copy with the new upstream file and move that
   source's `commit` in `src/quality_gates/upstream.json` to the new head.
3. Under *Consider*, propose *borrow* or *skip* for each change to an adapted
   skill, with a reason in plain words, and let the builder decide on the
   issue. Borrow what was agreed in a normal pull request that also updates
   the skill's page in [docs/adapted/](adapted/README.md). Then move that
   source's `commit` to the new head and name it on its pages.
4. Release, as above.

A project gets the update when it bumps its pin and reruns `qg-skills`. Until
then its `qg-skills --check` test fails, so a stale copy cannot pass CI.

## Developing this repo

```bash
uv venv && uv pip install -e .
.venv/bin/python -m unittest discover -s tests
.venv/bin/comment-debt
```

This repo runs its own gates and carries no comment debt: `comment-debt.json` is
`{}`.

How the code is laid out, and where each new piece belongs:
[code structure](adr/code-structure.md).
