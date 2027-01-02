# Coding standards

Judgement rules a reviewer checks a change against. A review checks the diff
against every rule, and each finding cites its rule's number. Each rule has its
reason and its source. A rule a script can check becomes a gate and leaves this
file.

## Releasing

1. **Every change a consumer receives has its own CHANGELOG line.** An entry
   says what a consumer sees now and what to do on bumping the pin. It names
   old behaviour only inside a step that needs it: old message text a script
   may match, or a leftover to move or delete.
   Reason: the `changelog` workflow only checks that `CHANGELOG.md` moved, so
   a release can ship a change no line tells the consumer about (PR #219 had
   to add lines PR #211 missed).
   Source: sprint 3 retro, finding 6 (#207, 2026-11-24).

11. **A step that tells a consumer to rename, move or split a file, or to
    change a workflow, has been run end to end through every gate that reads
    that file, `qg tolerated` included.** With no safe step to give, the
    step says to ask the builder.
    Reason: #243's fix round advised a baseline file per language; `qg
    tolerated` reads only the fixed names, so growth in the new file passed
    CI without the builder's label.
    Source: sprint 3a retro (2026-11-27).

## Writing into a consumer's project

2. **Code that writes, overwrites or deletes in a consumer's project checks
   every input it trusts before its first write, and has a test for each odd
   form.** A fix for a review finding gets the same tests. The odd forms:
   - **the name:** one that differs only in case, and every other way the tool
     names the same thing (for example an agent's header `name:`);
   - **the path:** one containing a folder separator or `..`, a link leading
     outside the project, leading nowhere or looping, and every other spelling
     of the same path;
   - **what is there:** a folder or special file where a file is expected, or
     a file or folder the process cannot read or write;
   - **the content:** unreadable bytes, or valid syntax with the wrong layout.

   When a spec says two outputs match, one test compares them for every form
   in its scenario table.

   Reason: PR #238 needed two review rounds and 15 fixes, two of them data
   loss, and most round-2 findings were in round-1 fixes; #343, #356, #370 to #372 and #394 each then found a form no test
   covered. In #427, a fix made `qg-skills --check` and `qg-skills` print
   different lines for the same path, though the spec said they match, and no
   test compared the two.
   Source: #101 retro (2026-11-25); #393 retro (2026-12-08); #427 retro
   (2026-12-25).

3. **Parse the shape, then judge the value.** A reader matches its input's
   structure as broadly as the format allows, and reports a value it does not
   recognise as an error or warning that names it.
   Reason: a file a person edits by hand is a wider format than the one our
   code writes. PR #238's second review found agent headers with a byte-order
   mark, quotes and an inline comment, and a `settings.json` that parsed but
   had the wrong layout.
   Source: AgenticOS coding standards, rule 2; #101 retro (2026-11-25).

4. **A marker counts only where it is used: outside inline code, code blocks
   and quoted examples.** Code blocks are found through `fences.py`.
   Reason: in AgenticOS, a description that quoted a marker as an example
   published a private item.
   Source: AgenticOS coding standards, rule 3.

9. **A command found in a consumer's file counts only as the command word of
   a command segment, never as a substring.** Each reader has a test for a
   file name, an argument and a trailing comment that name the command.
   **Code that places something by such a find writes only when exactly one
   place qualifies;** otherwise it prints a note saying where to put it by
   hand.
   Reason: two of #234's hard review findings came from deciding "this job
   runs a gate" by a substring of the workflow text, the second in the fix
   for the first; `qg setup` now only checks for its CI step by command
   word and prints it to paste.
   Source: #234 retro (2026-11-26).

## Changing behaviour

5. **When a change replaces a component, list what the old one did that people
   can see, and test each item in the new one.**
   Reason: in AgenticOS, a replacement passed every test it had and dropped
   a feature people used for eight days.
   Source: AgenticOS coding standards, rule 1.

6. **A change that adds a file the package ships runs the tool from a built
   wheel.**
   Reason: tests run from the source tree, where every file is present. A
   shipped file missing from `package-data` in `pyproject.toml` passes them
   and reaches no consumer (PR #238 added `agents/*`).
   Source: AgenticOS coding standards, rule 6, adapted; #101 retro
   (2026-11-25).

10. **A new way to write a baseline goes through every existing baseline
    rule, and its tests run those rules through it.** The rules hold, and its
    tests run them, for every gate and every baseline a gate writes, a merged
    sibling's included:
    - an unmeasured entry is kept;
    - an entry outside what the gate checks is kept;
    - an unreadable baseline stops the write.

    The tests loop over the ways to write, so a new way joins the loop and
    gets every case.
    Reason: #192 needed three review rounds with hard findings; each fix
    added a path (`--rerecord`, the refusal before `settle`) that skipped a
    rule the old path kept, and its ADR sentence described the intent, not
    the code.
    Source: #192 retro (2026-11-26).

12. **Each new or changed sentence in an ADR, compendium page, skill,
    README, GLOSSARY or CHANGELOG names, in the report, the code line or
    test that makes it true.** A sentence about what an outside tool does
    (lizard, clippy, SwiftLint, coverage.py, GitHub) names the real run that
    shows it. A missing line blocks review only as kind 1 of
    `/implement-spec` *Review rounds* says. In rules 12 and 13, README means
    `README.md`, `docs/gates.md`, `docs/skills.md`, `docs/setup.md` and
    `docs/releasing.md`.
    Reason: in sprint 3a, #192, #236, #244 and #255 each shipped or nearly
    shipped a sentence the code or the tool contradicted; the reviewer
    found each by a real run.
    Source: sprint 3a retro (2026-11-27).

13. **A fix that changes behaviour makes every sentence about that behaviour
    true in the same commit:** compendium, skills, README, GLOSSARY and
    CHANGELOG.
    Reason: #196's and #243's second rounds found hard findings in sentences
    a first-round fix had made false.
    Source: sprint 3a retro (2026-11-27).

14. **A CHANGELOG or docs-page sentence about what a command refuses names
    only the cases a test covers.** The full list of what a command refuses
    lives only on its docs page, which lists each known untested case as `not
    checked yet` with its issue number. The CHANGELOG entry says what changed
    and what a consumer does, and links there. Each sentence it does hold
    about what a command prints, writes or exits with was run before review.
    The README names no refusal cases.
    Reason: in #393, review rounds 2 to 4 each reworked one `settings.json`
    sentence because it claimed more cases than the tests covered; in #427, 5
    of the 12 blocking findings were wrong or missing CHANGELOG statements,
    all in one entry that repeated the docs page's refusal list.
    Source: #393 retro (2026-12-08); #427 retro (2026-12-25).

15. **One home per sentence.** Before you write a sentence that states a
    current rule in a skill, an agent, `CODING_STANDARDS.md`, GLOSSARY, README
    or a compendium or docs page, search for one that already says it. Link to
    it. Copy it word for word only where a shipped skill or agent must hold it
    in its own file, or the compendium page that records it must state it, and
    name every holder in a test. Write new prose only for a fact no sentence
    holds. A CHANGELOG entry or decision-log line records a change, and rule 13
    keeps an unreleased CHANGELOG entry true.
    Reason: #412's review rounds 1 to 3 each found a statement of the doc
    scope missing (F1, N1, J9) or left stale beside the one that changed (K2,
    J10).
    Source: #412 retro (2026-12-20).

16. **A change to code that allows or refuses something runs the old and new
    versions on the same inputs, and explains each verdict that got weaker
    with a real run.**
    Reason: a random comparison before round 2 of #434 showed newly allowed
    commands. A sample was read and judged harmless, not run in bash. Round 2
    found three real misses.
    Source: #434 retro (2026-12-25).

17. **New prose gets the pass for its reader before review.** Text in a
    skill, an agent, `CLAUDE.md`, `CODING_STANDARDS.md`, the glossary or the
    compendium gets `writing-for-agents`. Text in the README or a docs page
    it links, compendium pages aside, gets `unslop`. Wording the builder is
    asked to agree gets its pass first. Apart from the whole-file review
    below, a pass covers only the text the branch adds or rewrites, and
    changes no fact, exit code, message a command prints or sentence the
    builder agreed. A style point alone never blocks a merge.

    **A change that adds to a skill, an agent, this file or a compendium page
    also gets one `writing-for-agents` review of the whole file,** once per
    pull request, after its last ticket and before its first review round,
    and not again in fix rounds. The review asks:
    - Does something already say this?
    - Does the addition make anything else outdated or unnecessary?
    - Should some of it move to a page read only when needed?

    The pull request's Evidence section says what was removed or merged, or
    why nothing was. The review cuts or merges a sentence the builder agreed
    only when another sentence still says the same thing; any other change to
    it goes to the builder. A clean-up of text the addition does not touch,
    repeat or outdate is filed as its own issue. Word-for-word copies are
    left alone: skills copied unchanged from upstream, generated
    `references/` pages, and sentences a test holds the same in several
    files.

    Reason: the 0.20.0 release note went out hard to read, and nothing in the
    process asked for a pass.
    Source: #454 (2026-12-25); #482 (2027-01-02).

## Tests

7. **A derived view is tested against its source by ID.**
   Reason: a test that matches by display text skips every renamed item and
   passes without checking it.
   Source: AgenticOS coding standards, rule 4.

8. **The hardest case to detect gets its own test.** Two cases that run
   different code are two tests, however alike their wording.
   Reason: `Reviewer.md` and `reviewer.md` read alike but are one file on
   macOS and two on Linux; PR #238 missed the case until review.
   Source: AgenticOS coding standards, rule 5; #101 retro (2026-11-25).
