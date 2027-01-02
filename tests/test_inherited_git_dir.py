import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from quality_gates import project_files

from gate_pins import CC_CHECK, CRAP, GIT_IDENTITY

BIG = "def big(a):\n" + "".join(f"    if a == {n}:\n        return {n}\n" for n in range(10)) + "    return a\n"
CODE = {"pkg/a.py": BIG, "sub/b.py": BIG.replace("big", "other")}
UNRUN = {"executed_lines": [], "missing_lines": list(range(1, len(BIG.splitlines()) + 1))}
COVERAGE = json.dumps({"files": {name: UNRUN for name in CODE}})
SOURCES = {**CODE, "coverage.json": COVERAGE, "note.txt": "one\n"}
ROOT = Path(__file__).resolve().parents[1]
GATES = {
    "cc-check": (CC_CHECK, "cc.json", ()),
    "crap": (CRAP, "crap.json", ("--lang", "python", "--no-color", "--coverage-json", "coverage.json")),
}
SCANNED = ("pkg", "sub")
GIT_LOCATIONS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX")


def clean_environment(**extra):
    kept = {name: value for name, value in os.environ.items() if name not in GIT_LOCATIONS}
    return {**kept, "NO_COLOR": "1", **extra}


def run(command, cwd, **extra):
    return subprocess.run([str(part) for part in command], cwd=cwd, env=clean_environment(**extra),
                          capture_output=True, text=True)


def git(cwd, *args):
    done = run(["git", *GIT_IDENTITY, *args], cwd)
    if done.returncode != 0:
        raise AssertionError(f"git {args}: {done.stderr}")
    return done.stdout


def gate(name, *extra, files=SCANNED, baseline=None):
    module, stored, flags = GATES[name]
    return [sys.executable, "-m", module, *flags, "--baseline", baseline or stored, *extra, *files]


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Fixture(unittest.TestCase):
    def folder(self):
        made = Path(os.path.realpath(tempfile.mkdtemp(prefix="git-dir-")))
        self.addCleanup(shutil.rmtree, made, True)
        return made

    def project(self, files=SOURCES, separate_git_dir=False):
        outer = self.folder()
        root = outer / "repo"
        root.mkdir()
        where = (f"--separate-git-dir={outer / 'elsewhere.git'}",) if separate_git_dir else ()
        git(root, "init", "-q", "-b", "main", *where, ".")
        for name, text in files.items():
            write(root, name, text)
        for name in GATES:
            self.assertEqual(run(gate(name, "--update"), root).returncode, 0, name)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "fixture")
        return root

    def linked_worktree(self, root):
        linked = self.folder() / "linked"
        git(root, "worktree", "add", "-q", "-b", "side", str(linked))
        return linked

    def hook(self, root, command):
        hooks = self.folder()
        seen = hooks / "seen"
        lines = " ".join(shlex.quote(str(part)) for part in command)
        write(hooks, "pre-commit",
              f"#!/bin/sh\nenv | grep -E '^GIT_(DIR|WORK_TREE|INDEX_FILE)=' > {shlex.quote(str(seen))}\n"
              f"exec {lines}\n")
        (hooks / "pre-commit").chmod(0o755)
        git(root, "config", "core.hooksPath", str(hooks))
        return seen

    def commit(self, root, command, *git_options, only=()):
        seen = self.hook(root, command)
        write(root, "note.txt", "two\n")
        if not only:
            run(["git", *git_options, "add", "note.txt"], root)
        done = run(["git", *GIT_IDENTITY, *git_options, "commit", "-q", "-m", "change", *only], root)
        exported = dict(line.split("=", 1) for line in seen.read_text(encoding="utf-8").splitlines())
        return done, exported

    def assert_nothing_new(self, done):
        output = done.stdout + done.stderr
        self.assertEqual(done.returncode, 0, output)
        self.assertNotRegex(output, r"(?m)^FAIL ")


class InheritedGitDirTest(Fixture):
    def test_a_commit_in_the_main_checkout_finds_the_baselined_functions(self):
        for name in GATES:
            with self.subTest(name):
                done, _ = self.commit(self.project(), gate(name))
                self.assert_nothing_new(done)

    def test_a_commit_in_a_linked_worktree_finds_the_baselined_functions(self):
        for name in GATES:
            with self.subTest(name):
                done, exported = self.commit(self.linked_worktree(self.project()), gate(name))
                self.assertEqual(("GIT_DIR" in exported, "GIT_WORK_TREE" in exported), (True, False))
                self.assert_nothing_new(done)

    def test_a_commit_with_the_git_directory_elsewhere_finds_the_baselined_functions(self):
        for name in GATES:
            with self.subTest(name):
                done, exported = self.commit(self.project(separate_git_dir=True), gate(name))
                self.assertEqual(("GIT_DIR" in exported, "GIT_WORK_TREE" in exported), (True, False))
                self.assert_nothing_new(done)

    def test_with_git_dir_and_an_absolute_git_work_tree_both_set_keys_come_from_that_tree(self):
        for name in GATES:
            with self.subTest(name):
                root, git_dir = self.detached_tree()
                self.assert_nothing_new(run(gate(name), root, GIT_DIR=str(git_dir), GIT_WORK_TREE=str(root)))

    def test_a_commit_with_a_relative_git_work_tree_exported_finds_the_baselined_functions(self):
        for name in GATES:
            with self.subTest(name):
                linked = self.linked_worktree(self.project())
                done, exported = self.commit(linked, gate(name), "--work-tree=.")
                self.assertEqual(("GIT_DIR" in exported, exported.get("GIT_WORK_TREE")), (True, "."))
                self.assert_nothing_new(done)

    def detached_tree(self):
        root = self.project()
        git_dir = root.parent / "detached.git"
        (root / ".git").rename(git_dir)
        return root, git_dir

    def test_with_git_dir_set_and_no_dot_git_in_the_tree_keys_come_from_the_working_folder(self):
        for name in GATES:
            with self.subTest(name):
                root, git_dir = self.detached_tree()
                self.assert_nothing_new(run(gate(name), root, GIT_DIR=str(git_dir)))

    def test_with_core_worktree_set_in_the_git_directory_keys_come_from_that_tree(self):
        for name in GATES:
            with self.subTest(name):
                root, git_dir = self.detached_tree()
                git(root, f"--git-dir={git_dir}", "config", "core.worktree", str(root))
                self.assert_nothing_new(run(gate(name), root, GIT_DIR=str(git_dir)))

    def test_git_commit_of_one_file_succeeds_with_the_index_git_names_for_it(self):
        for name in GATES:
            with self.subTest(name):
                linked = self.linked_worktree(self.project())
                write(linked, "staged.txt", "left behind\n")
                git(linked, "add", "staged.txt")
                done, exported = self.commit(linked, gate(name), only=("note.txt",))
                self.assertIn("GIT_INDEX_FILE", exported)
                self.assert_nothing_new(done)
                self.assertEqual(git(linked, "show", "--name-only", "--format=").split(), ["note.txt"])

    def test_a_commit_in_a_linked_worktree_leaves_out_what_the_choice_file_excludes(self):
        choice = json.dumps({**json.loads((ROOT / "quality-gates.json").read_text(encoding="utf-8")), "exclude": ["pkg/gen/"]})
        for name in GATES:
            with self.subTest(name):
                root = self.project({**SOURCES, "quality-gates.json": choice})
                linked = self.linked_worktree(root)
                write(linked, "pkg/gen/c.py", BIG.replace("big", "generated"))
                git(linked, "add", "pkg/gen/c.py")
                done, _ = self.commit(linked, gate(name))
                self.assert_nothing_new(done)
                self.assertNotIn("generated", done.stdout + done.stderr)

    def test_a_baseline_outside_the_repository_is_written_from_a_linked_worktree_hook(self):
        for name in GATES:
            with self.subTest(name):
                outside = self.folder() / "kept.json"
                linked = self.linked_worktree(self.project())
                done, _ = self.commit(linked, gate(name, "--update", baseline=outside))
                self.assert_nothing_new(done)
                self.assertTrue(outside.is_file())

    def test_a_baseline_main_holds_is_not_recreated_from_a_linked_worktree_hook(self):
        for name in GATES:
            with self.subTest(name):
                linked = self.linked_worktree(self.project())
                stored = linked / GATES[name][1]
                stored.unlink()
                done, _ = self.commit(linked, gate(name, "--update"))
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("main", done.stdout + done.stderr)
                self.assertFalse(stored.exists())

    def root_found(self, start, cwd, **exported):
        before = os.getcwd()
        os.chdir(cwd)
        try:
            with mock.patch.dict(os.environ, clean_environment(**exported), clear=True):
                return project_files.top_of(start)
        finally:
            os.chdir(before)

    def test_the_root_of_a_folder_in_the_tree_is_found_without_the_exported_git_dir(self):
        root = self.project()
        self.assertEqual(self.root_found(root / "pkg", root, GIT_DIR=str(root / ".git")), root)

    def test_the_working_folders_tree_is_the_root_of_a_folder_inside_it(self):
        root, git_dir = self.detached_tree()
        self.assertEqual(self.root_found(root / "pkg", root, GIT_DIR=str(git_dir)), root)

    def test_the_working_folders_tree_is_not_the_root_of_a_folder_outside_it(self):
        root, git_dir = self.detached_tree()
        self.assertIsNone(self.root_found(self.folder(), root, GIT_DIR=str(git_dir)))

    def test_a_tree_with_no_dot_git_inside_another_repository_keeps_its_own_root(self):
        root, git_dir = self.detached_tree()
        git(root.parent, "init", "-q", ".")
        self.assertEqual(self.root_found(root / "pkg", root, GIT_DIR=str(git_dir)), root)
        for name in GATES:
            with self.subTest(name):
                self.assert_nothing_new(run(gate(name), root, GIT_DIR=str(git_dir)))

    def test_a_repository_nested_in_the_one_git_dir_names_keeps_its_own_root(self):
        root = self.project()
        nested = root / "nested"
        nested.mkdir()
        git(nested, "init", "-q", ".")
        self.assertEqual(self.root_found(nested, root, GIT_DIR=str(root / ".git")), nested)

    def test_a_subfolder_of_a_repository_nested_in_the_one_git_dir_names_finds_that_repository(self):
        root = self.project()
        nested = root / "nested"
        (nested / "pkg").mkdir(parents=True)
        git(nested, "init", "-q", ".")
        found = self.root_found(nested / "pkg", nested / "pkg", GIT_DIR=str(root / ".git"))
        self.assertEqual(found, nested)

    def test_with_core_worktree_set_a_run_from_outside_the_tree_finds_that_tree(self):
        root, git_dir = self.detached_tree()
        git(root, f"--git-dir={git_dir}", "config", "core.worktree", str(root))
        other = self.project()
        for cwd in (self.folder(), other):
            with self.subTest(cwd):
                self.assertEqual(self.root_found(None, cwd, GIT_DIR=str(git_dir)), root)

    def test_a_git_directory_named_dot_git_kept_elsewhere_does_not_hand_the_tree_to_an_outer_repository(self):
        root, git_dir = self.detached_tree()
        kept = self.folder() / ".git"
        git_dir.rename(kept)
        git(root.parent, "init", "-q", ".")
        for configured in (False, True):
            if configured:
                git(root, f"--git-dir={kept}", "config", "core.worktree", str(root))
            for start in (None, root / "pkg"):
                with self.subTest(configured=configured, start=start):
                    self.assertEqual(self.root_found(start, root, GIT_DIR=str(kept)), root)


if __name__ == "__main__":
    unittest.main()
