import contextlib
import io
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from quality_gates import agent_docs, project_files, skills_sync, status
from test_skills_sync import self_exit

RUNS_AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
NEEDS_PERMISSIONS = unittest.skipIf(RUNS_AS_ROOT, "root reads and writes any file")
TEMPLATE_NAMES = ["issue-tracker-github.md", "issue-tracker-gitlab.md", "issue-tracker-local.md", "triage-labels.md",
                  "domain.md", "pull-request.md", "coding-standards.md"]


def entry_of(path):
    found = os.lstat(path)
    if stat.S_ISLNK(found.st_mode):
        return "link", os.readlink(path)
    if stat.S_ISDIR(found.st_mode):
        return "folder", stat.S_IMODE(found.st_mode)
    if stat.S_ISREG(found.st_mode):
        return "file", stat.S_IMODE(found.st_mode), path.read_bytes() if os.access(path, os.R_OK) else None
    return "special", stat.S_IMODE(found.st_mode)


def snapshot(root):
    found = {}
    for folder, folders, files in os.walk(root):
        for name in folders + files:
            found[Path(folder) / name] = entry_of(Path(folder) / name)
    return found


def ignores_case_in(folder):
    probe = Path(folder) / "Probe"
    probe.write_text("x", encoding="utf-8")
    try:
        return (Path(folder) / "probe").exists()
    finally:
        probe.unlink()


def run_skills(argv, source=skills_sync.SHIPPED, hooks=project_files.HOOKS_SOURCE, agents=project_files.AGENTS_SOURCE):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self_exit() as code:
        skills_sync.main(argv, source, hooks, agents)
    return code[0], out.getvalue(), err.getvalue()


class ProjectCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.claude_md = self.repo / "CLAUDE.md"
        self.claude_md.write_text("# p\n", encoding="utf-8")

    def lock(self, path, mode):
        path.chmod(mode)
        self.addCleanup(path.chmod, 0o755 if path.is_dir() else 0o644)

    def outside(self, name="outside"):
        folder = self.tmp / name
        folder.mkdir()
        return folder

    def assert_refusal(self, code, err, *paths):
        self.assertEqual(code, 2, err)
        self.assertEqual(err.count("\n"), 1, err)
        self.assertNotIn("Traceback", err)
        self.assertIn("Nothing was changed.", err)
        for path in paths:
            self.assertIn(str(path), err)


class QgSkillsPreflight(ProjectCase):
    def setUp(self):
        super().setUp()
        self.source = self.tmp / "shipped"
        self.write(self.source / "cc-python" / "SKILL.md", "cc python v1")
        self.hooks = self.tmp / "shipped-hooks"
        self.write(self.hooks / "stage_guard.py", "guard")
        self.write(self.hooks / "no_background.py", "refuse")
        self.agents_source = self.tmp / "shipped-agents"
        self.write(self.agents_source / "reviewer.md", "reviewer v1")
        self.claude = self.repo / ".claude"
        self.dest = self.claude / "skills"

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def sync(self, *flags):
        return run_skills(["--dest", str(self.dest), *flags], self.source, self.hooks, self.agents_source)

    def assert_sync_refuses_and_changes_nothing(self, *paths):
        before = snapshot(self.tmp)
        code, out, err = self.sync()
        self.assert_refusal(code, err, *paths)
        self.assertTrue(err.startswith("qg-skills: "), err)
        self.assertEqual(out, "")
        self.assertEqual(snapshot(self.tmp), before)

    def test_sync_refuses_a_hook_file_spelled_differently_from_the_shipped_name_only_in_case(self):
        if not ignores_case_in(self.tmp):
            self.skipTest("a case-sensitive file system keeps the two names apart")
        self.write(self.claude / "hooks" / "No_Background.py", "the project's own hook")
        self.assert_sync_refuses_and_changes_nothing(self.claude / "hooks" / "no_background.py")

    def test_sync_refuses_a_hooks_folder_that_is_a_link_to_a_folder_outside_the_project(self):
        outside = self.outside()
        self.claude.mkdir()
        (self.claude / "hooks").symlink_to(outside)
        self.assert_sync_refuses_and_changes_nothing(self.claude / "hooks")
        self.assertEqual(list(outside.iterdir()), [])

    def test_sync_refuses_a_claude_folder_that_is_a_link_and_writes_no_asking_line_beside_the_folder_it_points_to(self):
        outside = self.outside("a3-out")
        self.claude.symlink_to(outside)
        self.assert_sync_refuses_and_changes_nothing(self.claude)
        self.assertEqual(self.claude_md.read_text(encoding="utf-8"), "# p\n")
        self.assertFalse((self.tmp / "CLAUDE.md").exists())

    def test_sync_refuses_a_skills_folder_that_is_a_link_to_a_folder_outside_the_project(self):
        outside = self.outside("a3b-out") / "x" / "skills"
        outside.mkdir(parents=True)
        self.claude.mkdir()
        self.dest.symlink_to(outside)
        self.assert_sync_refuses_and_changes_nothing(self.dest)
        self.assertEqual(self.claude_md.read_text(encoding="utf-8"), "# p\n")
        self.assertFalse((self.tmp / "a3b-out" / "CLAUDE.md").exists())

    def test_sync_refuses_a_link_to_a_folder_inside_the_project_too(self):
        (self.repo / "vendor").mkdir()
        self.claude.mkdir()
        (self.claude / "agents").symlink_to(self.repo / "vendor")
        self.assert_sync_refuses_and_changes_nothing(self.claude / "agents")

    def test_sync_refuses_a_dangling_claude_md_link_and_creates_nothing_at_its_target(self):
        target = self.outside("a4b-out") / "new.md"
        self.claude_md.unlink()
        self.claude_md.symlink_to(target)
        self.assert_sync_refuses_and_changes_nothing(self.claude_md)
        self.assertFalse(os.path.lexists(target))

    @NEEDS_PERMISSIONS
    def test_sync_refuses_a_claude_md_that_cannot_be_read(self):
        self.lock(self.claude_md, 0)
        self.assert_sync_refuses_and_changes_nothing(self.claude_md)

    def test_sync_refuses_a_claude_md_that_is_not_utf8_text(self):
        self.claude_md.write_bytes(b"\xff\xfe bad\n")
        self.assert_sync_refuses_and_changes_nothing(self.claude_md)

    def test_sync_with_dots_in_the_dest_still_refuses_a_dangling_claude_md_link_and_creates_nothing_at_its_target(self):
        target = self.outside("dots-out") / "new.md"
        self.claude_md.unlink()
        self.claude_md.symlink_to(target)
        before = snapshot(self.tmp)
        code, out, err = run_skills(["--dest", str(self.dest / ".." / "skills")], self.source, self.hooks,
                                    self.agents_source)
        self.assert_refusal(code, err, self.claude_md)
        self.assertEqual(snapshot(self.tmp), before)
        self.assertFalse(os.path.lexists(target))

    @NEEDS_PERMISSIONS
    def test_sync_with_dots_in_the_dest_still_refuses_a_read_only_claude_md_before_any_write(self):
        self.lock(self.claude_md, 0o444)
        before = snapshot(self.tmp)
        code, out, err = run_skills(["--dest", str(self.dest / ".." / "skills")], self.source, self.hooks,
                                    self.agents_source)
        self.assert_refusal(code, err, self.claude_md)
        self.assertEqual(snapshot(self.tmp), before)

    def test_sync_with_a_folder_and_dots_before_the_claude_folder_writes_the_asking_line_in_the_projects_claude_md(self):
        (self.repo / "a").mkdir()
        dest = self.repo / "a" / ".." / ".claude" / "skills"
        code, out, err = run_skills(["--dest", str(dest)], self.source, self.hooks, self.agents_source)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(project_files.ASKING_LINE, self.claude_md.read_text(encoding="utf-8"))
        self.assertTrue((self.claude / "hooks" / "stage_guard.py").is_file())

    def test_sync_with_a_relative_dest_given_from_a_subfolder_writes_the_asking_line_in_the_projects_claude_md(self):
        (self.repo / "sub").mkdir()
        previous = os.getcwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.repo / "sub")
        code, out, err = run_skills(["--dest", "../.claude/skills"], self.source, self.hooks, self.agents_source)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(project_files.ASKING_LINE, self.claude_md.read_text(encoding="utf-8"))

    def test_sync_with_an_absolute_dest_writes_the_asking_line_in_the_projects_claude_md(self):
        code, out, err = run_skills(["--dest", str(self.dest)], self.source, self.hooks, self.agents_source)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(project_files.ASKING_LINE, self.claude_md.read_text(encoding="utf-8"))

    def test_sync_refuses_a_fifo_at_a_hook_path_without_opening_it(self):
        (self.claude / "hooks").mkdir(parents=True)
        os.mkfifo(self.claude / "hooks" / "stage_guard.py")
        self.assert_sync_refuses_and_changes_nothing(self.claude / "hooks" / "stage_guard.py")

    def test_sync_refuses_a_hooks_path_that_is_a_regular_file(self):
        self.write(self.claude / "hooks", "x\n")
        self.assert_sync_refuses_and_changes_nothing(self.claude / "hooks")

    @NEEDS_PERMISSIONS
    def test_sync_refuses_a_settings_json_that_cannot_be_read(self):
        self.write(self.claude / "settings.json", "{}\n")
        self.lock(self.claude / "settings.json", 0)
        self.assert_sync_refuses_and_changes_nothing(self.claude / "settings.json")

    def test_sync_refuses_a_settings_json_that_is_a_folder_and_writes_no_hooks(self):
        (self.claude / "settings.json").mkdir(parents=True)
        self.assert_sync_refuses_and_changes_nothing(
            f"{self.claude / 'settings.json'} is a folder, not a regular file")

    @NEEDS_PERMISSIONS
    def test_sync_refuses_a_read_only_claude_md_that_needs_the_asking_rule_line(self):
        self.lock(self.claude_md, 0o444)
        self.assert_sync_refuses_and_changes_nothing(self.claude_md)

    @NEEDS_PERMISSIONS
    def test_sync_carries_on_when_a_read_only_claude_md_already_holds_the_asking_rule_line(self):
        self.assertEqual(self.sync()[0], 0)
        self.lock(self.claude_md, 0o444)
        before = snapshot(self.tmp)
        code, out, err = self.sync()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(snapshot(self.tmp), before)

    def test_sync_refuses_a_folder_at_claude_md(self):
        self.claude_md.unlink()
        self.claude_md.mkdir()
        self.assert_sync_refuses_and_changes_nothing(self.claude_md)

    def test_sync_names_every_bad_path_in_one_refusal(self):
        self.claude.mkdir()
        (self.claude / "hooks").symlink_to(self.outside())
        self.claude_md.unlink()
        self.claude_md.mkdir()
        os.mkfifo(self.claude / "agents")
        self.assert_sync_refuses_and_changes_nothing(self.claude / "hooks", self.claude / "agents", self.claude_md)

    def test_a_fresh_project_installs_reruns_unchanged_and_checks_clean(self):
        code, out, err = self.sync()
        self.assertEqual((code, err), (0, ""))
        for path in (self.dest / "cc-python" / "SKILL.md", self.claude / "agents" / "reviewer.md",
                     self.claude / "hooks" / "stage_guard.py", self.claude / "settings.json"):
            self.assertTrue(path.is_file(), path)
        self.assertIn(project_files.ASKING_LINE, self.claude_md.read_text(encoding="utf-8"))
        first = snapshot(self.tmp)
        self.assertEqual(self.sync()[0], 0)
        self.assertEqual(snapshot(self.tmp), first)
        self.assertEqual(self.sync("--check")[0], 0)


class QgSkillsOnLockedSkillFolder(ProjectCase):
    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.dest = project_files.skills_dir(self.repo)
        code, _, err = run_skills(["--dest", str(self.dest)])
        self.assertEqual((code, err), (0, ""))
        self.lock(self.dest / "standards", 0)

    @NEEDS_PERMISSIONS
    def test_check_stops_with_exit_2_and_names_a_skill_folder_it_cannot_open(self):
        before = snapshot(self.tmp)
        code, out, err = run_skills(["--dest", str(self.dest), "--check"])
        self.assertEqual(snapshot(self.tmp), before)
        self.assertEqual(code, 2, out + err)
        self.assertRegex(err, r"^qg-skills: .*skills/standards: cannot be read: Permission denied\. Nothing was changed\..*\n$")
        self.assertNotIn("missing", out)

    @NEEDS_PERMISSIONS
    def test_status_stops_with_exit_2_and_names_a_skill_folder_it_cannot_open(self):
        before = snapshot(self.tmp)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = status.main([], root=self.repo)
        self.assertEqual(snapshot(self.tmp), before)
        self.assertEqual(code, 2, out.getvalue())
        self.assertRegex(err.getvalue(), r"^qg status: .*skills/standards: cannot be read: Permission denied\n$")
        self.assertNotIn("missing", out.getvalue())


class QgAgentDocsPreflight(ProjectCase):
    def setUp(self):
        super().setUp()
        self.templates = self.tmp / "templates"
        self.templates.mkdir()
        for name in TEMPLATE_NAMES:
            (self.templates / name).write_text(f"{name} v1\n", encoding="utf-8")
        (self.templates / "escaped.md").write_text("escaped.md v1 ({gates})\n", encoding="utf-8")

    def run_docs(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            agent_docs.main(["--tracker", "github", "--root", str(self.repo)], self.templates)
        return stop.exception.code, out.getvalue(), err.getvalue()

    def assert_docs_refuses_and_changes_nothing(self, *paths):
        before = snapshot(self.tmp)
        code, out, err = self.run_docs()
        self.assert_refusal(code, err, *(path.relative_to(self.repo) for path in paths))
        self.assertTrue(err.startswith("qg-agent-docs: "), err)
        self.assertEqual(out, "")
        self.assertEqual(snapshot(self.tmp), before)

    def test_docs_refuses_a_dangling_claude_md_link_and_creates_nothing_at_its_target(self):
        target = self.outside("a4-out") / "new.md"
        self.claude_md.unlink()
        self.claude_md.symlink_to(target)
        self.assert_docs_refuses_and_changes_nothing(self.claude_md)
        self.assertFalse(os.path.lexists(target))

    def test_docs_refuses_a_claude_md_link_to_a_file_outside_the_project(self):
        target = self.outside() / "theirs.md"
        target.write_text("# theirs\n", encoding="utf-8")
        self.claude_md.unlink()
        self.claude_md.symlink_to(target)
        self.assert_docs_refuses_and_changes_nothing(self.claude_md)
        self.assertEqual(target.read_text(encoding="utf-8"), "# theirs\n")

    @NEEDS_PERMISSIONS
    def test_docs_refuses_a_read_only_claude_md_that_needs_the_agent_skills_block(self):
        self.lock(self.claude_md, 0o444)
        self.assert_docs_refuses_and_changes_nothing(self.claude_md)

    @NEEDS_PERMISSIONS
    def test_docs_refuses_a_read_only_claude_md_that_has_the_block_but_not_its_pull_requests_section(self):
        self.claude_md.write_text("# p\n\n## Agent skills\n\n### Issue tracker\n\nx\n", encoding="utf-8")
        self.lock(self.claude_md, 0o444)
        self.assert_docs_refuses_and_changes_nothing(self.claude_md)

    @NEEDS_PERMISSIONS
    def test_docs_carries_on_when_a_read_only_claude_md_already_holds_the_whole_block(self):
        self.assertEqual(self.run_docs()[0], 0)
        self.lock(self.claude_md, 0o444)
        before = snapshot(self.tmp)
        code, out, err = self.run_docs()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("CLAUDE.md Agent skills block: already in place", out)
        self.assertEqual(snapshot(self.tmp), before)

    def test_docs_stops_on_a_claude_md_that_is_not_utf8_text_and_changes_nothing(self):
        self.claude_md.write_bytes(b"\xff\xfe bad\n")
        before = snapshot(self.tmp)
        code, out, err = self.run_docs()
        self.assertEqual(code, 2, err)
        self.assertIn("CLAUDE.md cannot be read as text", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(snapshot(self.tmp), before)

    def test_docs_refuses_a_folder_at_claude_md(self):
        self.claude_md.unlink()
        self.claude_md.mkdir()
        self.assert_docs_refuses_and_changes_nothing(self.claude_md)

    def test_a_fresh_project_gets_its_docs_and_a_rerun_reports_already_in_place_and_changes_nothing(self):
        code, out, err = self.run_docs()
        self.assertEqual((code, err), (0, ""))
        for path in (self.repo / "docs" / "agents" / "domain.md", self.repo / "CODING_STANDARDS.md",
                     self.repo / ".github" / "pull_request_template.md"):
            self.assertTrue(path.is_file(), path)
        self.assertIn("CLAUDE.md Agent skills block: added", out)
        first = snapshot(self.tmp)
        code, out, err = self.run_docs()
        self.assertEqual((code, err), (0, ""))
        self.assertIn("CLAUDE.md Agent skills block: already in place", out)
        self.assertNotIn("created", out)
        self.assertEqual(snapshot(self.tmp), first)
