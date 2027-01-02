import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from doc_pages import ROOT, text_of
from quality_gates import project_files
from quality_gates.references import line_of, phrase

RETIRED = ROOT / "tests/retired_wording.json"
REQUIRED = ("phrase", "replaced_by", "issue")
TRACKED_FILES = ("git", "ls-files", "-z")
HISTORY = ("CHANGELOG.md", "docs/adr/archive/", ".out-of-scope/", "tests/")
WORKFLOWS = ".github/workflows/"


def is_live(name):
    return (name.endswith(".md") or name.startswith(WORKFLOWS)) and not name.startswith(HISTORY)


def live_texts(root):
    listing = project_files.run_git(TRACKED_FILES, root).stdout.decode("utf-8")
    names = [name for name in listing.split("\0") if is_live(name) and (root / name).is_file()]
    return {name: text_of(root / name) for name in names}


def pattern_of(entry):
    return re.compile(phrase(*map(re.escape, entry["phrase"].split())), re.IGNORECASE)


def allowed(entry):
    return entry.get("allowed", {})


def incomplete(entry):
    missing = [field for field in REQUIRED if not entry.get(field, "").strip()]
    missing += [f"reason to allow {name}" for name, reason in allowed(entry).items() if not reason.strip()]
    return [f"{entry.get('phrase') or entry}: the entry has no {field}" for field in missing]


def left_in_live_text(entry, texts):
    return [
        f"{name}:{line_of(text, match)}: holds the retired phrase \"{entry['phrase']}\" ({entry['issue']}); "
        f"write instead: {entry['replaced_by']}"
        for name, text in texts.items() if name not in allowed(entry)
        for match in pattern_of(entry).finditer(text)
    ]


def unused_exceptions(entry, texts):
    return [
        f"{name}: no longer holds \"{entry['phrase']}\"; remove the exception"
        for name in allowed(entry) if not pattern_of(entry).search(texts.get(name, ""))
    ]


def problems_of(entry, texts):
    return incomplete(entry) or left_in_live_text(entry, texts) + unused_exceptions(entry, texts)


def problems(entries, texts):
    return [problem for entry in entries for problem in problems_of(entry, texts)]


def entry(**changes):
    return {"phrase": "old words here", "replaced_by": "the new words", "issue": "#1", "allowed": {}, **changes}


class RetiredWording(unittest.TestCase):
    def test_no_live_file_holds_a_retired_phrase(self):
        found = problems(json.loads(text_of(RETIRED)), live_texts(ROOT))
        self.assertEqual(found, [], "\n" + "\n".join(found))

    def test_a_phrase_left_in_a_live_file_is_named_with_its_line_and_what_to_write(self):
        self.assertEqual(
            problems([entry()], {"docs/a.md": "one\ntwo old words here\n"}),
            ['docs/a.md:2: holds the retired phrase "old words here" (#1); write instead: the new words'],
        )

    def test_a_phrase_split_across_two_lines_is_found_where_it_starts(self):
        self.assertIn("a.md:2: ", problems([entry()], {"a.md": "one\nold\n  words here"})[0])

    def test_a_phrase_in_other_capitals_is_found(self):
        self.assertEqual(len(problems([entry()], {"a.md": "Old WORDS here"})), 1)

    def test_a_phrase_in_an_allowed_file_passes(self):
        self.assertEqual(problems([entry(allowed={"a.md": "quoted"})], {"a.md": "old words here"}), [])

    def test_a_phrase_in_an_allowed_file_and_another_names_only_the_other(self):
        found = problems([entry(allowed={"a.md": "quoted"})], {"a.md": "old words here", "b.md": "old words here"})
        self.assertEqual([line.split(":")[0] for line in found], ["b.md"])

    def test_an_exception_for_a_file_without_the_phrase_or_gone_is_to_be_removed(self):
        for texts in ({"a.md": "new words"}, {}):
            with self.subTest(texts=texts):
                self.assertEqual(
                    problems([entry(allowed={"a.md": "quoted"})], texts),
                    ['a.md: no longer holds "old words here"; remove the exception'],
                )

    def test_an_entry_with_no_replacement_or_issue_or_an_exception_with_no_reason_is_named(self):
        for changes, missing in (({"replaced_by": ""}, "replaced_by"), ({"issue": " "}, "issue"),
                                 ({"allowed": {"a.md": ""}}, "reason to allow a.md")):
            with self.subTest(missing=missing):
                self.assertEqual(problems([entry(**changes)], {}), [f"old words here: the entry has no {missing}"])

    def test_the_rule_on_changing_a_standard_names_the_list(self):
        rule = " ".join(text_of(ROOT / "CLAUDE.md").split()).split("**A standard changes on its compendium page.**", 1)[1].split(" - **")[0]
        self.assertIn(
            "When a rule's wording is replaced, add its most distinctive old phrase to the retired-wording list "
            f"(`{RETIRED.relative_to(ROOT).as_posix()}`).",
            rule,
        )


class LiveFiles(unittest.TestCase):
    def test_live_text_is_every_tracked_markdown_and_workflow_file_outside_the_history_and_the_tests(self):
        live = ("README.md", "docs/adr/a.md", "src/quality_gates/skills/a/SKILL.md", ".claude/agents/a.md", ".github/workflows/a.yml")
        left_out = ("CHANGELOG.md", "docs/adr/archive/ADR-001-a.md", ".out-of-scope/a.md", "tests/fixtures/a.md", "src/a.py")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            for name in (*live, *left_out):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("old words here", encoding="utf-8")
            subprocess.run(["git", "add", "--", *live, *left_out], cwd=root, check=True)
            (root / "untracked.md").write_text("old words here", encoding="utf-8")
            self.assertEqual(sorted(live_texts(root)), sorted(live))


if __name__ == "__main__":
    unittest.main()
