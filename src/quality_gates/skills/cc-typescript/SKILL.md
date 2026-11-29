---
name: cc-typescript
description: >
  Cyclomatic complexity check for TypeScript and JavaScript via cc-check --lang typescript (lizard); flags functions above CC 8 and proposes refactors. Use when asked to check TypeScript or JavaScript complexity.
---

# /cc-typescript — TypeScript and JavaScript Cyclomatic Complexity Check

Runs `cc-check --lang typescript` against `.ts`, `.tsx`, `.js`, `.jsx`, `.cjs` and
`.mjs` files and reports functions above the complexity threshold. lizard counts, by the
[TypeScript counting rule](references/typescript-counting.md).

## Invocation

```
/cc-typescript [path] [--threshold N]
```

- `path` — file or directory (default: `src`)
- `--threshold N` — flag CC > N (default: 8). A project may pass a lower number, never a higher one

## Steps

1. Identify the source directories. The tool looks only at the [files in scope](references/files-in-scope.md), the files git would commit less the choice file's exclusions, and follows symlinked folders by the [symlink rule](references/symlinked-folders.md). If source you expected is missing, check `.gitignore` and `exclude` in `quality-gates.json`. A last `Skipped N folder(s):` line names folders marked `(already scanned)`: each was scanned once and is not lost source.
2. Run:
   ```bash
   cc-check --lang typescript <dirs> --threshold 8
   ```
   If the repo has a CC baseline (e.g. `cc-baseline.json`), add `--baseline <file>`: it then fails only on new or worse functions.
   Use `cc-check` as the gate rather than ESLint's `complexity` rule, so CC and CRAP share one counter.
3. Report every flagged function with file, line and CC.
4. For each violation propose a concrete refactor: extract named helpers, replace `switch` or `if/else if` chains with a lookup object, return early instead of nesting.

Done when every flagged function is reported with a refactor, or the run is clean.

## What counts

The [TypeScript counting rule](references/typescript-counting.md) says what lizard counts, including default values.

lizard drops the next function that ends after a `// #lizard forgive` comment, so `cc-check` never scores it. Add none: with `no-comments-typescript` chosen `comment-debt` counts it as a silencer, held in `silencer-baseline.json`, and a new one fails the gate.

A comment containing `GENERATED CODE` (capitals, one space, in any comment form) makes lizard stop reading the file there, so `cc-check` and `crap` name the file `UNMEASURED`, with the line, and fail. The functions before the comment are still scored, and a function the comment sits inside only up to it, so its CC is cut down. Move generated files out of the scan with `exclude` in `quality-gates.json`: an `exclude` entry grows the tolerated list, so ask the builder for the `tolerated-growth` label on that pull request (an agent never applies it). In a file that is not generated, delete the comment instead: the functions it hid then appear, and one over the threshold is new, or worse than its entry (a function the comment sat inside), so `--update` refuses it; fix it, or `--rerecord` and ask the builder for the label. The [complexity ceiling](references/complexity-ceiling.md) holds the full rule.

Functions that start on the same line, such as a callback in the first line of its holder, are each counted on their own. `crap` matches their coverage by the [shared start line rule](references/shared-start-line.md); `cc-check` is unaffected.

## Baseline keys

A TypeScript run shares `cc-baseline.json` with a Python one: it judges and writes only its own language's entries and keeps the rest, by the [baseline ratchet](references/baseline-ratchet.md). Where the file already holds Python's entries, record TypeScript's with `--rerecord`, since `--update` refuses a new function.

A name that repeats in a file is keyed with its order, `path::(anonymous)#2`, by the [repeated-names rule](references/repeated-names.md). A file behind a symlinked folder is keyed by its real path, by the [baseline key rule](references/baseline-keys.md).

## Dependencies

lizard ships with quality-gates. No Node packages are needed for CC.

## Installing the commands

`cc-check`, `crap` and `comment-debt` come from the quality-gates Python package. If one is missing, install with the install line in `/setup-standards`.
