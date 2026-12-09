import re
import unittest
from pathlib import Path

from doc_pages import FRONT_AND_PAGES, text_of
from quality_gates import qg

ROOT = Path(__file__).resolve().parent.parent
NAMED_COMMAND = re.compile(r"`(qg(?: [a-z][a-z-]*|-[a-z][a-z-]*))")
SCRIPT_LINE = re.compile(r"^([a-z][a-z-]*) = \"quality_gates\.", re.MULTILINE)
SCRIPTS_TABLE = re.compile(r"^\[project\.scripts\]\n(.*?)(?=^\[|\Z)", re.MULTILINE | re.DOTALL)
FIRST_RELEASE = re.compile(r"^## \d", re.MULTILINE)
PROSE_FOLDERS = ["src/quality_gates/skills", "src/quality_gates/agents", ".claude/skills", ".claude/agents"]


def real_commands():
    table = SCRIPTS_TABLE.search((ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)
    scripts = set(SCRIPT_LINE.findall(table))
    return scripts | {f"qg {name}" for name in qg.COMMANDS}


def unreleased(changelog):
    release = FIRST_RELEASE.search(changelog)
    return changelog[:release.start()] if release else changelog


def prose_files():
    files = [(path, text_of(path)) for path in FRONT_AND_PAGES]
    files.append((ROOT / "CHANGELOG.md", unreleased((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))))
    for folder in PROSE_FOLDERS:
        files += [(path, path.read_text(encoding="utf-8")) for path in sorted((ROOT / folder).rglob("*.md"))]
    return files


def unknown_commands(text, known):
    return sorted({name for name in NAMED_COMMAND.findall(text)} - known)


class CommandNames(unittest.TestCase):
    def test_every_command_the_readme_pages_skills_agents_and_unreleased_changelog_name_exists(self):
        known = real_commands()
        for path, text in prose_files():
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertEqual(unknown_commands(text, known), [])

    def test_a_made_up_qg_subcommand_is_reported(self):
        self.assertEqual(unknown_commands("labels them in `qg components` now", real_commands()), ["qg components"])

    def test_a_made_up_qg_script_is_reported(self):
        self.assertEqual(unknown_commands("run `qg-lint --check`", real_commands()), ["qg-lint"])

    def test_the_real_subcommands_and_scripts_are_known(self):
        self.assertTrue({"qg setup", "qg status", "qg-skills", "qg-references", "comment-debt"} <= real_commands())

    def test_released_changelog_entries_are_history_and_are_not_checked(self):
        self.assertEqual(unreleased("# Changelog\n\n## Unreleased\n\n- new\n\n## 0.1.0 — 2026-01-01\n\n- `qg gone`\n"),
                         "# Changelog\n\n## Unreleased\n\n- new\n\n")


if __name__ == "__main__":
    unittest.main()
