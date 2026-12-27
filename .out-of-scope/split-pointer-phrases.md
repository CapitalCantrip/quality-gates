# Pointer phrases split by a blockquote marker or a zero-width space

`qg-references --check-text`, and the rule block check it shares patterns
with, refuse a phrase that points outside its file, such as "see below", also
when whitespace splits it. They do not catch two other splits: a blockquote
marker after the line break, and a zero-width space between the words.

## Why this is out of scope

The check is about wording. A miss leaves a vague pointer in a reference file
for a reviewer to notice; no gate passes code because of it.

Catching a blockquote split means reading Markdown structure, where the check
reads plain text. Zero-width characters are a family, so handling one invites
the next. Neither form has turned up in a real draft.

Revisit if one does.

## Prior requests

- #461: "see / > below" and a zero-width space pass `--check-text`
