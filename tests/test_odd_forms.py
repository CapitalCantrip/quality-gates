import contextlib
import errno
import io
import itertools
import json
import os
import resource
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from unittest import mock

from quality_gates import agent_docs, comment_debt, crap, project_files, quality_check, setup_choices, status
from test_install_preflight import (NEEDS_PERMISSIONS, TEMPLATE_NAMES, entry_of, ignores_case_in, run_skills,
                                    snapshot)

SECONDS_BEFORE_A_RUN_COUNTS_AS_HUNG = 20
SMALL_FILE_LIMIT = 16_384
TOO_LARGE = "x" * (2 * SMALL_FILE_LIMIT)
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


@contextlib.contextmanager
def files_no_larger_than(size):
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))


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


COMMENT_DEBT, SILENCERS, CHOICE = "comment-debt.json", "silencer-baseline.json", "quality-gates.json"
SETUP_FILES = (COMMENT_DEBT, SILENCERS, CHOICE)
UNUSABLE_BASELINES = ("{bad", "[]", '{"a.py": "x"}')
STALE_BASELINE = '{"gone.py": 9}\n'
NO_FORMAT_VERSION = f"{CHOICE}: missing field 'format_version'"
ONE_FILE_WITH = (f"; {CHOICE} and {{0}} are the same file; delete both and restore both from the last commit where they "
                 "were separate files")
CHOICE_READERS = {"qg status": (status.main, [], 3), "qg-agent-docs": (agent_docs.main, ["--tracker", "github"], 3),
                  "comment-debt": (comment_debt.main, [], 2), "cc-check": (quality_check.main, ["app.py"], 2),
                  "crap": (crap.main, ["--lang", "python", "app.py"], 2)}
PREFIXES = {"qg setup": "qg setup: ", "qg setup --go": "qg setup: ", "qg status": "qg status: ",
            "qg-agent-docs": "qg-agent-docs: ", "comment-debt": "comment-debt: ", "cc-check": "ERROR: ", "crap": "[crap] "}
SETUP_READERS = {"qg setup": (setup_choices.main, [], 3), "qg setup --go": (setup_choices.main, ["--go"], 3)}
NO_COMPONENTS_YET = project_files.choice_text(project_files.Choice(("python",)))


def qg_setup(sources, root, *flags):
    out, err = io.StringIO(), io.StringIO()
    here = os.getcwd()
    os.chdir(root)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup_choices.main([*(flags or ("--go", "--choose", "no-comments"))], source=sources.skills,
                                      hooks=sources.hooks)
    finally:
        os.chdir(here)
    return code, out.getvalue(), err.getvalue()


def before_any_run(repo):
    return None


def before_the_comment_gate_is_chosen(repo):
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "app.py").write_text("x = 1  # noqa: E501\n# why\n", encoding="utf-8")
    for name in (COMMENT_DEBT, SILENCERS):
        (repo / name).write_text(STALE_BASELINE, encoding="utf-8")
    (repo / CHOICE).write_text(NO_COMPONENTS_YET, encoding="utf-8")


@dataclass(frozen=True)
class Command:
    name: str
    run: Callable
    files: tuple
    folders: tuple
    replaced_whole: tuple = ()
    docs: tuple = ()
    prefix: str = ""
    prepare: Callable = before_any_run
    runs_first: bool = True
    may_be_missing: tuple = (None, CLAUDE_MD)

    @property
    def starts_its_line(self):
        return self.prefix or f"{self.name}: "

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
    Command("qg setup --go", qg_setup, files=SETUP_FILES, folders=(), prefix="qg setup: ",
            prepare=before_the_comment_gate_is_chosen, runs_first=False, may_be_missing=SETUP_FILES),
)
WRITES_THE_INSTRUCTION_FILE = [command for command in COMMANDS if CLAUDE_MD in command.files]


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


def holding(text):
    return lambda path, outside: path.write_text(text, encoding="utf-8")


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
A_CHOICE_FILE_THAT_CANNOT_BE_READ = {link_to_itself, folder_in_its_place, pipe, no_permissions, not_utf8}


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

    def prepared(self, command, name="repo"):
        self.fresh(name)
        command.prepare(self.repo)

    def installed(self, command, name="repo"):
        self.prepared(command, name)
        if command.runs_first:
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
        self.assertTrue(err.startswith(command.starts_its_line), err)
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

    def assert_the_choice_file_ends_it(self, command, *flags):
        before = snapshot(self.repo), snapshot(self.outside)
        code, out, err = self.run_command(command, *flags)
        self.assertEqual((code, out, err.count("\n")), (3, "", 1), err)
        self.assertTrue(err.startswith("qg setup: "), err)
        self.assertIn(CHOICE, err)
        self.assertEqual((snapshot(self.repo), snapshot(self.outside)), before)

    def assert_stops(self, command, path, form):
        if path == CHOICE and form in A_CHOICE_FILE_THAT_CANNOT_BE_READ:
            self.assert_the_choice_file_ends_it(command)
        elif command.docs_at(path):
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
                        check(command, path, form)

    def assert_every_case_stops(self, forms, paths_of):
        self.each_case(forms, paths_of, self.assert_stops)

    def assert_names_what_it_cannot_read(self, command, path, form):
        if path == CHOICE:
            return self.assert_the_choice_file_ends_it(command)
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

    def assert_is_replaced(self, command, path, form):
        if path.startswith(".claude/agents/"):
            (self.repo / ".claude/agents/.shipped-by-quality-gates").write_text("reviewer\n", encoding="utf-8")
        code, _, err = self.run_command(command)
        self.assertEqual((code, err), (0, ""))
        self.assertNotEqual((self.repo / path).read_bytes(), NOT_UTF8)


class EveryCommand(OddFormCase):
    def test_qg_skills_qg_agent_docs_and_setup_are_all_in_the_list_the_cases_run_against(self):
        self.assertEqual([command.name for command in COMMANDS], ["qg-skills", "qg-agent-docs", "qg setup --go"])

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
        for command in WRITES_THE_INSTRUCTION_FILE:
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
        self.prepared(command, name)
        self.link_the_instruction_file_by_its_full_path()
        self.assertEqual(command.run(self.sources, self.repo)[0], 0)
        plain = {path.relative_to(self.repo): entry for path, entry in snapshot(self.repo).items()
                 if path.name != CLAUDE_MD}
        self.prepared(command, name)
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
        for command in WRITES_THE_INSTRUCTION_FILE:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / CLAUDE_MD).rename(self.repo / "AGENTS.md")
                (self.repo / CLAUDE_MD).symlink_to("AGENTS.md")
                code, _, err = self.run_command(command)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(os.readlink(self.repo / CLAUDE_MD), "AGENTS.md")
                self.assertNotEqual((self.repo / "AGENTS.md").read_text(encoding="utf-8"), "# p\n")

    def test_a_dangling_claude_md_is_refused_though_an_agents_md_is_beside_it(self):
        for command in WRITES_THE_INSTRUCTION_FILE:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / "AGENTS.md").write_text("# a\n", encoding="utf-8")
                dangling_link_outside(self.repo / CLAUDE_MD, self.outside)
                self.assert_refuses(command, CLAUDE_MD)

    def test_an_odd_agents_md_is_refused_when_there_is_no_claude_md(self):
        for command in WRITES_THE_INSTRUCTION_FILE:
            for label, form in {**FILE_FORMS, "not UTF-8": not_utf8}.items():
                with self.subTest(command.name, form=label):
                    self.fresh()
                    (self.repo / CLAUDE_MD).rename(self.repo / "AGENTS.md")
                    form(self.repo / "AGENTS.md", self.outside)
                    self.assert_refuses(command, "AGENTS.md")

    @NEEDS_PERMISSIONS
    def test_a_read_only_instruction_file_that_needs_a_line_is_refused(self):
        for command in WRITES_THE_INSTRUCTION_FILE:
            with self.subTest(command.name):
                self.fresh()
                (self.repo / CLAUDE_MD).chmod(0o444)
                self.assertIn(TAIL + FIX_ACCESS, self.assert_refuses(command, f"{CLAUDE_MD}: cannot be written"))

    @NEEDS_PERMISSIONS
    def test_a_project_folder_that_cannot_be_written_is_refused_when_the_run_creates_something_in_it(self):
        for command in COMMANDS:
            for missing in command.may_be_missing:
                with self.subTest(command.name, missing=missing):
                    self.prepared(command)
                    if missing:
                        (self.repo / missing).unlink()
                    self.repo.chmod(0o555)
                    self.assert_refuses(command, "the project folder: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_project_folder_that_cannot_be_listed_is_refused(self):
        for command in COMMANDS:
            with self.subTest(command.name):
                self.prepared(command)
                before = snapshot(self.repo)
                self.repo.chmod(0o311)
                code, out, err = self.run_command(command)
                self.repo.chmod(0o755)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("the project folder: cannot be read: Permission denied", err)
                self.assertEqual(snapshot(self.repo), before)


BY_NAME = {command.name: command for command in COMMANDS}
SKILLS, AGENT_DOCS = BY_NAME.get("qg-skills"), BY_NAME.get("qg-agent-docs")
SETUP = BY_NAME.get("qg setup --go")


class QgSetupOddForms(OddFormCase):
    def test_each_file_linked_inside_the_project_is_written_through_and_stays_a_link(self):
        for path in SETUP_FILES:
            with self.subTest(path):
                self.installed(SETUP)
                self.assertEqual(self.run_command(SETUP)[::2], (0, ""))
                plain = (self.repo / path).read_bytes()
                self.installed(SETUP)
                (self.repo / path).rename(self.repo / "moved.json")
                (self.repo / path).symlink_to("moved.json")
                self.assertEqual(self.run_command(SETUP)[::2], (0, ""))
                self.assertEqual(os.readlink(self.repo / path), "moved.json")
                self.assertEqual((self.repo / "moved.json").read_bytes(), plain)

    def test_two_setup_files_that_are_one_file_are_refused_by_name_when_the_run_would_change_either(self):
        for one, other in itertools.permutations(SETUP_FILES, 2):
            for make_them_one in (link_to, hard_link_to):
                with self.subTest(one, other=other, form=make_them_one.__name__):
                    self.installed(SETUP)
                    make_them_one(self.repo / one, self.repo / other)
                    first, second = (name for name in SETUP_FILES if name in (one, other))
                    if CHOICE in (one, other) and other != CHOICE:
                        self.assert_the_choice_file_ends_it(SETUP)
                        continue
                    err = self.assert_refuses(SETUP, f"{first} and {second} are the same file; delete both and restore both "
                                                     "from the last commit where they were separate files")
                    self.assertEqual("bad baseline" in err, other == CHOICE, err)

    def test_a_shared_setup_file_is_named_in_the_same_line_as_another_problem(self):
        self.installed(SETUP)
        link_to(self.repo / COMMENT_DEBT, self.repo / SILENCERS)
        link_to_the_same_outside(self.repo / CHOICE, self.outside)
        err = self.assert_refuses(SETUP, f"{COMMENT_DEBT} and {SILENCERS} are the same file")
        self.assertIn(f"{CHOICE} leads outside the project", err)

    def test_a_choice_file_shared_with_a_baseline_is_refused_when_no_comment_language_is_switched_on(self):
        for make_them_one in (link_to, hard_link_to):
            with self.subTest(make_them_one.__name__):
                self.installed(SETUP)
                make_them_one(self.repo / COMMENT_DEBT, self.repo / CHOICE)
                self.assert_refuses(SETUP, f"{COMMENT_DEBT} and {CHOICE} are the same file", "--go", "--add-language",
                                    "shell")

    def test_baselines_that_are_one_file_do_not_stop_a_run_that_changes_neither(self):
        plans = {"no comment language switched on": ("--go", "--add-language", "shell"),
                 "both texts already as planned": ("--go", "--choose", "no-comments")}
        for label, flags in plans.items():
            for make_them_one in (link_to, hard_link_to):
                with self.subTest(label, form=make_them_one.__name__):
                    self.installed(SETUP)
                    (self.repo / "app.py").write_text("x = 1\n", encoding="utf-8")
                    for name in (COMMENT_DEBT, SILENCERS):
                        (self.repo / name).write_text("{}\n", encoding="utf-8")
                    make_them_one(self.repo / COMMENT_DEBT, self.repo / SILENCERS)
                    self.assertEqual(self.run_command(SETUP, *flags)[::2], (0, ""))
                    self.assertEqual((self.repo / COMMENT_DEBT).read_text(encoding="utf-8"), "{}\n")
                    self.assertNotEqual((self.repo / CHOICE).read_text(encoding="utf-8"), NO_COMPONENTS_YET)

    def test_a_setup_file_hard_linked_to_a_file_that_is_not_one_of_the_three_is_written_through(self):
        for name in SETUP_FILES:
            for folder in ("repo", "outside"):
                with self.subTest(name, folder=folder):
                    self.installed(SETUP)
                    other = getattr(self, folder) / "other.json"
                    os.link(self.repo / name, other)
                    before = other.read_bytes()
                    self.assertEqual(self.run_command(SETUP)[::2], (0, ""))
                    self.assertNotEqual(other.read_bytes(), before)
                    self.assertEqual(other.read_bytes(), (self.repo / name).read_bytes())

    def test_a_plan_is_shown_when_two_baselines_are_one_file(self):
        for make_them_one in (link_to, hard_link_to):
            with self.subTest(make_them_one.__name__):
                self.installed(SETUP)
                make_them_one(self.repo / COMMENT_DEBT, self.repo / SILENCERS)
                before = snapshot(self.repo)
                self.assertEqual(self.run_command(SETUP, "--choose", "no-comments")[::2], (0, ""))
                self.assertEqual(snapshot(self.repo), before)

    def test_a_file_the_run_leaves_unchanged_may_lead_outside_and_the_others_are_written(self):
        self.installed(SETUP)
        self.assertEqual(self.run_command(SETUP)[0], 0)
        (self.repo / CHOICE).write_text(NO_COMPONENTS_YET, encoding="utf-8")
        for name in (COMMENT_DEBT, SILENCERS):
            link_to_the_same_outside(self.repo / name, self.outside)
            (self.outside / "theirs").rename(self.outside / name)
            (self.repo / name).unlink()
            (self.repo / name).symlink_to(self.outside / name)
        before = snapshot(self.outside)
        self.assertEqual(self.run_command(SETUP)[::2], (0, ""))
        self.assertEqual(project_files.read_choice(self.repo).chosen, ("no-comments",))
        self.assertEqual(snapshot(self.outside), before)

    @NEEDS_PERMISSIONS
    def test_read_only_files_the_run_leaves_unchanged_do_not_stop_it(self):
        self.installed(SETUP)
        self.assertEqual(self.run_command(SETUP)[0], 0)
        for name in SETUP_FILES:
            (self.repo / name).chmod(0o444)
        before = snapshot(self.repo)
        self.repo.chmod(0o555)
        self.assertEqual(self.run_command(SETUP)[::2], (0, ""))
        self.assertEqual(snapshot(self.repo), before)

    @NEEDS_PERMISSIONS
    def test_a_read_only_file_the_run_would_change_is_refused(self):
        for name in SETUP_FILES:
            with self.subTest(name):
                self.installed(SETUP)
                (self.repo / name).chmod(0o444)
                self.assertIn(TAIL + FIX_ACCESS, self.assert_refuses(SETUP, f"{name}: cannot be written"))

    def test_every_problem_is_named_in_one_line(self):
        self.installed(SETUP)
        pipe(self.repo / COMMENT_DEBT, self.outside)
        (self.repo / SILENCERS).write_text("{bad", encoding="utf-8")
        dangling_link_outside(self.repo / CHOICE, self.outside)
        err = self.assert_refuses(SETUP, "comment-debt.json is a special file, not a regular file")
        self.assertIn(f"bad baseline {self.repo / SILENCERS}", err)
        self.assertIn("quality-gates.json leads outside the project", err)
        self.assertIn(TAIL + ", or fix its JSON, then rerun qg setup --go.", err)

    def test_a_baseline_linked_to_a_pipe_outside_is_refused_without_opening_it(self):
        for name in (COMMENT_DEBT, SILENCERS):
            with self.subTest(name):
                self.installed(SETUP)
                os.mkfifo(self.outside / "pipe")
                remove(self.repo / name)
                (self.repo / name).symlink_to(self.outside / "pipe")
                self.assert_refuses(SETUP, f"{name} leads outside the project")

    def test_a_plan_that_cannot_use_a_baseline_ends_in_one_line_and_names_the_plan_to_rerun(self):
        forms = {"a pipe": pipe, "a folder": folder_in_its_place, "a loop": link_to_itself, "not UTF-8": not_utf8,
                 **{text: holding(text) for text in UNUSABLE_BASELINES}}
        if os.geteuid():
            forms["no permissions"] = no_permissions
        for label, form in forms.items():
            for name in (COMMENT_DEBT, SILENCERS):
                with self.subTest(label, name=name):
                    self.installed(SETUP)
                    form(self.repo / name, self.outside)
                    err = self.assert_refuses(SETUP, name, "--choose", "no-comments")
                    self.assertTrue(err.endswith("then rerun qg setup.\n"), err)

    def test_a_baseline_with_bad_content_is_refused_before_any_write(self):
        for text in UNUSABLE_BASELINES:
            for name in (COMMENT_DEBT, SILENCERS):
                with self.subTest(text, name=name):
                    self.installed(SETUP)
                    (self.repo / name).write_text(text, encoding="utf-8")
                    err = self.assert_refuses(SETUP, f"bad baseline {self.repo / name}")
                    self.assertIn(TAIL + ", or fix its JSON", err)

    def test_a_baseline_with_bad_content_that_leads_outside_is_named_for_both(self):
        self.installed(SETUP)
        (self.repo / COMMENT_DEBT).write_text("{bad", encoding="utf-8")
        link_to_the_same_outside(self.repo / COMMENT_DEBT, self.outside)
        err = self.assert_refuses(SETUP, "comment-debt.json leads outside the project")
        self.assertIn(f"bad baseline {self.repo / COMMENT_DEBT}", err)

    def test_a_plan_is_shown_when_only_the_write_would_be_refused(self):
        self.installed(SETUP)
        link_to_the_same_outside(self.repo / COMMENT_DEBT, self.outside)
        before = snapshot(self.repo), snapshot(self.outside)
        code, out, err = self.run_command(SETUP, "--choose", "no-comments")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("comment-debt.json: will change", out)
        self.assertEqual((snapshot(self.repo), snapshot(self.outside)), before)

    def test_a_choice_file_that_cannot_be_read_ends_a_plan_as_it_ends_a_write(self):
        for form in (link_to_itself, folder_in_its_place, pipe, not_utf8):
            with self.subTest(form.__name__):
                self.installed(SETUP)
                form(self.repo / CHOICE, self.outside)
                self.assert_the_choice_file_ends_it(SETUP, "--json")

    def said_by(self, run, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), stopped_when_hung():
            try:
                code = run(args)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue() + err.getvalue()

    def said_by_every_reader_of_the_choice_file(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.repo)
        before = snapshot(self.repo)
        said = {}
        for name, (run, args, expected) in {**SETUP_READERS, **CHOICE_READERS}.items():
            code, said[name] = self.said_by(run, args)
            self.assertEqual(code, expected, said[name])
            self.assertEqual(snapshot(self.repo), before, name)
        os.chdir(self.tmp)
        return said

    def assert_every_reader_says(self, line):
        for name, said in self.said_by_every_reader_of_the_choice_file().items():
            with self.subTest(name):
                self.assertEqual([printed for printed in said.splitlines() if CHOICE in printed], [PREFIXES[name] + line])

    def share_the_choice_file(self, make_them_one, baseline, text=STALE_BASELINE):
        self.installed(SETUP)
        (self.repo / baseline).write_text(text, encoding="utf-8")
        make_them_one(self.repo / CHOICE, self.repo / baseline)

    def test_a_choice_file_that_is_one_file_with_any_baseline_is_said_to_be_by_every_command_that_reads_it(self):
        for baseline in (COMMENT_DEBT, "cc-baseline.json", "crap-baseline.json", SILENCERS):
            for make_them_one in (link_to, hard_link_to):
                with self.subTest(baseline, form=make_them_one.__name__):
                    self.share_the_choice_file(make_them_one, baseline)
                    self.assert_every_reader_says(NO_FORMAT_VERSION + ONE_FILE_WITH.format(baseline))

    def test_a_choice_file_that_is_one_file_with_two_baselines_is_named_with_comment_debt(self):
        self.share_the_choice_file(hard_link_to, SILENCERS)
        hard_link_to(self.repo / COMMENT_DEBT, self.repo / SILENCERS)
        self.assert_every_reader_says(NO_FORMAT_VERSION + ONE_FILE_WITH.format(COMMENT_DEBT))

    def test_a_shared_choice_file_with_any_other_fault_in_its_content_gets_the_same_ending(self):
        no_chosen = NO_COMPONENTS_YET.replace('"chosen"', '"picked"')
        faults = {"{}": NO_FORMAT_VERSION, no_chosen: f"{CHOICE}: components: missing field 'chosen'",
                  "{bad": f"{{repo}}/{CHOICE}: not valid JSON: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"}
        for text, reason in faults.items():
            with self.subTest(text):
                self.share_the_choice_file(link_to, COMMENT_DEBT, text)
                self.assert_every_reader_says(reason.format(repo=self.repo) + ONE_FILE_WITH.format(COMMENT_DEBT))

    def test_a_choice_file_of_its_own_that_holds_a_baselines_text_is_not_said_to_be_shared(self):
        self.installed(SETUP)
        (self.repo / CHOICE).write_text(STALE_BASELINE, encoding="utf-8")
        self.assert_every_reader_says(NO_FORMAT_VERSION)

    def test_a_shared_choice_file_that_holds_a_valid_choice_is_read(self):
        self.share_the_choice_file(link_to, COMMENT_DEBT, NO_COMPONENTS_YET)
        self.assertEqual(project_files.read_choice(self.repo).languages, ("python",))

    @NEEDS_PERMISSIONS
    def test_a_shared_choice_file_that_cannot_be_read_keeps_its_plain_reason(self):
        self.share_the_choice_file(link_to, COMMENT_DEBT)
        (self.repo / COMMENT_DEBT).chmod(0)
        with self.assertRaises(project_files.BrokenFileError) as stopped:
            project_files.read_choice(self.repo)
        self.assertEqual(str(stopped.exception), f"{self.repo / CHOICE}: cannot be read: Permission denied")

    def test_a_choice_file_that_is_no_regular_file_is_named_once_by_every_command_that_reads_it(self):
        self.addCleanup(os.chdir, os.getcwd())
        for name, (run, args, expected) in CHOICE_READERS.items():
            for form in (pipe, folder_in_its_place, link_to_itself):
                with self.subTest(name, form=form.__name__):
                    self.installed(SETUP)
                    form(self.repo / CHOICE, self.outside)
                    os.chdir(self.repo)
                    code, said = self.said_by(run, args)
                    self.assertEqual((code, said.count(CHOICE)), (expected, 1), said)

    def test_a_choice_file_that_can_be_read_but_is_not_valid_ends_in_exit_3(self):
        for text in ("{bad", "[]", "{}"):
            with self.subTest(text):
                self.installed(SETUP)
                (self.repo / CHOICE).write_text(text, encoding="utf-8")
                self.assert_the_choice_file_ends_it(SETUP)


def git_in(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True, capture_output=True)


class ASetupWriteThatFailsPartway(OddFormCase):
    CUT_IN_THE_FIRST_FILE, CUT_IN_THE_LAST_FILE = 5, 60
    CHOOSE = ("--go", "--choose", "no-comments")
    CHOOSE_RUST = ("--go", "--choose", "no-comments-rust")

    def git(self, *args):
        git_in(self.repo, *args)

    def a_project_with_no_setup_files(self):
        self.fresh()
        self.git("init", "-q")
        (self.repo / "app.py").write_text("x = 1\n# why\n", encoding="utf-8")

    def a_project_with_every_setup_file_committed(self):
        self.a_project_with_no_setup_files()
        self.assertEqual(self.run_command(SETUP, *self.CHOOSE)[0], 0)
        (self.repo / "main.rs").write_text("// why\nfn main() {}\n", encoding="utf-8")
        self.git("add", "app.py", "main.rs", *SETUP_FILES)
        self.git("commit", "-q", "-m", "setup")

    def assert_cut_off(self, name, size, flags):
        cut = self.repo / name
        with files_no_larger_than(size):
            code, out, err = self.run_command(SETUP, *flags)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, f"qg setup: {cut}: File too large. Some files may already be written; restore {cut} from "
                              "git, or delete it if it is new, then rerun the same command.\n")
        self.assertEqual(cut.stat().st_size, size)

    def assert_the_same_command_now_leaves_every_file_whole(self, flags, debt):
        code, _, err = self.run_command(SETUP, *flags)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads((self.repo / COMMENT_DEBT).read_text(encoding="utf-8")), debt)
        self.assertEqual(json.loads((self.repo / SILENCERS).read_text(encoding="utf-8")), {})
        self.assertIn(flags[-1], project_files.read_choice(self.repo).chosen)

    def test_in_a_new_first_file_names_it_and_deleting_it_then_rerunning_repairs_the_project(self):
        self.a_project_with_no_setup_files()
        self.assert_cut_off(COMMENT_DEBT, self.CUT_IN_THE_FIRST_FILE, self.CHOOSE)
        self.assertFalse((self.repo / CHOICE).exists())
        (self.repo / COMMENT_DEBT).unlink()
        self.assert_the_same_command_now_leaves_every_file_whole(self.CHOOSE, {"app.py": 1})

    def test_in_a_committed_first_file_leaves_the_others_and_restoring_it_then_rerunning_repairs_the_project(self):
        self.a_project_with_every_setup_file_committed()
        others = [(self.repo / name).read_bytes() for name in (SILENCERS, CHOICE)]
        self.assert_cut_off(COMMENT_DEBT, self.CUT_IN_THE_FIRST_FILE, self.CHOOSE_RUST)
        self.assertEqual([(self.repo / name).read_bytes() for name in (SILENCERS, CHOICE)], others)
        self.git("restore", COMMENT_DEBT)
        self.assert_the_same_command_now_leaves_every_file_whole(self.CHOOSE_RUST, {"app.py": 1, "main.rs": 1})

    def test_in_a_new_choice_file_leaves_the_baselines_whole_and_deleting_it_then_rerunning_repairs_the_project(self):
        self.a_project_with_no_setup_files()
        self.assert_cut_off(CHOICE, self.CUT_IN_THE_LAST_FILE, self.CHOOSE)
        self.assertEqual(json.loads((self.repo / COMMENT_DEBT).read_text(encoding="utf-8")), {"app.py": 1})
        self.assertEqual(json.loads((self.repo / SILENCERS).read_text(encoding="utf-8")), {})
        (self.repo / CHOICE).unlink()
        self.assert_the_same_command_now_leaves_every_file_whole(self.CHOOSE, {"app.py": 1})

    def test_in_a_committed_choice_file_is_repaired_by_restoring_it_then_rerunning(self):
        self.a_project_with_every_setup_file_committed()
        self.assert_cut_off(CHOICE, self.CUT_IN_THE_LAST_FILE, self.CHOOSE_RUST)
        self.git("restore", CHOICE)
        self.assert_the_same_command_now_leaves_every_file_whole(self.CHOOSE_RUST, {"app.py": 1, "main.rs": 1})

    def test_through_a_link_names_the_file_it_leads_to_and_restoring_that_one_repairs_the_project(self):
        self.a_project_with_every_setup_file_committed()
        (self.repo / "kept").mkdir()
        (self.repo / COMMENT_DEBT).rename(self.repo / "kept" / "debt.json")
        (self.repo / COMMENT_DEBT).symlink_to("kept/debt.json")
        self.git("add", COMMENT_DEBT, "kept/debt.json")
        self.git("commit", "-q", "-m", "linked")
        self.assert_cut_off("kept/debt.json", self.CUT_IN_THE_FIRST_FILE, self.CHOOSE_RUST)
        self.git("restore", "kept/debt.json")
        self.assert_the_same_command_now_leaves_every_file_whole(self.CHOOSE_RUST, {"app.py": 1, "main.rs": 1})
        self.assertTrue((self.repo / COMMENT_DEBT).is_symlink())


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

    def run_from(self, folder, dest, *flags):
        here = os.getcwd()
        os.chdir(folder)
        try:
            return run_skills(["--dest", str(dest), *flags], self.sources.skills, self.sources.hooks, self.sources.agents)
        finally:
            os.chdir(here)

    def said_with_and_without_check(self, folder, dest):
        before = snapshot(self.repo.parent)
        installs, checks = (self.run_from(self.repo / folder, dest, *flags) for flags in ((), ("--check",)))
        self.assertEqual(installs, checks)
        self.assertEqual(snapshot(self.repo.parent), before)
        return installs

    def test_qg_skills_and_check_give_the_same_line_for_a_dest_outside_a_claude_folder_and_write_nothing(self):
        dests = {
            "the project's top": (".", ".", "{repo}", "{case}"),
            "a folder of another name": (".", "vendor/skills", "vendor/skills", "{repo}/vendor"),
            "the same, by its full path": (".", "{repo}/vendor/skills", "{repo}/vendor/skills", "{repo}/vendor"),
            "skills at the project's top": (".", "skills", "skills", "{repo}"),
            "the claude folder itself": (".claude", ".", "{repo}/.claude", "{repo}"),
            "a folder at the top of the disk": (".", "/skills", "/skills", "/"),
            "the top of the disk": (".", "/", "/", "/"),
            "a link from elsewhere to the skills folder": (".", "way-in", "way-in", "{repo}"),
        }
        for label, (folder, dest, shown, parent) in dests.items():
            with self.subTest(label):
                self.installed(SKILLS)
                (self.repo / "way-in").symlink_to(".claude/skills")
                where = {"repo": self.repo, "case": self.repo.parent}
                said = self.said_with_and_without_check(folder, dest.format(**where))
                self.assertEqual(said, (2, "", f"qg-skills: {shown.format(**where)} is in the folder {parent.format(**where)}, "
                                            "not in a .claude folder. Nothing was changed. Give --dest a path ending "
                                            ".claude/skills, then rerun qg-skills.\n"))

    def test_a_dest_through_a_link_to_the_claude_folder_gets_the_line_that_names_the_link(self):
        self.installed(SKILLS)
        (self.repo / "dotc").symlink_to(".claude")
        code, out, err = self.said_with_and_without_check(".", "dotc/skills")
        self.assertEqual((code, out, err.count("\n")), (2, "", 1))
        self.assertIn("dotc is a link, not a folder", err)

    def test_another_case_of_the_claude_folder_is_judged_by_the_disk_it_is_on_not_the_one_its_volume_is_mounted_in(self):
        self.fresh()
        with mock.patch.object(project_files, "is_mounted_here", lambda path: path == self.repo):
            self.assertFalse(project_files.is_claude_folder(self.repo / ".CLAUDE"))

    def test_another_case_of_the_claude_folder_in_dest_installs_into_a_project_that_has_none_yet(self):
        if not ignores_case_in(self.tmp):
            self.skipTest("a case-sensitive file system keeps the two names apart")
        self.fresh()
        self.assertEqual(self.run_from(self.repo, ".CLAUDE/skills")[::2], (0, ""))
        self.assertTrue((self.repo / ".claude/skills/crap/SKILL.md").is_file())
        self.assertEqual(self.run_from(self.repo, ".CLAUDE/skills", "--check")[::2], (0, ""))

    def test_another_case_of_the_claude_folder_in_dest_is_refused_where_the_disk_keeps_the_names_apart(self):
        if ignores_case_in(self.tmp):
            self.skipTest("this file system treats the two names as one")
        self.fresh()
        before = snapshot(self.repo)
        self.assertEqual(self.run_from(self.repo, ".CLAUDE/skills")[0], 2)
        self.assertEqual(snapshot(self.repo), before)

    def test_a_run_from_a_folder_that_is_gone_ends_in_one_line_that_says_so(self):
        self.addCleanup(os.chdir, os.getcwd())
        for flags in ((), ("--check",)):
            for dest in (["--dest", "."], ["--dest", ".."], ["--dest", "skills"], []):
                with self.subTest(dest=dest, flags=flags):
                    self.installed(SKILLS)
                    gone = self.repo / ".claude/skills/gone"
                    gone.mkdir()
                    os.chdir(gone)
                    gone.rmdir()
                    before = snapshot(self.repo)
                    code, out, err = run_skills([*dest, *flags], self.sources.skills, self.sources.hooks,
                                                self.sources.agents)
                    os.chdir(self.tmp)
                    self.assertEqual((code, out), (2, ""))
                    self.assertEqual(err, "qg-skills: the current folder: cannot be read: No such file or directory\n")
                    self.assertEqual(snapshot(self.repo), before)

    def assert_a_write_past_the_size_limit_names(self, command, path):
        with files_no_larger_than(SMALL_FILE_LIMIT):
            code, out, err = self.run_command(command)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, f"{command.name}: {self.repo / path}: File too large. Some files may already be written; "
                              f"fix this, then rerun {command.name}.\n")
        self.assertEqual((self.repo / path).stat().st_size, SMALL_FILE_LIMIT)

    def test_a_write_that_fails_partway_names_the_projects_copy_not_the_packages_file(self):
        shipped = {".claude/hooks/no_background.py": self.sources.hooks / "no_background.py",
                   ".claude/skills/crap/references/list.md": self.sources.skills / "crap/references/list.md",
                   ".claude/agents/reviewer.md": self.sources.agents / "reviewer.md"}
        for path, source in shipped.items():
            with self.subTest(path):
                self.fresh()
                small = source.read_text(encoding="utf-8")
                source.write_text(TOO_LARGE, encoding="utf-8")
                self.assert_a_write_past_the_size_limit_names(SKILLS, path)
                source.write_text(small, encoding="utf-8")

    def test_a_write_that_fails_partway_names_the_file_of_the_projects_own_it_adds_to(self):
        own = {".claude/settings.json": '{"ours": "' + TOO_LARGE + '"}\n', CLAUDE_MD: TOO_LARGE}
        for path, text in own.items():
            with self.subTest(path):
                self.fresh()
                (self.repo / ".claude").mkdir()
                (self.repo / path).write_text(text, encoding="utf-8")
                self.assert_a_write_past_the_size_limit_names(SKILLS, path)

    def test_settings_nested_too_deeply_to_read_are_refused_as_not_valid_json(self):
        for flags in ((), ("--check",)):
            with self.subTest(flags):
                self.installed(SKILLS)
                (self.repo / ".claude/settings.json").write_text("[" * 200_000, encoding="utf-8")
                self.assert_refuses(SKILLS, ".claude/settings.json is not valid JSON", *flags)

    def test_settings_that_can_be_read_but_are_nested_too_deeply_to_write_back_are_refused_before_any_write(self):
        self.fresh()
        with mock.patch.object(project_files, "settings_text", side_effect=RecursionError("too deep")):
            self.assert_refuses(SKILLS, ".claude/settings.json is not valid JSON (too deep)")

    def test_a_link_to_a_folder_inside_the_project_where_an_agent_no_longer_shipped_was_goes_and_the_folder_stays(self):
        def link_to_a_folder_inside(path, outside):
            path.unlink()
            (self.repo / "ours").mkdir()
            (self.repo / "ours/kept.md").write_text("kept\n", encoding="utf-8")
            path.symlink_to(self.repo / "ours")

        self.with_an_agent_no_longer_shipped(link_to_a_folder_inside)
        code, out, _ = self.run_command(SKILLS, "--check")
        self.assertEqual((code, "agents/old.md: not shipped" in out), (1, True), out)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        self.assertFalse(os.path.lexists(self.repo / ".claude/agents/old.md"))
        self.assertEqual((self.repo / "ours/kept.md").read_text(encoding="utf-8"), "kept\n")

    @NEEDS_PERMISSIONS
    def test_a_file_with_no_permissions_where_an_agent_no_longer_shipped_was_is_removed(self):
        self.with_an_agent_no_longer_shipped(no_permissions)
        self.assertEqual(self.run_command(SKILLS, "--check")[0], 1)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        self.assertFalse(os.path.lexists(self.repo / ".claude/agents/old.md"))

    @NEEDS_PERMISSIONS
    def test_check_passes_on_a_skill_folder_that_cannot_be_written(self):
        self.installed(SKILLS)
        (self.repo / ".claude/skills/crap").chmod(0o555)
        self.assertEqual(self.run_command(SKILLS, "--check")[0], 0)

    @NEEDS_PERMISSIONS
    def test_a_file_beside_the_agents_without_md_in_its_name_is_passed_over_before_it_is_looked_at(self):
        for flags in ((), ("--check",)):
            with self.subTest(flags):
                self.installed(SKILLS)
                self.link_into_a_locked_folder(".claude/agents/x.txt")
                self.assertEqual(self.run_command(SKILLS, *flags)[::2], (0, ""))

    @NEEDS_PERMISSIONS
    def test_read_only_files_in_the_package_make_the_second_run_refuse_its_own_copies(self):
        self.fresh()
        shipped = self.sources.skills / "crap/SKILL.md"
        shipped.chmod(0o444)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        self.assert_refuses(SKILLS, ".claude/skills/crap/SKILL.md: cannot be written: Permission denied")

    @unittest.skipUnless(hasattr(os, "chflags"), "only macOS and BSD lock a file with a flag")
    def test_a_file_of_the_projects_own_locked_with_uchg_inside_a_shipped_skill_stops_the_run_partway(self):
        self.installed(SKILLS)
        locked = self.repo / ".claude/skills/crap/ours.md"
        locked.write_text("ours\n", encoding="utf-8")
        os.chflags(locked, stat.UF_IMMUTABLE)
        self.addCleanup(os.chflags, locked, 0)
        code, _, err = self.run_command(SKILLS)
        self.assertEqual((code, err), (2, f"qg-skills: {self.repo}/.claude/skills/crap: File exists. Some files may already "
                                          "be written; fix this, then rerun qg-skills.\n"))
        self.assertEqual(locked.read_text(encoding="utf-8"), "ours\n")

    @unittest.skipUnless(sys.platform == "darwin", "only macOS sets an access list with chmod")
    def test_a_shipped_skills_folder_whose_access_list_denies_delete_stops_the_run_partway(self):
        self.installed(SKILLS)
        folder = self.repo / ".claude/skills/crap"
        subprocess.run(["chmod", "+a", "everyone deny delete", str(folder)], check=True)
        self.addCleanup(subprocess.run, ["chmod", "-N", str(folder)], check=True)
        code, _, err = self.run_command(SKILLS)
        self.assertEqual((code, err), (2, f"qg-skills: {folder}: File exists. Some files may already "
                                          "be written; fix this, then rerun qg-skills.\n"))

    def test_a_hook_hard_linked_to_another_file_is_written_through(self):
        self.installed(SKILLS)
        hook, theirs = self.repo / ".claude/hooks/no_background.py", self.outside / "theirs.py"
        theirs.write_text("theirs\n", encoding="utf-8")
        hook.unlink()
        os.link(theirs, hook)
        self.assertEqual(self.run_command(SKILLS)[0], 0)
        self.assertEqual(theirs.read_text(encoding="utf-8"), "no_background.py v1\n")

    @NEEDS_PERMISSIONS
    def test_check_names_only_the_first_of_two_links_into_one_locked_folder(self):
        self.installed(SKILLS)
        self.link_into_a_locked_folder(".claude/skills/crap/x.md")
        (self.repo / ".claude/skills/crap/y.md").symlink_to(self.outside / "locked/f")
        err = self.assert_refuses(SKILLS, ": cannot be read: Permission denied", "--check")
        self.assertEqual(sum(f"crap/{name}.md" in err for name in "xy"), 1, err)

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
    def test_a_read_only_settings_json_that_registers_only_the_stage_guard_is_refused_before_anything_is_written(self):
        self.installed(SKILLS)
        settings = self.repo / ".claude/settings.json"
        settings.write_text(settings.read_text(encoding="utf-8").replace("label_guard.py", "another.py"), encoding="utf-8")
        settings.chmod(0o444)
        self.assert_refuses(SKILLS, ".claude/settings.json: cannot be written: Permission denied")

    @NEEDS_PERMISSIONS
    def test_a_read_only_settings_json_is_refused_only_when_a_guard_is_not_registered(self):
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


TRIAGE_DOC, DOMAIN_DOC = DOCS[1], DOCS[2]


def record_of(name):
    return f"docs/agents/.base/{Path(name).name}"


def link_to(path, target):
    path.unlink()
    path.symlink_to(target)


def linked_from(path, target):
    path.unlink()
    target.rename(path)
    target.symlink_to(path)


def hard_link_to(path, target):
    path.unlink()
    os.link(target, path)


class QgAgentDocsOddForms(OddFormCase):
    def test_a_write_that_fails_partway_names_the_project_file_it_was_writing(self):
        for path in (DOCS[2], CLAUDE_MD):
            with self.subTest(path):
                self.fresh()
                template = self.sources.templates / "domain.md"
                small = template.read_text(encoding="utf-8")
                (template if path == DOCS[2] else self.repo / CLAUDE_MD).write_text(TOO_LARGE, encoding="utf-8")
                with files_no_larger_than(SMALL_FILE_LIMIT):
                    code, out, err = self.run_command(AGENT_DOCS)
                template.write_text(small, encoding="utf-8")
                self.assertEqual((code, out), (2, ""))
                self.assertEqual(err, f"qg-agent-docs: {self.repo / path}: File too large. Some files may already be "
                                      "written; fix this, then rerun qg-agent-docs.\n")
                self.assertEqual((self.repo / path).stat().st_size, SMALL_FILE_LIMIT)

    def test_a_root_that_is_no_folder_ends_in_one_line_that_does_not_say_files_may_be_written(self):
        reasons = {"nope": "nope: cannot be read: No such file or directory",
                   "file": "file: cannot be read: Not a directory", "loop": "loop is a link that loops"}
        for name, reason in reasons.items():
            with self.subTest(name):
                self.fresh()
                (self.repo / "file").write_text("x\n", encoding="utf-8")
                (self.repo / "loop").symlink_to("loop")
                before = snapshot(self.repo)
                here = os.getcwd()
                os.chdir(self.repo)
                try:
                    said = qg_agent_docs(self.sources, name)
                finally:
                    os.chdir(here)
                self.assertEqual(said, (2, "", f"qg-agent-docs: {reason}\n"))
                self.assertEqual(snapshot(self.repo), before)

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
        for path in (*DOCS, *AGENT_DOCS.folders):
            with self.subTest(path):
                self.older()
                (self.repo / path).rename(self.repo / "moved")
                (self.repo / path).symlink_to(self.repo / "moved")
                code, out, err = self.run_command(AGENT_DOCS)
                self.assertEqual((code, err), (0, ""))
                self.assertNotIn("not written", out)
                self.assertTrue((self.repo / path).is_symlink())

    def assert_an_edit_to_a_doc_that_is_its_own_record_survives_two_runs(self, name, make_them_one):
        self.installed(AGENT_DOCS)
        doc, record = self.repo / name, self.repo / "docs/agents/.base" / Path(name).name
        make_them_one(doc, record)
        doc.write_text("edited\n", encoding="utf-8")
        before = snapshot(self.repo)
        for _ in range(2):
            code, out, err = self.run_command(AGENT_DOCS)
            self.assertEqual((code, err), (0, ""))
            self.assertIn(f"{name}: not written; {name} and its record docs/agents/.base/{doc.name} are the same file\n", out)
            self.assertEqual(out.count("not written"), 1, out)
            self.assertEqual(snapshot(self.repo), before)
        self.assert_the_changelog_step_parts_them([doc], [doc, record])

    def edit(self, docs):
        for doc in docs:
            doc.write_text("edited\n", encoding="utf-8")

    def assert_the_changelog_step_parts_them(self, docs, delete):
        for path in delete:
            path.unlink()
        self.assertEqual(self.run_command(AGENT_DOCS)[::2], (0, ""))
        self.edit(docs)
        for _ in range(2):
            self.assertNotIn("not written", self.run_command(AGENT_DOCS)[1])
        self.assertEqual({doc.read_text(encoding="utf-8") for doc in docs}, {"edited\n"})

    def test_an_edit_to_a_doc_that_is_the_same_file_as_its_record_survives_two_runs(self):
        def record_links_to_doc(doc, record):
            record.unlink()
            record.symlink_to(doc)

        def doc_links_to_record(doc, record):
            doc.unlink()
            doc.symlink_to(record)

        def hard_linked(doc, record):
            record.unlink()
            os.link(doc, record)

        for name in DOCS:
            for make_them_one in (record_links_to_doc, doc_links_to_record, hard_linked):
                with self.subTest(name, form=make_them_one.__name__):
                    self.assert_an_edit_to_a_doc_that_is_its_own_record_survives_two_runs(name, make_them_one)

    def said_twice_with_nothing_changed(self):
        before = snapshot(self.repo)
        said = []
        for _ in range(2):
            code, out, err = self.run_command(AGENT_DOCS)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(snapshot(self.repo), before)
            said.append(out)
        self.assertEqual(said[0], said[1])
        return said[0]

    def rows_not_written(self, out):
        return [line for line in out.splitlines() if "not written" in line]

    def test_a_record_that_is_a_link_inside_the_project_is_refused_whatever_it_leads_to(self):
        def to_a_file(target):
            target.write_text("ours\n", encoding="utf-8")

        def to_a_file_not_utf8(target):
            target.write_bytes(NOT_UTF8)

        for name in DOCS:
            for form in (to_a_file, to_a_file_not_utf8, Path.mkdir):
                with self.subTest(name, form=form.__name__):
                    self.installed(AGENT_DOCS)
                    (self.repo / name).write_text("edited\n", encoding="utf-8")
                    form(self.repo / "ours")
                    link_to(self.repo / record_of(name), self.repo / "ours")
                    self.assertEqual(self.rows_not_written(self.said_twice_with_nothing_changed()),
                                     [f"{name}: not written; {record_of(name)} is a link, not a regular file"])

    def test_deleting_a_record_that_is_a_link_and_rerunning_gives_a_separate_record_that_keeps_later_edits(self):
        for name in DOCS:
            with self.subTest(name):
                self.installed(AGENT_DOCS)
                doc, record = self.repo / name, self.repo / record_of(name)
                (self.repo / "README.md").write_text("ours\n", encoding="utf-8")
                link_to(record, self.repo / "README.md")
                self.assert_the_changelog_step_parts_them([doc], [record])
                self.assertEqual((record.is_symlink(), record.is_file()), (False, True))
                self.assertEqual((self.repo / "README.md").read_text(encoding="utf-8"), "ours\n")

    def assert_the_text_survives(self, name, other, make_them_one):
        self.installed(AGENT_DOCS)
        make_them_one(self.repo / record_of(name), self.repo / other)
        with (self.repo / other).open("a", encoding="utf-8") as text:
            text.write("edited\n")
        rows = self.rows_not_written(self.said_twice_with_nothing_changed())
        self.assertEqual(rows, [f"{name}: not written; its record {record_of(name)} and {other} are the same file"])

    def test_a_record_that_is_the_same_file_as_another_doc_or_the_instruction_file_leaves_its_text_alone(self):
        for name in DOCS:
            for other in (*DOCS, CLAUDE_MD):
                for make_them_one in (link_to, linked_from, hard_link_to):
                    if other != name:
                        with self.subTest(name, other=other, form=make_them_one.__name__):
                            self.assert_the_text_survives(name, other, make_them_one)

    def test_two_records_that_are_one_file_leave_both_docs_alone(self):
        for name in DOCS:
            for other in (doc for doc in DOCS if doc != name):
                for make_them_one in (link_to, hard_link_to):
                    with self.subTest(name, other=other, form=make_them_one.__name__):
                        self.installed(AGENT_DOCS)
                        self.edit([self.repo / name, self.repo / other])
                        make_them_one(self.repo / record_of(name), self.repo / record_of(other))
                        rows = self.rows_not_written(self.said_twice_with_nothing_changed())
                        self.assertEqual(set(rows), {
                            f"{one}: not written; its record {record_of(one)} and {record_of(two)} are the same file"
                            for one, two in ((name, other), (other, name))})

    def test_an_unedited_file_shared_with_another_docs_record_is_not_updated_and_the_rest_are(self):
        for make_them_one in (link_to, linked_from, hard_link_to):
            with self.subTest(make_them_one.__name__):
                self.older()
                domain, triage, tracker = DOMAIN_DOC, TRIAGE_DOC, DOCS[0]
                make_them_one(self.repo / record_of(domain), self.repo / triage)
                for _ in range(2):
                    code, out, err = self.run_command(AGENT_DOCS)
                    self.assertEqual((code, err), (0, ""))
                    self.assertEqual(self.rows_not_written(out), [
                        f"{triage}: not written; {triage} and {record_of(domain)} are the same file",
                        f"{domain}: not written; its record {record_of(domain)} and {triage} are the same file"])
                    self.assertEqual((self.repo / triage).read_text(encoding="utf-8"), "older\n")
                    self.assertNotEqual((self.repo / tracker).read_text(encoding="utf-8"), "older\n")

    def test_an_instruction_file_shared_with_a_record_does_not_get_the_block(self):
        for make_them_one in (link_to, linked_from, hard_link_to):
            with self.subTest(make_them_one.__name__):
                self.installed(AGENT_DOCS)
                (self.repo / CLAUDE_MD).write_text("# ours\n", encoding="utf-8")
                make_them_one(self.repo / record_of(DOMAIN_DOC), self.repo / CLAUDE_MD)
                self.assertEqual(self.rows_not_written(self.said_twice_with_nothing_changed()), [
                    f"{DOMAIN_DOC}: not written; its record {record_of(DOMAIN_DOC)} and {CLAUDE_MD} are the same file",
                    f"{CLAUDE_MD} Agent skills block: not written; {CLAUDE_MD} and {record_of(DOMAIN_DOC)} are the same "
                    "file"])

    def test_a_record_hard_linked_to_a_file_the_run_does_not_handle_is_written_through(self):
        self.older()
        (self.repo / "README.md").write_text("older\n", encoding="utf-8")
        hard_link_to(self.repo / record_of(DOMAIN_DOC), self.repo / "README.md")
        code, out, err = self.run_command(AGENT_DOCS)
        self.assertEqual((code, err, self.rows_not_written(out)), (0, "", []))
        self.assertEqual((self.repo / "README.md").read_bytes(), (self.repo / DOMAIN_DOC).read_bytes())

    def test_a_folder_of_records_linked_to_a_folder_of_the_projects_own_replaces_a_file_with_a_records_name(self):
        self.fresh()
        (self.repo / "ours").mkdir()
        (self.repo / "ours/domain.md").write_text("ours\n", encoding="utf-8")
        (self.repo / "docs/agents").mkdir(parents=True)
        (self.repo / "docs/agents/.base").symlink_to(self.repo / "ours")
        code, out, err = self.run_command(AGENT_DOCS)
        self.assertEqual((code, err, self.rows_not_written(out)), (0, "", []))
        self.assertEqual((self.repo / "ours/domain.md").read_bytes(), (self.repo / DOMAIN_DOC).read_bytes())

    def assert_every_row_is_as_usual(self):
        code, out, err = self.run_command(AGENT_DOCS)
        self.assertEqual((code, err, self.rows_not_written(out)), (0, "", []))

    def assert_the_copy_out_step_parts_them(self, name, other):
        named = [self.repo / path for path in (name, record_of(name), other)]
        instructions = self.repo / CLAUDE_MD
        texts = {path: path.read_bytes() for path in (*named, instructions) if ".base" not in path.parts}
        for path in named:
            path.unlink()
        instructions.write_bytes(texts[instructions])
        self.assert_every_row_is_as_usual()
        for path, text in texts.items():
            path.write_bytes(text)
        self.assert_every_row_is_as_usual()
        self.assert_every_row_is_as_usual()
        self.assertEqual({path: path.read_bytes() for path in texts}, texts)
        self.assertEqual(len({project_files.identity_of(path) for path in named}), len(named))

    def test_copying_out_the_files_a_row_names_then_deleting_them_and_rerunning_loses_no_text(self):
        for name in DOCS:
            for other in (*DOCS, CLAUDE_MD, *map(record_of, DOCS)):
                for make_them_one in (link_to, linked_from, hard_link_to):
                    if other not in (name, record_of(name)):
                        with self.subTest(name, other=other, form=make_them_one.__name__):
                            self.installed(AGENT_DOCS)
                            (self.repo / name).write_text("edited\n", encoding="utf-8")
                            make_them_one(self.repo / record_of(name), self.repo / other)
                            self.assert_the_copy_out_step_parts_them(name, other)

    def test_edits_survive_two_runs_when_the_folder_of_records_is_a_link_to_the_docs_folder(self):
        self.installed(AGENT_DOCS)
        records = self.repo / "docs/agents/.base"
        shutil.rmtree(records)
        records.symlink_to(".")
        names = [name for name in DOCS if name.startswith("docs/agents/")]
        docs = [self.repo / name for name in names]
        self.edit(docs)
        for _ in range(2):
            code, out, err = self.run_command(AGENT_DOCS)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual([name for name in DOCS if f"{name}: not written; " in out], names)
            self.assertEqual({doc.read_text(encoding="utf-8") for doc in docs}, {"edited\n"})
        self.assert_the_changelog_step_parts_them(docs, [*docs, records])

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
