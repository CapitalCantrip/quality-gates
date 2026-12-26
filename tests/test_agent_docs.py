import contextlib
import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from quality_gates import agent_docs, project_files


EARLIER_ESCAPED = """---
name: escaped
about: A problem that got past every gate and was found later
labels: escaped
---

## What happened

## How it was found (using the product, a review, a crash, other)

## Which gate should have caught it (none could)
"""


class AgentDocs(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.templates = self.root / "templates"
        self.templates.mkdir()
        for name in ["issue-tracker-github.md", "issue-tracker-gitlab.md", "issue-tracker-local.md", "triage-labels.md", "domain.md", "pull-request.md", "coding-standards.md"]:
            (self.templates / name).write_text(f"{name} v1\n")
        (self.templates / "escaped.md").write_text("escaped.md v1 ({gates})\n")
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "CLAUDE.md").write_text("# Repo\n")
        self.docs = self.repo / "docs" / "agents"
        self.issue_templates = self.repo / ".github" / "ISSUE_TEMPLATE"
        self.escaped = self.issue_templates / "escaped.md"

    def run_tool(self, tracker="github"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            agent_docs.main(["--tracker", tracker, "--root", str(self.repo)], self.templates)
        self.assertEqual(stop.exception.code, 0)
        return out.getvalue()

    def choose(self, *components):
        choice = project_files.Choice(languages=("python",), chosen=components)
        (self.repo / "quality-gates.json").write_text(project_files.choice_text(choice))

    def run_tool_exit(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stop:
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)], self.templates)
        return stop.exception.code, err.getvalue()

    def template(self, name, text):
        (self.templates / name).write_text(text)

    def test_a_first_run_writes_the_three_docs_from_the_chosen_trackers_templates(self):
        out = self.run_tool()
        self.assertEqual((self.docs / "issue-tracker.md").read_text(), "issue-tracker-github.md v1\n")
        self.assertEqual((self.docs / "triage-labels.md").read_text(), "triage-labels.md v1\n")
        self.assertEqual((self.docs / "domain.md").read_text(), "domain.md v1\n")
        self.assertIn("docs/agents/issue-tracker.md: created", out)

    def test_a_root_flag_works_from_a_working_folder_that_was_deleted(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        gone = self.root / "gone"
        gone.mkdir()
        os.chdir(gone)
        gone.rmdir()
        self.assertIn("docs/agents/issue-tracker.md: created", self.run_tool())

    def test_a_local_tracker_gets_the_local_template_and_summary(self):
        self.run_tool("local")
        self.assertEqual((self.docs / "issue-tracker.md").read_text(), "issue-tracker-local.md v1\n")
        self.assertIn("Markdown files under `.scratch/`", (self.repo / "CLAUDE.md").read_text())

    def test_the_agent_skills_block_is_added_once(self):
        self.run_tool()
        self.run_tool()
        text = (self.repo / "CLAUDE.md").read_text()
        self.assertTrue(text.startswith("# Repo\n\n## Agent skills\n"))
        self.assertEqual(text.count("## Agent skills"), 1)
        self.assertIn("GitHub Issues on this repo, through the `gh` CLI. See `docs/agents/issue-tracker.md`.", text)

    def test_a_first_run_writes_the_pull_request_template(self):
        out = self.run_tool()
        self.assertEqual((self.repo / ".github" / "pull_request_template.md").read_text(), "pull-request.md v1\n")
        self.assertIn(".github/pull_request_template.md: created", out)

    def test_the_agent_skills_block_routes_pull_requests_to_the_pr_skill(self):
        self.run_tool()
        self.assertIn("### Pull requests\n\nWrite every PR body with the `pr` skill", (self.repo / "CLAUDE.md").read_text())

    def test_an_older_agent_skills_block_gains_the_pull_requests_section_once(self):
        (self.repo / "CLAUDE.md").write_text("# Repo\n\n## Agent skills\n\n### Issue tracker\n\nOurs.\n\n## Later\n")
        out = self.run_tool()
        self.run_tool()
        text = (self.repo / "CLAUDE.md").read_text()
        self.assertEqual(text.count("### Pull requests"), 1)
        self.assertLess(text.index("### Pull requests"), text.index("## Later"))
        self.assertIn("Ours.", text)
        self.assertIn("Agent skills block: pull requests section added", out)

    def test_the_shipped_pull_request_template_matches_the_pr_skill(self):
        skill = (agent_docs.TEMPLATES.parent / "skills" / "pr" / "SKILL.md").read_text()
        shipped = (agent_docs.TEMPLATES / "pull-request.md").read_text()
        body = skill.split("```markdown\n", 1)[1].split("```\n", 1)[0]
        self.assertTrue(shipped.endswith(body))

    def test_a_first_run_with_the_shipped_templates_asks_briefs_for_a_scenario_row_per_odd_form(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)], agent_docs.TEMPLATES)
        self.assertEqual(stop.exception.code, 0)
        written = " ".join((self.docs / "triage-labels.md").read_text().split())
        self.assertIn(
            "A brief for code that writes into a project carries one scenario row for each odd form in the project's rule on writing into a project, giving the exit code and what is on disk afterwards.",
            written,
        )

    def test_a_second_run_reports_everything_in_place_and_changes_nothing(self):
        self.run_tool()
        before = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        out = self.run_tool()
        after = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(out.count("already in place"), 7)

    def test_an_unedited_doc_follows_a_template_upgrade(self):
        self.run_tool()
        self.template("domain.md", "domain.md v2\n")
        out = self.run_tool()
        self.assertEqual((self.docs / "domain.md").read_text(), "domain.md v2\n")
        self.assertIn("domain.md: updated to the new template; you had not edited it", out)

    def test_an_edited_doc_is_kept_and_the_templates_own_change_is_shown(self):
        self.run_tool()
        (self.docs / "domain.md").write_text("domain.md v1\nour rule\n")
        self.template("domain.md", "domain.md v2\n")
        out = self.run_tool()
        self.assertEqual((self.docs / "domain.md").read_text(), "domain.md v1\nour rule\n")
        self.assertIn("customised by you, and the template has changed since", out)
        self.assertIn("-domain.md v1\n+domain.md v2\n", out)
        self.assertNotIn("our rule", out)

    def test_an_edited_doc_with_an_unchanged_template_is_left_quietly(self):
        self.run_tool()
        (self.docs / "triage-labels.md").write_text("our labels\n")
        out = self.run_tool()
        self.assertEqual((self.docs / "triage-labels.md").read_text(), "our labels\n")
        self.assertIn("triage-labels.md: customised by you; the template has not changed", out)

    def test_a_doc_written_before_this_tool_is_kept_and_compared_with_the_template(self):
        self.docs.mkdir(parents=True)
        (self.docs / "domain.md").write_text("hand written\n")
        out = self.run_tool()
        self.assertEqual((self.docs / "domain.md").read_text(), "hand written\n")
        self.assertIn("no record of the template it started from", out)
        self.assertIn("-hand written\n+domain.md v1\n", out)

    def test_a_first_run_writes_coding_standards_at_the_project_root(self):
        out = self.run_tool()
        self.assertEqual((self.repo / "CODING_STANDARDS.md").read_text(), "coding-standards.md v1\n")
        self.assertIn("CODING_STANDARDS.md: created", out)

    def test_a_second_run_leaves_coding_standards_unchanged(self):
        self.run_tool()
        out = self.run_tool()
        self.assertEqual((self.repo / "CODING_STANDARDS.md").read_text(), "coding-standards.md v1\n")
        self.assertIn("CODING_STANDARDS.md: already in place", out)

    def test_a_projects_own_coding_standards_is_kept_byte_for_byte(self):
        own = b"# Our rules\r\n\r\n1. **Keep it.**\xc2\xa0\r\n"
        (self.repo / "CODING_STANDARDS.md").write_bytes(own)
        self.run_tool()
        self.run_tool()
        self.assertEqual((self.repo / "CODING_STANDARDS.md").read_bytes(), own)

    def test_a_coding_standards_file_whose_name_differs_only_in_case_is_kept_and_no_second_one_is_written(self):
        for name in ("Coding_Standards.md", "coding_standards.MD"):
            with self.subTest(name):
                (self.repo / name).write_bytes(b"ours\n")
                self.addCleanup((self.repo / name).unlink, missing_ok=True)
                out = self.run_tool()
                self.assertEqual([p.name for p in self.repo.iterdir() if p.name.lower() == "coding_standards.md"], [name])
                self.assertEqual((self.repo / name).read_bytes(), b"ours\n")
                self.assertIn(f"CODING_STANDARDS.md: not written; {name} is already a coding standards file", out)
                (self.repo / name).unlink()

    def test_a_coding_standards_file_that_links_outside_the_project_through_a_dot_dot_target_is_not_written_through(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.repo / "CODING_STANDARDS.md").symlink_to(Path("..") / "outside" / "x.md")
        out = self.run_tool()
        self.assertEqual(list(outside.rglob("*")), [])
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md leads outside the project", out)

    def test_a_coding_standards_file_that_is_a_link_leading_nowhere_inside_the_project_is_reported(self):
        (self.repo / "CODING_STANDARDS.md").symlink_to(self.repo / "nowhere.md")
        out = self.run_tool()
        self.assertFalse((self.repo / "nowhere.md").exists())
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md is a link that leads nowhere", out)

    def test_a_coding_standards_file_that_is_a_link_to_itself_is_reported_without_a_traceback(self):
        (self.repo / "CODING_STANDARDS.md").symlink_to(self.repo / "CODING_STANDARDS.md")
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md", self.run_tool())

    def test_a_coding_standards_file_that_is_not_text_is_kept_and_reported(self):
        (self.repo / "CODING_STANDARDS.md").write_bytes(b"\xff\xfe\x00bad")
        out = self.run_tool()
        self.assertEqual((self.repo / "CODING_STANDARDS.md").read_bytes(), b"\xff\xfe\x00bad")
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md cannot be read as text", out)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads every file")
    def test_a_coding_standards_file_that_cannot_be_read_is_kept_and_reported(self):
        locked = self.repo / "CODING_STANDARDS.md"
        locked.write_bytes(b"ours\n")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)
        out = self.run_tool()
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md: cannot be read: Permission denied", out)

    def test_a_coding_standards_path_that_is_a_folder_is_reported_and_nothing_is_written_there(self):
        (self.repo / "CODING_STANDARDS.md").mkdir()
        out = self.run_tool()
        self.assertEqual(list((self.repo / "CODING_STANDARDS.md").iterdir()), [])
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md is a folder, not a regular file", out)

    def test_a_record_of_the_coding_standards_template_that_is_not_text_stops_the_write_and_is_reported(self):
        self.run_tool()
        (self.docs / ".base" / "CODING_STANDARDS.md").write_bytes(b"\xff\xfe\x00bad")
        self.template("coding-standards.md", "coding-standards.md v2\n")
        out = self.run_tool()
        self.assertEqual((self.repo / "CODING_STANDARDS.md").read_text(), "coding-standards.md v1\n")
        self.assertIn("not written; docs/agents/.base/CODING_STANDARDS.md cannot be read as text", out)

    def test_a_record_of_the_coding_standards_template_that_links_outside_the_project_is_not_written_through(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.docs / ".base").mkdir(parents=True)
        (self.docs / ".base" / "CODING_STANDARDS.md").symlink_to(outside / "x.md")
        out = self.run_tool()
        self.assertEqual(list(outside.rglob("*")), [])
        self.assertFalse((self.repo / "CODING_STANDARDS.md").exists())
        self.assertIn("not written; docs/agents/.base/CODING_STANDARDS.md leads outside the project", out)

    def test_an_edited_coding_standards_file_is_kept_with_a_one_line_report_and_no_diff(self):
        self.run_tool()
        (self.repo / "CODING_STANDARDS.md").write_text("1. **Our rule.**\n")
        self.template("coding-standards.md", "coding-standards.md v2\n")
        out = self.run_tool()
        self.assertEqual((self.repo / "CODING_STANDARDS.md").read_text(), "1. **Our rule.**\n")
        self.assertIn("CODING_STANDARDS.md: customised by you; kept as it is\n", out)
        self.assertNotIn("@@", out)
        self.assertNotIn("coding-standards.md v2", out)

    def test_the_package_ships_a_template_for_every_tracker_it_offers(self):
        for tracker in agent_docs.TRACKER_SUMMARIES:
            for template in agent_docs.plan(tracker).values():
                self.assertTrue((agent_docs.TEMPLATES / template).is_file(), template)

    def test_a_first_run_writes_the_escaped_issue_template(self):
        out = self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (none could)\n")
        self.assertIn(".github/ISSUE_TEMPLATE/escaped.md: created", out)

    def test_the_fourth_question_offers_the_projects_gates_and_none_could(self):
        self.choose("complexity-python", "crap", "no-comments", "no-comments-shell", "session-helpers")
        self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (comment-debt, cc-check, crap, or none could)\n")

    def test_a_gate_with_no_command_of_its_own_is_offered_by_its_step_name_once(self):
        self.choose("complexity-swift", "complexity-rust")
        self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (swiftlint, cargo-clippy, or none could)\n")

    def test_a_component_that_is_no_gate_adds_no_option(self):
        self.choose("design-helpers", "session-helpers")
        self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (none could)\n")

    def test_a_chosen_component_this_release_does_not_know_adds_no_option(self):
        self.choose("complexity-python", "from-a-later-release")
        self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (cc-check, or none could)\n")

    def test_an_unedited_template_follows_the_gates_the_project_gains(self):
        self.run_tool()
        self.choose("crap")
        out = self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (crap, or none could)\n")
        self.assertIn("escaped.md: updated to the new template; you had not edited it", out)

    def test_an_edited_escaped_template_is_kept_when_the_gates_change(self):
        self.run_tool()
        self.escaped.write_text("our three questions\n")
        self.choose("crap")
        out = self.run_tool()
        self.assertEqual(self.escaped.read_text(), "our three questions\n")
        self.assertIn("escaped.md: customised by you", out)

    def test_an_escaped_template_written_before_this_tool_is_kept(self):
        self.issue_templates.mkdir(parents=True)
        self.escaped.write_text("hand written\n")
        out = self.run_tool()
        self.assertEqual(self.escaped.read_text(), "hand written\n")
        self.assertIn("no record of the template it started from", out)

    def test_a_template_whose_file_name_differs_only_in_case_is_kept_and_no_second_one_is_written(self):
        self.issue_templates.mkdir(parents=True)
        (self.issue_templates / "Escaped.md").write_text("hand written\n")
        out = self.run_tool()
        self.assertEqual(sorted(p.name for p in self.issue_templates.iterdir()), ["Escaped.md"])
        self.assertIn(".github/ISSUE_TEMPLATE/escaped.md: not written; .github/ISSUE_TEMPLATE/Escaped.md is already an escaped template", out)

    def test_a_template_in_another_file_that_names_itself_escaped_is_kept_and_no_second_one_is_written(self):
        self.issue_templates.mkdir(parents=True)
        for file_name, text in (("bug.md", "---\nname: 'Escaped'\nabout: ours\n---\n"),
                                ("quoted.md", "---\n\"name\": escaped\nabout: ours\n---\nbody\n"),
                                ("spaced.md", "---\nname : escaped\nabout: ours\n---\nbody\n"),
                                ("form.yml", "\ufeffname: escaped\nbody: []\n")):
            with self.subTest(file_name):
                (self.issue_templates / file_name).write_text(text, encoding="utf-8")
                self.addCleanup((self.issue_templates / file_name).unlink, missing_ok=True)
                out = self.run_tool()
                self.assertFalse(self.escaped.exists())
                self.assertIn(f"not written; .github/ISSUE_TEMPLATE/{file_name} is already an escaped template", out)
                (self.issue_templates / file_name).unlink()

    def test_a_yaml_form_named_escaped_is_kept_however_its_opening_is_written(self):
        openings = {
            "a document start with no end": "---\nname: escaped\nbody: []\n",
            "a document start with a trailing space": "--- \nname: escaped\nbody: []\n",
            "a document start after a byte order mark": "\ufeff---\nname: escaped\nbody: []\n",
            "a document start with a comment on it": "--- # ours\nname: escaped\nbody: []\n",
            "a document start with Windows line ends": "---\r\nname: escaped\r\nbody: []\r\n",
            "a document start closed by an end marker": "---\nname: escaped\nbody: []\n...\n",
            "a comment line before the name": "---\n# our form\nname: escaped\nbody: []\n",
            "a comment line before the document start": "# our form\n---\nname: escaped\nbody: []\n",
            "a directive before the document start": "%YAML 1.2\n---\nname: escaped\nbody: []\n",
            "a name after another key": "---\ndescription: ours\nname: escaped\nbody: []\n",
            "a quoted name key": "---\n\"name\": escaped\nbody: []\n",
            "a single quoted name key": "---\n'name': escaped\nbody: []\n",
            "a space before the colon": "---\nname : escaped\nbody: []\n",
        }
        self.issue_templates.mkdir(parents=True)
        for suffix in (".yml", ".yaml", ".YML"):
            for label, text in openings.items():
                with self.subTest(label, suffix=suffix):
                    form = self.issue_templates / f"form{suffix}"
                    form.write_bytes(text.encode("utf-8"))
                    out = self.run_tool()
                    written = self.escaped.exists()
                    self.escaped.unlink(missing_ok=True)
                    form.unlink()
                    self.assertFalse(written)
                    self.assertIn(f"not written; .github/ISSUE_TEMPLATE/form{suffix} is already an escaped template", out)

    def test_a_yaml_form_whose_escaped_name_is_only_nested_inside_another_key_does_not_block_ours(self):
        self.issue_templates.mkdir(parents=True)
        (self.issue_templates / "form.yml").write_text("---\nname: bug\nbody:\n  - attributes:\n      name: escaped\n")
        self.run_tool()
        self.assertTrue(self.escaped.exists())

    def test_a_template_that_only_mentions_escaped_in_its_text_does_not_block_ours(self):
        self.issue_templates.mkdir(parents=True)
        (self.issue_templates / "bug.md").write_text("---\nname: bug\nabout: name: escaped\n---\nname: escaped\n")
        (self.issue_templates / "plain.md").write_text("name: escaped\n")
        self.run_tool()
        self.assertTrue(self.escaped.exists())

    def test_an_escaped_template_that_is_not_text_is_kept_and_reported(self):
        self.issue_templates.mkdir(parents=True)
        self.escaped.write_bytes(b"\xff\xfe\x00bad")
        out = self.run_tool()
        self.assertEqual(self.escaped.read_bytes(), b"\xff\xfe\x00bad")
        self.assertIn("escaped.md: not written; .github/ISSUE_TEMPLATE/escaped.md cannot be read as text", out)

    def test_a_record_of_the_template_that_is_not_text_stops_the_write_and_is_reported(self):
        self.run_tool()
        (self.docs / ".base" / "escaped.md").write_bytes(b"\xff\xfe\x00bad")
        self.choose("crap")
        out = self.run_tool()
        self.assertEqual(self.escaped.read_text(), "escaped.md v1 (none could)\n")
        self.assertIn("not written; docs/agents/.base/escaped.md cannot be read as text", out)

    def test_an_escaped_template_path_that_is_a_folder_is_reported_and_nothing_is_written_there(self):
        self.escaped.mkdir(parents=True)
        out = self.run_tool()
        self.assertEqual(list(self.escaped.iterdir()), [])
        self.assertIn("escaped.md: not written; .github/ISSUE_TEMPLATE/escaped.md is a folder, not a regular file", out)

    def test_an_issue_template_folder_that_is_a_file_is_reported_and_left_alone(self):
        (self.repo / ".github").mkdir()
        self.issue_templates.write_text("not a folder\n")
        out = self.run_tool()
        self.assertEqual(self.issue_templates.read_text(), "not a folder\n")
        self.assertIn("not written; .github/ISSUE_TEMPLATE is a regular file, not a folder", out)

    def test_a_github_folder_that_links_outside_the_project_has_nothing_written_through_it(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.repo / ".github").symlink_to(outside, target_is_directory=True)
        out = self.run_tool()
        self.assertEqual(list(outside.rglob("*")), [])
        self.assertIn(".github/ISSUE_TEMPLATE/escaped.md: not written; .github/ISSUE_TEMPLATE/escaped.md leads outside the project", out)
        self.assertIn(".github/pull_request_template.md: not written; .github/pull_request_template.md leads outside the project", out)

    def test_an_escaped_template_that_is_a_dangling_link_outside_the_project_is_not_written_through(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.issue_templates.mkdir(parents=True)
        self.escaped.symlink_to(outside / "x.md")
        out = self.run_tool()
        self.assertEqual(list(outside.rglob("*")), [])
        self.assertIn("not written; .github/ISSUE_TEMPLATE/escaped.md leads outside the project", out)

    def test_a_record_of_the_template_that_is_a_dangling_link_outside_the_project_is_not_written_through(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.docs / ".base").mkdir(parents=True)
        (self.docs / ".base" / "escaped.md").symlink_to(outside / "x.md")
        out = self.run_tool()
        self.assertEqual(list(outside.rglob("*")), [])
        self.assertFalse(self.escaped.exists())
        self.assertIn("not written; docs/agents/.base/escaped.md leads outside the project", out)

    def test_an_escaped_template_that_is_a_link_leading_nowhere_inside_the_project_is_reported(self):
        self.issue_templates.mkdir(parents=True)
        self.escaped.symlink_to(self.repo / "nowhere.md")
        out = self.run_tool()
        self.assertFalse((self.repo / "nowhere.md").exists())
        self.assertIn("not written; .github/ISSUE_TEMPLATE/escaped.md is a link that leads nowhere", out)

    def test_an_escaped_template_that_is_a_link_to_itself_is_reported_without_a_traceback(self):
        self.issue_templates.mkdir(parents=True)
        self.escaped.symlink_to(self.escaped)
        out = self.run_tool()
        self.assertIn("not written; .github/ISSUE_TEMPLATE/escaped.md", out)

    def test_a_form_whose_name_has_a_trailing_comment_still_names_itself_escaped(self):
        self.issue_templates.mkdir(parents=True)
        (self.issue_templates / "esc.yml").write_text("name: escaped # the escape form\nbody: []\n")
        out = self.run_tool()
        self.assertFalse(self.escaped.exists())
        self.assertIn("not written; .github/ISSUE_TEMPLATE/esc.yml is already an escaped template", out)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads every file")
    def test_a_template_that_cannot_be_read_stops_the_escaped_write_and_is_reported(self):
        self.issue_templates.mkdir(parents=True)
        locked = self.issue_templates / "bug.md"
        locked.write_text("---\nname: bug\n---\n")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)
        out = self.run_tool()
        self.assertFalse(self.escaped.exists())
        self.assertFalse((self.docs / ".base" / "escaped.md").exists())
        self.assertIn("not written; .github/ISSUE_TEMPLATE/bug.md: cannot be read: Permission denied", out)

    def test_a_gitlab_or_local_tracker_plans_no_github_issue_template_and_the_report_does_not_mention_it(self):
        for tracker in ("gitlab", "local"):
            with self.subTest(tracker):
                self.assertNotIn(project_files.ESCAPED_TEMPLATE, agent_docs.plan(tracker))
                out = self.run_tool(tracker)
                self.assertFalse(self.issue_templates.exists())
                self.assertNotIn("escaped", out)

    def test_an_unreadable_choice_file_stops_before_anything_is_written(self):
        (self.repo / "quality-gates.json").write_text("{not json")
        code, err = self.run_tool_exit()
        self.assertEqual(code, 3)
        self.assertIn("quality-gates.json: not valid JSON", err)
        self.assertEqual(sorted(p.name for p in self.repo.iterdir()), ["CLAUDE.md", "quality-gates.json"])

    def test_the_shipped_escaped_template_takes_the_projects_gates_in_its_fourth_heading(self):
        self.choose("complexity-python", "crap", "no-comments")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)])
        self.assertIn("\n## Which gate should have caught it (comment-debt, cc-check, crap, or none could)\n",
                      self.escaped.read_text())

    def test_the_shipped_escaped_template_asks_four_questions_in_front_matter_that_labels_it(self):
        text = (agent_docs.TEMPLATES / "escaped.md").read_text()
        self.assertTrue(text.startswith("---\nname: escaped\n"))
        self.assertIn("\nlabels: escaped\n", text)
        self.assertEqual([line for line in text.splitlines() if line.startswith("## ")], [
            "## What happened",
            "## How it was found (using the product, a review, a crash, other)",
            "## Earliest point it could have been stopped (idea, spec, module map, ticket brief, build, review, gate)",
            "## Which gate should have caught it ({gates})",
        ])

    def test_the_stage_list_is_fixed_text_that_no_gate_choice_changes(self):
        stage = "## Earliest point it could have been stopped (idea, spec, module map, ticket brief, build, review, gate)\n"
        for chosen in ((), ("complexity-python", "crap", "no-comments")):
            with self.subTest(chosen):
                self.choose(*chosen)
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                    agent_docs.main(["--tracker", "github", "--root", str(self.repo)])
                self.assertIn("\n" + stage, self.escaped.read_text())
                self.escaped.unlink()
                (self.docs / ".base" / "escaped.md").unlink()

    def test_an_unedited_three_question_template_from_an_earlier_run_updates_to_the_four_question_one(self):
        self.escaped.parent.mkdir(parents=True)
        (self.docs / ".base").mkdir(parents=True)
        self.escaped.write_text(EARLIER_ESCAPED)
        (self.docs / ".base" / "escaped.md").write_text(EARLIER_ESCAPED)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)])
        self.assertIn("escaped.md: updated to the new template; you had not edited it", out.getvalue())
        text = self.escaped.read_text()
        self.assertIn("\n## Earliest point it could have been stopped (", text)
        self.assertEqual(len([line for line in text.splitlines() if line.startswith("## ")]), 4)
        self.assertEqual((self.docs / ".base" / "escaped.md").read_text(), text)

REVIEW_CHECKS_PAGE = agent_docs.TEMPLATES.parent / "skills" / "standards" / "review-checks.md"
PROJECT_RULES_HEADING = "## The project's rules\n\n"


def format_paragraph_on_the_review_checks_page():
    after = REVIEW_CHECKS_PAGE.read_text(encoding="utf-8").split(PROJECT_RULES_HEADING, 1)[1]
    return after.split("\n\n", 1)[0]


class ShippedCodingStandards(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        (self.repo / "CLAUDE.md").write_text("# Repo\n")
        self.file = self.repo / "CODING_STANDARDS.md"

    def run_tool(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)])
        self.assertEqual(stop.exception.code, 0)
        return out.getvalue()

    def test_the_scaffolded_file_holds_the_format_paragraph_of_the_review_checks_page(self):
        self.run_tool()
        text = self.file.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Coding standards\n\n"))
        paragraph = " ".join(format_paragraph_on_the_review_checks_page().split())
        self.assertIn(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", paragraph), " ".join(text.split()))

    def test_the_scaffolded_file_states_the_format_and_leaves_no_link_or_placeholder_behind(self):
        self.run_tool()
        text = " ".join(self.file.read_text(encoding="utf-8").split())
        for sentence in ("each numbered, with its **Reason** and its **Source**",
                         "A rule a script can check is a gate and leaves the file"):
            self.assertIn(sentence, text)
        self.assertNotIn("](", text)
        self.assertNotIn("{format}", text)

    def test_an_unedited_scaffold_follows_the_review_checks_page_when_its_format_paragraph_changes(self):
        self.run_tool()
        page = self.repo / "page.md"
        page.write_text(f"{agent_docs.PROJECT_RULES_HEADING}A changed format paragraph.\n\nMore.\n", encoding="utf-8")
        with mock.patch.object(agent_docs, "REVIEW_CHECKS_PAGE", page):
            out = self.run_tool()
        self.assertEqual(self.file.read_text(encoding="utf-8"), "# Coding standards\n\nA changed format paragraph.\n")
        self.assertIn("CODING_STANDARDS.md: updated to the new template; you had not edited it", out)


class ShippedTriageLabels(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]
    HEADING = "## Before `ready-for-agent`"
    BORROWED_RULE = (
        "A brief that borrows a rule from another step or skill says what the rule leads to here "
        "(a draft marked ready, a merge or a stop) whenever that differs from where it came from"
    )

    BORROWED_EXAMPLE = (
        "(quality-gates#278: a brief borrowed `implement-spec` step 8's re-check rules for own-PR review, "
        "where a clean round merges instead of marking a draft ready, so the regression rule became a way "
        "to merge with a hard finding open)."
    )

    SCENARIO_TABLE = (
        "A brief that changes a skill's steps, an agent's loop or a hook carries a scenario table: "
        "one row per case with its expected outcome, covering failure and partial states "
        "(a CI failure after a clean round, a revert, a half-installed state, a stop after round 4) "
        "as well as the happy paths. The reviewer's real runs confirm the table rather than discover it "
        "(quality-gates#278: the reviewer's scratch-repo runs found the design gaps in rounds 1, 2 and 4)."
    )
    ODD_FORM_ROWS = (
        "A brief for code that writes into a project carries one scenario row for each odd form in the project's rule "
        "on writing into a project, giving the exit code and what is on disk afterwards."
    )
    TEMPLATE = ROOT / "src/quality_gates/agent_doc_templates/triage-labels.md"
    BARE_ISSUE = re.compile(r"(?<![\w/])#\d+")

    def test_the_shipped_template_names_no_issue_without_its_repo(self):
        self.assertEqual(self.BARE_ISSUE.findall(self.TEMPLATE.read_text(encoding="utf-8")), [])

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        (self.repo / "CLAUDE.md").write_text("# Repo\n")
        self.file = self.repo / project_files.TRIAGE_LABELS_DOC

    def run_tool(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)])
        self.assertEqual(stop.exception.code, 0)
        return out.getvalue()

    def template_before_the_scenario_table(self):
        text = self.TEMPLATE.read_text(encoding="utf-8")
        return text.split("\nA brief that changes a skill's steps", 1)[0]

    def before_ready_for_agent(self, path):
        text = path.read_text(encoding="utf-8")
        self.assertIn(self.HEADING, text, f"{path.name} has no heading {self.HEADING!r}")
        return " ".join(text.split(self.HEADING, 1)[1].split("\n## ", 1)[0].split())

    def test_the_shipped_template_tells_a_brief_that_borrows_a_rule_to_say_where_it_now_leads(self):
        template = self.ROOT / "src/quality_gates/agent_doc_templates/triage-labels.md"
        self.assertIn(self.BORROWED_RULE, self.before_ready_for_agent(template))

    def test_this_repos_triage_labels_doc_carries_the_same_borrowed_rule_sentence(self):
        self.assertIn(self.BORROWED_RULE, self.before_ready_for_agent(self.ROOT / "docs/agents/triage-labels.md"))

    def test_the_borrowed_rule_example_names_the_issue_with_its_repo_and_the_skill_whose_step_it_borrowed(self):
        for path in (self.TEMPLATE, self.ROOT / "docs/agents/triage-labels.md"):
            with self.subTest(path.name):
                self.assertIn(self.BORROWED_EXAMPLE, self.before_ready_for_agent(path))

    def test_the_template_and_this_repos_triage_labels_doc_ask_for_a_scenario_row_per_odd_form(self):
        for path in (self.TEMPLATE, self.ROOT / "docs/agents/triage-labels.md"):
            with self.subTest(path.name):
                self.assertIn(self.ODD_FORM_ROWS, self.before_ready_for_agent(path))

    def test_the_shipped_template_tells_a_brief_that_changes_a_skill_an_agent_loop_or_a_hook_to_carry_a_scenario_table(self):
        self.assertIn(self.SCENARIO_TABLE, self.before_ready_for_agent(self.TEMPLATE))

    def test_this_repos_triage_labels_doc_carries_the_same_scenario_table_paragraph(self):
        self.assertIn(self.SCENARIO_TABLE, self.before_ready_for_agent(self.ROOT / "docs/agents/triage-labels.md"))

    def test_the_adapted_table_row_for_the_triage_labels_template_names_the_scenario_table_and_its_evidence(self):
        text = " ".join((self.ROOT / "docs/adapted/setup-standards.md").read_text(encoding="utf-8").split())
        self.assertIn(
            "The triage-labels template adds a section, *Before `ready-for-agent`*, telling a brief that borrows a rule "
            "from another step or skill to say what the rule leads to here when that differs, and a brief that changes "
            "a skill's steps, an agent's loop or a hook to carry a scenario table, and a brief for code that writes into a "
            "project to carry a scenario row for each odd form |",
            text,
        )
        self.assertIn("On #278 the reviewer's scratch-repo runs found the design gaps in rounds 1, 2 and 4 (#365). |", text)

    def test_a_never_edited_triage_labels_file_is_written_with_the_scenario_table_paragraph(self):
        out = self.run_tool()
        self.assertIn(self.SCENARIO_TABLE, self.before_ready_for_agent(self.file))
        self.assertIn("triage-labels.md: created", out)

    def test_a_triage_labels_file_unedited_since_before_the_scenario_table_gains_the_paragraph(self):
        earlier = self.template_before_the_scenario_table()
        self.file.parent.mkdir(parents=True)
        self.file.write_text(earlier, encoding="utf-8")
        project_files.write_kept(self.repo, project_files.template_base(self.file), earlier)
        out = self.run_tool()
        self.assertIn(self.SCENARIO_TABLE, self.before_ready_for_agent(self.file))
        self.assertIn("triage-labels.md: updated to the new template; you had not edited it", out)

    def test_a_customised_triage_labels_file_is_kept_and_the_scenario_table_change_is_printed(self):
        earlier = self.template_before_the_scenario_table()
        ours = earlier + "\nour own rule\n"
        self.file.parent.mkdir(parents=True)
        self.file.write_text(ours, encoding="utf-8")
        project_files.write_kept(self.repo, project_files.template_base(self.file), earlier)
        out = self.run_tool()
        self.assertEqual(self.file.read_text(encoding="utf-8"), ours)
        self.assertIn("triage-labels.md: customised by you, and the template has changed since", out)
        printed = " ".join(line[1:] for line in out.splitlines() if line.startswith("+") and not line.startswith("+++"))
        self.assertIn(self.SCENARIO_TABLE, printed)
        self.assertNotIn("our own rule", out)


if __name__ == "__main__":
    unittest.main()
