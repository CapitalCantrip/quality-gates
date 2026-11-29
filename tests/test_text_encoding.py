import ast
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src/quality_gates"
TEXT_METHODS = {"read_text", "write_text"}
OPENER = "open"
NOT_TEXT_OPENERS = {"os"}
BINARY = "b"


def callee_name(call):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id, None
    if isinstance(func, ast.Attribute):
        owner = func.value.id if isinstance(func.value, ast.Name) else None
        return func.attr, owner
    return None, None


def opens_a_text_file(call):
    name, owner = callee_name(call)
    return name in TEXT_METHODS or (name == OPENER and owner not in NOT_TEXT_OPENERS)


def constant_mode(call):
    modes = [keyword.value for keyword in call.keywords if keyword.arg == "mode"]
    positional = 0 if isinstance(call.func, ast.Attribute) else 1
    modes += call.args[positional:positional + 1]
    return modes[0].value if modes and isinstance(modes[0], ast.Constant) else ""


def is_binary(call):
    return BINARY in constant_mode(call)


def names_its_encoding(call):
    return any(keyword.arg == "encoding" for keyword in call.keywords)


def text_access_without_encoding(path):
    calls = (node for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, ast.Call))
    return [call.lineno for call in calls
            if opens_a_text_file(call) and not is_binary(call) and not names_its_encoding(call)]


def found_in(source):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "planted.py"
        path.write_text(source, encoding="utf-8")
        return text_access_without_encoding(path)


class TextEncoding(unittest.TestCase):
    def test_every_text_read_and_write_in_the_package_names_its_encoding(self):
        found = {f"{path.relative_to(PACKAGE)}:{line}": "no encoding="
                 for path in sorted(PACKAGE.rglob("*.py")) for line in text_access_without_encoding(path)}
        self.assertEqual(found, {})

    def test_a_planted_open_read_text_or_write_text_without_encoding_is_found(self):
        for source in ('open(p)', 'open(p, "w")', 'open(p, mode="r")', 'p.open()', 'p.read_text()',
                       'p.write_text(text)', 'p.read_text(errors="replace")', 'with open(\n    p,\n) as f:\n    pass'):
            with self.subTest(source):
                self.assertEqual(len(found_in(source)), 1)

    def test_a_text_read_or_write_that_names_its_encoding_is_not_found(self):
        for source in ('open(p, encoding="utf-8")', 'open(p, "w", encoding="utf-8")', 'p.open(encoding="utf-8")',
                       'p.read_text(encoding="utf-8")', 'p.write_text(text, encoding="utf-8")'):
            with self.subTest(source):
                self.assertEqual(found_in(source), [])

    def test_a_binary_open_and_a_file_descriptor_open_are_exempt(self):
        for source in ('open(p, "rb")', 'open(p, mode="wb")', 'p.open("rb")', 'p.open(mode="ab")',
                       'os.open(p, os.O_RDONLY)', 'p.read_bytes()', 'p.write_bytes(data)'):
            with self.subTest(source):
                self.assertEqual(found_in(source), [])


if __name__ == "__main__":
    unittest.main()
