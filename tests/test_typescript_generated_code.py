import importlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import lizard

from quality_gates import complexity_scan, crap
from quality_gates import quality_check as qc
from test_where_lizard_stops import BRANCHY, OTHER_FILE, call

auto_open = importlib.import_module("lizard_ext.auto_open")

OK = "export function ok() { return 1; }\n"
BIG = f"function big(x) {{\n{BRANCHY}  return -1;\n}}\n"
EXTENSIONS = (".ts", ".js")
LIZARD_EXTENSIONS = (".ts", ".js", ".tsx", ".jsx")
BOTH_GATES = ("cc_check", "crap")

DROPPING_FORMS = {
    "a line comment": "// GENERATED CODE",
    "a block comment": "/* GENERATED CODE */",
    "a doc block comment": "/** GENERATED CODE */",
    "a triple-slash comment": "/// GENERATED CODE",
    "a line comment with the words inside a sentence": "// This file is GENERATED CODE, do not edit",
    "a block comment with the words on its second line": "/*\n * Header\n * GENERATED CODE\n */",
    "a trailing comment after code": "const x = 1; // GENERATED CODE",
    "a trailing comment after a division by of": "return of / 2; // GENERATED CODE",
    "a trailing comment after a division by await": "const y = await / 2; // GENERATED CODE",
    "a trailing comment after a division after a generic": "const y = a.b<c> / 2; // GENERATED CODE",
}
NON_DROPPING_FORMS = {
    "a lower-case comment": "// generated code",
    "a comment with two spaces between the words": "// GENERATED  CODE",
    "a double-quoted string": 'const s = "GENERATED CODE";',
    "a single-quoted string": "const s = 'GENERATED CODE';",
    "a template literal": "const s = `GENERATED CODE`;",
    "an @generated comment": "// @generated",
}


def lizard_functions(source, extension):
    return lizard.analyze_file.analyze_source_code(f"gen{extension}", source).function_list


def lizard_names(source, extension):
    return [fn.name for fn in lizard_functions(source, extension)]


def lizard_names_in_bytes(raw, extension):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"gen{extension}"
        path.write_bytes(raw)
        return [fn.name for fn in lizard.analyze_files([str(path)]).__next__().function_list]


def in_a_latin_1_locale():
    def open_as_latin_1(*args, **kwargs):
        mode = args[1] if len(args) > 1 else kwargs.get("mode", "r")
        if "b" not in mode and not kwargs.get("encoding"):
            kwargs["encoding"] = "latin-1"
        return io.open(*args, **kwargs)
    return patch.object(auto_open, "io", SimpleNamespace(open=open_as_latin_1))


def file_with(middle):
    return f"{OK}{middle}\n{BIG}"


class InGitTempDir(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        before = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, before)
        subprocess.run(["git", "init", "-q"], check=True)
        Path("src").mkdir()
        Path("src/other.ts").write_text(OTHER_FILE, encoding="utf-8")

    def cc_check(self, *extra):
        return call(qc.main, ["--lang", "typescript", "src", *extra], self.root)

    def crap(self, *extra):
        return call(crap.main, ["--lang", "typescript", "--no-coverage", "--min-cc", "1", "src", *extra], self.root)

    def write(self, name, text):
        Path(name).write_text(text, encoding="utf-8")

    def scored_in(self, name):
        report = json.loads(self.crap("--json")[1])
        return sorted(row["name"] for row in report["functions"] if row["file"] == name)


class TypeScriptGeneratedCodeTest(InGitTempDir):

    def test_lizard_still_stops_reading_at_each_form_the_rule_names(self):
        for label, comment in DROPPING_FORMS.items():
            for extension in LIZARD_EXTENSIONS:
                with self.subTest(form=label, extension=extension):
                    self.assertEqual(lizard_names(file_with(comment), extension), ["ok"])

    def test_lizard_still_reads_past_each_form_the_rule_leaves_alone(self):
        for label, comment in NON_DROPPING_FORMS.items():
            for extension in LIZARD_EXTENSIONS:
                with self.subTest(form=label, extension=extension):
                    self.assertEqual(lizard_names(file_with(comment), extension), ["ok", "big"])

    def test_each_dropping_form_makes_both_gates_name_the_file_unmeasured_and_exit_1(self):
        for label, comment in DROPPING_FORMS.items():
            for extension in EXTENSIONS:
                for gate in BOTH_GATES:
                    with self.subTest(form=label, extension=extension, gate=gate):
                        name = f"src/gen{extension}"
                        self.write(name, file_with(comment))
                        code, out, err = getattr(self, gate)()
                        self.assertEqual(code, 1, out + err)
                        self.assertIn(f"UNMEASURED {name}: ", out)

    def test_each_dropping_form_leaves_the_function_lizard_dropped_out_of_the_scoring(self):
        for label, comment in DROPPING_FORMS.items():
            for extension in EXTENSIONS:
                with self.subTest(form=label, extension=extension):
                    name = f"src/gen{extension}"
                    self.write(name, file_with(comment))
                    self.assertEqual(self.scored_in(name), ["ok"])
                    self.assertNotIn("big", self.cc_check()[1])

    def test_each_non_dropping_form_leaves_the_file_measured_in_both_gates(self):
        for label, comment in NON_DROPPING_FORMS.items():
            for extension in EXTENSIONS:
                for gate in BOTH_GATES:
                    with self.subTest(form=label, extension=extension, gate=gate):
                        self.write(f"src/gen{extension}", file_with(comment))
                        out = getattr(self, gate)()[1]
                        self.assertNotIn("UNMEASURED", out)
                        self.assertIn("big", out)

    def test_the_reason_names_the_comment_and_its_line(self):
        self.write("src/gen.ts", file_with("// GENERATED CODE"))
        self.assertIn("UNMEASURED src/gen.ts: lizard stops reading at the GENERATED CODE comment on line 2, "
                      "so its functions from there on were not counted\n", self.cc_check()[1])

    def test_the_reason_names_the_line_a_multi_line_comment_starts_on(self):
        self.write("src/gen.ts", file_with(DROPPING_FORMS["a block comment with the words on its second line"]))
        self.assertIn("comment on line 2,", self.cc_check()[1])

    def test_the_reason_names_the_first_such_comment_when_there_are_two(self):
        self.write("src/gen.ts", f"{OK}// GENERATED CODE\n{BIG}/* GENERATED CODE */\n")
        self.assertIn("on line 2,", self.cc_check()[1])

    def test_a_function_that_ends_before_the_comment_is_still_scored_in_a_file_named_unmeasured(self):
        self.write("src/gen.ts", file_with("// GENERATED CODE"))
        self.assertEqual(self.scored_in("src/gen.ts"), ["ok"])

    def test_the_two_file_run_names_the_stopped_file_alone_and_exits_1(self):
        self.write("src/gen.ts", file_with("// GENERATED CODE"))
        code, out, err = self.cc_check()
        self.assertEqual(code, 1, out + err)
        self.assertIn("UNMEASURED src/gen.ts: ", out)
        self.assertNotIn("UNMEASURED src/other.ts", out)
        self.assertIn("Functions checked:  2", out)

    def test_a_generated_code_file_alone_in_the_run_is_unmeasured_not_empty(self):
        self.write("src/gen.ts", "// GENERATED CODE\nconst x = 1;\n")
        code, out, err = call(qc.main, ["--lang", "typescript", "src/gen.ts"], self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("UNMEASURED src/gen.ts: ", out)

    def test_a_file_with_windows_line_endings_and_the_comment_is_unmeasured(self):
        Path("src/gen.ts").write_bytes(file_with("// GENERATED CODE").replace("\n", "\r\n").encode())
        self.assertIn("UNMEASURED src/gen.ts: ", self.cc_check()[1])

    def test_crap_json_lists_the_file_under_unmeasured(self):
        self.write("src/gen.js", file_with("// GENERATED CODE"))
        self.assertEqual(json.loads(self.crap("--json")[1])["unmeasured"], ["src/gen.js"])

    def test_a_file_with_only_an_ordinary_comment_stays_measured(self):
        self.write("src/gen.ts", file_with("// an ordinary comment"))
        self.assertNotIn("UNMEASURED", self.cc_check()[1])

    def test_a_file_whose_words_are_split_by_a_byte_lizard_discards_is_unmeasured(self):
        raw = file_with("// GENERATED\x80 CODE").encode("latin-1")
        self.assertEqual(lizard_names_in_bytes(raw, ".ts"), ["ok"])
        Path("src/gen.ts").write_bytes(raw)
        code, out, err = self.cc_check()
        self.assertEqual(code, 1, out + err)
        self.assertIn("UNMEASURED src/gen.ts: ", out)

    def test_the_rule_reads_a_file_in_the_locale_encoding_lizard_reads_it_in(self):
        raw = f'{OK}const s = "a\\\x80"; // GENERATED CODE, "do not edit"\n{BIG}'.encode("latin-1")
        Path("src/gen.ts").write_bytes(raw)
        with in_a_latin_1_locale():
            self.assertEqual([fn.name for fn in lizard.analyze_files(["src/gen.ts"]).__next__().function_list], ["ok"])
            found = complexity_scan.scan(["src/gen.ts"], "typescript")
        self.assertEqual(found.unread, ["src/gen.ts"])

    def test_a_function_the_comment_sits_inside_is_scored_only_up_to_the_comment(self):
        inside = f"function mid(x) {{\n{BRANCHY}  // GENERATED CODE\n{BRANCHY}  return -1;\n}}\n"
        self.assertEqual([(fn.name, fn.cyclomatic_complexity) for fn in lizard_functions(inside, ".ts")],
                         [("mid", 10)])
        self.write("src/gen.ts", inside)
        report = json.loads(self.crap("--json")[1])
        self.assertEqual([(row["name"], row["cc"]) for row in report["functions"] if row["file"] == "src/gen.ts"],
                         [("mid", 10)])
        self.assertEqual(report["unmeasured"], ["src/gen.ts"])

    def test_a_regex_literal_holding_the_words_is_not_a_comment(self):
        self.write("src/gen.ts", file_with("const r = /GENERATED CODE/;"))
        self.assertNotIn("UNMEASURED", self.cc_check()[1])


KNOWN_GAPS = {
    "JSX text in a tsx file": (".tsx", "const e = <div>// GENERATED CODE</div>;", ["ok", "big"]),
    "JSX text in a jsx file": (".jsx", "const e = <div>// GENERATED CODE</div>;", ["ok", "big"]),
    "a comment inside a template literal's placeholder": (".ts", "const t = `a ${ /* GENERATED CODE */ 1 }`;",
                                                         ["ok", "big"]),
    "an unclosed block comment before a function": (".ts", "/* GENERATED CODE", ["ok", "big"]),
}


class KnownGapsTest(InGitTempDir):

    def test_lizard_reads_on_where_the_rule_names_the_file_for_each_known_gap(self):
        for label, (extension, middle, lizard_lists) in KNOWN_GAPS.items():
            with self.subTest(gap=label):
                source = file_with(middle)
                self.assertEqual(lizard_names(source, extension), lizard_lists)
                name = f"src/gen{extension}"
                self.write(name, source)
                self.assertIn(f"UNMEASURED {name}: ", self.cc_check()[1])

    def test_an_unclosed_block_comment_at_the_end_of_the_file_is_named_though_nothing_follows_it(self):
        source = f"{OK}{BIG}/* GENERATED CODE\n"
        self.assertEqual(lizard_names(source, ".ts"), ["ok", "big"])
        self.write("src/gen.ts", source)
        self.assertIn("UNMEASURED src/gen.ts: ", self.cc_check()[1])

    def test_a_jsx_comment_in_a_js_file_stops_lizard_as_the_rule_says(self):
        source = file_with("const e = <div>// GENERATED CODE</div>;")
        self.assertEqual(lizard_names(source, ".js"), ["ok"])
        self.write("src/gen.js", source)
        self.assertIn("UNMEASURED src/gen.js: ", self.cc_check()[1])


if __name__ == "__main__":
    unittest.main()
