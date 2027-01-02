import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from doc_pages import ROOT, text_of

SKILLS = ROOT / "src/quality_gates/skills"
PAGE = SKILLS / "standards/principles/file-an-escape.md"
HEADING = "## Look back at a retro"
RETRO_STEP = (
    "4. **Look back for escapes.** Follow *Look back at a retro* in "
    "`.claude/skills/standards/principles/file-an-escape.md`, and present its report with the candidates."
)
FILTER = re.compile(r"--jq '(.*)'$")
START = "2026-12-25"
COUNTED = {"number": 5, "title": "Counts", "closed_at": "2026-12-25T00:10:00Z", "state_reason": "completed"}


def look_back():
    return text_of(PAGE).split(HEADING, 1)[1]


def command(opening):
    found = [line.strip() for line in look_back().splitlines() if line.strip().startswith(opening)]
    return found[0]


class ScratchRepo:
    def __init__(self, folder):
        self.folder = folder
        self.run("git init -q -b main")
        self.commit("Add f")

    def run(self, script):
        identity = "export GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a@b GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a@b; "
        ran = subprocess.run(["bash", "-c", identity + script], cwd=self.folder, capture_output=True, text=True, check=True)
        return ran.stdout.splitlines()

    def commit(self, subject):
        self.run(f"echo '{subject}' >> f && git add f && git commit -q -m '{subject}'")

    def undone_changes(self, since="2000-01-01"):
        return self.run(command("git log").replace("<branch>", "main").replace("<date>", since))


class UndoneChanges(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = ScratchRepo(folder.name)

    def test_a_history_with_no_revert_prints_nothing(self):
        self.repo.commit("Revert to the old colour in the README")
        self.assertEqual(self.repo.undone_changes(), [])

    def test_a_reverted_commit_is_listed_with_its_date_and_subject(self):
        self.repo.run("git revert --no-edit HEAD")
        listed = self.repo.undone_changes()
        self.assertEqual(len(listed), 1)
        self.assertRegex(listed[0], r'^[0-9a-f]+ \d{4}-\d\d-\d\d Revert "Add f"$')

    def test_a_revert_given_another_subject_is_listed_by_its_body(self):
        self.repo.run("git revert --no-commit HEAD && git commit -q -m 'Take f out' -m 'This reverts commit abc.'")
        self.assertEqual(len(self.repo.undone_changes()), 1)

    def test_a_revert_before_the_start_is_left_out(self):
        self.repo.run("GIT_COMMITTER_DATE=2026-12-24T12:00:00Z git revert --no-edit HEAD")
        self.assertEqual(len(self.repo.undone_changes("2026-12-24")), 1)
        self.assertEqual(self.repo.undone_changes(START), [])

    def test_the_start_is_midnight_utc_whatever_the_computers_time_zone(self):
        self.repo.run(f"GIT_COMMITTER_DATE={START}T00:30:00Z git revert --no-edit HEAD")
        for zone in ("Pacific/Auckland", "America/Los_Angeles"):
            with self.subTest(zone=zone), mock.patch.dict(os.environ, TZ=zone):
                self.assertEqual(len(self.repo.undone_changes(START)), 1)
                self.assertEqual(self.repo.undone_changes("2026-12-26"), [])


@unittest.skipUnless(shutil.which("jq"), "jq is not installed")
class FixedBugs(unittest.TestCase):
    def listed(self, *issues):
        filter_text = FILTER.search(command("gh api --paginate")).group(1).replace("<date>", START)
        ran = subprocess.run(["jq", "-r", filter_text], input=json.dumps(issues), capture_output=True, text=True, check=True)
        return ran.stdout.splitlines()

    def test_a_bug_closed_as_completed_on_the_start_date_is_listed(self):
        self.assertEqual(self.listed(COUNTED), ["#5 closed 2026-12-25 Counts"])

    def test_a_pull_request_with_the_bug_label_is_left_out(self):
        self.assertEqual(self.listed({**COUNTED, "pull_request": {"url": "x"}}), [])

    def test_a_bug_closed_as_not_planned_is_left_out(self):
        self.assertEqual(self.listed({**COUNTED, "state_reason": "not_planned"}), [])

    def test_a_bug_closed_before_the_start_and_edited_since_is_left_out(self):
        self.assertEqual(self.listed({**COUNTED, "closed_at": "2026-12-24T23:59:59Z"}), [])


class LookBackWording(unittest.TestCase):
    def test_the_retro_looks_back_before_it_presents_the_candidates_and_holds_no_detail_of_its_own(self):
        retro = text_of(SKILLS / "retro/SKILL.md")
        self.assertIn(RETRO_STEP + "\n\n5. Present these candidates", retro)
        self.assertEqual(retro.count("escape"), 2)

    def test_the_standards_index_names_the_retro_as_a_moment_to_read_the_page(self):
        index = " ".join(text_of(SKILLS / "standards/SKILL.md").split())
        self.assertIn("no release has had it; and at a retro, to look back for the ones nobody filed.", index)

    def test_every_date_is_utc_and_the_checks_apply_at_every_look_back(self):
        text = " ".join(look_back().split())
        self.assertIn("1. Every date here is a UTC date. **Start** at the date on the `Escape look-back:` line", text)
        self.assertIn("With no line, choose a way and try it. The checks below apply either way:", text)
        self.assertIn("The date is today's (`date -u +%F`) when both lists were read;", text)


if __name__ == "__main__":
    unittest.main()
