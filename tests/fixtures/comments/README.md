# Comment corpus

One folder per comment language: `rust`, `shell`, `swift`, `typescript`, `python`. `tests/test_comment_corpus.py` reads every file in every folder with `comment_debt.LANGUAGES[<folder>].reading(source, ())` and checks which lines it finds as comment lines. A new case is a new file; no test changes.

## File names

`<what>.lines-<n>[-<n>...][.xfail].<extension>` or `<what>.lines-none[.xfail].<extension>`

- `<what>` is a sentence in dashes naming the case.
- `lines-<n>-<n>` lists the line numbers, counted from 1, the file must give as comment lines: `lines-2-8` is lines 2 and 8, `lines-none` is no line. List them in increasing order, none twice; the test refuses a name that does not. The test compares the line numbers, not how many there are.
- Two files whose names differ only in punctuation (`a-b` and `a_b`) become the same test, so the corpus test refuses them.
- `.xfail` marks a case the reader gets wrong today. The test reports it as an expected failure. When the reader is fixed the test reports an unexpected success and the run fails until the file is renamed without `.xfail`.

## A reader finding lands as a file first

When a review, a bug or a new language form shows the reader counting wrongly, add the file before changing the reader: a file with the right lines (red), then the fix (green). Mark it `.xfail` only when the fix ships in a later ticket.

Put the comment-looking text where a wrong reading changes the lines found. A `//` swallowed by a misread regex on a line that also ends in a comment still gives that line, so end the case with a comment on the next line.

One case per file: two forms that run different code are two files.

## What the expected lines come from

The oracle for a case is not the reader.

- Shell: what bash reads. Run `bash -x <file>` in an empty directory and check that every `#` the file counts as a comment is absent from the trace and the output, and every `#` it does not count is present (as an argument, as heredoc text or inside a quoted word). Paste the output into the PR.
- Other languages: the language's own compiler or a run of the file where one is at hand; otherwise the language reference.

## What stays out of the corpus

- Cases that need a convention switched on (`rust-safety`): the corpus reads with no conventions.
- Cases that need a line ending other than `\n`: the files are read as text, which turns `\r\n` into `\n`.
- Checks on the kind of a comment or on the blanked copy: those are in `tests/test_code_reader.py`.
