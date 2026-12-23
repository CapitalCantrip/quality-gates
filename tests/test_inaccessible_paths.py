import contextlib
import errno
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from quality_gates import (agent_docs, comment_debt, crap, project_files, quality_check, ratchet, setup_choices,
                           skills_sync, status)
from quality_gates.errors import ToolError
from quality_gates.manifest import BrokenFileError
from test_skills_sync import tree

RUNS_AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
PACKAGE = Path(project_files.__file__).parent
PATHLIB_KIND_CALL = re.compile(r"\.(is_file|is_dir|is_symlink)\(")


@contextmanager
def deny_stat(path):
    stat = Path.stat

    def stat_file(candidate, *args, **kwargs):
        if candidate == path:
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return stat(candidate, *args, **kwargs)

    with patch.object(Path, "stat", stat_file):
        yield


def run_agent_docs(repo):
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err), \
            unittest.TestCase().assertRaises(SystemExit) as stop:
        agent_docs.main(["--tracker", "github", "--root", str(repo)])
    return stop.exception.code, err.getvalue()


class InaccessiblePaths(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_choice_reports_an_unreadable_file(self):
        choice = self.root / project_files.CHOICE_FILE
        with deny_stat(choice), self.assertRaisesRegex(BrokenFileError, "cannot be read.*Permission denied"):
            project_files.read_choice(self.root)

    def test_an_unreadable_error_carries_its_message_and_no_strerror_attribute(self):
        blocked = self.root / "blocked.py"
        with deny_stat(blocked), self.assertRaises(project_files.Unreadable) as raised:
            project_files.is_there(blocked)
        self.assertEqual(str(raised.exception), f"{blocked}: cannot be read: Permission denied")
        self.assertFalse(hasattr(raised.exception, "strerror"))

    def test_status_distinguishes_inaccessible_and_missing_files(self):
        with deny_stat(self.root / "blocked.py"):
            self.assertEqual(project_files.file_state(self.root, "blocked.py"), project_files.UNREADABLE)
            self.assertEqual(project_files.file_state(self.root, "deleted.py"), project_files.MISSING)

    def test_comment_debt_keeps_an_inaccessible_file_unmeasured(self):
        with deny_stat(self.root / "blocked.py"):
            measured = comment_debt.measure(self.root, {"blocked.py": str, "deleted.py": str})
        self.assertEqual(measured, {"blocked.py": None})

    def test_comment_debt_counts_no_comments_for_a_tracked_link_that_loops(self):
        (self.root / "loop.py").symlink_to("loop.py")
        self.assertEqual(comment_debt.measure(self.root, {"loop.py": str}), {})

    def test_cc_check_and_crap_name_an_explicit_path_that_is_a_link_that_loops(self):
        looping = self.root / "loop.py"
        looping.symlink_to("loop.py")
        for gate, args in ((quality_check.main, [str(looping)]), (crap.main, ["--lang", "python", str(looping)])):
            err = io.StringIO()
            with self.subTest(gate.__module__), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(err):
                self.assertEqual(self.exit_code_of(gate, args), 2)
                self.assertIn("loop.py is a link that loops", err.getvalue())

    def exit_code_of(self, gate, args):
        with patch("sys.argv", ["gate", *args]):
            try:
                return gate()
            except SystemExit as stop:
                return stop.code

    def test_status_and_setup_report_the_rest_of_the_project_when_a_link_in_it_loops(self):
        for name in (".claude", ".claude/skills/crap", ".claude/agents/reviewer.md", "tests", ".github/workflows",
                     "pyproject.toml"):
            for command in (status.main, setup_choices.main):
                with self.subTest(name, command=command.__module__), tempfile.TemporaryDirectory() as folder:
                    looping = Path(folder) / name
                    looping.parent.mkdir(parents=True, exist_ok=True)
                    looping.symlink_to(looping.name)
                    subprocess.run(["git", "init", "-q", folder], check=True)
                    subprocess.run(["git", "-C", folder, "add", name], check=True)
                    err = io.StringIO()
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                        code = self.exit_code_of(lambda: command([], root=Path(folder)), [])
                    self.assertEqual((code or 0, err.getvalue()), (0, ""))

    def test_setup_does_not_treat_an_inaccessible_silencer_baseline_as_new(self):
        baseline = project_files.silencer_baseline(self.root)
        with deny_stat(baseline), self.assertRaisesRegex(ToolError, "Permission denied"):
            setup_choices.silencer_names(self.root, SimpleNamespace(choice=None), {"python"})

    def test_an_inaccessible_explicit_path_is_not_reported_missing(self):
        blocked = self.root / "blocked.py"
        with deny_stat(blocked), self.assertRaisesRegex(ToolError, "Permission denied"):
            project_files.files_in_scope([blocked], self.root)

    def test_a_file_or_folder_that_cannot_be_reached_is_unreadable_not_absent(self):
        (self.root / "file.md").write_text("x", encoding="utf-8")
        (self.root / "folder").mkdir()
        for name in ("file.md", "folder"):
            with self.subTest(name), deny_stat(self.root / name):
                found = project_files.what_is_at(self.root, self.root / name)
                self.assertEqual((found.kind, found.unreadable.errno), (None, errno.EACCES))

    def test_a_link_that_loops_is_never_absent(self):
        looping = self.root / "loop.md"
        looping.symlink_to("loop.md")
        self.assertEqual(project_files.what_is_at(self.root, looping), project_files.AtPath(link=project_files.LOOPS))
        self.assertEqual(project_files.file_state(self.root, "loop.md"), project_files.UNREADABLE)
        with self.assertRaisesRegex(ToolError, r"loop\.md is a link that loops$"):
            project_files.is_there(looping)

    def test_a_link_that_loops_is_neither_a_file_nor_a_folder(self):
        looping = self.root / "loop.md"
        looping.symlink_to("loop.md")
        self.assertFalse(project_files.is_a_file(looping))
        self.assertFalse(project_files.is_a_folder(looping))

    def test_a_choice_file_or_baseline_that_loops_is_reported_not_taken_as_missing(self):
        (self.root / project_files.CHOICE_FILE).symlink_to(project_files.CHOICE_FILE)
        baseline = project_files.silencer_baseline(self.root)
        baseline.symlink_to(baseline.name)
        with self.assertRaisesRegex(BrokenFileError, "is a link that loops$"):
            project_files.read_choice(self.root)
        with self.assertRaisesRegex(ToolError, "is a link that loops$"):
            ratchet.stored_baseline(baseline, updating=True)

    def test_no_module_asks_pathlib_whether_a_path_is_a_file_folder_or_link(self):
        found = [f"{path.name}:{number}" for path in sorted(PACKAGE.rglob("*.py"))
                 for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if PATHLIB_KIND_CALL.search(line)]
        self.assertEqual(found, [])

    def test_an_inaccessible_marker_stops_detection_with_a_tool_error_naming_it(self):
        marker = "pyproject.toml"
        scope = SimpleNamespace(listed={marker}, excluded=())
        with deny_stat(self.root / marker), \
                self.assertRaisesRegex(ToolError, "^pyproject.toml: cannot be read: Permission denied$"):
            project_files.marker_files(self.root, scope)


class InstructionFilesThatAreNotUtf8(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_qg_agent_docs_says_a_claude_md_that_is_not_utf8_cannot_be_read_as_text_and_writes_nothing(self):
        repo = self.root / "repo"
        repo.mkdir()
        claude_md = repo / "CLAUDE.md"
        claude_md.write_bytes(b"# Repo caf\xe9\n")
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*CLAUDE\.md cannot be read as text\. Nothing was changed\..*\n$")
        self.assertEqual(list(repo.rglob("*")), [claude_md])

    def test_qg_agent_docs_says_an_agents_md_that_is_not_utf8_cannot_be_read_as_text_and_writes_nothing(self):
        repo = self.root / "repo"
        repo.mkdir()
        agents_md = repo / "AGENTS.md"
        agents_md.write_bytes(b"# Repo caf\xe9\n")
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*AGENTS\.md cannot be read as text\. Nothing was changed\..*\n$")
        self.assertEqual(list(repo.rglob("*")), [agents_md])

    def test_qg_agent_docs_says_a_claude_md_linked_to_a_file_that_is_not_utf8_cannot_be_read_as_text_and_writes_nothing(self):
        repo = self.root / "repo"
        repo.mkdir()
        target = repo / "latin1.md"
        target.write_bytes(b"# Repo caf\xe9\n")
        (repo / "CLAUDE.md").symlink_to(target)
        before = tree(repo)
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*CLAUDE\.md cannot be read as text\. Nothing was changed\..*\n$")
        self.assertEqual(tree(repo), before)
        self.assertEqual(target.read_bytes(), b"# Repo caf\xe9\n")


@unittest.skipIf(RUNS_AS_ROOT, "root reaches a folder without permissions")
class UnreachableFolders(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def lock(self, folder):
        folder.mkdir(exist_ok=True)
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o755)

    def test_status_says_an_unreachable_claude_folder_cannot_be_read_and_calls_nothing_missing(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.lock(project_files.claude_dir(self.root))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = status.main([], root=self.root)
        self.assertEqual(code, 2, out.getvalue())
        self.assertRegex(err.getvalue(), r"^qg status: .*\.claude/.*: cannot be read: Permission denied\n$")
        self.assertNotIn("missing", out.getvalue())

    def hide_claude_md_beside_agents_md(self):
        hidden = self.root / "hidden"
        hidden.mkdir()
        (hidden / "CLAUDE.md").write_text("ours\n", encoding="utf-8")
        (self.root / "CLAUDE.md").symlink_to(hidden / "CLAUDE.md")
        (self.root / "AGENTS.md").write_text("theirs\n", encoding="utf-8")
        self.lock(hidden)

    def test_instruction_file_refuses_to_choose_when_claude_md_cannot_be_reached(self):
        self.hide_claude_md_beside_agents_md()
        with self.assertRaisesRegex(ToolError, r"CLAUDE\.md: cannot be read: Permission denied$"):
            project_files.instruction_file(self.root)

    def test_qg_skills_writes_nothing_when_claude_md_cannot_be_reached(self):
        self.hide_claude_md_beside_agents_md()
        with self.assertRaisesRegex(ToolError, r"CLAUDE\.md: cannot be read: Permission denied\. Nothing was changed\."):
            skills_sync.install(project_files.skills_dir(self.root), skills_sync.SHIPPED, project_files.HOOKS_SOURCE,
                                project_files.AGENTS_SOURCE)
        self.assertFalse(project_files.claude_dir(self.root).exists())
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), "theirs\n")

    def test_qg_skills_says_an_unreachable_hooks_folder_cannot_be_read_and_writes_nothing(self):
        (self.root / "CLAUDE.md").write_text("# Repo\n", encoding="utf-8")
        project_files.claude_dir(self.root).mkdir()
        self.lock(project_files.hooks_dir(project_files.claude_dir(self.root)))
        dest = project_files.skills_dir(self.root)
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err), \
                self.assertRaises(SystemExit) as stop:
            skills_sync.main(["--dest", str(dest)])
        self.assertEqual(stop.exception.code, 2)
        self.assertRegex(err.getvalue(), r"^qg-skills: .*\.claude/hooks: cannot be read: Permission denied\. Nothing was changed\..*\n$")
        self.assertEqual(sorted(p.name for p in project_files.claude_dir(self.root).iterdir()), ["hooks"])
        self.assertEqual((self.root / "CLAUDE.md").read_text(encoding="utf-8"), "# Repo\n")

    def link_into_locked_folder(self, link, name):
        hidden = link.parent / "hidden"
        hidden.mkdir(exist_ok=True)
        (hidden / name).write_text("ours\n", encoding="utf-8")
        link.symlink_to(hidden / name)
        self.lock(hidden)

    def test_qg_agent_docs_says_an_unreachable_file_at_the_root_cannot_be_read_and_writes_nothing(self):
        repo = self.root / "repo"
        repo.mkdir()
        self.link_into_locked_folder(repo / "link.md", "link.md")
        before = tree(repo)
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*link\.md: cannot be read: Permission denied\n$")
        self.assertEqual(tree(repo), before)

    def test_qg_agent_docs_says_an_unreachable_issue_template_cannot_be_read_and_writes_nothing(self):
        repo = self.root / "repo"
        templates = repo / ".github" / "ISSUE_TEMPLATE"
        templates.mkdir(parents=True)
        self.link_into_locked_folder(templates / "bug.md", "bug.md")
        before = tree(repo)
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*ISSUE_TEMPLATE/bug\.md: cannot be read: Permission denied\n$")
        self.assertEqual(tree(repo), before)

    def test_qg_agent_docs_says_an_unreachable_claude_md_cannot_be_read_and_writes_nothing(self):
        repo = self.root / "repo"
        repo.mkdir()
        self.link_into_locked_folder(repo / "CLAUDE.md", "CLAUDE.md")
        before = tree(repo)
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*CLAUDE\.md: cannot be read: Permission denied\. Nothing was changed\..*\n$")
        self.assertEqual(tree(repo), before)

    def test_qg_agent_docs_checks_an_unreachable_claude_md_before_writing_when_the_coding_standards_path_is_bad_too(self):
        repo = self.root / "repo"
        (repo / project_files.CODING_STANDARDS).mkdir(parents=True)
        self.link_into_locked_folder(repo / "CLAUDE.md", "CLAUDE.md")
        before = tree(repo)
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*CLAUDE\.md: cannot be read: Permission denied\. Nothing was changed\..*\n$")
        self.assertEqual(tree(repo), before)

    def test_qg_agent_docs_says_a_claude_md_without_read_permission_cannot_be_read_and_writes_nothing(self):
        repo = self.root / "repo"
        repo.mkdir()
        claude_md = repo / "CLAUDE.md"
        claude_md.write_text("ours\n", encoding="utf-8")
        claude_md.chmod(0)
        self.addCleanup(claude_md.chmod, 0o644)
        code, err = run_agent_docs(repo)
        self.assertEqual(code, 2)
        self.assertRegex(err, r"^qg-agent-docs: \S*CLAUDE\.md: cannot be read: Permission denied\. Nothing was changed\..*\n$")
        self.assertEqual(list(repo.rglob("*")), [claude_md])

    def test_qg_skills_refuses_a_linked_skills_folder_before_it_looks_beside_the_folder_it_points_to(self):
        repo, elsewhere = self.root / "repo", self.root / "elsewhere"
        (elsewhere / "repo" / "skills").mkdir(parents=True)
        project_files.claude_dir(repo).mkdir(parents=True)
        dest = project_files.skills_dir(repo)
        dest.symlink_to(elsewhere / "repo" / "skills")
        self.link_into_locked_folder(elsewhere / "CLAUDE.md", "CLAUDE.md")
        before = tree(self.root)
        with contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(ToolError, r"repo/\.claude/skills is a link, not a folder\. Nothing was changed\."):
            skills_sync.install(dest, skills_sync.SHIPPED, project_files.HOOKS_SOURCE, project_files.AGENTS_SOURCE)
        self.assertEqual(tree(self.root), before)

    def installed_project(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "CLAUDE.md").write_text("# Repo\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            skills_sync.install(project_files.skills_dir(self.root), skills_sync.SHIPPED, project_files.HOOKS_SOURCE,
                                project_files.AGENTS_SOURCE)

    def move_into_locked_folder(self, path):
        hidden = self.root / "hidden"
        hidden.mkdir(exist_ok=True)
        path.rename(hidden / path.name)
        path.symlink_to(hidden / path.name)
        self.lock(hidden)

    def status_parts(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = status.main(["--json"], root=self.root)
        self.assertEqual(code, 0)
        report = json.loads(out.getvalue())
        return {(p["kind"], p["id"]): p["status"] for c in report["components"] for p in c["parts"]}

    def test_status_reports_an_unreachable_claude_md_as_unknown_and_shows_the_rest(self):
        self.installed_project()
        self.move_into_locked_folder(self.root / "CLAUDE.md")
        parts = self.status_parts()
        self.assertEqual(parts[("claude_md_line", status.ASKING_RULE)], status.UNKNOWN)
        self.assertEqual(parts[("hook", project_files.STAGE_GUARD)], status.INSTALLED)
        self.assertIn(status.INSTALLED, {found for (kind, _), found in parts.items() if kind == "skill"})

    def test_status_reports_an_unreachable_hook_as_unknown_and_shows_the_rest(self):
        self.installed_project()
        self.move_into_locked_folder(project_files.hooks_dir(project_files.claude_dir(self.root)) / "no_background.py")
        parts = self.status_parts()
        self.assertEqual(parts[("hook", "no_background.py")], status.UNKNOWN)
        self.assertEqual(parts[("claude_md_line", status.ASKING_RULE)], status.INSTALLED)

    def test_status_reports_a_hook_without_read_permission_as_unknown_and_shows_the_rest(self):
        self.installed_project()
        self.lock_file(project_files.hooks_dir(project_files.claude_dir(self.root)) / "no_background.py")
        parts = self.status_parts()
        self.assertEqual(parts[("hook", "no_background.py")], status.UNKNOWN)
        self.assertEqual(parts[("hook", project_files.STAGE_GUARD)], status.INSTALLED)

    def lock_file(self, path):
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)

    def test_status_reports_the_stage_guard_as_unknown_when_settings_cannot_be_reached(self):
        self.installed_project()
        self.move_into_locked_folder(project_files.settings_file(project_files.claude_dir(self.root)))
        parts = self.status_parts()
        self.assertEqual(parts[("hook", project_files.STAGE_GUARD)], status.UNKNOWN)
        self.assertEqual(parts[("claude_md_line", status.ASKING_RULE)], status.INSTALLED)
