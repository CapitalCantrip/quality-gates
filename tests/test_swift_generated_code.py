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
from test_where_lizard_stops import OTHER_FILE, call

auto_open = importlib.import_module("lizard_ext.auto_open")

SWIFT_BRANCHES = "".join(f"    if x == {n} {{ return {n} }}\n" for n in range(9))
OK = "func ok() -> Int { return 1 }\n"
BIG = f"func big(x: Int) -> Int {{\n{SWIFT_BRANCHES}    return -1\n}}\n"
OTHER_SWIFT = "func other(x: Int) -> Int {\n    if x > 0 { return 1 }\n    return 2\n}\n"

DROPPING_FORMS = {
    "a line comment": "// GENERATED CODE",
    "a block comment": "/* GENERATED CODE */",
    "a doc block comment": "/** GENERATED CODE */",
    "a triple-slash comment": "/// GENERATED CODE",
    "a line comment with the words inside a sentence": "// This file is GENERATED CODE, do not edit",
    "a block comment with the words on its second line": "/*\n * Header\n * GENERATED CODE\n */",
    "a trailing comment after code": "let x = 1 // GENERATED CODE",
    "a nested block comment holding the words in its inner comment": "/* outer /* GENERATED CODE */ end */",
    "a nested block comment holding the words after its inner comment": "/* outer /* inner */ GENERATED CODE */",
    "a comment in a string interpolation": 'let s = "a \\(1 /* GENERATED CODE */) b"',
    "a comment in a raw string interpolation": 'let s = #"a \\#(1 /* GENERATED CODE */) b"#',
    "a comment in a two-hash raw string interpolation": 'let s = ##"a \\##(1 /* GENERATED CODE */) b"##',
    "a comment in a three-hash raw string interpolation": 'let s = ###"a \\###(1 /* GENERATED CODE */) b"###',
    "a comment in a raw multi-line string interpolation": 'let s = #"""\n\\#(1 /* GENERATED CODE */)\n"""#',
    "a comment in a two-hash raw multi-line string interpolation":
        'let s = ##"""\n\\##(1 /* GENERATED CODE */)\n"""##',
    "a line comment in a raw string interpolation": 'let s = #"a \\#(1 // GENERATED CODE\n) b"#',
}
NON_DROPPING_FORMS = {
    "a lower-case comment": "// generated code",
    "a comment with two spaces between the words": "// GENERATED  CODE",
    "a double-quoted string": 'let s = "GENERATED CODE"',
    "a raw string": 'let s = #"GENERATED CODE"#',
    "a multi-line string": 'let s = """\nGENERATED CODE\n"""',
    "a multi-line string holding a line comment": 'let s = """\n// GENERATED CODE\n"""',
    "a string holding a line comment": 'let s = "// GENERATED CODE"',
    "an @generated comment": "// @generated",
    "a raw string whose backslash-paren is not an interpolation": 'let s = #"a \\(1 /* GENERATED CODE */) b"#',
    "a two-hash raw string with a one-hash interpolation mark": 'let s = ##"a \\#(1 /* GENERATED CODE */) b"##',
}


def lizard_functions(source):
    return lizard.analyze_file.analyze_source_code("gen.swift", source).function_list


def lizard_names(source):
    return [fn.name for fn in lizard_functions(source)]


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
        Path("S").mkdir()
        Path("S/other.swift").write_text(OTHER_SWIFT, encoding="utf-8")

    def crap(self, *extra, target="S"):
        return call(crap.main, ["--lang", "swift", "--no-coverage", "--min-cc", "1", target, *extra], self.root)

    def write(self, name, text):
        Path(name).write_text(text, encoding="utf-8")

    def scored_in(self, name):
        report = json.loads(self.crap("--json")[1])
        return sorted(row["name"] for row in report["functions"] if row["file"] == name)


class SwiftGeneratedCodeTest(InGitTempDir):

    def test_lizard_still_stops_reading_at_each_form_the_rule_names(self):
        for label, comment in DROPPING_FORMS.items():
            with self.subTest(form=label):
                self.assertEqual(lizard_names(file_with(comment)), ["ok"])

    def test_lizard_still_reads_past_each_form_the_rule_leaves_alone(self):
        for label, comment in NON_DROPPING_FORMS.items():
            with self.subTest(form=label):
                self.assertEqual(lizard_names(file_with(comment)), ["ok", "big"])

    def test_each_dropping_form_makes_crap_name_the_file_unmeasured_and_exit_1(self):
        for label, comment in DROPPING_FORMS.items():
            with self.subTest(form=label):
                self.write("S/g.swift", file_with(comment))
                code, out, err = self.crap()
                self.assertEqual(code, 1, out + err)
                self.assertIn("UNMEASURED S/g.swift: ", out)

    def test_each_dropping_form_leaves_the_function_lizard_dropped_out_of_the_scoring(self):
        for label, comment in DROPPING_FORMS.items():
            with self.subTest(form=label):
                self.write("S/g.swift", file_with(comment))
                self.assertEqual(self.scored_in("S/g.swift"), ["ok"])

    def test_each_non_dropping_form_leaves_the_file_measured(self):
        for label, comment in NON_DROPPING_FORMS.items():
            with self.subTest(form=label):
                self.write("S/g.swift", file_with(comment))
                out = self.crap()[1]
                self.assertNotIn("UNMEASURED", out)
                self.assertIn("big", out)

    def test_the_reason_names_the_comment_and_its_line(self):
        self.write("S/g.swift", file_with("// GENERATED CODE"))
        self.assertIn("UNMEASURED S/g.swift: lizard stops reading at the GENERATED CODE comment on line 2, "
                      "so its functions from there on were not counted\n", self.crap()[1])

    def test_the_reason_names_the_line_a_multi_line_comment_starts_on(self):
        self.write("S/g.swift", file_with(DROPPING_FORMS["a block comment with the words on its second line"]))
        self.assertIn("comment on line 2,", self.crap()[1])

    def test_the_reason_names_the_first_such_comment_when_there_are_two(self):
        self.write("S/g.swift", f"{OK}// GENERATED CODE\n{BIG}/* GENERATED CODE */\n")
        self.assertIn("on line 2,", self.crap()[1])

    def test_the_two_file_run_names_the_stopped_file_and_still_scores_ok(self):
        self.write("S/g.swift", file_with("// GENERATED CODE"))
        code, out, err = self.crap()
        self.assertEqual(code, 1, out + err)
        self.assertIn("UNMEASURED S/g.swift: ", out)
        self.assertNotIn("UNMEASURED S/other.swift", out)
        self.assertEqual(self.scored_in("S/g.swift"), ["ok"])
        self.assertIn("2 function(s)", out)

    def test_a_generated_code_file_alone_in_the_run_is_unmeasured_not_empty(self):
        self.write("S/g.swift", file_with("// GENERATED CODE"))
        code, out, err = self.crap(target="S/g.swift")
        self.assertEqual(code, 1, out + err)
        self.assertIn("UNMEASURED S/g.swift: ", out)
        self.assertNotIn("no functions analysed", out + err)

    def test_a_generated_code_file_with_no_function_before_the_comment_is_unmeasured_not_empty(self):
        self.write("S/g.swift", "// GENERATED CODE\nlet x = 1\n")
        code, out, err = self.crap(target="S/g.swift")
        self.assertEqual(code, 1, out + err)
        self.assertIn("UNMEASURED S/g.swift: ", out)
        self.assertNotIn("no functions analysed", out + err)

    def test_a_file_with_windows_line_endings_and_the_comment_is_unmeasured(self):
        Path("S/g.swift").write_bytes(file_with("// GENERATED CODE").replace("\n", "\r\n").encode())
        self.assertIn("UNMEASURED S/g.swift: ", self.crap()[1])

    def test_crap_json_lists_the_file_under_unmeasured(self):
        self.write("S/g.swift", file_with("// GENERATED CODE"))
        self.assertEqual(json.loads(self.crap("--json")[1])["unmeasured"], ["S/g.swift"])

    def test_a_file_with_only_an_ordinary_comment_stays_measured(self):
        self.write("S/g.swift", file_with("// an ordinary comment"))
        self.assertNotIn("UNMEASURED", self.crap()[1])

    def test_the_rule_reads_a_file_in_the_locale_encoding_lizard_reads_it_in(self):
        raw = f'{OK}let s = "a\\\x80" // GENERATED CODE, "do not edit"\n{BIG}'.encode("latin-1")
        Path("S/g.swift").write_bytes(raw)
        with in_a_latin_1_locale():
            self.assertEqual([fn.name for fn in lizard.analyze_files(["S/g.swift"]).__next__().function_list], ["ok"])
            found = complexity_scan.scan(["S/g.swift"], "swift")
        self.assertEqual(found.unread, ["S/g.swift"])

    def test_a_function_the_comment_sits_inside_is_not_scored_at_all(self):
        inside = f"func mid(x: Int) -> Int {{\n{SWIFT_BRANCHES}    // GENERATED CODE\n{SWIFT_BRANCHES}    return -1\n}}\n"
        self.assertEqual(lizard_names(f"{OK}{inside}"), ["ok"])
        self.write("S/g.swift", f"{OK}{inside}")
        report = json.loads(self.crap("--json")[1])
        self.assertEqual(sorted(row["name"] for row in report["functions"] if row["file"] == "S/g.swift"), ["ok"])
        self.assertEqual(report["unmeasured"], ["S/g.swift"])

    def test_a_regex_literal_holding_the_words_is_not_a_comment(self):
        self.write("S/g.swift", file_with("let r = /GENERATED CODE/"))
        self.assertNotIn("UNMEASURED", self.crap()[1])

    def test_a_swift_file_holding_the_words_does_not_make_a_typescript_run_name_it(self):
        self.write("S/g.swift", file_with("// GENERATED CODE"))
        Path("S/t.ts").write_text(OTHER_FILE, encoding="utf-8")
        out = call(crap.main, ["--lang", "typescript", "--no-coverage", "--min-cc", "1", "S"], self.root)[1]
        self.assertNotIn("g.swift", out)


KNOWN_GAPS = {
    "an extended regex literal followed by a comment": "let r = #/ab/# // GENERATED CODE",
    "an extended regex literal holding the words": "let r = #/ab // GENERATED CODE/#",
}


class KnownGapsTest(InGitTempDir):

    def test_lizard_reads_on_where_the_rule_names_the_file_for_each_known_gap(self):
        for label, middle in KNOWN_GAPS.items():
            with self.subTest(gap=label):
                source = file_with(middle)
                self.assertEqual(lizard_names(source), ["ok", "big"])
                self.write("S/g.swift", source)
                self.assertIn("UNMEASURED S/g.swift: ", self.crap()[1])

    def test_a_comment_in_the_interpolation_of_a_raw_string_with_six_hashes_is_missed_though_lizard_stops(self):
        source = file_with('let s = ######"a \\######(1 /* GENERATED CODE */) b"######')
        self.assertEqual(lizard_names(source), ["ok"])
        self.write("S/g.swift", source)
        code, out, err = self.crap()
        self.assertNotIn("UNMEASURED", out)

    def test_an_unclosed_block_comment_at_the_end_of_the_file_is_named_though_nothing_follows_it(self):
        source = f"{OK}{BIG}/* GENERATED CODE\n"
        self.assertEqual(lizard_names(source), ["ok", "big"])
        self.write("S/g.swift", source)
        self.assertIn("UNMEASURED S/g.swift: ", self.crap()[1])


if __name__ == "__main__":
    unittest.main()
