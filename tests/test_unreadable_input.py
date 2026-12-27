import ast
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from quality_gates import json_report, manifest, project_files, qg, ratchet, xccov
from quality_gates.errors import ToolError
from quality_gates.manifest import BrokenFileError
from test_odd_forms import CHOICE, CHOICE_READERS, NO_COMPONENTS_YET, PREFIXES, SETUP_READERS

PACKAGE = Path(project_files.__file__).resolve().parent
HOOKS = PACKAGE / "hooks"
TOO_DEEP = "[" * 200_000
PARSERS = {"load", "loads", "JSONDecoder"}
SECONDS_FOR_A_HOOK = 20


def loaded_hook(name):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", HOOKS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def through_a_hook(name):
    return lambda path: loaded_hook(name).payload_from(io.StringIO(path.read_text(encoding="utf-8")))


def through_xccov(path):
    with mock.patch.object(xccov, "_xccov_report", return_value=path.read_text(encoding="utf-8")):
        return xccov.load("r.xcresult")


def through_the_ratchet(path):
    return ratchet.baseline_from(path.read_bytes(), path)


READERS = {
    "hooks/no_background.py::payload_from": (through_a_hook("no_background"), "UnreadableInput"),
    "hooks/stage_guard.py::payload_from": (through_a_hook("stage_guard"), "UnreadableInput"),
    "json_report.py::load_json": (lambda path: json_report.load_json(str(path), "file", "file"), "ToolError"),
    "manifest.py::json_from": (lambda path: manifest.json_from(path.read_bytes(), "x.json"), "BrokenFileError"),
    "manifest.py::read_json": (manifest.read_json, "BrokenFileError"),
    "project_files.py::settings_from": (project_files.read_settings, "SettingsError"),
    "ratchet.py::baseline_or_fault": (through_the_ratchet, "BaselineError"),
    "xccov.py::load": (through_xccov, "ToolError"),
}


def names_json(node):
    if isinstance(node, ast.ImportFrom):
        return node.module == "json"
    if isinstance(node, ast.Import):
        return any(name.name == "json" and name.asname for name in node.names)
    return (isinstance(node, ast.Attribute) and node.attr in PARSERS
            and isinstance(node.value, ast.Name) and node.value.id == "json")


def places_that_read_json(source, shown):
    functions = [node for node in ast.walk(source) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    inside = {id(found): function.name for function in functions for found in ast.walk(function)}
    return {f"{shown}::{inside.get(id(node), '<module>')}" for node in ast.walk(source) if names_json(node)}


def every_place_the_package_reads_json():
    return {place for path in sorted(PACKAGE.rglob("*.py"))
            for place in places_that_read_json(ast.parse(path.read_text(encoding="utf-8")),
                                               path.relative_to(PACKAGE).as_posix())}


class InAFolderOfItsOwn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()


class EveryPlaceThePackageReadsJson(InAFolderOfItsOwn):
    def test_each_one_has_a_reader_in_this_table(self):
        self.assertEqual(every_place_the_package_reads_json(), set(READERS))

    def test_each_one_refuses_a_file_nested_too_deeply_with_its_own_error(self):
        file = self.root / "deep.json"
        file.write_text(TOO_DEEP, encoding="utf-8")
        for place, (read, refusal) in READERS.items():
            with self.subTest(place):
                with self.assertRaises(Exception) as raised:
                    read(file)
                self.assertEqual(type(raised.exception).__name__, refusal)

    def test_a_reader_that_imports_the_parser_by_name_is_found_too(self):
        source = ast.parse("def f(t):\n    from json import loads\n    return loads(t)\ndef g(t):\n    return json.loads(t)\n")
        self.assertEqual(places_that_read_json(source, "x.py"), {"x.py::f", "x.py::g"})

    def test_a_reader_that_imports_json_under_another_name_is_found_too(self):
        source = ast.parse("def f(t):\n    import json as j\n    return j.loads(t)\n")
        self.assertEqual(places_that_read_json(source, "x.py"), {"x.py::f"})
        self.assertEqual(places_that_read_json(ast.parse("import json as j\n"), "x.py"), {"x.py::<module>"})


READ_BY = {**SETUP_READERS, **CHOICE_READERS, "qg tolerated": (qg.main, ["tolerated", "--against", "HEAD"], 2)}
STARTS = {**PREFIXES, "qg tolerated": "qg tolerated: "}


class AChoiceFileThatIsNotValidJson(InAFolderOfItsOwn):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        self.commit(NO_COMPONENTS_YET)

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.root, check=True,
                       capture_output=True)

    def commit(self, text):
        (self.root / CHOICE).write_text(text, encoding="utf-8")
        self.git("add", CHOICE, "app.py")
        self.git("commit", "-q", "-m", "choice")

    def said_by(self, name):
        run, args, _ = READ_BY[name]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = run(args)
            except SystemExit as stop:
                code = stop.code
        return code, [line for line in out.getvalue().splitlines() if CHOICE in line]

    def test_one_nested_too_deeply_gets_the_line_and_exit_code_of_any_other_from_every_command_that_reads_it(self):
        for text in ("{", TOO_DEEP):
            (self.root / CHOICE).write_text(text, encoding="utf-8")
            for name, (_, _, expected) in READ_BY.items():
                with self.subTest(name, text=text[:2]):
                    code, lines = self.said_by(name)
                    self.assertEqual((code, len(lines)), (expected, 1), lines)
                    self.assertTrue(lines[0].startswith(f"{STARTS[name]}{self.root / CHOICE}: not valid JSON: "), lines)

    def test_one_nested_too_deeply_at_the_ref_ends_qg_tolerated_the_same_way(self):
        self.commit(TOO_DEEP)
        code, lines = self.said_by("qg tolerated")
        self.assertEqual((code, len(lines)), (2, 1), lines)
        self.assertTrue(lines[0].startswith(f"qg tolerated: HEAD:{CHOICE}: not valid JSON: "), lines)


BULK, LABEL = "git add -A", "gh pr edit 5 --add-label loosening"
GUARDS = {
    "stage_guard": ("the stage guard", {"command": BULK}, f"Blocked by the stage guard: `{BULK}` stages every changed file"),
    "label_guard": ("the label guard", {"command": LABEL}, f"Blocked by the label guard: `{LABEL}` adds the builder's"),
    "no_background": ("the no-background hook", {"command": "sleep 5", "run_in_background": True},
                      "run it in the foreground with a longer timeout; "),
}
NOT_READABLE = {"nested too deeply": TOO_DEEP.encode(), "an open brace": b"{", "text": b"not json", "empty": b""}
NOT_UTF_8 = b'{"tool_input": "caf\xe9"}'
STRICT = {"PYTHONIOENCODING": "utf-8:strict"}
NOT_A_CALL = (b"[]", b"[1]", b'{"tool_input": {}}', b'{"tool_input": []}', b'{"tool_input": null}', b"null")
CANNOT_READ = "Blocked by {}: it cannot read its input ("
RUN_IT_AGAIN = "). Run the same command again; if it is blocked again, tell the builder.\n"


class AHookScriptGivenThisOnItsStandardInput(InAFolderOfItsOwn):
    def said_by(self, name, given, **settings):
        environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **settings}
        done = subprocess.run([sys.executable, str(HOOKS / f"{name}.py")], input=given, capture_output=True,
                              cwd=self.root, env=environment, timeout=SECONDS_FOR_A_HOOK)
        self.assertEqual(done.stdout, b"")
        return done.returncode, done.stderr.decode("utf-8")

    def assert_cannot_read(self, shown, code, said):
        self.assertEqual((code, said.count("\n")), (2, 1), said)
        self.assertTrue(said.startswith(CANNOT_READ.format(shown)), said)
        self.assertTrue(said.endswith(RUN_IT_AGAIN), said)

    def test_blocks_the_call_in_one_line_when_it_cannot_read_it(self):
        for name, (shown, _, _) in GUARDS.items():
            for form, given in NOT_READABLE.items():
                with self.subTest(name, form=form):
                    self.assert_cannot_read(shown, *self.said_by(name, given))

    def test_blocks_bytes_that_are_not_utf_8_when_python_reads_its_input_strictly(self):
        for name, (shown, _, _) in GUARDS.items():
            with self.subTest(name):
                self.assert_cannot_read(shown, *self.said_by(name, NOT_UTF_8, **STRICT))

    def test_lets_valid_json_through_that_is_not_a_call_it_judges(self):
        for name in GUARDS:
            for given in NOT_A_CALL:
                with self.subTest(name, given=given):
                    self.assertEqual(self.said_by(name, given), (0, ""))

    def test_still_refuses_the_call_it_judges_with_its_own_message_and_lets_another_run(self):
        for name, (_, refused, message) in GUARDS.items():
            with self.subTest(name):
                code, said = self.said_by(name, json.dumps({"tool_input": refused}).encode())
                self.assertEqual(code, 2)
                self.assertTrue(said.startswith(message), said)
                self.assertEqual(self.said_by(name, b'{"tool_input": {"command": "ls"}}'), (0, ""))


if __name__ == "__main__":
    unittest.main()
