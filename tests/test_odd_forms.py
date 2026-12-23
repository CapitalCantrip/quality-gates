import contextlib
import errno
import io
import os
import shutil
import signal
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from unittest import mock

from quality_gates import agent_docs, project_files
from test_install_preflight import (NEEDS_PERMISSIONS, TEMPLATE_NAMES, entry_of, ignores_case_in, run_skills,
                                    snapshot)

SECONDS_BEFORE_A_RUN_COUNTS_AS_HUNG = 20
NOT_UTF8 = b"caf\xe9\n"
CLAUDE_MD = "CLAUDE.md"
TAIL = "Nothing was changed. Remove or rename each one"
FIX_ACCESS = ", or fix its permissions or encoding"
COMPOSED, DECOMPOSED = "caf\u00e9", "cafe\u0301"


class Hung(BaseException):
    pass


@contextlib.contextmanager
def stopped_when_hung():
    def stop(*_):
        raise Hung("the run waited on a path it should not have opened")

    previous = signal.signal(signal.SIGALRM, stop)
    signal.alarm(SECONDS_BEFORE_A_RUN_COUNTS_AS_HUNG)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


class Sources:
    def __init__(self, root):
        self.skills, self.hooks, self.agents = root / "skills", root / "hooks", root / "agents"
        self.templates = root / "templates"
        self.write(self.skills / "crap" / "SKILL.md", "crap v1\n")
        self.write(self.skills / "crap" / "references" / "list.md", "list v1\n")
        self.write(self.skills / "tidy" / "SKILL.md", "tidy v1\n")
        for name in ("stage_guard.py", "no_background.py"):
            self.write(self.hooks / name, f"{name} v1\n")
        self.write(self.agents / "reviewer.md", "reviewer v1\n")
        for name in TEMPLATE_NAMES:
            self.write(self.templates / name, f"{name} v1\n")
        self.write(self.templates / "escaped.md", "escaped v1 ({gates})\n")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def qg_skills(sources, root, *flags):
    return run_skills(["--dest", os.path.join(root, ".claude", "skills"), *flags], sources.skills, sources.hooks,
                      sources.agents)


def qg_agent_docs(sources, root):
    out, err, code = io.StringIO(), io.StringIO(), None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            agent_docs.main(["--tracker", "github", "--root", str(root)], sources.templates)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


@dataclass(frozen=True)
class Command:
    name: str
    run: Callable
    files: tuple
    folders: tuple
    replaced_whole: tuple = ()
    docs: tuple = ()

    def docs_at(self, path):
        def touches(name):
            return any(f"{written}/".startswith(f"{path}/")
                       for written in (name, f"docs/agents/.base/{Path(name).name}"))

        return [name for name in self.docs if touches(name)]


DOCS = ("docs/agents/issue-tracker.md", "docs/agents/triage-labels.md", "docs/agents/domain.md",
        ".github/pull_request_template.md", "CODING_STANDARDS.md", ".github/ISSUE_TEMPLATE/escaped.md")
REPLACED_WHOLE = (".claude/hooks/no_background.py", ".claude/agents/reviewer.md", ".claude/skills/crap/SKILL.md",
                  ".claude/skills/crap/references/list.md")
COMMANDS = (
    Command("qg-skills", qg_skills,
            files=(*REPLACED_WHOLE, ".claude/settings.json", ".claude/agents/.shipped-by-quality-gates", CLAUDE_MD),
            folders=(".claude", ".claude/hooks", ".claude/agents", ".claude/skills", ".claude/skills/crap",
                     ".claude/skills/crap/references"),
            replaced_whole=REPLACED_WHOLE),
    Command("qg-agent-docs", qg_agent_docs,
            files=(CLAUDE_MD, *DOCS, *(f"docs/agents/.base/{Path(name).name}" for name in DOCS)),
            folders=("docs", "docs/agents", "docs/agents/.base", ".github", ".github/ISSUE_TEMPLATE"),
            docs=DOCS),
)


def remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def link_to_the_same_outside(path, outside):
    path.rename(outside / "theirs")
    path.symlink_to(outside / "theirs")


def dangling_link_outside(path, outside):
    remove(path)
    path.symlink_to(outside / "new")


def link_into_a_locked_folder(path, outside):
    (outside / "locked").mkdir()
    path.rename(outside / "locked" / "theirs")
    path.symlink_to(outside / "locked" / "theirs")
    (outside / "locked").chmod(0)


def link_to_a_locked_folder(path, outside):
    remove(path)
    (outside / "locked").mkdir()
    path.symlink_to(outside / "locked")
    (outside / "locked").chmod(0)


def link_to_a_folder_holding_a_locked_one(path, outside):
    link_to_the_same_outside(path, outside)
    (outside / "theirs" / "locked").mkdir()
    (outside / "theirs" / "locked").chmod(0)


def names_only(path, outside):
    path.chmod(0o444)


def dangling_link_inside(path, outside):
    remove(path)
    path.symlink_to("nowhere")


def link_to_itself(path, outside):
    remove(path)
    path.symlink_to(path.name)


def pipe(path, outside):
    remove(path)
    os.mkfifo(path)


def folder_in_its_place(path, outside):
    remove(path)
    path.mkdir()


def file_in_its_place(path, outside):
    remove(path)
    path.write_text("x\n", encoding="utf-8")


def no_permissions(path, outside):
    path.chmod(0)


def not_utf8(path, outside):
    path.write_bytes(NOT_UTF8)


def another_case(path, outside):
    path.rename(path.with_name("moving"))
    path.with_name("moving").rename(path.with_name(path.name.swapcase()))


LINK_FORMS = {
    "a link leading outside": link_to_the_same_outside,
    "a dangling link leading outside": dangling_link_outside,
    "a dangling link leading inside": dangling_link_inside,
    "a link that loops": link_to_itself,
}
FILE_FORMS = {**LINK_FORMS, "a folder": folder_in_its_place, "a pipe": pipe}
FOLDER_FORMS = {**LINK_FORMS, "a file": file_in_its_place, "a pipe": pipe}


class OddFormCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.addCleanup(self.unlock)
        self.sources = Sources(self.tmp / "sources")
        self.runs = 0
        self.fresh()

    def unlock(self):
        for folder, folders, files in os.walk(self.tmp):
            for name in folders + files:
                path = Path(folder) / name
                if not path.is_symlink():
                    path.chmod(0o755)

    def fresh(self, name="repo"):
        self.runs += 1
        case = self.tmp / f"case{self.runs}"
        self.repo, self.outside = case / name, case / "outside"
        self.repo.mkdir(parents=True)
        self.outside.mkdir()
        (self.repo / CLAUDE_MD).write_text("# p\n", encoding="utf-8")

    def installed(self, command, name="repo"):
        self.fresh(name)
        code, _, err = command.run(self.sources, self.repo)
        self.assertEqual((code, err), (0, ""))

    def run_command(self, command, *flags):
        with stopped_when_hung():
            return command.run(self.sources, self.repo, *flags)

    def assert_refuses(self, command, path, *flags):
        before = snapshot(self.repo), snapshot(self.outside)
        code, out, err = self.run_command(command, *flags)
        self.assertEqual((code, out), (2, ""), err)
        self.assertEqual(err.count("\n"), 1, err)
        self.assertTrue(err.startswith(f"{command.name}: "), err)
        self.assertIn(path, err)
        self.assertIn(TAIL, err)
        self.assertEqual((snapshot(self.repo), snapshot(self.outside)), before)
        return err

    def assert_skips(self, command, path):
        odd = self.repo / path
        before = entry_of(odd), snapshot(odd), snapshot(self.outside)
        code, out, err = self.run_command(command)
        self.assertEqual((code, err), (0, ""))
        skipped = [name for name in command.docs if f"{name}: not written; " in out]
        self.assertEqual(skipped, command.docs_at(path), out)
        self.assertEqual((entry_of(odd), snapshot(odd), snapshot(self.outside)), before)

    def assert_stops(self, command, path):
        if command.docs_at(path):
            self.assert_skips(command, path)
        else:
            self.assert_refuses(command, path)

    def each_case(self, forms, paths_of, check):
        for command in COMMANDS:
            for label, form in forms.items():
                for path in paths_of(command):
                    with self.subTest(command.name, form=label, path=path):
                        self.installed(command)
                        form(self.repo / path, self.outside)
                        check(command, path)

    def assert_every_case_stops(self, forms, paths_of):
        self.each_case(forms, paths_of, self.assert_stops)

    def assert_names_what_it_cannot_read(self, command, path):
        before = entry_of(self.repo / path)
        code, out, err = self.run_command(command)
        self.assertEqual(entry_of(self.repo / path), before)
        if command.docs_at(path):
            self.assertEqual((code, err), (0, ""))
            self.assertEqual([name for name in command.docs if f"{name}: not written; " in out], command.docs_at(path))
        else:
            self.assertEqual((code, out), (2, ""))
            self.assertIn(f"{path}: cannot be read: Permission denied", err)
            self.assertIn(TAIL + FIX_ACCESS, err)

    def assert_is_replaced(self, command, path):
        if path.startswith(".claude/agents/"):
            (self.repo / ".claude/agents/.shipped-by-quality-gates").write_text("reviewer\n", encoding="utf-8")
        code, _, err = self.run_command(command)
        self.assertEqual((code, err), (0, ""))
        self.assertNotEqual((self.repo / path).read_bytes(), NOT_UTF8)


class EveryCommand(OddFormCase):
    def test_qg_skills_and_qg_agent_docs_are_both_in_the_list_the_cases_run_against(self):
        self.assertEqual([command.name for command in COMMANDS], ["qg-skills", "qg-agent-docs"])

    def test_an_odd_form_at_a_file_path_stops_the_write_and_changes_nothing_there_or_outside(self):
        self.assert_every_case_stops(FILE_FORMS, lambda command: command.files)

    def test_an_odd_form_at_a_folder_path_stops_the_write_and_changes_nothing_there_or_outside(self):
        self.assert_every_case_stops(FOLDER_FORMS, lambda command: command.folders)

    @NEEDS_PERMISSIONS
    def test_a_file_or_folder_that_cannot_be_read_stops_the_write(self):
        self.each_case({"no permissions": no_permissions}, lambda command: command.files + command.folders,
                       self.assert_names_what_it_cannot_read)

    def test_a_file_read_as_text_that_is_not_utf8_stops_the_write(self):
        self.assert_every_case_stops(
            {"not UTF-8": not_utf8}, lambda command: [f for f in command.files if f not in command.replaced_whole])

    def test_a_file_replaced_whole_is_replaced_when_it_is_not_utf8(self):
        self.each_case({"not UTF-8": not_utf8}, lambda command: command.replaced_whole, self.assert_is_replaced)

    def test_a_fixed_name_spelled_in_another_case_on_disk_stops_the_write(self):
        if not ignores_case_in(self.tmp):
            self.skipTest("a case-sensitive file system keeps the two names apart")
        self.assert_every_case_stops(
            {"another case": another_case},
            lambda command: [path for path in command.files + command.folders if not path.startswith("docs/agents/.base/")
                             or not path.endswith(("escaped.md", "CODING_STANDARDS.md"))])

    def test_a_file_named_in_another_case_is_left_alone_where_the_disk_keeps_the_names_apart(self):
        if ignores_case_in(self.tmp):
            self.skipTest("this file system treats the two names as one")
        for command in COMMANDS:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / CLAUDE_MD).rename(self.repo / "claude.md")
                self.assertEqual(self.run_command(command)[0], 0)
                self.assertEqual((self.repo / "claude.md").read_text(encoding="utf-8"), "# p\n")
                self.assertTrue((self.repo / CLAUDE_MD).is_file())

    def link_the_instruction_file_by_its_full_path(self):
        (self.repo / CLAUDE_MD).rename(self.repo / "AGENTS.md")
        (self.repo / CLAUDE_MD).symlink_to(self.repo / "AGENTS.md")

    def assert_runs_as_the_plain_spelling(self, command, spelled, name="repo"):
        self.fresh(name)
        self.link_the_instruction_file_by_its_full_path()
        self.assertEqual(command.run(self.sources, self.repo)[0], 0)
        plain = {path.relative_to(self.repo): entry for path, entry in snapshot(self.repo).items()
                 if path.name != CLAUDE_MD}
        self.fresh(name)
        self.link_the_instruction_file_by_its_full_path()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.repo.parent)
        code, _, err = command.run(self.sources, spelled(self.repo))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual({path.relative_to(self.repo): entry for path, entry in snapshot(self.repo).items()
                 if path.name != CLAUDE_MD}, plain)

    def linked(self, repo):
        (repo.parent / "way-in").symlink_to(repo)
        return repo.parent / "way-in"

    def test_every_spelling_of_the_project_path_runs_as_the_plain_one(self):
        spellings = {
            "dots": lambda repo: f"{repo}/../outside/../{repo.name}",
            "absolute": str,
            "relative": lambda repo: repo.name,
            "a trailing slash": lambda repo: f"{repo}/",
            "through a link": self.linked,
        }
        for command in COMMANDS:
            for label, spelled in spellings.items():
                with self.subTest(command.name, spelling=label):
                    self.assert_runs_as_the_plain_spelling(command, spelled)

    def test_another_case_in_the_project_path_runs_as_the_spelling_on_disk(self):
        if not ignores_case_in(self.tmp):
            self.skipTest("a case-sensitive file system keeps the two names apart")
        for command in COMMANDS:
            with self.subTest(command.name):
                self.assert_runs_as_the_plain_spelling(command, lambda repo: repo.with_name("REPO"))

    def test_a_composed_accent_in_the_project_path_runs_as_the_decomposed_one_on_disk(self):
        (self.tmp / DECOMPOSED).mkdir()
        if not (self.tmp / COMPOSED).exists():
            self.skipTest("this file system keeps the two spellings apart")
        for command in COMMANDS:
            for on_disk, given in ((DECOMPOSED, COMPOSED), (COMPOSED, DECOMPOSED)):
                with self.subTest(command.name, given=ascii(given)):
                    self.assert_runs_as_the_plain_spelling(command, lambda repo: repo.with_name(given), name=on_disk)

    def test_a_claude_md_linked_to_the_agents_md_beside_it_is_written_through_and_stays_a_link(self):
        for command in COMMANDS:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / CLAUDE_MD).rename(self.repo / "AGENTS.md")
                (self.repo / CLAUDE_MD).symlink_to("AGENTS.md")
                code, _, err = self.run_command(command)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(os.readlink(self.repo / CLAUDE_MD), "AGENTS.md")
                self.assertNotEqual((self.repo / "AGENTS.md").read_text(encoding="utf-8"), "# p\n")

    def test_a_dangling_claude_md_is_refused_though_an_agents_md_is_beside_it(self):
        for command in COMMANDS:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / "AGENTS.md").write_text("# a\n", encoding="utf-8")
                dangling_link_outside(self.repo / CLAUDE_MD, self.outside)
                self.assert_refuses(command, CLAUDE_MD)

    def test_an_odd_agents_md_is_refused_when_there_is_no_claude_md(self):
        for command in COMMANDS:
            for label, form in {**FILE_FORMS, "not UTF-8": not_utf8}.items():
                with self.subTest(command.name, form=label):
                    self.fresh()
                    (self.repo / CLAUDE_MD).rename(self.repo / "AGENTS.md")
                    form(self.repo / "AGENTS.md", self.outside)
                    self.assert_refuses(command, "AGENTS.md")

    @NEEDS_PERMISSIONS
    def test_a_read_only_instruction_file_that_needs_a_line_is_refused(self):
        for command in COMMANDS:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / CLAUDE_MD).chmod(0o444)
                self.assertIn(TAIL + FIX_ACCESS, self.assert_refuses(command, f"{CLAUDE_MD}: cannot be written"))

    @NEEDS_PERMISSIONS
    def test_a_project_folder_that_cannot_be_written_is_refused_when_the_run_creates_something_in_it(self):
        for command in COMMANDS:
            for has_claude_md in (True, False):
                with self.subTest(command.name, has_claude_md=has_claude_md):
                    self.fresh()
                    if not has_claude_md:
                        (self.repo / CLAUDE_MD).unlink()
                    self.repo.chmod(0o555)
                    self.assert_refuses(command, "the project folder: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_project_folder_that_cannot_be_listed_is_refused(self):
        for command in COMMANDS:
            with self.subTest(command.name):
                self.fresh()
                self.repo.chmod(0o311)
                code, out, err = self.run_command(command)
                self.repo.chmod(0o755)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("the project folder: cannot be read: Permission denied", err)
                self.assertEqual(sorted(p.name for p in self.repo.iterdir()), [CLAUDE_MD])


BY_NAME = {command.name: command for command in COMMANDS}
SKILLS, AGENT_DOCS = BY_NAME.get("qg-skills"), BY_NAME.get("qg-agent-docs")


class QgSkillsOddForms(OddFormCase):
    def test_a_dest_given_from_inside_the_claude_folder_runs_as_the_plain_one(self):
        self.installed(SKILLS)
        plain = {path.relative_to(self.repo): entry for path, entry in snapshot(self.repo).items()}
        given = {".": ".claude/skills", "..": ".claude/skills/crap", "skills": ".claude", "../skills": ".claude/hooks",
                 "../.claude/skills": "docs", "../../skills": ".claude/skills/crap"}
        self.addCleanup(os.chdir, os.getcwd())
        for dest, folder in given.items():
            for flags in ((), ("--check",)):
                with self.subTest(dest=dest, folder=folder, flags=flags):
                    self.installed(SKILLS)
                    (self.repo / folder).mkdir(exist_ok=True)
                    os.chdir(self.repo / folder)
                    code, _, err = run_skills(["--dest", dest, *flags], self.sources.skills, self.sources.hooks,
                                              self.sources.agents)
                    os.chdir(self.tmp)
                    self.assertEqual((code, err), (0, ""))
                    found = {path.relative_to(self.repo): entry for path, entry in snapshot(self.repo).items()
                             if path.name != "docs"}
                    self.assertEqual(found, plain)

    def test_a_dest_given_from_a_folder_that_is_gone_ends_in_one_line_that_says_so(self):
        self.addCleanup(os.chdir, os.getcwd())
        for flags in ((), ("--check",)):
            for dest in (["--dest", "."], ["--dest", ".."]):
                with self.subTest(dest=dest, flags=flags):
                    self.installed(SKILLS)
                    gone = self.repo / ".claude/skills/gone"
                    gone.mkdir()
                    os.chdir(gone)
                    gone.rmdir()
                    code, out, err = run_skills([*dest, *flags], self.sources.skills, self.sources.hooks,
                                                self.sources.agents)
                    os.chdir(self.tmp)
                    self.assertEqual((code, out), (2, ""))
                    self.assertEqual(err, "qg-skills: the current folder: cannot be read: No such file or directory\n")

    def link_into_a_locked_folder(self, name):
        locked = self.outside / "locked"
        locked.mkdir()
        (locked / "f").write_text("f\n", encoding="utf-8")
        (self.repo / name).symlink_to(locked / "f")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o755)

    @NEEDS_PERMISSIONS
    def test_check_names_a_link_into_a_locked_folder_beside_every_other_problem(self):
        for name in (".claude/skills/crap/x.md", ".claude/agents/x.md"):
            with self.subTest(name):
                self.installed(SKILLS)
                self.link_into_a_locked_folder(name)
                (self.repo / ".claude/settings.json").write_text("{bad", encoding="utf-8")
                code, out, err = self.run_command(SKILLS, "--check")
                self.assertEqual((code, out, err.count("\n")), (2, "", 1))
                self.assertIn(f"{name}: cannot be read: Permission denied", err)
                self.assertIn("settings.json is not valid JSON", err)
                self.assertIn(TAIL, err)

    @NEEDS_PERMISSIONS
    def test_a_link_into_a_locked_folder_where_an_agent_no_longer_shipped_was_is_removed(self):
        self.with_an_agent_no_longer_shipped(lambda path, outside: path.unlink())
        self.link_into_a_locked_folder(".claude/agents/old.md")
        self.assertEqual(self.run_command(SKILLS, "--check")[0], 1)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        self.assertFalse(os.path.lexists(self.repo / ".claude/agents/old.md"))

    def test_a_link_leading_outside_is_never_written_through_when_dest_is_the_folder_it_runs_from(self):
        self.installed(SKILLS)
        mine = self.outside / "mine.py"
        mine.write_text("mine\n", encoding="utf-8")
        hook = self.repo / ".claude/hooks/no_background.py"
        hook.unlink()
        hook.symlink_to(mine)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.repo / ".claude/skills")
        code, _, err = run_skills(["--dest", "."], self.sources.skills, self.sources.hooks, self.sources.agents)
        self.assertEqual(code, 2)
        self.assertIn("no_background.py is a link, not a regular file", err)
        self.assertEqual(mine.read_text(encoding="utf-8"), "mine\n")

    def with_an_agent_no_longer_shipped(self, form):
        self.installed(SKILLS)
        (self.repo / ".claude/agents/.shipped-by-quality-gates").write_text("old\nreviewer\n", encoding="utf-8")
        (self.repo / ".claude/agents/old.md").write_text("old\n", encoding="utf-8")
        form(self.repo / ".claude/agents/old.md", self.outside)

    def test_a_folder_or_special_file_where_an_agent_no_longer_shipped_was_is_refused(self):
        for label, form, kind in (("a folder", folder_in_its_place, "a folder"), ("a pipe", pipe, "a special file")):
            for flags in ((), ("--check",)):
                with self.subTest(label, flags=flags):
                    self.with_an_agent_no_longer_shipped(form)
                    (self.repo / ".claude/settings.json").write_text("{bad", encoding="utf-8")
                    err = self.assert_refuses(SKILLS, f".claude/agents/old.md is {kind}, not a regular file", *flags)
                    self.assertIn("settings.json is not valid JSON", err)

    def test_a_link_where_an_agent_no_longer_shipped_was_is_removed_and_what_it_leads_to_stays(self):
        for label, form in LINK_FORMS.items():
            with self.subTest(label):
                self.with_an_agent_no_longer_shipped(form)
                before = snapshot(self.outside)
                code, out, _ = self.run_command(SKILLS, "--check")
                self.assertEqual((code, "agents/old.md: not shipped" in out), (1, True), out)
                self.assertEqual(self.run_command(SKILLS)[0], 0)
                self.assertFalse(os.path.lexists(self.repo / ".claude/agents/old.md"))
                self.assertEqual(snapshot(self.outside), before)

    @NEEDS_PERMISSIONS
    def test_a_link_where_an_agent_no_longer_shipped_was_is_refused_when_its_folder_cannot_be_written(self):
        self.with_an_agent_no_longer_shipped(dangling_link_outside)
        (self.repo / ".claude/agents").chmod(0o555)
        self.assert_refuses(SKILLS, ".claude/agents: cannot be written: Permission denied")

    def test_check_names_bad_settings_content_in_the_same_line_as_another_bad_path(self):
        self.installed(SKILLS)
        (self.repo / ".claude/settings.json").write_text("{bad", encoding="utf-8")
        link_to_itself(self.repo / ".claude/hooks/no_background.py", self.outside)
        err = self.assert_refuses(SKILLS, "no_background.py is a link that loops", "--check")
        self.assertIn("settings.json is not valid JSON", err)

    @NEEDS_PERMISSIONS
    def test_check_refuses_a_folder_of_the_projects_own_inside_a_shipped_skill_it_cannot_read(self):
        self.installed(SKILLS)
        (self.repo / ".claude/skills/crap/ours").mkdir()
        (self.repo / ".claude/skills/crap/ours").chmod(0)
        self.assert_refuses(SKILLS, ".claude/skills/crap/ours: cannot be read: Permission denied", "--check")

    def test_check_passes_over_a_looping_link_of_the_projects_own_inside_a_shipped_skill(self):
        self.installed(SKILLS)
        (self.repo / ".claude/skills/crap/x.md").symlink_to("x.md")
        self.assertEqual(self.run_command(SKILLS, "--check")[0], 0)

    def test_a_link_to_the_same_file_inside_the_project_is_refused_at_every_claude_path(self):
        for path in (f for f in SKILLS.files + SKILLS.folders if f != CLAUDE_MD):
            with self.subTest(path):
                self.installed(SKILLS)
                (self.repo / path).rename(self.repo / "moved")
                (self.repo / path).symlink_to(self.repo / "moved")
                self.assert_refuses(SKILLS, f"{path} is a link, not a ")

    def test_check_gives_the_refusal_for_each_odd_form_a_sync_would_refuse(self):
        for forms, paths in ((FILE_FORMS, SKILLS.files), (FOLDER_FORMS, SKILLS.folders)):
            for label, form in forms.items():
                for path in paths:
                    with self.subTest(form=label, path=path):
                        self.installed(SKILLS)
                        form(self.repo / path, self.outside)
                        self.assertEqual(self.assert_refuses(SKILLS, path, "--check"), self.assert_refuses(SKILLS, path))

    @NEEDS_PERMISSIONS
    def test_check_names_a_file_or_folder_it_cannot_read(self):
        for path in SKILLS.files + SKILLS.folders:
            with self.subTest(path):
                self.installed(SKILLS)
                (self.repo / path).chmod(0)
                code, out, err = self.run_command(SKILLS, "--check")
                self.assertEqual((code, out), (2, ""))
                self.assertIn(f"{path}: cannot be read: Permission denied", err)

    @NEEDS_PERMISSIONS
    def test_check_gives_the_line_a_sync_gives_for_each_path_a_permission_keeps_it_from(self):
        both = {"no permissions": no_permissions, "link into a locked folder": link_into_a_locked_folder,
                "link to a locked folder": link_to_a_locked_folder}
        folders = {**both, "names only": names_only,
                   "link to a folder holding a locked one": link_to_a_folder_holding_a_locked_one}
        for forms, paths in ((both, SKILLS.files), (folders, SKILLS.folders)):
            for label, form in forms.items():
                for path in paths:
                    with self.subTest(form=label, path=path):
                        self.installed(SKILLS)
                        form(self.repo / path, self.outside)
                        checked = self.run_command(SKILLS, "--check")
                        self.assertEqual(checked, self.run_command(SKILLS))
                        self.assertEqual(checked[:2], (2, ""))

    @NEEDS_PERMISSIONS
    def test_a_shipped_agent_that_links_into_a_locked_folder_is_named_once_when_the_shipped_list_is_missing(self):
        for flags in ((), ("--check",)):
            with self.subTest(flags):
                self.installed(SKILLS)
                (self.repo / ".claude/agents/.shipped-by-quality-gates").unlink()
                link_into_a_locked_folder(self.repo / ".claude/agents/reviewer.md", self.outside)
                err = self.run_command(SKILLS, *flags)[2]
                self.assertEqual(err.count("reviewer.md"), 1, err)

    @NEEDS_PERMISSIONS
    def test_check_passes_on_an_installed_project_that_cannot_be_written(self):
        self.installed(SKILLS)
        for path in SKILLS.files:
            (self.repo / path).chmod(0o444)
        self.assertEqual(self.run_command(SKILLS, "--check")[0], 0)

    def test_check_with_a_looping_claude_folder_names_the_loop_once(self):
        self.fresh()
        (self.repo / ".claude").symlink_to(".claude")
        err = self.assert_refuses(SKILLS, ".claude is a link that loops", "--check")
        self.assertEqual(err.count("loops"), 1)
        self.assertNotIn("permissions", err)

    @NEEDS_PERMISSIONS
    def test_a_read_only_file_the_sync_rewrites_is_refused(self):
        for path in (*REPLACED_WHOLE, ".claude/agents/.shipped-by-quality-gates"):
            with self.subTest(path):
                self.installed(SKILLS)
                (self.repo / path).chmod(0o444)
                self.assert_refuses(SKILLS, f"{path}: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_read_only_settings_json_is_refused_only_when_the_guard_is_not_registered(self):
        self.installed(SKILLS)
        (self.repo / ".claude/settings.json").chmod(0o444)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        (self.repo / ".claude/settings.json").chmod(0o644)
        (self.repo / ".claude/settings.json").write_text("{}\n", encoding="utf-8")
        (self.repo / ".claude/settings.json").chmod(0o444)
        self.assert_refuses(SKILLS, ".claude/settings.json: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_folder_that_cannot_be_written_is_refused_when_the_sync_creates_or_deletes_something_in_it(self):
        missing = {".claude": ".claude/settings.json", ".claude/hooks": ".claude/hooks/no_background.py",
                   ".claude/agents": ".claude/agents/reviewer.md", ".claude/skills": None, ".claude/skills/crap": None,
                   ".claude/skills/crap/references": None}
        for path, gone in missing.items():
            with self.subTest(path):
                self.installed(SKILLS)
                if gone:
                    (self.repo / gone).unlink()
                (self.repo / path).chmod(0o555)
                self.assert_refuses(SKILLS, f"{path}: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_an_agents_folder_that_cannot_be_written_is_refused_when_an_agent_no_longer_shipped_must_go(self):
        self.installed(SKILLS)
        (self.repo / ".claude/agents/old.md").write_text("old\n", encoding="utf-8")
        (self.repo / ".claude/agents/.shipped-by-quality-gates").write_text("old\nreviewer\n", encoding="utf-8")
        (self.repo / ".claude/agents").chmod(0o555)
        self.assert_refuses(SKILLS, ".claude/agents: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_project_folder_that_cannot_be_written_passes_when_the_sync_creates_nothing_in_it(self):
        self.installed(SKILLS)
        self.repo.chmod(0o555)
        self.assertEqual(self.run_command(SKILLS)[0], 0)

    @NEEDS_PERMISSIONS
    def test_a_folder_of_the_projects_own_inside_a_shipped_skill_that_cannot_be_emptied_is_refused(self):
        self.installed(SKILLS)
        (self.repo / ".claude/skills/crap/ours").mkdir()
        (self.repo / ".claude/skills/crap/ours/x").write_text("x", encoding="utf-8")
        (self.repo / ".claude/skills/crap/ours").chmod(0o555)
        self.assert_refuses(SKILLS, ".claude/skills/crap/ours: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_folder_of_the_projects_own_inside_a_shipped_skill_that_cannot_be_read_is_refused(self):
        self.installed(SKILLS)
        (self.repo / ".claude/skills/crap/skills").mkdir()
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        (self.repo / ".claude/skills/crap/skills").mkdir()
        (self.repo / ".claude/skills/crap/skills").chmod(0)
        self.assert_refuses(SKILLS, ".claude/skills/crap/skills: cannot be read: Permission denied")

    def test_a_link_of_the_projects_own_inside_a_shipped_skill_goes_and_what_it_leads_to_stays(self):
        self.installed(SKILLS)
        (self.outside / "x").write_text("x", encoding="utf-8")
        (self.repo / ".claude/skills/crap/ours").symlink_to(self.outside)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        self.assertFalse(os.path.lexists(self.repo / ".claude/skills/crap/ours"))
        self.assertEqual((self.outside / "x").read_text(encoding="utf-8"), "x")

    def test_bad_settings_content_is_named_in_the_same_refusal_as_another_bad_path(self):
        for text, reason in (("{bad", "is not valid JSON"), ("[]", "must hold a JSON object"),
                             ('{"hooks": []}', "`hooks` must be a JSON object")):
            with self.subTest(text):
                self.installed(SKILLS)
                (self.repo / ".claude/settings.json").write_text(text, encoding="utf-8")
                dangling_link_outside(self.repo / ".claude/hooks/stage_guard.py", self.outside)
                err = self.assert_refuses(SKILLS, ".claude/hooks/stage_guard.py is a link, not a regular file")
                self.assertIn(reason, err)
                self.assertIn(TAIL + ", or fix its JSON, then rerun qg-skills.", err)

    def test_an_agent_name_clash_is_refused_with_no_word_about_permissions(self):
        for name, text in (("code-reviewer.md", "---\nname: reviewer\n---\n"), ("Reviewer.md", "ours\n")):
            with self.subTest(name):
                self.fresh()
                (self.repo / ".claude/agents").mkdir(parents=True)
                (self.repo / ".claude/agents" / name).write_text(text, encoding="utf-8")
                err = self.assert_refuses(SKILLS, f"{name} is the project's own agent")
                self.assertIn(TAIL + ", then rerun qg-skills.", err)

    def test_a_looping_link_beside_the_shipped_agents_does_not_stop_the_sync(self):
        self.installed(SKILLS)
        (self.repo / ".claude/agents/ours.md").symlink_to("ours.md")
        self.assertEqual(self.run_command(SKILLS)[0], 0)

    def test_the_refusal_gives_every_path_in_the_spelling_of_dest(self):
        self.fresh()
        remove(self.repo / CLAUDE_MD)
        (self.repo / CLAUDE_MD).mkdir()
        (self.repo / ".claude").write_text("x", encoding="utf-8")
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.repo)
        err = run_skills(["--dest", ".claude/skills"], self.sources.skills, self.sources.hooks, self.sources.agents)[2]
        self.assertEqual(err, "qg-skills: .claude is a regular file, not a folder; CLAUDE.md is a folder, not a regular "
                              "file. Nothing was changed. Remove or rename each one, then rerun qg-skills.\n")

    def test_another_case_of_the_claude_folder_in_dest_runs_as_the_spelling_on_disk(self):
        if not ignores_case_in(self.tmp):
            self.skipTest("a case-sensitive file system keeps the two names apart")
        self.installed(SKILLS)
        before = snapshot(self.repo)
        code, _, err = run_skills(["--dest", str(self.repo / ".CLAUDE" / "Skills")], self.sources.skills,
                                  self.sources.hooks, self.sources.agents)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(snapshot(self.repo), before)


class QgAgentDocsOddForms(OddFormCase):
    def older(self):
        self.installed(AGENT_DOCS)
        for path in (f for f in AGENT_DOCS.files if f != CLAUDE_MD):
            (self.repo / path).write_text("older\n", encoding="utf-8")

    @NEEDS_PERMISSIONS
    def test_a_read_only_doc_or_record_the_run_would_change_is_reported_and_its_pair_is_left_alone(self):
        for path in (f for f in AGENT_DOCS.files if f != CLAUDE_MD):
            with self.subTest(path):
                self.older()
                (self.repo / path).chmod(0o444)
                self.assert_skips(AGENT_DOCS, path)
                self.assertEqual((self.repo / AGENT_DOCS.docs_at(path)[0]).read_text(encoding="utf-8"), "older\n")

    @NEEDS_PERMISSIONS
    def test_read_only_docs_the_run_leaves_unchanged_are_reported_as_already_in_place(self):
        self.installed(AGENT_DOCS)
        for path in AGENT_DOCS.files:
            (self.repo / path).chmod(0o444)
        code, out, err = self.run_command(AGENT_DOCS)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.count("already in place"), len(DOCS) + 1)

    @NEEDS_PERMISSIONS
    def test_a_docs_folder_that_cannot_be_written_skips_the_files_the_run_would_create_in_it(self):
        for path in AGENT_DOCS.folders:
            with self.subTest(path):
                self.fresh()
                (self.repo / path).mkdir(parents=True)
                (self.repo / path).chmod(0o555)
                self.assert_skips(AGENT_DOCS, path)

    def test_a_doc_or_folder_linked_inside_the_project_is_written_through_and_stays_a_link(self):
        for path in (*(f for f in AGENT_DOCS.files if f != CLAUDE_MD), *AGENT_DOCS.folders):
            with self.subTest(path):
                self.older()
                (self.repo / path).rename(self.repo / "moved")
                (self.repo / path).symlink_to(self.repo / "moved")
                code, out, err = self.run_command(AGENT_DOCS)
                self.assertEqual((code, err), (0, ""))
                self.assertNotIn("not written", out)
                self.assertTrue((self.repo / path).is_symlink())

    def test_a_bad_coding_standards_file_and_another_in_a_different_case_are_both_reported(self):
        if ignores_case_in(self.tmp):
            self.skipTest("this file system treats the two names as one")
        self.fresh()
        (self.repo / "CODING_STANDARDS.md").mkdir()
        (self.repo / "coding_standards.md").write_text("ours\n", encoding="utf-8")
        out = self.run_command(AGENT_DOCS)[1]
        self.assertIn("CODING_STANDARDS.md: not written; CODING_STANDARDS.md is a folder, not a regular file; "
                      "coding_standards.md is already a coding standards file", out)

    def test_a_looping_link_at_the_top_of_the_project_or_beside_the_templates_does_not_stop_the_run(self):
        self.installed(AGENT_DOCS)
        (self.repo / "ours.md").symlink_to("ours.md")
        (self.repo / ".github/ISSUE_TEMPLATE/ours.md").symlink_to("ours.md")
        code, out, err = self.run_command(AGENT_DOCS)
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("not written", out)

    def test_a_write_that_fails_after_the_checks_ends_in_one_line_that_says_files_may_be_written(self):
        self.fresh()
        full = OSError(errno.ENOSPC, "No space left on device", "docs/agents/domain.md")
        with mock.patch.object(project_files, "write_kept", side_effect=full):
            code, out, err = self.run_command(AGENT_DOCS)
        self.assertEqual((code, out, err), (2, "", "qg-agent-docs: docs/agents/domain.md: No space left on device. Some "
                                                   "files may already be written; fix this, then rerun qg-agent-docs.\n"))

    def test_the_refusal_names_the_instruction_file_from_the_project_folder(self):
        self.fresh()
        remove(self.repo / CLAUDE_MD)
        (self.repo / CLAUDE_MD).mkdir()
        self.assertEqual(self.run_command(AGENT_DOCS)[2],
                         "qg-agent-docs: CLAUDE.md is a folder, not a regular file. Nothing was changed. Remove or "
                         "rename each one, then rerun qg-agent-docs.\n")
