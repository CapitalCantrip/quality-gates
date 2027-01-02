# Wording pairs

Sentences reviews rejected, each beside the version that was accepted. Pairs 1, 3,
4, 5 and 7 are shortened from the originals. When to add a pair:
[Writing for agents](../adr/how-standards-are-made.md#writing-for-agents).

| # | Rejected | Accepted | Why |
|---|---|---|---|
| 1 | `qg-skills` stops on a `.claude/settings.json` it cannot read | … on a `.claude/settings.json` it has no permission to read (a link there is not checked yet, #394) | Claim only the cases a test covers (#393) |
| 2 | … the string `"true"` in any casing, which Claude Code reads as true | … the string `"true"` in any casing | Nobody had run the outside tool to see (#401) |
| 3 | Then ask whether to continue | After the hour stop, ask whether to continue. The round-4 stop and the step-back stop end with their own question | Say which case a step belongs to (#401) |
| 4 | sends an unmet one back once, and then asks the builder | sends an unmet one back once, and asks the builder when it is still unmet or needs a decision | Keep the exception with the rule (#450) |
| 5 | `--baseline` records current debt once | `--baseline` with `--update` records current debt once | Give the whole command that has the effect (#404) |
| 6 | Record any counting change in ADR-001 | Record any counting change in `docs/adr/counting-complexity.md` | Point to the current page, not the archive (#405) |
| 7 | (#278: the reviewer's runs found the gaps) | (quality-gates#278: the reviewer's runs found the gaps) | Shipped text is read in other projects (#401) |
