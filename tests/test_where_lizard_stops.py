import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from quality_gates import complexity_scan, crap, ratchet
from quality_gates import quality_check as qc

STOP = "STOP HERE"
FAKE_CAUSE = "the fake rule stops lizard at STOP HERE"
FAKE_REASON = f"{FAKE_CAUSE}, so its functions from there on were not counted"
BRANCHY = "".join(f"  if (x == {n}) {{ return {n}; }}\n" for n in range(9))
STOPPED_FILE = f"export function ok() {{ return 1; }}\n// {STOP}\nfunction big(x) {{\n{BRANCHY}  return -1;\n}}\n"
OTHER_FILE = "export function other(x) { if (x) { return 1; } return 2; }\n"
RUNS_AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def fake_rule(source):
    return FAKE_CAUSE if STOP in source else None


def refusing_rule(source):
    if STOP in source:
        raise RecursionError("nested too deep for the reader")
    return None


def call(entry, argv, root):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            entry(argv, root=root)
        except SystemExit as stop:
            return stop.code, out.getvalue(), err.getvalue()
    raise AssertionError("main did not exit")


class InGitTempDir(unittest.TestCase):
    rules = {"typescript": fake_rule}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        before = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, before)
        subprocess.run(["git", "init", "-q"], check=True)
        Path("src").mkdir()
        Path("src/gen.ts").write_text(STOPPED_FILE, encoding="utf-8")
        Path("src/other.ts").write_text(OTHER_FILE, encoding="utf-8")
        rules = patch.dict(complexity_scan.WHERE_LIZARD_STOPS, self.rules, clear=True)
        rules.start()
        self.addCleanup(rules.stop)


class ScanWithAStopRuleTest(InGitTempDir):

    def test_a_file_the_languages_rule_says_lizard_stopped_in_is_listed_as_unread(self):
        self.assertEqual(complexity_scan.scan(["src"], "typescript").unread, ["src/gen.ts"])

    def test_the_unread_finding_for_that_file_gives_the_rules_cause_in_the_unread_wording(self):
        found = complexity_scan.scan(["src"], "typescript")
        self.assertEqual([f.reason for f in complexity_scan.unread_findings(found, "complexity")], [FAKE_REASON])

    def test_the_functions_lizard_listed_in_that_file_are_still_returned(self):
        found = complexity_scan.scan(["src"], "typescript")
        self.assertEqual(sorted(fn.name for fn in found.functions), ["big", "ok", "other"])

    def test_a_stopped_file_with_no_function_lizard_listed_still_counts_as_a_file_scanned(self):
        Path("src/gen.ts").write_text(f"// {STOP}\nconst x = 1;\n", encoding="utf-8")
        self.assertEqual(complexity_scan.scan(["src/gen.ts"], "typescript").files, ["src/gen.ts"])

    def test_a_file_whose_rule_finds_nothing_is_not_unread(self):
        Path("src/gen.ts").write_text(STOPPED_FILE.replace(STOP, "an ordinary comment"), encoding="utf-8")
        found = complexity_scan.scan(["src"], "typescript")
        self.assertEqual((found.unread, sorted(fn.name for fn in found.functions)), ([], ["big", "ok", "other"]))


    @unittest.skipIf(RUNS_AS_ROOT, "root opens a file without read permission")
    def test_a_file_the_rule_cannot_open_is_left_to_lizard_as_today(self):
        locked = Path("src/gen.ts")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)
        found = complexity_scan.scan(["src"], "typescript")
        self.assertEqual((found.unread, found.files), ([], ["src/other.ts"]))


class ScanWithARuleThatCannotReadAFileTest(InGitTempDir):
    rules = {"typescript": refusing_rule}

    def test_a_file_the_rule_cannot_read_is_unread_with_a_reason_saying_the_rule_could_not_read_it(self):
        found = complexity_scan.scan(["src"], "typescript")
        reasons = [f.reason for f in complexity_scan.unread_findings(found, "complexity")]
        self.assertEqual((found.unread, reasons), (["src/gen.ts"], [complexity_scan.RULE_COULD_NOT_READ]))

    def test_a_file_the_rule_cannot_read_is_told_only_that_taking_it_out_of_the_scan_unblocks_update(self):
        found = complexity_scan.scan(["src"], "typescript")
        self.assertEqual([f.advice for f in complexity_scan.unread_findings(found, "complexity")],
                         [complexity_scan.UNREAD_RULE_FILE_BLOCKS_UPDATE])

    def test_a_file_lizard_stopped_reading_gets_the_advice_about_the_comment_that_stops_lizard(self):
        found = complexity_scan.Scan([], [], [], ["src/gen.ts"], {"src/gen.ts": FAKE_REASON})
        self.assertEqual([f.advice for f in complexity_scan.unread_findings(found, "complexity")],
                         [complexity_scan.STOPPED_FILE_BLOCKS_UPDATE])

    def test_the_functions_lizard_listed_in_a_file_the_rule_cannot_read_are_still_scored(self):
        found = complexity_scan.scan(["src"], "typescript")
        self.assertIn("big", [fn.name for fn in found.functions if fn.file == "src/gen.ts"])


class ScanOfALanguageWithNoStopRuleTest(InGitTempDir):
    rules = {"swift": fake_rule}

    def test_a_language_with_no_rule_reads_every_file_as_lizard_lists_it_and_marks_none_unread(self):
        found = complexity_scan.scan(["src"], "typescript")
        self.assertEqual((found.unread, found.files, sorted(fn.name for fn in found.functions)),
                         ([], ["src/gen.ts", "src/other.ts"], ["big", "ok", "other"]))


class GatesOnAStoppedFileTest(InGitTempDir):

    def cc_check(self, *extra):
        return call(qc.main, ["--lang", "typescript", "src", *extra], self.root)

    def crap(self, *extra):
        return call(crap.main, ["--lang", "typescript", "--no-coverage", "--min-cc", "1", "src", *extra], self.root)

    def test_cc_check_names_the_stopped_file_unmeasured_with_the_rules_reason_and_exits_1(self):
        code, out, _ = self.cc_check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"UNMEASURED src/gen.ts: {FAKE_REASON}\n", out)

    def test_cc_check_names_a_stopped_file_alone_in_the_run_unmeasured_instead_of_finding_no_functions(self):
        Path("src/gen.ts").write_text(f"// {STOP}\nconst x = 1;\n", encoding="utf-8")
        code, out, err = call(qc.main, ["--lang", "typescript", "src/gen.ts"], self.root)
        self.assertEqual(code, 1, out + err)
        self.assertIn(f"UNMEASURED src/gen.ts: {FAKE_REASON}\n", out)

    def test_cc_check_json_without_a_baseline_names_the_stopped_file_on_stderr_and_still_exits_0(self):
        code, out, err = self.cc_check("--format", "json")
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"UNMEASURED src/gen.ts: {FAKE_REASON}\n", err)

    def test_crap_names_the_stopped_file_unmeasured_with_the_rules_reason_and_exits_1(self):
        code, out, _ = self.crap()
        self.assertEqual(code, 1, out)
        self.assertIn(f"UNMEASURED src/gen.ts: {FAKE_REASON}\n", out)

    def test_the_crap_summary_names_the_stopped_file_unmeasured_with_its_reason_not_as_unreadable(self):
        out = self.crap()[1]
        self.assertIn(f"  src/gen.ts unmeasured: {FAKE_REASON}\n", out)
        self.assertNotIn("could not be read", out)

    def test_crap_json_lists_the_stopped_file_under_unmeasured_and_fails(self):
        code, out, _ = self.crap("--json")
        report = json.loads(out)
        self.assertEqual((code, report["pass"], report["unmeasured"]), (1, False, ["src/gen.ts"]))

    def test_crap_still_scores_every_function_lizard_listed_in_the_stopped_file(self):
        report = json.loads(self.crap("--json")[1])
        self.assertEqual(sorted((row["name"], row["cc"]) for row in report["functions"]),
                         [("big", 10), ("ok", 1), ("other", 2)])

    def test_cc_check_still_flags_a_function_lizard_listed_in_the_stopped_file(self):
        self.assertIn("gen.ts:3  big", self.cc_check()[1])


HELD_ENTRY = {"src/gen.ts::gone": 12}


class BaselineRuns:

    def setUp(self):
        super().setUp()
        Path("src/gen.ts").write_text(f"export function ok() {{ return 1; }}\n// {STOP}\n", encoding="utf-8")
        self.file = self.root / "baseline.json"
        self.file.write_text(json.dumps(HELD_ENTRY))

    def istanbul(self):
        report = {}
        for name in ("src/gen.ts", "src/other.ts"):
            lines = Path(name).read_text().count("\n")
            report[str(self.root / name)] = {
                "fnMap": {}, "branchMap": {}, "b": {},
                "statementMap": {str(n): {"start": {"line": n + 1}} for n in range(lines)},
                "s": {str(n): 0 for n in range(lines)}}
        coverage = self.root / "coverage-final.json"
        coverage.write_text(json.dumps(report))
        return str(coverage)

    def cc_check(self, *extra):
        return call(qc.main, ["--lang", "typescript", "src", "--baseline", str(self.file), *extra], self.root)

    def crap(self, *extra):
        argv = ["--lang", "typescript", "src", "--istanbul-json", self.istanbul(), "--baseline", str(self.file), *extra]
        return call(crap.main, argv, self.root)


class BaselineOfAStoppedFileTest(BaselineRuns, InGitTempDir):

    def assert_held_and_none_recorded(self, gate, *extra):
        code, out, err = gate(*extra)
        self.assertEqual(code, 1, out + err)
        self.assertIn(f"UNMEASURED src/gen.ts: {FAKE_REASON}\n", out)
        self.assertEqual(json.loads(self.file.read_text()), HELD_ENTRY)

    def test_cc_checks_plain_check_keeps_the_stopped_files_entry_and_fails(self):
        self.assert_held_and_none_recorded(self.cc_check)

    def test_cc_checks_update_keeps_the_stopped_files_entry_and_records_none_for_it(self):
        self.assert_held_and_none_recorded(self.cc_check, "--update")

    def test_cc_checks_rerecord_keeps_the_stopped_files_entry_and_records_none_for_it(self):
        self.assert_held_and_none_recorded(self.cc_check, "--rerecord")

    def test_cc_check_json_with_a_baseline_judges_the_stopped_file_and_fails(self):
        code, out, err = self.cc_check("--format", "json")
        self.assertEqual(code, 1, out + err)
        self.assertIn(f"UNMEASURED src/gen.ts: {FAKE_REASON}\n", err)

    def test_craps_plain_check_keeps_the_stopped_files_entry_and_fails(self):
        self.assert_held_and_none_recorded(self.crap)

    def test_craps_update_keeps_the_stopped_files_entry_and_records_none_for_it(self):
        self.assert_held_and_none_recorded(self.crap, "--update")

    def test_craps_rerecord_keeps_the_stopped_files_entry_and_records_none_for_it(self):
        self.assert_held_and_none_recorded(self.crap, "--rerecord")


BIG_THEN_STOP = f"function big(x) {{\n{BRANCHY}  return -1;\n}}\n// {STOP}\n"
EVERY_RUN = ((), ("--update",), ("--rerecord",))


class BaselineOfAStoppedFileWithAFunctionOverTheThresholdTest(BaselineRuns, InGitTempDir):

    def setUp(self):
        super().setUp()
        Path("src/gen.ts").write_text(BIG_THEN_STOP, encoding="utf-8")

    def assert_every_run_leaves(self, gate, entries):
        for extra in EVERY_RUN:
            with self.subTest(run=extra):
                self.file.write_text(json.dumps(entries))
                code, out, err = gate(*extra)
                self.assertEqual(code, 1, out + err)
                self.assertEqual(json.loads(self.file.read_text()), entries)

    def test_no_run_of_cc_check_records_an_entry_for_a_listed_function_of_the_stopped_file(self):
        self.assert_every_run_leaves(self.cc_check, HELD_ENTRY)

    def test_no_run_of_crap_records_an_entry_for_a_listed_function_of_the_stopped_file(self):
        self.assert_every_run_leaves(self.crap, HELD_ENTRY)

    def test_a_first_rerecord_with_no_baseline_file_records_no_entry_for_the_stopped_file_in_either_gate(self):
        for gate in (self.cc_check, self.crap):
            with self.subTest(gate=gate.__name__):
                self.file.unlink()
                code, out, err = gate("--rerecord")
                self.assertEqual(code, 1, out + err)
                self.assertNotIn("src/gen.ts::big", json.loads(self.file.read_text()))

    def test_a_rerecord_that_leaves_a_listed_function_over_the_threshold_names_it_in_a_fail_line(self):
        for gate in (self.cc_check, self.crap):
            with self.subTest(gate=gate.__name__):
                self.file.write_text(json.dumps(HELD_ENTRY))
                code, out, err = gate("--rerecord")
                self.assertEqual(code, 1, out + err)
                self.assertRegex(out, r"(?m)^FAIL src/gen\.ts::big: [\d.]+, new$")

    def test_every_run_of_cc_check_keeps_the_stopped_files_entries_as_they_were(self):
        self.assert_every_run_leaves(self.cc_check, {**HELD_ENTRY, "src/gen.ts::big": 30})

    def test_every_run_of_crap_keeps_the_stopped_files_entries_as_they_were(self):
        self.assert_every_run_leaves(self.crap, {**HELD_ENTRY, "src/gen.ts::big": 300.0})

    def test_the_check_says_a_listed_function_over_the_threshold_blocks_update_until_the_file_or_comment_goes(self):
        for gate in (self.cc_check, self.crap):
            with self.subTest(gate=gate.__name__):
                code, out, err = gate()
                self.assertEqual(code, 1, out + err)
                self.assertIn(complexity_scan.STOPPED_FILE_BLOCKS_UPDATE, out + err)


if __name__ == "__main__":
    unittest.main()
