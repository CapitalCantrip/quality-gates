import ast
import builtins
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from doc_pages import FRONT_AND_PAGES
from quality_gates import agent_docs, languages, setup_choices, skills_sync, status, tolerated
from quality_gates import project_files as pf
from quality_gates.errors import ToolError
from quality_gates.manifest import BrokenFileError


def git_repo(folder):
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return Path(folder).resolve()


class ProjectFiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.claude = self.root / ".claude"
        self.hooks = self.root / "shipped-hooks"
        self.hooks.mkdir()
        (self.hooks / "stage_guard.py").write_text("guard v1\n")
        (self.hooks / "no_background.py").write_text("refuse v1\n")

    def differences(self):
        return pf.differences(self.claude, self.root, self.hooks)

    def sync(self):
        pf.sync(self.claude, self.root, self.hooks)

    def settings(self):
        return json.loads((self.claude / "settings.json").read_text())

    def test_a_bare_project_lacks_the_guard_both_registrations_and_the_asking_line(self):
        self.assertEqual(self.differences(), [
            "hooks/no_background.py: missing",
            "hooks/stage_guard.py: missing",
            "settings.json: the stage guard is not registered as a PreToolUse hook",
            "settings.json: the label guard is not registered as a PreToolUse hook",
            "CLAUDE.md: the asking-rule line is missing or out of date",
        ])

    def test_after_a_sync_nothing_differs(self):
        self.sync()
        self.assertEqual(self.differences(), [])

    def test_a_second_sync_changes_nothing(self):
        self.sync()
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.sync()
        after = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_the_copied_guard_is_executable(self):
        self.sync()
        self.assertTrue((self.claude / "hooks" / "stage_guard.py").stat().st_mode & 0o100)

    def test_the_copied_no_background_hook_is_executable_and_an_edit_to_it_differs_until_a_sync(self):
        self.sync()
        copy = self.claude / "hooks" / "no_background.py"
        self.assertTrue(copy.stat().st_mode & 0o100)
        copy.write_text("weakened\n")
        self.assertEqual(self.differences(), ["hooks/no_background.py: differs"])
        self.sync()
        self.assertEqual(copy.read_text(), "refuse v1\n")

    def test_an_edited_guard_differs_and_a_sync_restores_it(self):
        self.sync()
        (self.claude / "hooks" / "stage_guard.py").write_text("weakened\n")
        self.assertEqual(self.differences(), ["hooks/stage_guard.py: differs"])
        self.sync()
        self.assertEqual((self.claude / "hooks" / "stage_guard.py").read_text(), "guard v1\n")

    def test_registration_keeps_the_projects_other_settings_and_hooks(self):
        self.claude.mkdir()
        existing = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "lint"}]}],
                                            "SessionStart": [{"hooks": [{"type": "command", "command": "setup"}]}]}}
        (self.claude / "settings.json").write_text(json.dumps(existing))
        self.sync()
        settings = self.settings()
        self.assertEqual(settings["model"], "x")
        self.assertEqual(settings["hooks"]["SessionStart"], existing["hooks"]["SessionStart"])
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "lint")
        self.assertEqual(settings["hooks"]["PreToolUse"][1:], [{
            "matcher": "Bash",
            "hooks": [{"type": "command", "command": f'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/{name}"'}],
        } for name in ("stage_guard.py", "label_guard.py")])

    def test_a_guard_registered_by_hand_is_not_registered_twice(self):
        self.claude.mkdir()
        mine = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"command": "python3 .claude/hooks/stage_guard.py"}, {"command": "python3 .claude/hooks/label_guard.py"}]}]}}
        (self.claude / "settings.json").write_text(json.dumps(mine))
        self.sync()
        self.assertEqual(self.settings(), mine)

    def test_a_project_that_registers_only_the_stage_guard_lacks_the_label_guard_until_a_sync_adds_it_after_its_own_hooks(self):
        self.sync()
        settings = self.settings()
        stage_guard = settings["hooks"]["PreToolUse"][0]
        own = {"matcher": "Bash", "hooks": [{"type": "command", "command": "lint"}]}
        settings["hooks"]["PreToolUse"] = [stage_guard, own]
        (self.claude / "settings.json").write_text(json.dumps(settings))
        self.assertEqual(self.differences(), ["settings.json: the label guard is not registered as a PreToolUse hook"])
        self.sync()
        self.assertEqual(self.differences(), [])
        self.assertEqual(self.settings()["hooks"]["PreToolUse"][:2], [stage_guard, own])
        self.assertIn("label_guard.py", self.settings()["hooks"]["PreToolUse"][2]["hooks"][0]["command"])

    def registered(self, command):
        settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]}}
        return pf.LABEL_GUARD not in pf.unregistered_guards(settings)

    def test_a_guard_named_in_a_file_name_an_argument_or_a_comment_is_not_registered(self):
        for command in ("python3 tools/pr_label_guard.py", "python3 .claude/hooks/my_label_guard.py",
                        "python3 tools/label_guard.py", "echo .claude/hooks/label_guard.py",
                        "python3 lint.py .claude/hooks/label_guard.py", "true # python3 .claude/hooks/label_guard.py"):
            with self.subTest(command):
                self.assertFalse(self.registered(command))

    def test_a_guard_run_as_the_command_or_by_python_is_registered(self):
        for command in (pf.GUARD_COMMAND.format(pf.LABEL_GUARD), "python3 .claude/hooks/label_guard.py",
                        "/usr/bin/python3 -B .claude/hooks/label_guard.py", '"$CLAUDE_PROJECT_DIR"/.claude/hooks/label_guard.py',
                        'cd "$CLAUDE_PROJECT_DIR" && python3 .claude/hooks/label_guard.py',
                        "PYTHONUTF8=1 python3 .claude/hooks/label_guard.py", "python3 -X utf8 .claude/hooks/label_guard.py",
                        "/usr/bin/env python3 .claude/hooks/label_guard.py", "exec python3 .claude/hooks/label_guard.py",
                        "uv run python .claude/hooks/label_guard.py", "uv run .claude/hooks/label_guard.py"):
            with self.subTest(command):
                self.assertTrue(self.registered(command))

    def test_invalid_settings_json_is_reported_and_left_untouched(self):
        self.claude.mkdir()
        (self.claude / "settings.json").write_text("{not json")
        with self.assertRaises(pf.SettingsError):
            self.sync()
        self.assertEqual((self.claude / "settings.json").read_text(), "{not json")

    def test_settings_that_are_not_an_object_are_reported(self):
        self.claude.mkdir()
        (self.claude / "settings.json").write_text("[]")
        with self.assertRaises(pf.SettingsError):
            self.differences()

    def test_the_asking_line_is_appended_to_an_existing_claude_md(self):
        (self.root / "CLAUDE.md").write_text("# Project\n\nRules.\n")
        self.sync()
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "# Project\n\nRules.\n\n" + pf.ASKING_LINE + "\n")

    def test_an_older_wording_of_the_asking_line_is_replaced_in_place(self):
        (self.root / "CLAUDE.md").write_text("# P\n\n**Asking the builder:** old words.\n\n## More\n")
        self.sync()
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "# P\n\n" + pf.ASKING_LINE + "\n\n## More\n")

    def test_agents_md_is_used_when_there_is_no_claude_md(self):
        (self.root / "AGENTS.md").write_text("# Agents\n")
        self.sync()
        self.assertIn(pf.ASKING_LINE, (self.root / "AGENTS.md").read_text())
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_claude_md_is_created_when_the_project_has_neither_file(self):
        self.sync()
        self.assertEqual((self.root / "CLAUDE.md").read_text(), pf.ASKING_LINE + "\n")


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "src/quality_gates/skills"
DOCUMENTS = [*FRONT_AND_PAGES, *sorted((ROOT / "docs/adr").glob("*.md")), *sorted(SKILLS.rglob("*.md"))]
TYPESCRIPT_SUFFIXES = languages.LANGUAGES["typescript"].suffixes


def paragraphs(text):
    return [paragraph for paragraph in re.split(r"\n\s*\n", text) if paragraph.strip()]


def suffixes_named(paragraph):
    return {suffix for suffix in TYPESCRIPT_SUFFIXES if f"`{suffix}`" in paragraph}


class DocumentedSuffixes(unittest.TestCase):
    def test_a_paragraph_naming_two_or_more_typescript_suffixes_names_all_of_them(self):
        partial = [
            f"{path.relative_to(ROOT)}: {' '.join(paragraph.split())[:70]}"
            for path in DOCUMENTS
            for paragraph in paragraphs(path.read_text(encoding="utf-8"))
            if 2 <= len(suffixes_named(paragraph)) < len(TYPESCRIPT_SUFFIXES)
        ]
        self.assertEqual(partial, [])

    def test_the_crap_and_cc_python_skills_link_the_naming_rule_instead_of_restating_its_names(self):
        for skill in ("crap", "cc-python"):
            with self.subTest(skill):
                text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn("](references/function-names.md)", text)
                for restated in ("K.Inner.deep", "outer.inner"):
                    self.assertNotIn(restated, text)


PACKAGE = ROOT / "src/quality_gates"
PROJECT_MODULE = "project_files"
OS_LOOKUPS = {"os.walk", "os.scandir", "os.listdir", "os.getcwd"}
CWD_LOOKUP = "Path.cwd"
PATH_CALLS = {"glob", "rglob", "iterdir"}
GIT_LOOKUPS = ("rev-parse", "ls-files", "--show-toplevel")
ALLOWED = {
    ("references.read_rules", "glob"): "reads the package's own decision pages",
    ("references.archived", "glob"): "reads the package's own archived ADRs",
    ("references.skill_documents", "rglob"): "reads the package's own skills",
    ("references.write", "iterdir"): "tidies the package's own skill references",
    ("references.strays", "glob"): "reads the package's own skill references",
    ("skills_sync.skill_names", "iterdir"): "lists the shipped skills",
    ("quality_check.display_path", CWD_LOOKUP): "shows a path relative to where the command ran, not a root",
    ("stage_guard.main", "os.getcwd"): "the shipped hook runs alone in a project and cannot import the package",
}


def git_lookup(node):
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return None
    return next((word for word in GIT_LOOKUPS if word in node.value), None)


def import_names(node):
    if isinstance(node, ast.ImportFrom) and node.module:
        return {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
    if isinstance(node, ast.Import):
        return {alias.asname: alias.name for alias in node.names if alias.asname}
    return {}


def imported_as(tree):
    return {name: full for node in ast.walk(tree) for name, full in import_names(node).items()}


def dotted_name(func):
    parts = []
    while isinstance(func, ast.Attribute):
        parts.insert(0, func.attr)
        func = func.value
    return ".".join([func.id, *parts]) if isinstance(func, ast.Name) else ""


def resolved(name, imports):
    head, dot, rest = name.partition(".")
    return imports.get(head, head) + dot + rest


def call_lookup(node, imports):
    if not isinstance(node, ast.Call):
        return None
    name = resolved(dotted_name(node.func), imports)
    if name in OS_LOOKUPS:
        return name
    if name.split(".")[-2:] == CWD_LOOKUP.split("."):
        return CWD_LOOKUP
    method = getattr(node.func, "attr", None)
    return method if method in PATH_CALLS else None


def lookups_in(tree):
    imports = imported_as(tree)
    for name, top in places(tree):
        for node in ast.walk(top):
            label = git_lookup(node) or call_lookup(node, imports)
            if label:
                yield name, node.lineno, label


def places(tree):
    for node in tree.body:
        name = node.name if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else "<module>"
        yield name, node


def root_lookups_and_walks(module_paths):
    found = {}
    for path in module_paths:
        for name, line, label in lookups_in(ast.parse(path.read_text(encoding="utf-8"))):
            found.setdefault((f"{path.stem}.{name}", label), line)
    return found


def package_modules():
    return sorted(PACKAGE.rglob("*.py"))


class ProjectModuleOwnsTheRootAndTheWalks(unittest.TestCase):
    def test_outside_the_project_module_no_code_asks_git_for_the_root_lists_tracked_files_or_walks_the_project(self):
        outside = [path for path in package_modules() if path.stem != PROJECT_MODULE]
        found = root_lookups_and_walks(outside)
        self.assertEqual({where: line for where, line in found.items() if where not in ALLOWED}, {})

    def test_the_check_recognises_every_kind_of_root_lookup_and_walk(self):
        sources = [
            'run(["git", "rev-parse", "--show-toplevel"])',
            'run(["git", "ls-files", "*.py"])',
            "os.walk(root)",
            "os.listdir(root)",
            "os.getcwd()",
            "Path.cwd()",
            "root.rglob('*')",
            "root.glob('*.py')",
            "root.iterdir()",
            "pathlib.Path.cwd()",
            "from os import walk\nwalk(root)",
            "from os import listdir as ls\nls(root)",
            "import os as o\no.scandir(root)",
            "from pathlib import Path as P\nP.cwd()",
        ]
        for source in sources:
            with self.subTest(source):
                self.assertTrue(any(lookups_in(ast.parse(source))))

    def test_the_check_ignores_walking_a_syntax_tree(self):
        for source in ("ast.walk(tree)", "from ast import walk\nwalk(tree)"):
            with self.subTest(source):
                self.assertFalse(any(lookups_in(ast.parse(source))))

    def test_an_allowed_place_is_allowed_only_the_lookup_it_lists(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "references.py"
            path.write_text("import os\n\ndef read_rules(adr_dir):\n    return adr_dir.glob('ADR-*.md'), os.walk(adr_dir)\n",
                            encoding="utf-8")
            found = root_lookups_and_walks([path])
        self.assertEqual({where for where in found if where not in ALLOWED}, {("references.read_rules", "os.walk")})

    def test_every_allowed_place_still_looks_up_or_walks_so_the_list_holds_no_dead_entry(self):
        self.assertEqual(set(ALLOWED) - set(root_lookups_and_walks(package_modules())), set())


KEPT_NAMES = {
    "CLAUDE.md", "AGENTS.md", "agents", "pull_request_template.md", ".github", "workflows",
    ".githooks", "pre-commit", ".claude", "settings.json", "comment-debt.json",
    "quality-gates.json", "cc-baseline.json", "crap-baseline.json", "silencer-baseline.json",
}


def names_kept_file(node):
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return False
    text = node.value
    return not any(c.isspace() for c in text) and bool(KEPT_NAMES & set(text.split("/")))


def kept_file_names(module_paths):
    found = {}
    for path in module_paths:
        for name, top in places(ast.parse(path.read_text(encoding="utf-8"))):
            for node in ast.walk(top):
                if names_kept_file(node):
                    found.setdefault(f"{path.stem}.{name}", node.lineno)
    return found


class ProjectModuleOwnsTheKeptFiles(unittest.TestCase):
    def test_outside_the_project_module_no_code_names_a_file_quality_gates_keeps_in_a_project(self):
        outside = [path for path in package_modules() if path.stem != PROJECT_MODULE]
        self.assertEqual(kept_file_names(outside), {})

    def test_the_check_recognises_every_kept_file_however_its_path_is_spelled(self):
        sources = [
            'root / "CLAUDE.md"',
            'root / "AGENTS.md"',
            'Path("docs") / "agents"',
            '"docs/agents/domain.md"',
            'Path(".github") / "pull_request_template.md"',
            'root / ".github" / "workflows"',
            '".githooks/pre-commit"',
            'root / ".claude"',
            'claude_dir / "settings.json"',
            'Path(".claude") / "skills"',
            'root / "comment-debt.json"',
            '"silencer-baseline.json"',
        ]
        for source in sources:
            with self.subTest(source):
                self.assertTrue(any(names_kept_file(node) for node in ast.walk(ast.parse(source))))

    def test_the_silencer_baseline_has_its_fixed_name_at_the_root(self):
        root = Path(tempfile.mkdtemp())
        self.assertEqual(pf.silencer_baseline(root), root / "silencer-baseline.json")

    def test_the_project_module_names_every_baseline_the_tolerated_list_adds_up(self):
        root = Path(tempfile.mkdtemp())
        names = ["cc-baseline.json", "crap-baseline.json", "comment-debt.json", "silencer-baseline.json"]
        self.assertEqual(pf.baseline_files(root), [root / name for name in names])

    def test_the_check_ignores_prose_that_mentions_a_kept_file(self):
        prose = '"Add the asking-rule line to CLAUDE.md. See `docs/agents/domain.md`."'
        self.assertFalse(any(names_kept_file(node) for node in ast.walk(ast.parse(prose))))


OPENS_ALLOWED = {
    "skills_sync.sync": "copies the shipped skills into the project's skills folder",
    "skills_sync.skill_differences": "compares the skill copies with the shipped skills",
}


COMPREHENSION_FRAMES = {"<listcomp>", "<setcomp>", "<dictcomp>", "<genexpr>"}


def package_caller():
    frame = sys._getframe(2)
    while frame is not None:
        path, name = Path(frame.f_code.co_filename), frame.f_code.co_name
        if PACKAGE in path.parents and name not in COMPREHENSION_FRAMES:
            return f"{path.stem}.{name}"
        frame = frame.f_back
    return None


@contextlib.contextmanager
def opens_inside(root):
    found = {}
    original = builtins.open

    def recording_open(file, *args, **kwargs):
        if isinstance(file, (str, os.PathLike)) and root in Path(os.path.abspath(file)).parents:
            found.setdefault(package_caller(), Path(file).relative_to(root).as_posix())
        return original(file, *args, **kwargs)

    with mock.patch("builtins.open", recording_open), mock.patch("io.open", recording_open):
        yield found


class ProjectModuleReadsAndWritesTheKeptFiles(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())
        (self.root / ".github" / "workflows").mkdir(parents=True)
        (self.root / ".github" / "workflows" / "ci.yml").write_text("run: crap --lang python\n")
        (self.root / ".githooks").mkdir()
        (self.root / ".githooks" / "pre-commit").write_text("comment-debt\n")
        (self.root / "pyproject.toml").write_text("[project]\n")
        (self.root / "a.py").write_text("x = 1\n")

    def run_commands(self):
        with contextlib.redirect_stdout(io.StringIO()):
            for command in (
                lambda: agent_docs.main(["--tracker", "github", "--root", str(self.root)]),
                lambda: skills_sync.main(["--dest", str(self.root / ".claude" / "skills")]),
                lambda: skills_sync.main(["--check", "--dest", str(self.root / ".claude" / "skills")]),
            ):
                with self.assertRaises(SystemExit):
                    command()
            status.main([], root=self.root)

    def test_outside_the_project_module_qg_agent_docs_qg_skills_and_qg_status_open_no_file_in_the_project(self):
        with opens_inside(self.root) as found:
            self.run_commands()
        self.assertEqual({caller: path for caller, path in found.items() if caller.split(".")[0] != PROJECT_MODULE and caller not in OPENS_ALLOWED}, {})

    def test_the_commands_do_open_the_kept_files_so_the_recording_sees_them(self):
        with opens_inside(self.root) as found:
            self.run_commands()
        self.assertTrue(any(caller.startswith(PROJECT_MODULE + ".") for caller in found))

    def test_every_allowed_opener_still_opens_a_file_in_the_project_so_the_list_holds_no_dead_entry(self):
        with opens_inside(self.root) as found:
            self.run_commands()
        self.assertEqual(set(OPENS_ALLOWED) - set(found), set())


RATCHET_MODULE = "ratchet"
RATCHET_CATCH = "ratchet.attempt"
COULD_NOT_RUN = "ToolError"
CATCHES_ALLOWED = {
    "project_files.root_of_scanned": "falls back to the root of the folder the command ran in",
    "project_files.read_or_problem": "names an agent or skill file it cannot reach in the same refusal as the other paths",
    "setup_choices.main": "a non-gate command that reports its own setup errors",
    "skills_sync.main": "a non-gate command that reports its own setup errors",
    "agent_docs.main": "a non-gate command that reports its own setup errors",
    "status.main": "qg status reports, it does not gate",
    "status.hook_status": "qg status shows a hook it cannot reach as unknown and reports the rest",
    "status.claude_md_line_status": "qg status shows an instruction file it cannot reach as unknown and reports the rest",
    "tolerated.main": "qg tolerated checks the tolerated list, not code, and reports its own errors",
}
CATCH_EVERY_ERROR = {"Exception", "BaseException"}
SUPPRESS = "suppress"
GATE_MODULES = ("comment_debt", "quality_check", "crap")
RATCHET_PATH = "quality_gates.ratchet"
GATE_INTERFACE = {"Finding", "Location", "Asked", "Wording", "Result", "enforce", "run_gate", "silencer_asked", "readable", "add_rerecord"}
BASELINE_FORMAT = "json"


def last_names(node):
    members = node.elts if isinstance(node, ast.Tuple) else [node]
    return {dotted_name(member).split(".")[-1] for member in members} - {""}


def assigned_alias(node):
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id, last_names(node.value)
    return None


def type_parents(tree):
    parents = {node.name: {dotted_name(base).split(".")[-1] for base in node.bases}
               for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    for alias in filter(None, map(assigned_alias, ast.walk(tree))):
        parents.setdefault(alias[0], set()).update(alias[1])
    return parents


def could_not_run_types(trees):
    bases = {name: found for tree in trees for name, found in type_parents(tree).items()}
    named = {COULD_NOT_RUN}
    grown = True
    while grown:
        more = {name for name, found in bases.items() if found & named} - named
        named |= more
        grown = bool(more)
    return named


def named_errors(nodes, imports):
    members = [member for node in nodes for member in (node.elts if isinstance(node, ast.Tuple) else [node])]
    return {resolved(dotted_name(member), imports).split(".")[-1] for member in members}


def caught_errors(node, imports):
    if isinstance(node, ast.ExceptHandler):
        return CATCH_EVERY_ERROR if node.type is None else named_errors([node.type], imports)
    if isinstance(node, ast.Call) and resolved(dotted_name(node.func), imports).split(".")[-1] == SUPPRESS:
        return named_errors(node.args, imports)
    return set()


def catches_in(tree, named):
    imports = imported_as(tree)
    for name, top in places(tree):
        for node in ast.walk(top):
            if caught_errors(node, imports) & (named | CATCH_EVERY_ERROR):
                yield name, node.lineno


def could_not_run_catches(module_paths, named):
    found = {}
    for path in module_paths:
        for name, line in catches_in(ast.parse(path.read_text(encoding="utf-8")), named):
            found.setdefault(f"{path.stem}.{name}", line)
    return found


def package_trees():
    return [ast.parse(path.read_text(encoding="utf-8")) for path in package_modules()]


class TheRatchetAloneTurnsCouldNotRunIntoDidNotRun(unittest.TestCase):
    def test_outside_the_ratchet_no_module_catches_the_could_not_run_error_or_a_subclass(self):
        outside = [path for path in package_modules() if path.stem != RATCHET_MODULE]
        found = could_not_run_catches(outside, could_not_run_types(package_trees()))
        self.assertEqual({where: line for where, line in found.items() if where not in CATCHES_ALLOWED}, {})

    def test_inside_the_ratchet_only_attempt_catches_the_could_not_run_error(self):
        inside = [PACKAGE / f"{RATCHET_MODULE}.py"]
        found = could_not_run_catches(inside, could_not_run_types(package_trees()))
        self.assertEqual(set(found), {RATCHET_CATCH})

    def test_the_check_knows_every_subclass_of_the_could_not_run_error(self):
        self.assertIn("Untagged", could_not_run_types(package_trees()))

    def test_the_check_recognises_every_way_of_naming_the_caught_error(self):
        sources = [
            "try:\n    f()\nexcept ToolError:\n    pass\n",
            "try:\n    f()\nexcept errors.ToolError as e:\n    pass\n",
            "try:\n    f()\nexcept (OSError, Untagged):\n    pass\n",
            "def g():\n    try:\n        f()\n    except Untagged:\n        pass\n",
            "from quality_gates.errors import ToolError as CouldNotRun\ntry:\n    f()\nexcept CouldNotRun:\n    pass\n",
            "import contextlib\nwith contextlib.suppress(ToolError):\n    f()\n",
            "from contextlib import suppress\nwith suppress(OSError, Untagged):\n    f()\n",
        ]
        for source in sources:
            with self.subTest(source):
                self.assertTrue(any(catches_in(ast.parse(source), {COULD_NOT_RUN, "Untagged"})))

    def test_the_check_counts_a_catch_of_every_error_as_a_catch_of_the_could_not_run_error(self):
        sources = [
            "try:\n    f()\nexcept:\n    pass\n",
            "try:\n    f()\nexcept Exception:\n    pass\n",
            "try:\n    f()\nexcept (OSError, BaseException):\n    pass\n",
            "import contextlib\nwith contextlib.suppress(Exception):\n    f()\n",
        ]
        for source in sources:
            with self.subTest(source):
                self.assertTrue(any(catches_in(ast.parse(source), {COULD_NOT_RUN})))

    def test_the_check_knows_a_name_given_to_the_could_not_run_error_by_assignment(self):
        trees = [ast.parse("CouldNotRun = ToolError\nEXPECTED = (OSError, CouldNotRun)\n")]
        self.assertTrue({"CouldNotRun", "EXPECTED"} <= could_not_run_types(trees))

    def test_the_check_ignores_catching_other_errors(self):
        source = (
            "import contextlib\ntry:\n    f()\nexcept (OSError, ValueError):\n    pass\n"
            "with contextlib.suppress(KeyError):\n    f()\n"
        )
        self.assertFalse(any(catches_in(ast.parse(source), {COULD_NOT_RUN})))

    def test_every_allowed_catch_still_catches_so_the_list_holds_no_dead_entry(self):
        found = could_not_run_catches(package_modules(), could_not_run_types(package_trees()))
        self.assertEqual(set(CATCHES_ALLOWED) - set(found), set())


def imports_baseline_format(node):
    if isinstance(node, ast.Import):
        return any(alias.name == BASELINE_FORMAT for alias in node.names)
    return isinstance(node, ast.ImportFrom) and node.module == BASELINE_FORMAT


def ratchet_names(node, imports):
    if isinstance(node, ast.ImportFrom) and node.module == RATCHET_PATH:
        return [f"{RATCHET_PATH}.{alias.name}" for alias in node.names]
    if isinstance(node, (ast.Name, ast.Attribute)):
        return [resolved(dotted_name(node), imports)]
    return []


def ratchet_parts(tree):
    imports = imported_as(tree)
    prefix = RATCHET_PATH + "."
    for node in ast.walk(tree):
        for name in ratchet_names(node, imports):
            if name.startswith(prefix):
                yield node.lineno, name[len(prefix):].split(".")[0]


def ratchet_bypasses(tree):
    for node in ast.walk(tree):
        if imports_baseline_format(node):
            yield node.lineno, BASELINE_FORMAT
    for line, part in ratchet_parts(tree):
        if part not in GATE_INTERFACE:
            yield line, f"ratchet.{part}"


def gate_tree(module):
    return ast.parse((PACKAGE / f"{module}.py").read_text(encoding="utf-8"))


class GatesReachTheRatchetOnlyThroughEnforce(unittest.TestCase):
    def test_no_gate_imports_json_or_uses_any_part_of_the_ratchet_outside_its_gate_interface(self):
        for module in GATE_MODULES:
            with self.subTest(module):
                self.assertEqual(list(ratchet_bypasses(gate_tree(module))), [])

    def test_every_part_of_the_gate_interface_is_used_by_a_gate_so_the_list_holds_no_dead_entry(self):
        used = {part for module in GATE_MODULES for _, part in ratchet_parts(gate_tree(module))}
        self.assertEqual(GATE_INTERFACE - used, set())

    def test_the_check_recognises_every_way_of_bypassing_enforce(self):
        sources = [
            "import json",
            "import json as j",
            "from json import loads",
            "from quality_gates import ratchet\nratchet.judge(found, {})",
            "from quality_gates import ratchet\nratchet.settle(find, file, False)",
            "from quality_gates import ratchet as r\nr.write(file, {})",
            "from quality_gates.ratchet import judge\njudge(found, {})",
            "from quality_gates import ratchet\nkeep = ratchet.write",
            "from quality_gates import ratchet\nratchet.read_baseline(file)",
            "from quality_gates import ratchet\nif result.having(ratchet.Outcome.FAILED):\n    pass",
            "import quality_gates.ratchet\nquality_gates.ratchet.stored_baseline(file, False)",
            "from quality_gates.ratchet import *",
            "from quality_gates.ratchet import Asked, attempt",
        ]
        for source in sources:
            with self.subTest(source):
                self.assertTrue(any(ratchet_bypasses(ast.parse(source))))

    def test_the_check_ignores_going_through_enforce_and_run_gate(self):
        source = (
            "from quality_gates import ratchet\nfrom quality_gates.ratchet import Result\n"
            "ratchet.enforce(find, ratchet.Asked(), out)\nratchet.run_gate(gate, argv, root, tag)\n"
            "ratchet.Finding(ratchet.Location(file), 1, kind, shown)\nratchet.Wording\n"
        )
        self.assertFalse(any(ratchet_bypasses(ast.parse(source))))


CONVENTIONS_DOC = ROOT / "docs" / "recognised-conventions.md"


def recorded_convention_ids():
    return re.findall(r"^\*\*Id\.\*\* `([a-z0-9-]+)`\.$", CONVENTIONS_DOC.read_text(encoding="utf-8"), re.MULTILINE)


class ChoiceFile(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())

    def write(self, data):
        (self.root / pf.CHOICE_FILE).write_text(json.dumps(data), encoding="utf-8")

    def valid(self, **changes):
        data = {"format_version": 1, "languages": ["python"], "exclude": ["tests/fixtures/"],
                "components": {"chosen": ["crap"], "declined": ["design-helpers"]}, "commit_time_limit_seconds": 2,
                "settings": {"no-comments": {"exclude": ["gen/"], "conventions": []}}}
        data.update(changes)
        return data

    def broken(self, data):
        self.write(data)
        with self.assertRaises(BrokenFileError) as raised:
            pf.read_choice(self.root)
        return str(raised.exception)

    def test_a_project_without_a_choice_file_has_no_choice(self):
        self.assertIsNone(pf.read_choice(self.root))

    def test_a_choice_file_is_read_into_its_record(self):
        self.write(self.valid())
        self.assertEqual(pf.read_choice(self.root), pf.Choice(
            languages=("python",), chosen=("crap",), declined=("design-helpers",), exclude=("tests/fixtures/",),
            commit_time_limit_seconds=2, comment_gate_exclude=("gen/",), conventions=()))

    def test_a_written_choice_reads_back_the_same_and_ends_in_a_newline(self):
        choice = pf.Choice(languages=("python", "shell"), chosen=("crap",), exclude=("tests/fixtures/",),
                           comment_gate_exclude=("gen/",), conventions=("rust-safety",))
        pf.write_kept(self.root, pf.CHOICE_FILE, pf.choice_text(choice))
        self.assertEqual(pf.read_choice(self.root), choice)
        self.assertTrue((self.root / pf.CHOICE_FILE).read_text(encoding="utf-8").endswith("}\n"))

    def test_a_new_choice_defaults_to_a_two_second_commit_limit_and_empty_comment_gate_settings(self):
        choice = pf.Choice(languages=("python",))
        self.assertEqual((choice.commit_time_limit_seconds, choice.comment_gate_exclude, choice.conventions), (2, (), ()))
        self.assertEqual(json.loads(pf.choice_text(choice))["settings"], {"no-comments": {"exclude": [], "conventions": []}})

    def test_a_language_the_registry_does_not_know_is_refused(self):
        self.assertIn("unknown language 'cobol'", self.broken(self.valid(languages=["python", "cobol"])))

    def test_rust_and_shell_can_be_recorded(self):
        self.write(self.valid(languages=["rust", "shell"]))
        self.assertEqual(pf.read_choice(self.root).languages, ("rust", "shell"))

    def test_a_convention_id_the_conventions_page_does_not_record_is_refused(self):
        settings = {"no-comments": {"exclude": [], "conventions": ["todo-markers"]}}
        self.assertIn("unknown convention 'todo-markers'", self.broken(self.valid(settings=settings)))

    def test_the_conventions_a_choice_file_accepts_are_exactly_those_the_conventions_page_records(self):
        self.assertEqual(sorted(pf.RECOGNISED_CONVENTIONS), sorted(recorded_convention_ids()))
        self.assertIn("rust-safety", pf.RECOGNISED_CONVENTIONS)

    def test_an_exclude_entry_not_written_from_the_repo_root_is_refused_by_name(self):
        for entry in ("./tests/fixtures/", "/tests/fixtures", "../shared", "tests/../gen", "tests//fixtures", "", "/"):
            with self.subTest(entry=entry):
                found = self.broken(self.valid(exclude=[entry]))
                self.assertIn(f"exclude entry '{entry}'", found)
                self.assertIn("from the repo root", found)

    def test_an_exclude_entry_from_the_repo_root_is_read_with_or_without_its_trailing_slash(self):
        self.write(self.valid(exclude=["tests/fixtures/", "gen", "a/b.py"]))
        self.assertEqual(pf.read_choice(self.root).exclude, ("tests/fixtures/", "gen", "a/b.py"))

    def test_a_missing_field_is_named(self):
        data = self.valid()
        del data["languages"]
        self.assertIn("missing field 'languages'", self.broken(data))

    def test_a_format_version_this_release_cannot_read_is_refused(self):
        self.assertIn("format_version", self.broken(self.valid(format_version=2)))

    def test_a_component_both_chosen_and_declined_is_refused(self):
        components = {"chosen": ["crap"], "declined": ["crap"]}
        self.assertIn("'crap' is both chosen and declined", self.broken(self.valid(components=components)))

    def test_a_commit_time_limit_that_is_not_a_positive_number_is_refused(self):
        for limit in (0, -1, "2", True):
            with self.subTest(limit):
                self.assertIn("commit_time_limit_seconds", self.broken(self.valid(commit_time_limit_seconds=limit)))

    def test_settings_for_a_component_that_has_none_are_refused(self):
        self.assertIn("unknown settings 'crap'", self.broken(self.valid(settings={"crap": {}})))

    def test_a_file_that_is_not_json_names_the_file(self):
        (self.root / pf.CHOICE_FILE).write_text("{", encoding="utf-8")
        with self.assertRaises(BrokenFileError) as raised:
            pf.read_choice(self.root)
        self.assertIn(pf.CHOICE_FILE, str(raised.exception))


class PlannedChanges(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())
        self.change = pf.PlannedChange(pf.CHOICE_FILE, pf.choice_text(pf.Choice(languages=("python",))))

    def test_a_planned_file_that_does_not_exist_will_be_created(self):
        self.assertEqual(pf.planned_state(self.root, self.change), "will be created")

    def test_a_planned_file_with_other_text_will_change(self):
        pf.write_kept(self.root, pf.CHOICE_FILE, "{}\n")
        self.assertEqual(pf.planned_state(self.root, self.change), "will change")

    def test_a_planned_file_with_the_same_text_is_unchanged(self):
        pf.write_kept(self.root, pf.CHOICE_FILE, self.change.text)
        self.assertEqual(pf.planned_state(self.root, self.change), "unchanged")

    def test_applying_writes_each_changed_file_and_leaves_the_others_untouched(self):
        pf.write_kept(self.root, "kept.txt", "same")
        before = (self.root / "kept.txt").stat().st_mtime_ns
        written = pf.apply_planned(self.root, [self.change, pf.PlannedChange("kept.txt", "same")])
        self.assertEqual(written, [pf.CHOICE_FILE])
        self.assertEqual(pf.read_kept(self.root, pf.CHOICE_FILE), self.change.text)
        self.assertEqual((self.root / "kept.txt").stat().st_mtime_ns, before)


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True,
                   capture_output=True)


def committed(root, name, data, branch="main"):
    git(root, "checkout", "-q", "-B", branch)
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(data)
    git(root, "add", "--", name)
    git(root, "commit", "-q", "-m", "add")


class MainsCopyOfAFile(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())

    def test_a_file_committed_on_main_is_read_as_the_bytes_main_holds_even_after_the_tree_changes(self):
        committed(self.root, "cc-baseline.json", b'{"a.py::old": 11}\n\xff')
        (self.root / "cc-baseline.json").unlink()
        self.assertEqual(pf.main_copy(self.root, "cc-baseline.json").data, b'{"a.py::old": 11}\n\xff')

    def test_a_file_in_a_folder_on_main_is_read_by_its_path_from_the_root(self):
        committed(self.root, "baselines/cc.json", b"{}\n")
        self.assertEqual(pf.main_copy(self.root, Path("baselines") / "cc.json").data, b"{}\n")

    def test_a_file_main_does_not_hold_is_absent(self):
        committed(self.root, "a.py", b"x = 1\n")
        (self.root / "cc-baseline.json").write_text("{}\n")
        self.assertIsNone(pf.main_copy(self.root, "cc-baseline.json"))

    def test_a_folder_on_main_is_absent_as_a_file(self):
        committed(self.root, "baselines/cc.json", b"{}\n")
        self.assertIsNone(pf.main_copy(self.root, "baselines"))

    def test_a_repo_with_no_default_branch_has_every_file_absent(self):
        committed(self.root, "cc-baseline.json", b"{}\n", branch="trunk")
        self.assertIsNone(pf.default_branch(self.root))
        self.assertIsNone(pf.main_copy(self.root, "cc-baseline.json"))

    def test_a_repo_with_no_commits_has_every_file_absent(self):
        (self.root / "cc-baseline.json").write_text("{}\n")
        self.assertIsNone(pf.default_branch(self.root))
        self.assertIsNone(pf.main_copy(self.root, "cc-baseline.json"))

    def test_master_is_the_default_branch_when_there_is_no_main(self):
        committed(self.root, "cc-baseline.json", b"{}\n", branch="master")
        self.assertEqual(pf.default_branch(self.root), "refs/heads/master")
        self.assertEqual(pf.main_copy(self.root, "cc-baseline.json"), pf.MainCopy("master", b"{}\n", "cc-baseline.json"))

    def test_the_remotes_default_branch_comes_before_a_local_main(self):
        committed(self.root, "cc-baseline.json", b"main\n")
        committed(self.root, "cc-baseline.json", b"trunk\n", branch="trunk")
        git(self.root, "update-ref", "refs/remotes/origin/trunk", "trunk")
        git(self.root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual(pf.main_copy(self.root, "cc-baseline.json"), pf.MainCopy("origin/trunk", b"trunk\n", "cc-baseline.json"))

    def test_a_local_main_is_named_main(self):
        committed(self.root, "cc-baseline.json", b"{}\n")
        self.assertEqual(pf.main_copy(self.root, "cc-baseline.json").branch, "main")

    def test_where_git_ignores_case_a_file_main_holds_is_found_under_another_spelling(self):
        committed(self.root, "baselines/cc-baseline.json", b"{}\n")
        git(self.root, "config", "core.ignorecase", "true")
        self.assertEqual(pf.main_copy(self.root, "Baselines/CC-Baseline.json"), pf.MainCopy("main", b"{}\n", "baselines/cc-baseline.json"))

    def test_where_git_heeds_case_another_spelling_is_absent(self):
        committed(self.root, "cc-baseline.json", b"{}\n")
        git(self.root, "config", "core.ignorecase", "false")
        self.assertIsNone(pf.main_copy(self.root, "CC-Baseline.json"))

    def test_a_file_is_read_at_any_ref_that_names_a_commit(self):
        committed(self.root, "cc-baseline.json", b"main\n")
        git(self.root, "update-ref", "refs/remotes/origin/main", "main")
        committed(self.root, "cc-baseline.json", b"later\n")
        self.assertEqual(pf.copy_at(self.root, "origin/main", "cc-baseline.json"), b"main\n")

    def test_a_baseline_named_by_its_absolute_path_is_read_from_its_path_in_the_repo(self):
        committed(self.root, "cc-baseline.json", b"{}\n")
        self.assertEqual(pf.main_copy(self.root, pf.baseline_files(self.root)[0]).data, b"{}\n")
        self.assertEqual(pf.copy_at(self.root, "main", pf.silencer_baseline(self.root)), None)

    def test_a_path_that_steps_up_and_back_in_is_read_as_the_file_it_names(self):
        committed(self.root, "cc-baseline.json", b"{}\n")
        self.assertEqual(pf.main_copy(self.root, "sub/../cc-baseline.json").data, b"{}\n")

    def test_a_path_outside_the_repo_is_refused(self):
        committed(self.root, "cc-baseline.json", b"{}\n")
        for name in ("../cc-baseline.json", self.root.parent / "cc-baseline.json"):
            with self.subTest(name), self.assertRaises(ToolError) as raised:
                pf.main_copy(self.root, name)
            self.assertIn("outside", str(raised.exception))

    def test_origin_main_alone_is_the_default_branch_as_in_a_ci_checkout(self):
        committed(self.root, "cc-baseline.json", b"base\n", branch="pr")
        git(self.root, "update-ref", "refs/remotes/origin/main", "pr")
        self.assertEqual(pf.default_branch(self.root), "refs/remotes/origin/main")
        self.assertEqual(pf.main_copy(self.root, "cc-baseline.json"), pf.MainCopy("origin/main", b"base\n", "cc-baseline.json"))

    def test_without_git_on_the_path_every_git_call_is_one_tool_error_naming_git(self):
        calls = (lambda: pf.git_root(self.root), lambda: pf.commit_of(self.root, "main"),
                 lambda: pf.copy_at(self.root, "main", "a.py"), lambda: pf.committable_files(self.root))
        for at, call in enumerate(calls):
            with self.subTest(at), mock.patch.dict(os.environ, {"PATH": str(self.root / "no-bin")}):
                with self.assertRaises(ToolError) as raised:
                    call()
                self.assertEqual(str(raised.exception), pf.NO_GIT)

    def test_a_ref_that_starts_with_a_dash_is_refused_before_git_sees_it(self):
        with mock.patch.object(pf.subprocess, "run") as run:
            self.assertIsNone(pf.commit_of(self.root, "--output=x"))
        run.assert_not_called()

    def test_a_ref_that_names_no_commit_has_every_file_absent(self):
        committed(self.root, "cc-baseline.json", b"{}\n")
        git(self.root, "branch", "None")
        for ref in ("origin/main", "--help", "-x", "main:cc-baseline.json", ""):
            with self.subTest(ref):
                self.assertIsNone(pf.commit_of(self.root, ref))
                self.assertIsNone(pf.copy_at(self.root, ref, "cc-baseline.json"))


STEP_LINES = (
    "- name: qg tolerated",
    "  if: github.event_name == 'pull_request'",
    "  shell: bash",
    "  env:",
    "    BASE: ${{ github.base_ref }}",
    "    QG_PR_LABELS: ${{ join(github.event.pull_request.labels.*.name, ',') }}",
    "  run: |",
    '    git fetch --no-tags --depth=1 origin "+refs/heads/${BASE}:refs/remotes/origin/${BASE}"',
    '    qg tolerated --against "origin/${BASE}"',
)


def step_at(indent):
    return "".join(indent + line + "\n" for line in STEP_LINES)


RERUNS_ON_LABELS = "\n  pull_request:\n    types: [opened, synchronize, reopened, labeled, unlabeled]"
WITH_LABELS = "      - env:\n          QG_PR_LABELS: ${{ join(github.event.pull_request.labels.*.name, ',') }}\n        run: "


def job(steps, on=RERUNS_ON_LABELS):
    return f"on: {on}\njobs:\n  test:\n    runs-on: ubuntu-24.04\n    steps:\n{steps}"


class ToleratedStepCheck(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())

    def workflow(self, name, text):
        pf.write_kept(self.root, f".github/workflows/{name}", text)

    def has_step(self, run, on="pull_request"):
        self.workflow("ci.yml", job(f"{WITH_LABELS}{run}\n", on))
        return not any(note.startswith(pf.PASTE_THE_STEP) for note in pf.tolerated_step_notes(self.root))

    def notes_for(self, text):
        self.workflow("ci.yml", text)
        return pf.tolerated_step_notes(self.root)

    def test_a_pull_request_workflow_whose_steps_run_qg_tolerated_needs_no_note(self):
        self.workflow("ci.yml", job("      - run: comment-debt\n" + step_at("      ")))
        self.assertEqual(pf.tolerated_step_notes(self.root), [])

    def test_without_such_a_workflow_the_one_note_holds_the_step_to_paste(self):
        for files in ({"ci.yml": job("      - run: comment-debt\n")},
                      {"ci.yml": job("      - run: comment-debt\n" + step_at("      "), "push")}):
            with self.subTest(files):
                for name, text in files.items():
                    self.workflow(name, text)
                notes = pf.tolerated_step_notes(self.root)
                self.assertEqual(len(notes), 1)
                self.assertIn("paste it at the end of the steps of the job that runs the gates", notes[0])
                self.assertIn("indented like the other steps of that job", notes[0])
                self.assertTrue(notes[0].endswith(step_at("      ").rstrip("\n")))

    def test_a_project_with_no_ci_files_gets_the_plain_note_with_no_github_text(self):
        notes = pf.tolerated_step_notes(self.root)
        self.assertEqual(notes, [pf.RUN_IT_IN_YOUR_CI])
        self.assertNotIn("github.", notes[0])
        self.assertIn("qg tolerated --against <base branch>", notes[0])
        self.assertIn("QG_PR_LABELS", notes[0])

    def test_a_project_with_only_a_gitlab_pipeline_gets_the_plain_note(self):
        (self.root / ".gitlab-ci.yml").write_text("test:\n  script: [make test]\n", "utf-8")
        self.assertEqual(pf.tolerated_step_notes(self.root), [pf.RUN_IT_IN_YOUR_CI])

    def test_a_workflows_folder_without_the_step_still_gets_the_github_step(self):
        self.workflow("ci.yml", job("      - run: comment-debt\n"))
        notes = pf.tolerated_step_notes(self.root)
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith(pf.PASTE_THE_STEP))
        self.assertNotEqual(notes, [pf.RUN_IT_IN_YOUR_CI])

    def test_a_workflow_that_only_mentions_qg_tolerated_does_not_count(self):
        for run in ("echo qg tolerated", "make lint  # qg tolerated", "cat qg-tolerated.log", "qg status tolerated",
                    "echo \"qg tolerated --against main\"", "make 'lint  # ; qg tolerated",
                    '"echo ok" # "; qg tolerated --against x"'):
            with self.subTest(run):
                self.assertFalse(self.has_step(run))
        self.workflow("ci.yml", job("      - name: qg tolerated\n        run: echo hi\n# qg tolerated\n"))
        self.assertNotEqual(pf.tolerated_step_notes(self.root), [])

    def test_qg_tolerated_run_by_path_after_an_assignment_or_after_another_command_counts(self):
        for run in (".venv/bin/qg tolerated --against origin/main", "BASE=main qg tolerated --against origin/main",
                    "git fetch origin main && qg tolerated --against origin/main",
                    "|\n          git fetch origin main\n          qg tolerated --against origin/main  # check"):
            with self.subTest(run):
                self.assertTrue(self.has_step(run))

    def test_every_spelling_of_a_pull_request_trigger_counts(self):
        for on in ("pull_request", "[push, pull_request]", "\n  - push\n  - pull_request",
                   "\n  push:\n    branches: [main]\n  pull_request:\n", "pull_request  # PRs",
                   "\n- push\n- pull_request", "[push,\n     pull_request]", "{push: {branches: [main]},\n  pull_request: {}}"):
            with self.subTest(on):
                self.assertTrue(self.has_step("qg tolerated --against origin/main", on))

    def test_a_workflow_that_does_not_run_on_pull_requests_does_not_count(self):
        for on in ("push", "pull_request_target", "\n  push:\n    branches: [pull_request]",
                   "push\nenv:\n  PR: ${{ github.event.pull_request.number }}", "{push: {branches: [pull_request]}}"):
            with self.subTest(on):
                self.assertFalse(self.has_step("qg tolerated --against origin/main", on))

    def test_an_unreadable_workflow_is_skipped(self):
        (self.root / ".github" / "workflows").mkdir(parents=True)
        (self.root / ".github" / "workflows" / "b.yml").write_bytes(b"\xff\xfe")
        self.workflow("ci.yml", job(step_at("      ")))
        self.assertEqual(pf.tolerated_step_notes(self.root), [])

    def test_a_step_that_does_not_pass_the_labels_gets_one_note_naming_the_workflow_and_the_variable(self):
        notes = self.notes_for(job(step_at("      ").replace(STEP_LINES[5].strip(), "QG_OTHER: x")))
        self.assertEqual(notes, [pf.PASS_THE_LABELS.format(".github/workflows/ci.yml")])
        self.assertIn("QG_PR_LABELS: ${{ join(github.event.pull_request.labels.*.name, ',') }}", notes[0])

    def test_a_variable_named_only_in_a_value_or_a_comment_does_not_pass_the_labels(self):
        for env in ("          BASE: QG_PR_LABELS\n", "          # QG_PR_LABELS: x\n          BASE: x\n",
                    "          BASE: \"QG_PR_LABELS: x\"\n"):
            with self.subTest(env):
                text = job(f"      - env:\n{env}        run: qg tolerated --against origin/main\n")
                self.assertEqual(self.notes_for(text), [pf.PASS_THE_LABELS.format(".github/workflows/ci.yml")])

    def test_labels_passed_in_a_flow_mapping_or_an_assignment_before_the_command_count(self):
        for step in ("      - env: {BASE: x, QG_PR_LABELS: '${{ github.head_ref }}'}\n        run: qg tolerated --against x\n",
                     "      - run: QG_PR_LABELS=a,b qg tolerated --against x\n"):
            with self.subTest(step):
                self.assertEqual(self.notes_for(job(step)), [])

    def test_a_workflow_that_runs_the_step_wrongly_gets_its_note_even_when_another_runs_it_rightly(self):
        self.workflow("good.yml", job(step_at("      ")))
        self.workflow("ci.yml", job("      - run: qg tolerated --against origin/main\n"))
        self.assertEqual(pf.tolerated_step_notes(self.root), [pf.PASS_THE_LABELS.format(".github/workflows/ci.yml")])

    def test_a_trigger_that_does_not_rerun_on_labels_gets_one_note_naming_the_types(self):
        for on in ("pull_request", "[push, pull_request]", "\n  pull_request:\n    types: [opened, labeled]",
                   "\n  pull_request:\n    branches: [labeled, unlabeled]",
                   "\n  pull_request:\n    types: [opened]  # labeled, unlabeled",
                   "\n  pull_request:\n    types: opened  # labeled unlabeled"):
            with self.subTest(on):
                notes = self.notes_for(job(step_at("      "), on))
                self.assertEqual(notes, [pf.RERUN_ON_LABELS.format(".github/workflows/ci.yml")])
                self.assertIn("types: [opened, synchronize, reopened, labeled, unlabeled]", notes[0])

    def test_types_as_a_block_list_count(self):
        on = "\n  push:\n  pull_request:\n    types:\n      - opened\n      - labeled\n      - unlabeled  # labels\n"
        self.assertEqual(self.notes_for(job(step_at("      "), on)), [])

    def test_the_skill_shows_the_same_step_setup_prints(self):
        skill = (Path(pf.__file__).parent / "skills" / "setup-standards" / "ci-tolerated.md").read_text("utf-8")
        self.assertIn(step_at("      "), skill)
        self.assertIn("indented like the other steps of that job", " ".join(skill.split()))


class ChoiceFileAtARef(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())

    def test_the_choice_file_committed_at_a_ref_is_read_as_a_choice(self):
        text = pf.choice_text(pf.Choice(languages=("python",), exclude=("vendor/",)))
        committed(self.root, pf.CHOICE_FILE, text.encode())
        (self.root / pf.CHOICE_FILE).unlink()
        self.assertEqual(pf.choice_at(self.root, "main"), pf.Choice(languages=("python",), exclude=("vendor/",)))

    def test_a_ref_without_a_choice_file_has_no_choice(self):
        committed(self.root, "a.py", b"x = 1\n")
        self.assertIsNone(pf.choice_at(self.root, "main"))

    def test_a_ref_naming_no_commit_is_an_error_naming_the_ref_not_an_absent_choice(self):
        committed(self.root, "a.py", b"x = 1\n")
        with self.assertRaises(ToolError) as raised:
            pf.choice_at(self.root, "origin/nowhere")
        self.assertEqual(str(raised.exception), pf.NOT_A_COMMIT.format("origin/nowhere"))

    def test_one_check_names_a_ref_that_names_no_commit_and_passes_one_that_does(self):
        committed(self.root, "a.py", b"x = 1\n")
        self.assertEqual(pf.checked_commit(self.root, "main"), pf.commit_of(self.root, "main"))
        with self.assertRaises(ToolError) as raised:
            pf.checked_commit(self.root, "origin/nowhere")
        self.assertEqual(str(raised.exception), pf.NOT_A_COMMIT.format("origin/nowhere"))

    def refusal(self, version):
        committed(self.root, pf.CHOICE_FILE, json.dumps({"format_version": version, "languages": []}).encode())
        with self.assertRaises(ToolError) as raised:
            pf.choice_at(self.root, "main")
        self.assertIn("main:quality-gates.json", str(raised.exception))
        return str(raised.exception)

    def test_a_choice_file_of_a_newer_format_at_a_ref_is_refused_as_newer_naming_its_version(self):
        self.assertIn("format_version 2 is newer", self.refusal(2))

    def test_a_format_version_that_is_not_a_positive_whole_number_cannot_be_read(self):
        for version in ("2", None, True, 1.5, 0, -1):
            with self.subTest(version):
                message = self.refusal(version)
                self.assertIn(f"cannot read format_version {version!r}", message)
                self.assertNotIn("newer", message)

    def test_a_choice_file_of_an_older_shape_at_a_ref_is_read_for_what_it_holds(self):
        old = {"format_version": 1, "languages": ["python"], "exclude": ["vendor/"]}
        committed(self.root, pf.CHOICE_FILE, json.dumps(old).encode())
        self.assertEqual(pf.choice_at(self.root, "main"), pf.Choice(languages=("python",), exclude=("vendor/",)))

    def test_a_malformed_choice_file_at_a_ref_is_a_tool_error_naming_the_ref(self):
        for data in (b"{", b"\xff", b"[]", b'{"languages": "python"}', b'{"languages": ["cobol"]}'):
            with self.subTest(data):
                committed(self.root, pf.CHOICE_FILE, data)
                with self.assertRaises(ToolError) as raised:
                    pf.choice_at(self.root, "main")
                self.assertIn("main:quality-gates.json", str(raised.exception))


class OneRootFinder(unittest.TestCase):
    def test_inside_a_git_repo_the_root_is_the_top_of_the_repo_wherever_the_command_runs(self):
        repo = git_repo(tempfile.mkdtemp())
        (repo / "src").mkdir()
        self.assertEqual(pf.git_root(repo / "src"), repo)

    def test_outside_a_git_repo_finding_the_root_fails_with_a_message_naming_git(self):
        folder = Path(tempfile.mkdtemp())
        with self.assertRaises(ToolError) as raised:
            pf.git_root(folder)
        self.assertEqual(str(raised.exception), pf.NOT_A_GIT_REPO)
        self.assertIn("git init", pf.NOT_A_GIT_REPO)

    def test_outside_a_git_repo_every_command_exits_2_with_the_one_message_and_no_traceback(self):
        from quality_gates import comment_debt, crap, quality_check
        commands = {
            "qg status": lambda: status.main([]),
            "qg setup": lambda: setup_choices.main([]),
            "qg tolerated": lambda: tolerated.main(["--against", "main"]),
            "comment-debt": lambda: comment_debt.main([], out=sys.stderr),
            "cc-check": lambda: quality_check.main(["."]),
            "crap": lambda: crap.main(["--lang", "python", "."]),
            "qg-agent-docs": lambda: agent_docs.main(["--tracker", "github"]),
        }
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(tempfile.mkdtemp())
        for name, command in commands.items():
            with self.subTest(name):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    try:
                        code = command()
                    except SystemExit as stop:
                        code = stop.code
                self.assertEqual(code, 2)
                self.assertIn(pf.NOT_A_GIT_REPO, err.getvalue())

    def test_a_scan_scope_finds_its_root_from_the_scanned_paths_and_covers_only_its_language(self):
        repo = git_repo(tempfile.mkdtemp())
        (repo / "src").mkdir()
        scope = pf.scan_scope([str(repo / "src")], "python")
        self.assertEqual((scope.root(), scope.covers("src/a.py"), scope.covers("src/b.swift")), (repo, True, False))

    def test_a_scan_scope_given_a_root_uses_it_and_reads_no_scanned_path(self):
        scope = pf.scan_scope(["/no/such/folder"], "swift", root=Path("/given"))
        self.assertEqual((scope.root(), scope.covers("a.swift"), scope.covers("a.py")), (Path("/given"), True, False))

    def test_the_project_module_has_one_root_finder_and_no_current_folder_fallback(self):
        self.assertFalse(hasattr(pf, "git_root_or_current_folder"))
        self.assertFalse(hasattr(pf, "current_folder"))


def case_insensitive(folder):
    probe = Path(folder) / "probe"
    probe.write_text("", encoding="utf-8")
    try:
        return (Path(folder) / "PROBE").exists()
    finally:
        probe.unlink()


class TypedCase(unittest.TestCase):
    def setUp(self):
        self.root = git_repo(tempfile.mkdtemp())
        (self.root / "src").mkdir()
        (self.root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.root)

    def test_a_path_typed_in_another_case_is_spelled_as_the_folder_lists_it(self):
        real_listdir = os.listdir
        listing = lambda folder: ["src"] if os.path.realpath(folder) == str(self.root) else real_listdir(folder)
        with mock.patch.object(pf.os, "listdir", side_effect=listing), \
                mock.patch.object(pf.os.path, "samefile", return_value=True):
            self.assertEqual(pf.on_disk_case(Path("SRC")), Path("src"))
            self.assertEqual(pf.on_disk_case(self.root / "SRC" / "a.py"), self.root / "src" / "a.py")

    def test_a_path_typed_in_its_own_case_is_unchanged(self):
        self.assertEqual(pf.on_disk_case(Path("src/a.py")), Path("src/a.py"))
        self.assertEqual(pf.on_disk_case(Path(".")), Path("."))

    @unittest.skipUnless(case_insensitive(tempfile.gettempdir()), "needs a case-insensitive filesystem, as on macOS")
    def test_on_a_case_insensitive_filesystem_a_path_typed_in_another_case_is_scanned_not_called_ignored(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            files, _ = pf.files_in_scope(["SRC"])
        self.assertEqual([f.as_posix() for f in files], ["src/a.py"])
        self.assertNotIn("git ignores it", err.getvalue())


if __name__ == "__main__":
    unittest.main()
