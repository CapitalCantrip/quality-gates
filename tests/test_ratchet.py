import functools
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import fields
from pathlib import Path
from unittest import mock

from quality_gates import complexity_scan, crap
from quality_gates import comment_debt as cd
from quality_gates import quality_check as qc
from quality_gates import ratchet
from quality_gates import xccov as xccov_reader
from quality_gates.errors import ToolError, Untagged


def branchy(name, branches, indent=""):
    body = "".join(f"{indent}    if x == {n}:\n{indent}        return {n}\n" for n in range(branches))
    return f"{indent}def {name}(x):\n{body}{indent}    return -1\n"


def call(entry, argv, root):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            entry(argv, root=root)
        except SystemExit as stop:
            return stop.code, out.getvalue() + err.getvalue()
    raise AssertionError("main did not exit")


class KeyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        before = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, before)
        (self.root / "shared" / "Shop").mkdir(parents=True)
        (self.root / "src").mkdir()
        (self.root / "shared" / "Shop" / "shop.py").write_text("x = 1\n")
        (self.root / "src" / "mod.py").write_text("x = 1\n")
        os.symlink(self.root / "shared" / "Shop", self.root / "src" / "Shop")

    def test_a_file_behind_a_symlinked_folder_is_keyed_by_its_real_path(self):
        self.assertEqual(ratchet.location(self.root, "src/Shop/shop.py", "f").key, "shared/Shop/shop.py::f")

    def test_an_absolute_file_behind_a_symlinked_folder_is_keyed_by_its_real_path(self):
        file = str(self.root / "src" / "Shop" / "shop.py")
        self.assertEqual(ratchet.location(self.root, file, "f").key, "shared/Shop/shop.py::f")

    def test_a_file_behind_a_link_to_a_folder_outside_the_repo_is_keyed_with_a_parent_step(self):
        outside = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(outside.cleanup)
        (Path(outside.name) / "o.py").write_text("x = 1\n")
        os.symlink(outside.name, self.root / "src" / "Out")
        expected = f"../{Path(outside.name).name}/o.py::f"
        self.assertEqual(ratchet.location(self.root, "src/Out/o.py", "f").key, expected)

    def test_an_ordinary_files_key_is_its_path_from_the_root(self):
        self.assertEqual(ratchet.location(self.root, "src/mod.py", "f").key, "src/mod.py::f")

    def test_an_ordinary_absolute_files_key_is_its_path_from_the_root(self):
        self.assertEqual(ratchet.location(self.root, str(self.root / "src" / "mod.py"), "f").key, "src/mod.py::f")

    def test_a_relative_file_with_dot_segments_is_keyed_without_them(self):
        self.assertEqual(ratchet.location(self.root, "./src/../src/mod.py", "f").key, "src/mod.py::f")

    def test_a_scanned_path_that_is_itself_a_link_is_keyed_by_its_real_path(self):
        os.symlink(self.root / "shared", self.root / "alias")
        self.assertEqual(ratchet.location(self.root, "alias/Shop/shop.py", "f").key, "shared/Shop/shop.py::f")

    def test_a_file_reached_through_a_link_and_a_dot_dot_step_is_keyed_by_where_the_step_really_lands(self):
        (self.root / "shared" / "up.py").write_text("x = 1\n")
        self.assertEqual(ratchet.location(self.root, "src/Shop/../up.py", "f").key, "shared/up.py::f")

    def test_one_file_reached_by_three_spellings_gets_one_key(self):
        spellings = ("src/Shop/shop.py", "shared/Shop/shop.py", str(self.root / "src" / "Shop" / ".." / "Shop" / "shop.py"))
        self.assertEqual({ratchet.location(self.root, s, "f").key for s in spellings}, {"shared/Shop/shop.py::f"})

    def test_a_logical_working_directory_does_not_change_the_key(self):
        alias = self.root.parent / (self.root.name + "-alias")
        os.symlink(self.root, alias)
        self.addCleanup(os.unlink, alias)
        self.assertEqual(ratchet.location(alias, str(alias / "src" / "Shop" / "shop.py"), "f").key, "shared/Shop/shop.py::f")


class ResultTest(unittest.TestCase):

    def test_the_result_holds_exactly_the_five_outcomes_adr_011_names(self):
        names = [outcome.name for outcome in ratchet.Outcome]
        self.assertEqual(names, ["PASSED", "FAILED", "BEHIND", "UNMEASURED", "DID_NOT_RUN"])

    def test_the_result_carries_no_display_text(self):
        shown = "SHOWN-NEVER-STORED"
        found = [ratchet.Finding(ratchet.Location("a.py", "f"), 3, "complexity", shown)]
        result = ratchet.judge(found, {"a.py::f": 4, "b.py::g": 2})
        self.assertNotIn(shown, repr(result))
        self.assertEqual([f.name for f in fields(result)], ["verdicts"])
        self.assertEqual([f.name for f in fields(result.verdicts[0])], ["location", "outcome", "now", "allowed"])

    def test_each_location_gets_one_outcome_from_its_finding_and_the_baseline(self):
        found = [
            finding("new.py", 5), finding("same.py", 4), finding("better.py", 2),
            finding("dark.py", None), finding("worse.py", 9),
        ]
        baseline = {"same.py::f": 4, "better.py::f": 3, "gone.py::f": 6, "worse.py::f": 8, "dark.py::f": 7}
        outcomes = {v.location.key: v.outcome for v in ratchet.judge(found, baseline).verdicts}
        self.assertEqual(outcomes, {
            "better.py::f": ratchet.Outcome.BEHIND,
            "dark.py::f": ratchet.Outcome.UNMEASURED,
            "gone.py::f": ratchet.Outcome.BEHIND,
            "new.py::f": ratchet.Outcome.FAILED,
            "same.py::f": ratchet.Outcome.PASSED,
            "worse.py::f": ratchet.Outcome.FAILED,
        })

    def test_two_findings_at_one_location_are_judged_by_the_higher_number(self):
        result = ratchet.judge([finding("a.py", 7), finding("a.py", 5)], {"a.py::f": 6})
        self.assertEqual([(v.outcome, v.now) for v in result.verdicts], [(ratchet.Outcome.FAILED, 7)])

    def test_a_verdict_keeps_the_location_its_gate_found_even_when_the_file_holds_the_key_separator(self):
        place = ratchet.Location("dir::x.py", "f")
        result = ratchet.judge([ratchet.Finding(place, 9, "complexity", "")], {})
        self.assertEqual([v.location for v in result.verdicts], [place])

    def test_a_location_both_failing_and_unmeasured_gets_one_failed_verdict(self):
        result = ratchet.judge([finding("a.py", 9), finding("a.py", None)], {})
        self.assertEqual([(v.location.key, v.outcome, v.now) for v in result.verdicts], [("a.py::f", ratchet.Outcome.FAILED, 9)])

    def test_a_location_unmeasured_and_scored_within_its_allowance_gets_one_unmeasured_verdict(self):
        result = ratchet.judge([finding("a.py", 9), finding("a.py", None)], {"a.py::f": 9})
        self.assertEqual([(v.location.key, v.outcome, v.allowed) for v in result.verdicts], [("a.py::f", ratchet.Outcome.UNMEASURED, 9)])

    def test_a_location_without_a_function_keys_the_baseline_by_its_file_alone(self):
        result = ratchet.judge([ratchet.Finding(ratchet.Location("a.py"), 2, "comment", "")], {"a.py": 3})
        expected = [(ratchet.Location("a.py"), ratchet.Outcome.BEHIND)]
        self.assertEqual([(v.location, v.outcome) for v in result.verdicts], expected)


def finding(file, number):
    return ratchet.Finding(ratchet.Location(file, "f"), number, "complexity", "")


def unread(file):
    return ratchet.Finding(ratchet.Location(file), None, "complexity", "", "file reason")


class UnreadFileTest(unittest.TestCase):

    def test_a_baselined_function_of_a_file_that_cannot_be_read_is_unmeasured_and_not_paid(self):
        result = ratchet.judge([unread("a.py")], {"a.py::f": 9, "b.py::g": 4})
        outcomes = [(v.location.key, v.outcome) for v in result.verdicts]
        self.assertEqual(outcomes, [("a.py", ratchet.Outcome.UNMEASURED), ("a.py::f", ratchet.Outcome.UNMEASURED),
                                    ("b.py::g", ratchet.Outcome.BEHIND)])

    def test_the_baselined_functions_of_a_file_that_cannot_be_read_keep_their_entries(self):
        result = ratchet.judge([unread("a.py")], {"a.py::f": 9})
        self.assertEqual(ratchet.lowered(result, {"a.py::f": 9}), {"a.py::f": 9})

    def test_a_file_whose_name_starts_like_an_unread_one_is_not_held(self):
        result = ratchet.judge([unread("a.py")], {"a.pyc::f": 9})
        self.assertEqual([v.outcome for v in result.verdicts if v.location.file == "a.pyc"], [ratchet.Outcome.BEHIND])

    def test_a_file_and_a_function_unmeasured_together_get_both_pieces_of_advice(self):
        out = io.StringIO()
        found = [unread("a.py"), ratchet.Finding(ratchet.Location("b.py", "g"), None, "crap", "", "")]
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "b.json"
            baseline.write_text("{}")
            ratchet.enforce(lambda: found, ratchet.Asked(baseline), out)
        self.assertIn(ratchet.UNREAD_ADVICE, out.getvalue())
        self.assertIn(ratchet.UNMEASURED_ADVICE, out.getvalue())

    def test_a_unmeasured_file_is_named_with_its_own_reason_and_a_function_with_the_gates_wording(self):
        out = io.StringIO()
        found = [unread("a.py"), ratchet.Finding(ratchet.Location("b.py", "g"), None, "crap", "", "")]
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "b.json"
            baseline.write_text("{}")
            ratchet.enforce(lambda: found, ratchet.Asked(baseline), out)
        self.assertIn("UNMEASURED a.py: file reason\n", out.getvalue())
        self.assertIn(f"UNMEASURED b.py::g: {ratchet.FUNCTION_WORDING.unmeasured}\n", out.getvalue())


class SettleTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "baseline.json"

    def test_a_check_without_a_baseline_file_did_not_run_and_exits_2(self):
        out = io.StringIO()

        def gate(argv, root):
            return ratchet.enforce(lambda: [finding("a.py", 5)], ratchet.Asked(self.file), out)

        result = ratchet.result_of(gate, [], None, "[t] ")
        self.assertEqual([v.outcome for v in result.verdicts], [ratchet.Outcome.DID_NOT_RUN])
        self.assertEqual(ratchet.exit_code(result), 2)
        self.assertEqual(out.getvalue(), f"No baseline at {self.file}. Run with --update to create one.\n")

    def test_a_baseline_error_is_printed_untagged_on_the_report_stream_the_gate_gave_the_ratchet(self):
        self.file.write_text("[]")
        out, err = io.StringIO(), io.StringIO()

        def gate(argv, root):
            return ratchet.enforce(lambda: [finding("a.py", 5)], ratchet.Asked(self.file), out)

        with redirect_stderr(err):
            code = ratchet.run_gate(gate, [], None, "[t] ")
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2, f"bad baseline {self.file}: must be an object, got list\n", ""))

    def test_a_tool_error_while_keying_reaches_run_gate_tagged_on_its_error_stream(self):
        self.file.write_text("{}")

        def unresolvable():
            raise ToolError("cannot resolve path 'x'")

        def gate(argv, root):
            return ratchet.enforce(lambda: [finding("a.py", 5)], ratchet.Asked(self.file), io.StringIO(), root=unresolvable)

        err = io.StringIO()
        with redirect_stderr(err):
            code = ratchet.run_gate(gate, [], None, "[t] ")
        self.assertEqual((code, err.getvalue()), (2, "[t] cannot resolve path 'x'\n"))

    def test_a_tool_error_while_keying_comes_before_a_missing_baseline(self):
        def unresolvable():
            raise ToolError("cannot resolve path 'x'")

        with self.assertRaisesRegex(ToolError, "cannot resolve"):
            ratchet.settle(lambda: [finding("a.py", 5)], self.file, updating=False, root=unresolvable)

    def test_a_baseline_with_text_that_is_not_json_names_the_file(self):
        self.file.write_text("<<<<<<< ours\n")
        with self.assertRaisesRegex(ratchet.BaselineError, f"^bad baseline {self.file}: Expecting value"):
            ratchet.settle(lambda: [finding("a.py", 5)], self.file, updating=False)

    def test_a_baseline_that_cannot_be_read_says_it_cannot_be_read_and_why(self):
        self.file.mkdir()
        with self.assertRaisesRegex(ratchet.BaselineError, f"^{re.escape(str(self.file))}: cannot be read: Is a directory$"):
            ratchet.settle(lambda: [finding("a.py", 5)], self.file, updating=False)

    def test_update_into_a_folder_that_does_not_exist_gives_the_os_error_naming_the_file(self):
        file = self.file.parent / "nodir" / "b.json"
        with self.assertRaisesRegex(ratchet.BaselineError, "No such file or directory"):
            ratchet.settle(lambda: [finding("a.py", 5)], file, updating=True)

    def test_a_result_sorts_its_verdicts_by_outcome_once(self):
        result = ratchet.judge([finding("a.py", 5), finding("b.py", 3)], {"a.py::f": 5})
        self.assertIs(result.having(ratchet.Outcome.FAILED), result.having(ratchet.Outcome.FAILED))
        self.assertEqual([v.location.key for v in result.having(ratchet.Outcome.FAILED)], ["b.py::f"])

    def test_a_check_without_a_baseline_file_never_asks_the_gate_to_find(self):
        def find():
            raise AssertionError("the gate was asked to find")

        with self.assertRaises(ToolError):
            ratchet.settle(find, self.file, updating=False)

    def test_update_writes_the_lowered_baseline_and_then_every_location_has_passed(self):
        self.file.write_text('{"a.py::f": 6, "b.py::f": 4}')
        result = ratchet.settle(lambda: [finding("a.py", 5)], self.file, updating=True).result
        self.assertEqual(self.file.read_text(), '{\n  "a.py::f": 5\n}\n')
        self.assertEqual([(v.location.key, v.outcome) for v in result.verdicts], [("a.py::f", ratchet.Outcome.PASSED)])

    def test_update_lowers_the_baseline_once_for_both_the_file_and_the_report(self):
        self.file.write_text('{"a.py::f": 6, "b.py::f": 4}')
        out = io.StringIO()
        with mock.patch.object(ratchet, "lowered", wraps=ratchet.lowered) as lowering:
            ratchet.enforce(lambda: [finding("a.py", 5)], ratchet.Asked(self.file, updating=True), out)
        self.assertEqual(lowering.call_count, 1)
        self.assertEqual(out.getvalue(), "baseline: 1 function(s) over the threshold\n")

    def test_update_refuses_a_failed_location_and_writes_nothing(self):
        self.file.write_text('{"a.py::f": 4}')
        result = ratchet.settle(lambda: [finding("a.py", 5)], self.file, updating=True).result
        self.assertEqual(self.file.read_text(), '{"a.py::f": 4}')
        self.assertEqual(ratchet.exit_code(result), 1)

    def test_update_keeps_the_entry_of_an_unmeasured_location_and_adds_none_for_a_new_one(self):
        self.file.write_text('{"a.py::f": 9}')
        result = ratchet.settle(lambda: [finding("a.py", None), finding("b.py", None)], self.file, updating=True).result
        self.assertEqual(json.loads(self.file.read_text()), {"a.py::f": 9})
        self.assertEqual(ratchet.exit_code(result), 1)


class BaselineFromBytesTest(unittest.TestCase):

    def test_a_baseline_is_read_from_bytes_as_the_file_would_be(self):
        self.assertEqual(ratchet.baseline_from(b'{"a.py::f": 11}\n', "main:cc-baseline.json"), {"a.py::f": 11})

    def test_bytes_that_are_not_a_baseline_raise_the_bad_baseline_error_naming_where_they_came_from(self):
        for data, why in ((b"{", "Expecting"), (b"\xff", "codec"), (b"[]", "must be an object"),
                          (b'{"a": "x"}', "must be a number")):
            with self.subTest(data), self.assertRaises(ratchet.BaselineError) as raised:
                ratchet.baseline_from(data, "main:cc-baseline.json")
            self.assertTrue(str(raised.exception).startswith("bad baseline main:cc-baseline.json: "))
            self.assertIn(why, str(raised.exception))


class StoredBaselineTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_a_baseline_that_is_not_there_is_the_missing_baseline_error_unless_updating(self):
        with self.assertRaises(ratchet.BaselineError) as raised:
            ratchet.stored_baseline(self.root / "b.json", updating=False)
        self.assertIn("No baseline at", str(raised.exception))
        self.assertIsNone(ratchet.stored_baseline(self.root / "b.json", updating=True))

    def test_a_baseline_below_a_file_is_not_there(self):
        (self.root / "a.py").write_text("x = 1\n")
        self.assertIsNone(ratchet.stored_baseline(self.root / "a.py" / "b.json", updating=True))

    def test_a_baseline_in_a_folder_that_cannot_be_searched_is_the_permission_error_whether_updating_or_not(self):
        folder = self.root / "locked"
        folder.mkdir()
        folder.chmod(0o600)
        self.addCleanup(folder.chmod, 0o700)
        for updating in (False, True):
            with self.subTest(updating=updating), self.assertRaises(ratchet.BaselineError) as raised:
                ratchet.stored_baseline(folder / "b.json", updating=updating)
            self.assertIn("Permission denied", str(raised.exception))


class SilencerBaselineTest(unittest.TestCase):

    def test_the_ratchet_asks_for_the_silencer_baseline_by_the_name_the_project_module_knows(self):
        root = Path(tempfile.mkdtemp())
        self.assertEqual(ratchet.silencer_asked(root), ratchet.Asked(root / "silencer-baseline.json"))
        self.assertEqual(ratchet.silencer_asked(root, updating=True).updating, True)


class RecordingTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "baseline.json"

    def record(self, found):
        return ratchet.baseline_text(ratchet.recorded(found, self.file, lambda path: path.endswith(".rs")))

    def test_recording_adds_an_entry_for_each_location_with_debt_and_keeps_every_other_entry_byte_for_byte(self):
        before = '{\n  "z.py": 3,\n  "zz.py": 1.5\n}\n'
        self.file.write_text(before)
        self.assertEqual(self.record([finding("a.rs", 2), finding("b.rs", 0)]), '{\n  "a.rs::f": 2,\n' + before[2:])

    def test_recording_sets_the_entry_of_each_location_it_finds_to_its_count_now(self):
        self.file.write_text('{\n  "a.rs::f": 5,\n  "z.py": 3\n}\n')
        self.assertEqual(json.loads(self.record([finding("a.rs", 2)])), {"a.rs::f": 2, "z.py": 3})

    def test_recording_drops_the_recorded_languages_entries_it_no_longer_finds_debt_for(self):
        self.file.write_text('{\n  "gone.rs": 4,\n  "paid.rs": 1,\n  "z.py": 3\n}\n')
        self.assertEqual(json.loads(self.record([finding("a.rs", 2), finding("paid.rs", 0)])), {"a.rs::f": 2, "z.py": 3})

    def test_recording_keeps_the_entry_of_a_file_it_cannot_measure_and_adds_none_for_one_without_an_entry(self):
        self.file.write_text('{\n  "broken.rs": 5,\n  "z.py": 3\n}\n')
        found = [ratchet.Finding(ratchet.Location(path), None, "comment lines", "") for path in ("broken.rs", "new.rs")]
        self.assertEqual(json.loads(self.record(found)), {"broken.rs": 5, "z.py": 3})

    def test_recording_without_a_baseline_file_starts_from_nothing(self):
        self.assertEqual(json.loads(self.record([finding("a.rs", 2)])), {"a.rs::f": 2})
        self.assertFalse(self.file.exists())

    def test_recording_over_a_malformed_baseline_is_a_tool_error_and_leaves_it_alone(self):
        self.file.write_text("[]")
        with self.assertRaises(ToolError):
            self.record([finding("a.rs", 2)])
        self.assertEqual(self.file.read_text(), "[]")


def comment_finding(file, number):
    return ratchet.Finding(ratchet.Location(file), number, "comment lines", "")


class SurvivalTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "baseline.json"

    def surviving(self, stored, found, covers=ratchet.covers_every_file):
        judged = {key: number for key, number in stored.items() if covers(ratchet.Location.from_key(key).file)}
        return ratchet.surviving(stored, ratchet.judge(found, judged), covers)

    def choosing(self, stored, found, replaces):
        self.file.write_text(json.dumps(stored))
        return ratchet.recorded(found, self.file, replaces)

    def test_an_entry_paid_down_is_lowered_to_the_count_now(self):
        self.assertEqual(self.surviving({"a.py": 5}, [comment_finding("a.py", 2)]), {"a.py": 2})

    def test_an_entry_paid_down_to_zero_is_dropped(self):
        self.assertEqual(self.surviving({"a.py": 5, "b.py": 1}, [comment_finding("a.py", 0), comment_finding("b.py", 1)]), {"b.py": 1})

    def test_an_entry_for_a_file_gone_from_scope_is_dropped(self):
        self.assertEqual(self.surviving({"gone.py": 4, "a.py": 1}, [comment_finding("a.py", 1)]), {"a.py": 1})

    def test_a_file_without_an_entry_gets_none_from_a_write_that_only_lowers(self):
        self.assertEqual(self.surviving({"a.py": 1}, [comment_finding("a.py", 1), comment_finding("new.py", 3)]), {"a.py": 1})

    def test_an_unmeasured_file_keeps_the_entry_it_has(self):
        self.assertEqual(self.surviving({"dark.py": 7}, [comment_finding("dark.py", None)]), {"dark.py": 7})

    def test_an_unmeasured_file_without_an_entry_gets_none(self):
        self.assertEqual(self.surviving({"a.py": 1}, [comment_finding("a.py", 1), comment_finding("dark.py", None)]), {"a.py": 1})

    def test_a_language_the_write_does_not_cover_keeps_its_entries_untouched(self):
        covers = lambda path: path.endswith(".py")
        stored = {"a.py": 3, "lib.rs": 4, "other.rs": 1.5}
        self.assertEqual(self.surviving(stored, [comment_finding("a.py", 2)], covers), {"a.py": 2, "lib.rs": 4, "other.rs": 1.5})

    def test_a_language_the_write_does_not_cover_keeps_an_entry_the_scan_found_no_debt_for(self):
        covers = lambda path: path.endswith(".py")
        self.assertEqual(self.surviving({"lib.rs": 4}, [], covers), {"lib.rs": 4})

    def test_a_language_being_chosen_has_its_entries_replaced_by_the_counts_now(self):
        stored = {"a.rs": 9, "gone.rs": 4, "paid.rs": 2, "z.py": 3}
        found = [comment_finding("a.rs", 2), comment_finding("paid.rs", 0)]
        self.assertEqual(self.choosing(stored, found, lambda path: path.endswith(".rs")), {"a.rs": 2, "z.py": 3})

    def test_a_language_being_chosen_gets_an_entry_for_debt_above_what_was_stored(self):
        found = [comment_finding("a.rs", 5)]
        self.assertEqual(self.choosing({"a.rs": 1}, found, lambda path: path.endswith(".rs")), {"a.rs": 5})

    def test_a_language_being_chosen_keeps_the_entry_of_an_unmeasured_file_and_adds_none_for_a_new_one(self):
        found = [comment_finding("dark.rs", None), comment_finding("new.rs", None)]
        self.assertEqual(self.choosing({"dark.rs": 5, "z.py": 3}, found, lambda path: path.endswith(".rs")), {"dark.rs": 5, "z.py": 3})

    def test_a_language_being_chosen_leaves_other_languages_entries_byte_for_byte(self):
        found = [comment_finding("a.rs", 2)]
        stored = {"zz.py": 1.5, "z.py": 3}
        self.assertEqual(self.choosing(stored, found, lambda path: path.endswith(".rs")), {"a.rs": 2, **stored})

    def test_a_file_found_outside_the_language_being_chosen_is_recorded_at_its_count_now(self):
        found = [comment_finding("a.py", 9), comment_finding("a.rs", 2)]
        self.assertEqual(self.choosing({"a.py": 3}, found, lambda path: path.endswith(".rs")), {"a.py": 9, "a.rs": 2})

    def test_a_file_counted_zero_and_unmeasured_at_once_gets_no_entry_it_did_not_have(self):
        found = [comment_finding("dark.rs", 0), comment_finding("dark.rs", None)]
        self.assertEqual(self.choosing({"z.py": 3}, found, lambda path: path.endswith(".rs")), {"z.py": 3})

    def test_an_unmeasured_file_allowed_zero_gets_no_entry(self):
        self.assertEqual(self.surviving({"dark.py": 0, "a.py": 1}, [comment_finding("a.py", 1), comment_finding("dark.py", None)]), {"a.py": 1})

    def test_a_first_update_writes_no_zero_entry_for_a_file_counted_zero_and_unmeasured_at_once(self):
        found = [comment_finding("dark.py", 0), comment_finding("dark.py", None), comment_finding("a.py", 2)]
        ratchet.settle(lambda: found, self.file, updating=True)
        self.assertEqual(json.loads(self.file.read_text()), {"a.py": 2})

    def test_choosing_and_update_both_keep_the_stored_entry_of_a_file_counted_zero_and_unmeasured_at_once(self):
        found = [comment_finding("dark.rs", 0), comment_finding("dark.rs", None)]
        chosen = self.choosing({"dark.rs": 3}, found, lambda path: path.endswith(".rs"))
        ratchet.settle(lambda: found, self.file, updating=True)
        self.assertEqual((chosen, json.loads(self.file.read_text())), ({"dark.rs": 3}, {"dark.rs": 3}))

    def test_a_zero_entry_outside_the_files_a_write_covers_is_dropped(self):
        covers_python = lambda path: path.endswith(".py")
        self.assertEqual(self.surviving({"lib.rs": 0, "a.py": 1}, [comment_finding("a.py", 1)], covers_python), {"a.py": 1})

    def test_update_decides_what_survives_through_the_one_function(self):
        self.file.write_text('{"a.py::f": 6, "b.py::f": 4}')
        with mock.patch.object(ratchet, "surviving", wraps=ratchet.surviving) as deciding:
            ratchet.settle(lambda: [finding("a.py", 5)], self.file, updating=True)
        self.assertEqual(deciding.call_count, 1)

    def test_choosing_decides_what_survives_through_the_one_function(self):
        self.file.write_text('{"a.rs": 6}')
        with mock.patch.object(ratchet, "surviving", wraps=ratchet.surviving) as deciding:
            ratchet.recorded([comment_finding("a.rs", 2)], self.file, lambda path: path.endswith(".rs"))
        self.assertEqual(deciding.call_count, 1)


class SharedKeyTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "baseline.json"
        self.file.write_text("{}")
        self.found = [finding("a.py", 9), finding("a.py", None)]

    def test_a_failing_score_and_an_unmeasured_figure_at_one_location_both_fail_the_check(self):
        out = io.StringIO()
        self.assertEqual(ratchet.exit_code(ratchet.enforce(lambda: self.found, ratchet.Asked(self.file), out)), 1)
        self.assertIn("FAIL a.py::f: 9, new", out.getvalue())
        self.assertIn("UNMEASURED a.py::f", out.getvalue())

    def test_update_refuses_a_failing_score_even_when_its_location_is_also_unmeasured(self):
        out = io.StringIO()
        self.assertEqual(ratchet.exit_code(ratchet.enforce(lambda: self.found, ratchet.Asked(self.file, updating=True), out)), 1)
        self.assertEqual(self.file.read_text(), "{}")
        self.assertIn("--update only lowers the baseline", out.getvalue())


class CcCheckFindsTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "mod.py").write_text("class A:\n" + branchy("m", 5, indent="    ") + branchy("f", 5))

    def located(self):
        found = complexity_scan.scan([str(self.root / "mod.py")], "python", root=self.root)
        return [f.location for f in qc.findings(found.functions, 3)]

    def test_the_same_code_gives_the_same_locations_on_two_runs(self):
        first = self.located()
        scanned = str(self.root / "mod.py")
        self.assertEqual(first, [ratchet.Location(scanned, "A.m"), ratchet.Location(scanned, "f")])
        self.assertEqual(self.located(), first)

    def test_cc_check_exits_with_the_code_the_ratchet_decides(self):
        file = self.root / "cc.json"
        argv = [str(self.root / "mod.py"), "--threshold", "3"]
        with mock.patch.object(ratchet, "exit_code", return_value=5):
            plain, _ = call(qc.main, argv, self.root)
            updated, _ = call(qc.main, [*argv, "--baseline", str(file), "--update"], self.root)
        self.assertEqual((plain, updated), (5, 5))
        self.assertEqual(json.loads(file.read_text()), {"mod.py::A.m": 6, "mod.py::f": 6})


class CrapFindsTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "mod.py").write_text("class A:\n" + branchy("m", 5, indent="    ") + branchy("f", 5))

    def located(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = crap.gate(["--lang", "python", str(self.root / "mod.py"), "--no-coverage"], self.root)
        return [v.location for v in result.verdicts]

    def test_the_same_code_gives_the_same_locations_on_two_runs(self):
        first = self.located()
        scanned = str(self.root / "mod.py")
        self.assertEqual(first, [ratchet.Location(scanned, "A.m"), ratchet.Location(scanned, "f")])
        self.assertEqual(self.located(), first)

    def test_each_finding_shows_what_its_fail_or_unmeasured_line_names(self):
        results = [
            crap.FunctionResult("mod.py", "f", 3, 6, 0.0, 42.0, "FAIL"),
            crap.FunctionResult("mod.py", "A.m", 9, 4, None, None, crap.UNMEASURED),
        ]
        shown = [f.display for f in crap.findings(results)]
        self.assertEqual(shown, ["FAIL  CRAP=42.0  mod.py:3  f", "UNMEASURED  CRAP=—  mod.py:9  A.m"])


class CommentDebtFindsTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "pkg").mkdir()
        (self.root / "pkg" / "b.py").write_text("x = 1  # b\n")
        (self.root / "a.py").write_text("# a\nx = 1\n")
        subprocess.run(["git", "-C", str(self.root), "add", "a.py", "pkg/b.py"], check=True)

    def located(self):
        return [f.location for f in cd.comment_findings(cd.measure(self.root, cd.checked_files(self.root)))]

    def test_the_same_code_gives_the_same_locations_on_two_runs(self):
        first = self.located()
        self.assertEqual(first, [ratchet.Location("a.py"), ratchet.Location("pkg/b.py")])
        self.assertEqual(self.located(), first)


HANDED = ratchet.Result((ratchet.Verdict(ratchet.Location("handed.py"), ratchet.Outcome.BEHIND),))


class AskedTest(unittest.TestCase):

    def test_a_run_without_a_baseline_judges_the_findings_against_an_empty_one_and_prints_nothing(self):
        out = io.StringIO()
        result = ratchet.enforce(lambda: [finding("a.py", 5), finding("b.py", None)], ratchet.Asked(), out)
        outcomes = [(v.location.key, v.outcome) for v in result.verdicts]
        self.assertEqual(outcomes, [("a.py::f", ratchet.Outcome.FAILED), ("b.py::f", ratchet.Outcome.UNMEASURED)])
        self.assertEqual(out.getvalue(), "")

    def test_a_run_that_is_not_judged_passes_and_names_only_the_files_it_could_not_read(self):
        out = io.StringIO()
        found = [finding("a.py", 5), unread("b.py")]
        result = ratchet.enforce(lambda: found, ratchet.Asked(judged=False), out)
        self.assertEqual(ratchet.exit_code(result), 0)
        self.assertEqual(out.getvalue(), "UNMEASURED b.py: file reason\n")

    def test_a_run_without_a_baseline_never_keys_a_location_from_the_root(self):
        def root():
            raise AssertionError("the root was asked for")

        with mock.patch.object(ratchet, "location", side_effect=ToolError("cannot resolve")):
            result = ratchet.enforce(lambda: [finding("a.py", 5)], ratchet.Asked(), io.StringIO(), root=root)
        self.assertEqual(ratchet.exit_code(result), 1)

    def test_a_run_with_a_baseline_keys_each_location_by_its_real_path_from_the_root(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(os.path.realpath(tmp.name))
        file = root / "baseline.json"
        found = [ratchet.Finding(ratchet.Location(str(root / "pkg" / "a.py"), "f"), 5, "complexity", "")]
        ratchet.enforce(lambda: found, ratchet.Asked(file, updating=True), io.StringIO(), root=lambda: root)
        self.assertEqual(json.loads(file.read_text()), {"pkg/a.py::f": 5})


class EveryRunGoesToTheRatchetTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.module = self.root / "mod.py"
        self.module.write_text(branchy("f", 5))
        subprocess.run(["git", "-C", str(self.root), "add", "mod.py"], check=True)
        self.file = self.root / "baseline.json"
        self.file.write_text("{}")
        self.coverage = self.root / "coverage.json"
        self.coverage.write_text(json.dumps({"files": {}}))

    def handed(self, gate, argv, **given):
        with mock.patch.object(ratchet, "enforce", return_value=HANDED), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return gate(argv, self.root, **given)

    def test_cc_check_hands_every_run_to_the_ratchet(self):
        for extra in ([], ["--format", "json"], ["--baseline", str(self.file)], ["--baseline", str(self.file), "--update"]):
            with self.subTest(extra=extra):
                self.assertIs(self.handed(qc.gate, [str(self.module), "--threshold", "3", *extra]), HANDED)

    def test_crap_hands_every_run_to_the_ratchet(self):
        measured = ["--coverage-json", str(self.coverage), "--baseline", str(self.file)]
        for extra in (["--no-coverage"], ["--no-coverage", "--json"], measured, [*measured, "--update"]):
            with self.subTest(extra=extra):
                self.assertIs(self.handed(crap.gate, ["--lang", "python", str(self.module), *extra]), HANDED)

    def test_comment_debt_hands_every_run_to_the_ratchet_once_for_comments_and_once_for_silencers(self):
        (self.root / "silencer-baseline.json").write_text("{}\n")
        for extra in ([], ["--status"], ["--update"]):
            with self.subTest(extra=extra):
                result = self.handed(cd.gate, extra, baseline=self.file, out=io.StringIO())
                self.assertEqual(result.verdicts, HANDED.verdicts * 2)

    def test_a_plain_cc_check_run_does_not_key_locations_for_a_baseline(self):
        with mock.patch.object(ratchet, "location", side_effect=ToolError("cannot resolve")) as keyed:
            code, _ = call(qc.main, [str(self.module), "--threshold", "3"], self.root)
        self.assertEqual((code, keyed.call_count), (1, 0))

    def test_a_plain_crap_run_does_not_key_locations_for_a_baseline(self):
        with mock.patch.object(ratchet, "location", side_effect=ToolError("cannot resolve")) as keyed:
            code, _ = call(crap.main, ["--lang", "python", str(self.module), "--no-coverage"], self.root)
        self.assertEqual((code, keyed.call_count), (1, 0))


class PaidDebtLeavesTheBaselineTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.file = self.root / "baseline.json"
        self.module = self.root / "mod.py"

    def baseline(self):
        return json.loads(self.file.read_text())

    def test_a_location_whose_count_reached_zero_or_vanished_owes_nothing(self):
        result = ratchet.judge([finding("zero.py", 0), finding("kept.py", 2)], {"zero.py::f": 3, "gone.py::f": 4, "kept.py::f": 2})
        owed = {v.location.key: ratchet.owes(v) for v in result.verdicts}
        self.assertEqual(owed, {"gone.py::f": False, "kept.py::f": True, "zero.py::f": False})
        self.assertEqual(ratchet.lowered(result, {"zero.py::f": 3, "gone.py::f": 4, "kept.py::f": 2}), {"kept.py::f": 2})

    def test_cc_check_update_drops_a_function_paid_down_to_the_threshold(self):
        argv = [str(self.module), "--threshold", "3", "--baseline", str(self.file)]
        self.module.write_text(branchy("f", 5))
        call(qc.main, [*argv, "--update"], self.root)
        self.module.write_text(branchy("f", 1))
        self.assertEqual(call(qc.main, [*argv, "--update"], self.root)[0], 0)
        self.assertEqual(self.baseline(), {})

    def test_crap_update_drops_a_function_paid_down_below_the_threshold(self):
        coverage = self.root / "coverage.json"
        argv = ["--lang", "python", str(self.module), "--coverage-json", str(coverage), "--baseline", str(self.file)]
        self.module.write_text(branchy("f", 2))
        lines = list(range(1, branchy("f", 2).count("\n") + 1))
        coverage.write_text(json.dumps({"files": {str(self.module): {"executed_lines": [], "missing_lines": lines}}}))
        call(crap.main, [*argv, "--update"], self.root)
        coverage.write_text(json.dumps({"files": {str(self.module): {"executed_lines": lines, "missing_lines": []}}}))
        self.assertEqual(call(crap.main, [*argv, "--update"], self.root)[0], 0)
        self.assertEqual(self.baseline(), {})

    def test_comment_debt_update_drops_a_file_paid_down_to_zero_comment_lines(self):
        self.module.write_text("# one\nx = 1\n")
        subprocess.run(["git", "-C", str(self.root), "add", "mod.py"], check=True)
        cd.main(["--update"], root=self.root, baseline=self.file, out=io.StringIO())
        self.module.write_text("x = 1\n")
        self.assertEqual(cd.main(["--update"], root=self.root, baseline=self.file, out=io.StringIO()), 0)
        self.assertEqual(self.baseline(), {})


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True,
                   capture_output=True)


class UpdateWillNotRecreateABaselineMainHasTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        git(self.root, "init", "-q", "-b", "main")
        self.module = self.root / "mod.py"
        self.module.write_text(branchy("old", 10))
        git(self.root, "add", "mod.py")
        self.file = self.root / "cc.json"

    def scratch(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name).resolve()

    def commit_baseline(self, text):
        self.file.write_text(text)
        git(self.root, "add", "cc.json")
        git(self.root, "commit", "-q", "-m", "baseline")

    def cc_check(self, file):
        return call(qc.main, [str(self.module), "--threshold", "8", "--baseline", str(file), "--update"], self.root)

    def assertRefused(self, code, out, file, restore=None):
        self.assertEqual(code, 2)
        self.assertFalse(file.exists())
        restore = file if restore is None else restore
        refusal = ratchet.MAIN_HAS_THE_BASELINE.format(file=file, restore=restore, branch="main")
        self.assertIn(refusal, out.splitlines())
        self.assertIn(f"git checkout main -- {restore}", refusal)
        self.assertIn("--rerecord", refusal)
        self.assertIn("`tolerated-growth` label", refusal)

    def test_cc_check_update_will_not_recreate_a_deleted_baseline_main_has_and_names_why_in_one_line(self):
        self.commit_baseline('{"mod.py::old": 11}\n')
        self.module.write_text(branchy("old", 10) + "\n\n" + branchy("new", 12))
        self.file.unlink()
        self.assertRefused(*self.cc_check(self.file), self.file)

    def test_crap_update_will_not_recreate_a_deleted_baseline_main_has(self):
        self.commit_baseline('{"mod.py::old": 132}\n')
        coverage = self.root / "coverage.json"
        coverage.write_text(json.dumps({"files": {str(self.module): {"executed_lines": [], "missing_lines": [1]}}}))
        self.file.unlink()
        argv = ["--lang", "python", str(self.module), "--coverage-json", str(coverage), "--baseline", str(self.file)]
        self.assertRefused(*call(crap.main, [*argv, "--update"], self.root), self.file)

    def test_comment_debt_update_will_not_recreate_a_deleted_baseline_main_has(self):
        self.module.write_text("# one\nx = 1\n")
        self.commit_baseline('{"mod.py": 1}\n')
        self.file.unlink()
        out = io.StringIO()
        with redirect_stderr(io.StringIO()):
            code = cd.main(["--update"], root=self.root, baseline=self.file, out=out)
        self.assertRefused(code, out.getvalue(), self.file)

    def test_update_records_a_first_baseline_when_main_has_none(self):
        git(self.root, "commit", "-q", "-m", "code")
        self.assertEqual(self.cc_check(self.file)[0], 0)
        self.assertEqual(json.loads(self.file.read_text()), {"mod.py::old": 11})

    def test_update_records_a_first_baseline_in_a_repo_with_no_commits(self):
        self.assertEqual(self.cc_check(self.file)[0], 0)
        self.assertEqual(json.loads(self.file.read_text()), {"mod.py::old": 11})

    def test_update_records_a_baseline_outside_any_repo_since_no_main_can_hold_it(self):
        self.commit_baseline('{"mod.py::old": 11}\n')
        elsewhere = self.scratch() / "cc.json"
        self.assertEqual(self.cc_check(elsewhere)[0], 0)
        self.assertEqual(json.loads(elsewhere.read_text()), {"mod.py::old": 11})

    def test_update_will_not_recreate_a_baseline_the_main_of_the_other_repo_holding_it_has(self):
        git(self.root, "commit", "-q", "-m", "code")
        other = self.scratch()
        git(other, "init", "-q", "-b", "main")
        file = other / "cc.json"
        file.write_text("{}\n")
        git(other, "add", "cc.json")
        git(other, "commit", "-q", "-m", "baseline")
        file.unlink()
        self.assertRefused(*self.cc_check(file), file)

    def test_update_will_not_recreate_a_baseline_under_another_spelling_where_git_ignores_case(self):
        self.commit_baseline('{"mod.py::old": 11}\n')
        git(self.root, "config", "core.ignorecase", "true")
        self.file.unlink()
        respelled = self.root / "CC.json"
        self.assertRefused(*self.cc_check(respelled), respelled, restore=self.file)

    def test_update_with_a_relative_baseline_path_checks_the_file_it_names(self):
        self.commit_baseline('{"mod.py::old": 11}\n')
        self.file.unlink()
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.root)
        self.assertRefused(*self.cc_check(Path("cc.json")), Path("cc.json"))

    def assertRerecorded(self, code, expected):
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.file.read_text()), expected)

    def test_cc_check_rerecord_records_what_it_measures_and_drops_entries_it_no_longer_finds_with_or_without_the_file(self):
        self.commit_baseline('{"gone.py::f": 20, "mod.py::old": 9}\n')
        self.module.write_text(branchy("old", 10) + "\n\n" + branchy("new", 12))
        for present in (True, False):
            with self.subTest(present=present):
                if not present:
                    self.file.unlink()
                argv = [str(self.module), "--threshold", "8", "--baseline", str(self.file), "--rerecord"]
                self.assertRerecorded(call(qc.main, argv, self.root)[0], {"mod.py::new": 13, "mod.py::old": 11})

    def test_crap_rerecord_records_afresh_when_main_has_the_baseline(self):
        self.commit_baseline('{"mod.py::old": 1}\n')
        coverage = self.root / "coverage.json"
        coverage.write_text(json.dumps({"files": {str(self.module): {"executed_lines": [], "missing_lines": [1]}}}))
        self.file.unlink()
        argv = ["--lang", "python", str(self.module), "--coverage-json", str(coverage), "--baseline", str(self.file)]
        code, _ = call(crap.main, [*argv, "--rerecord"], self.root)
        self.assertEqual(code, 0)
        self.assertEqual(list(json.loads(self.file.read_text())), ["mod.py::old"])
        self.assertGreater(json.loads(self.file.read_text())["mod.py::old"], 1)

    def commit_both_comment_baselines(self):
        self.module.write_text("# one\n# two\nx = 1  # " + SILENCER + "\n")
        self.silencers = self.root / "silencer-baseline.json"
        self.silencers.write_text('{"mod.py": 0}\n')
        git(self.root, "add", "mod.py", "silencer-baseline.json")
        self.commit_baseline('{"mod.py": 3}\n')

    def comment_debt(self, flag):
        out = io.StringIO()
        with redirect_stderr(out):
            code = cd.main([flag], root=self.root, baseline=self.file, out=out)
        return code, out.getvalue()

    def test_comment_debt_rerecord_records_afresh_when_main_has_the_baseline(self):
        self.commit_both_comment_baselines()
        self.file.unlink()
        self.silencers.unlink()
        self.assertRerecorded(self.comment_debt("--rerecord")[0], {"mod.py": 2})
        self.assertEqual(json.loads(self.silencers.read_text()), {"mod.py": 1})

    def test_comment_debt_update_after_main_s_silencer_baseline_is_deleted_writes_nothing_and_refuses(self):
        self.commit_both_comment_baselines()
        self.silencers.unlink()
        before = self.file.read_text()
        code, out = self.comment_debt("--update")
        self.assertEqual(code, 2)
        self.assertFalse(self.silencers.exists())
        self.assertEqual(self.file.read_text(), before)
        self.assertIn(ratchet.MAIN_HAS_THE_BASELINE.format(file=self.silencers, restore=self.silencers, branch="main"),
                      out.splitlines())

    def test_rerecord_without_a_baseline_flag_is_a_usage_error(self):
        for gate, argv in ((qc.main, [str(self.module), "--rerecord"]),
                           (crap.main, ["--lang", "python", str(self.module), "--no-coverage", "--rerecord"])):
            with self.subTest(gate.__module__):
                code, out = call(gate, argv, self.root)
                self.assertEqual(code, 2)
                self.assertIn("--rerecord needs --baseline", out)

    def test_rerecord_and_update_together_are_a_usage_error(self):
        argv = [str(self.module), "--baseline", str(self.file), "--update", "--rerecord"]
        self.assertEqual(call(qc.main, argv, self.root)[0], 2)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cd.main(["--update", "--rerecord"], root=self.root, baseline=self.file, out=io.StringIO())

    def test_update_that_finds_the_baseline_file_present_does_not_look_for_main(self):
        self.commit_baseline('{"mod.py::old": 11}\n')
        with mock.patch.object(ratchet.project_files, "default_branch") as looked:
            self.assertEqual(self.cc_check(self.file)[0], 0)
        looked.assert_not_called()


WRITES = ("--update", "--rerecord")
SILENCER = "prag" + "ma: no cover"


class EveryWayToWriteABaselineKeepsTheBaselineRulesTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        git(self.root, "init", "-q", "-b", "main")
        self.module = self.root / "mod.py"
        self.file = self.root / "baseline.json"

    def stored(self):
        return json.loads(self.file.read_text())

    def silencers(self):
        return json.loads((self.root / "silencer-baseline.json").read_text())

    def cc_check(self, flag):
        self.module.write_text(branchy("old", 10))
        (self.root / "bad.py").write_text("def f(:\n")
        argv = [str(self.module), str(self.root / "bad.py"), "--threshold", "8", "--baseline", str(self.file), flag]
        return call(qc.main, argv, self.root)

    def crap(self, flag):
        self.module.write_text(branchy("old", 10))
        other = self.root / "other.py"
        other.write_text(branchy("g", 2))
        coverage = self.root / "coverage.json"
        coverage.write_text(json.dumps({"files": {str(self.module): {"executed_lines": [], "missing_lines": [1]}}}))
        argv = ["--lang", "python", str(self.module), str(other), "--coverage-json", str(coverage),
                "--baseline", str(self.file), flag]
        return call(crap.main, argv, self.root)

    def comment_debt(self, flag):
        self.module.write_text("# one\ndef f(:\n")
        (self.root / "silencer-baseline.json").write_text('{"mod.py": 1}\n')
        with redirect_stderr(io.StringIO()):
            return cd.main([flag], root=self.root, baseline=self.file, out=io.StringIO()), ""

    def test_every_write_keeps_the_entry_of_an_unmeasured_function_or_file_in_every_gate(self):
        for gate, baseline in ((self.cc_check, {"bad.py::f": 11, "mod.py::old": 11}),
                               (self.crap, {"mod.py::old": 132, "other.py::g": 5}),
                               (self.comment_debt, {"mod.py": 1})):
            for flag in WRITES:
                with self.subTest(gate=gate.__name__, write=flag):
                    self.file.write_text(json.dumps(baseline))
                    self.assertEqual(gate(flag)[0], 1)
                    self.assertEqual(self.stored(), baseline)
                    if gate == self.comment_debt:
                        self.assertEqual(self.silencers(), {"mod.py": 1})

    def test_every_write_keeps_the_entry_of_a_file_outside_what_the_gate_checks(self):
        (self.root / "quality-gates.json").write_text(json.dumps({
            "format_version": 1, "languages": ["python"], "exclude": [],
            "components": {"chosen": [], "declined": []}, "commit_time_limit_seconds": 2,
            "settings": {"no-comments": {"exclude": [], "conventions": []}}}))
        self.module.write_text("# one\n# two\n")
        (self.root / "b.js").write_text("f(); // istanbul ignore next\n")
        for flag in WRITES:
            with self.subTest(write=flag):
                self.file.write_text('{"mod.py": 2, "b.js": 1}\n')
                (self.root / "silencer-baseline.json").write_text('{"b.js": 1}\n')
                with redirect_stderr(io.StringIO()):
                    code = cd.main([flag], root=self.root, baseline=self.file, out=io.StringIO())
                self.assertEqual(code, 0)
                self.assertEqual(self.stored(), {"mod.py": 2, "b.js": 1})
                self.assertEqual(self.silencers(), {"b.js": 1})

    def test_every_write_stops_at_an_unreadable_baseline_and_leaves_it_as_it_was_in_every_gate(self):
        for gate in (self.cc_check, self.crap, self.comment_debt):
            for flag in WRITES:
                with self.subTest(gate=gate.__name__, write=flag):
                    self.file.write_text("{not json\n")
                    self.assertEqual(gate(flag)[0], 2)
                    self.assertEqual(self.file.read_text(), "{not json\n")

    def test_every_write_stops_at_an_unreadable_silencer_baseline_before_writing_the_comment_baseline(self):
        self.module.write_text("# one\n")
        for flag in WRITES:
            with self.subTest(write=flag):
                self.file.write_text('{"mod.py": 5}\n')
                (self.root / "silencer-baseline.json").write_text("{not json\n")
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(cd.main([flag], root=self.root, baseline=self.file, out=io.StringIO()), 2)
                self.assertEqual(self.stored(), {"mod.py": 5})


class CcCheckRatchetTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "pkg").mkdir()
        self.module = self.root / "pkg" / "mod.py"
        self.file = self.root / "cc-baseline.json"

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, *functions):
        self.module.write_text("\n\n".join(functions))

    def gate(self, *extra):
        argv = [str(self.root / "pkg"), "--threshold", "3", "--baseline", str(self.file), *extra]
        return call(qc.main, argv, self.root)

    def baseline(self):
        return json.loads(self.file.read_text())

    def test_the_check_refuses_to_run_without_a_baseline_file(self):
        self.put(branchy("f", 5))
        code, out = self.gate()
        self.assertEqual(code, 2)
        self.assertIn("--update", out)
        self.assertFalse(self.file.exists())

    def test_a_baselined_function_whose_file_stops_parsing_is_unmeasured_kept_and_not_reported_as_paid(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put("def f(:\n")
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("UNMEASURED pkg/mod.py: " + complexity_scan.UNREAD, out)
        self.assertNotIn("PAID", out)
        self.assertEqual(self.gate("--update")[0], 1)
        self.assertEqual(self.baseline(), {"pkg/mod.py::f": 6})

    def test_an_unmeasured_file_gets_the_advice_for_files_and_not_the_advice_for_coverage(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put("def f(:\n")
        out = self.gate()[1]
        self.assertIn(ratchet.UNREAD_ADVICE, out)
        self.assertNotIn(ratchet.UNMEASURED_ADVICE, out)

    def test_a_python_file_radon_cannot_parse_gets_no_advice_about_a_file_lizard_stopped_reading(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put("def f(:\n")
        out = self.gate()[1]
        self.assertIn("UNMEASURED pkg/mod.py: " + complexity_scan.UNREAD, out)
        self.assertNotIn("lizard stopped reading", out)

    def test_the_baselined_function_is_scored_again_once_its_file_parses(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put("def f(:\n")
        self.gate("--update")
        self.put(branchy("f", 5))
        self.assertEqual(self.gate()[0], 0)

    def test_update_without_a_baseline_flag_is_a_usage_error(self):
        self.put(branchy("f", 5))
        code, _ = call(qc.main, [str(self.root), "--update"], self.root)
        self.assertEqual(code, 2)

    def test_the_first_update_records_only_functions_over_the_threshold(self):
        self.put(branchy("f", 5), branchy("g", 1))
        self.assertEqual(self.gate("--update")[0], 0)
        self.assertEqual(self.baseline(), {"pkg/mod.py::f": 6})
        self.assertEqual(self.gate()[0], 0)

    def test_baseline_keys_are_relative_to_the_repo_root_so_the_file_is_portable(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        for name in self.baseline():
            self.assertFalse(name.startswith("/"), name)
            self.assertNotIn(self.tmp.name, name)

    def test_a_function_behind_a_symlinked_folder_shows_its_link_path_and_is_baselined_by_its_real_path(self):
        (self.root / "pkg" / "real").mkdir()
        (self.root / "pkg" / "real" / "inner.py").write_text(branchy("g", 5))
        os.symlink(self.root / "pkg" / "real", self.root / "pkg" / "app")
        app = str(self.root / "pkg" / "app")
        _, shown = call(qc.main, [app, "--threshold", "3", "--format", "json"], self.root)
        call(qc.main, [app, "--threshold", "3", "--baseline", str(self.file), "--update"], self.root)
        self.assertEqual(([r["file"] for r in json.loads(shown)], self.baseline()), ([f"{app}/inner.py"], {"pkg/real/inner.py::g": 6}))

    def test_argument_order_does_not_change_which_keys_a_baseline_holds(self):
        (self.root / "pkg" / "real").mkdir()
        (self.root / "pkg" / "real" / "inner.py").write_text(branchy("g", 5))
        os.symlink(self.root / "pkg" / "real", self.root / "pkg" / "app")
        base = ["--threshold", "3", "--baseline", str(self.file)]
        self.assertEqual(call(qc.main, [str(self.root / "pkg"), *base, "--update"], self.root)[0], 0)
        before = self.baseline()
        code, out = call(qc.main, [str(self.root / "pkg" / "app"), str(self.root / "pkg"), *base], self.root)
        self.assertEqual((code, before), (0, {"pkg/real/inner.py::g": 6}))

    def test_a_method_is_keyed_by_its_class(self):
        self.put("class A:\n" + branchy("m", 5, indent="    "))
        self.gate("--update")
        self.assertIn("pkg/mod.py::A.m", self.baseline())

    def test_a_new_function_over_the_threshold_fails_the_check(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("f", 5), branchy("g", 4))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("FAIL pkg/mod.py::g: 5, new", out)

    def test_a_baselined_function_whose_score_rose_fails_the_check(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("f", 6))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("FAIL pkg/mod.py::f: 7, baseline allows 6", out)

    def test_a_renamed_function_counts_as_new(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("renamed", 5))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("pkg/mod.py::renamed: 6, new", out)

    def test_a_moved_function_counts_as_new(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.module.rename(self.root / "pkg" / "other.py")
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("pkg/other.py::f: 6, new", out)

    def test_a_score_that_fell_fails_until_update_records_it(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("f", 4))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("PAID pkg/mod.py::f: now 5, baseline still says 6", out)
        self.assertEqual(self.gate("--update")[0], 0)
        self.assertEqual(self.baseline(), {"pkg/mod.py::f": 5})
        self.assertEqual(self.gate()[0], 0)

    def test_a_function_that_drops_to_the_threshold_fails_until_update_removes_it(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("f", 2))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("at or below the threshold", out)
        self.gate("--update")
        self.assertEqual(self.baseline(), {})
        self.assertEqual(self.gate()[0], 0)

    def test_update_never_raises_a_score(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("f", 6))
        code, _ = self.gate("--update")
        self.assertEqual(code, 1)
        self.assertEqual(self.baseline(), {"pkg/mod.py::f": 6})

    def test_update_never_adds_a_new_function(self):
        self.put(branchy("f", 5))
        self.gate("--update")
        self.put(branchy("f", 5), branchy("g", 4))
        code, _ = self.gate("--update")
        self.assertEqual(code, 1)
        self.assertEqual(self.baseline(), {"pkg/mod.py::f": 6})

    def test_several_paths_are_checked_in_one_run(self):
        (self.root / "a.py").write_text(branchy("a", 5))
        (self.root / "b.py").write_text(branchy("b", 5))
        argv = [str(self.root / "a.py"), str(self.root / "b.py"), "--threshold", "3", "--format", "json"]
        code, out = call(qc.main, argv, self.root)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(r["name"] for r in json.loads(out)), ["a", "b"])

    def test_a_missing_path_among_several_is_an_error(self):
        (self.root / "a.py").write_text(branchy("a", 1))
        code, _ = call(qc.main, [str(self.root / "a.py"), str(self.root / "nope")], self.root)
        self.assertEqual(code, 2)


class CrapRatchetTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.module = self.root / "mod.py"
        self.coverage = self.root / "coverage.json"
        self.file = self.root / "crap-baseline.json"

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, *functions):
        text = "\n\n".join(functions)
        self.module.write_text(text)
        lines = list(range(1, text.count("\n") + 2))
        files = {str(self.module): {"executed_lines": [], "missing_lines": lines}}
        self.coverage.write_text(json.dumps({"files": files}))

    def gate(self, *extra):
        argv = ["--lang", "python", str(self.module), "--coverage-json", str(self.coverage),
                "--baseline", str(self.file), *extra]
        return call(crap.main, argv, self.root)

    def baseline(self):
        return json.loads(self.file.read_text())

    def test_crap_refuses_a_baseline_without_coverage(self):
        self.put(branchy("f", 2))
        argv = ["--lang", "python", str(self.module), "--no-coverage", "--baseline", str(self.file)]
        code, out = call(crap.main, argv, self.root)
        self.assertEqual(code, 2)
        self.assertIn("needs coverage", out)

    def test_crap_records_failing_functions_and_fails_on_a_new_one(self):
        self.put(branchy("f", 2))
        self.assertEqual(self.gate("--update")[0], 0)
        self.assertEqual(self.baseline(), {"mod.py::f": 12.0})
        self.assertEqual(self.gate()[0], 0)
        self.put(branchy("f", 2), branchy("g", 2))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("FAIL mod.py::g: 12.0, new", out)

    def test_crap_fails_when_a_baselined_score_rises(self):
        self.put(branchy("f", 2))
        self.gate("--update")
        self.put(branchy("f", 3))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("baseline allows 12.0", out)

    def unmeasured_gate(self, *extra):
        other = self.root / "other.py"
        other.write_text(branchy("g", 2))
        argv = ["--lang", "python", str(self.module), str(other), "--coverage-json", str(self.coverage),
                "--baseline", str(self.file), *extra]
        return call(crap.main, argv, self.root)

    def test_update_records_measured_functions_adds_no_entry_for_an_unmeasured_one_and_fails_naming_it(self):
        self.put(branchy("f", 2))
        code, out = self.unmeasured_gate("--update")
        self.assertEqual(code, 1)
        self.assertEqual(self.baseline(), {"mod.py::f": 12.0})
        self.assertIn("UNMEASURED other.py::g", out)

    def test_an_entry_for_a_function_that_becomes_unmeasured_is_kept_and_not_reported_as_paid(self):
        self.put(branchy("f", 2))
        self.gate("--update")
        self.coverage.write_text(json.dumps({"files": {}}))
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("UNMEASURED mod.py::f", out)
        self.assertNotIn("PAID", out)
        self.assertEqual(self.gate("--update")[0], 1)
        self.assertEqual(self.baseline(), {"mod.py::f": 12.0})

    def test_update_still_lowers_measured_entries_while_another_function_is_unmeasured(self):
        self.put(branchy("f", 3))
        self.gate("--update")
        self.put(branchy("f", 2))
        self.assertEqual(self.unmeasured_gate("--update")[0], 1)
        self.assertEqual(self.baseline(), {"mod.py::f": 12.0})

    def test_a_check_with_only_baselined_measured_functions_still_passes(self):
        self.put(branchy("f", 2))
        self.gate("--update")
        code, out = self.gate()
        self.assertEqual(code, 0)
        self.assertNotIn("UNMEASURED", out)


TYPESCRIPT_BRANCHY = "function g(x) {\n  if (x == 0) { return 0; }\n  if (x == 1) { return 1; }\n  return -1;\n}\n"
SWIFT_BRANCHY = "func g(x: Int) -> Int {\n  if x == 0 { return 0 }\n  if x == 1 { return 1 }\n  return -1\n}\n"
UNOWNED_ENTRY = {"tools/build.rs::main": 9}


class SharedBaseline:

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(os.path.realpath(self.tmp.name))
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_sources()

    def baseline(self):
        return json.loads(self.file.read_text())

    def hold(self, entries):
        self.file.write_text(json.dumps(entries))

    def both(self):
        return {**self.first_entry, **self.second_entry}

    def test_a_second_languages_rerecord_adds_its_entries_beside_the_first_languages(self):
        self.assertEqual(self.gate(self.first, "--update")[0], 0)
        self.assertEqual(self.baseline(), self.first_entry)
        self.assertEqual(self.gate(self.second, "--rerecord")[0], 0)
        self.assertEqual(self.baseline(), self.both())

    def test_a_rerecord_of_one_language_keeps_the_other_languages_entries(self):
        self.hold(self.both())
        self.assertEqual(self.gate(self.second, "--rerecord")[0], 0)
        self.assertEqual(self.baseline(), self.both())

    def test_a_plain_check_of_either_language_on_the_shared_file_passes_without_calling_the_other_paid(self):
        self.hold(self.both())
        for language in (self.first, self.second):
            with self.subTest(language=language):
                code, out = self.gate(language)
                self.assertEqual(code, 0, out)
                self.assertNotIn("PAID", out)

    def test_an_update_of_either_language_keeps_the_other_languages_entries(self):
        self.hold(self.both())
        for language in (self.first, self.second):
            with self.subTest(language=language):
                self.assertEqual(self.gate(language, "--update")[0], 0)
                self.assertEqual(self.baseline(), self.both())

    def test_an_entry_whose_file_no_run_owns_survives_every_run(self):
        self.hold({**self.both(), **UNOWNED_ENTRY})
        for language in (self.first, self.second):
            for extra in ((), ("--update",), ("--rerecord",)):
                with self.subTest(language=language, extra=extra):
                    self.assertEqual(self.gate(language, *extra)[0], 0)
                    self.assertEqual(self.baseline(), {**self.both(), **UNOWNED_ENTRY})


class CcCheckSharedBaselineTest(SharedBaseline, unittest.TestCase):
    first, second = "python", "typescript"
    first_entry = {"pkg/a.py::f": 6}
    second_entry = {"pkg/b.ts::g": 3}

    def write_sources(self):
        (self.root / "pkg").mkdir()
        (self.root / "pkg" / "a.py").write_text(branchy("f", 5))
        (self.root / "pkg" / "b.ts").write_text(TYPESCRIPT_BRANCHY)
        self.file = self.root / "cc-baseline.json"

    def gate(self, language, *extra):
        argv = ["--lang", language, str(self.root / "pkg"), "--threshold", "2", "--baseline", str(self.file), *extra]
        return call(qc.main, argv, self.root)


class CrapSharedBaseline(SharedBaseline):
    first = "python"
    first_entry = {"a.py::f": 12.0}
    second_entry = {"b.ts::g": 12.0}

    def write_sources(self):
        self.file = self.root / "crap-baseline.json"
        self.python = self.root / "a.py"
        self.python.write_text(branchy("f", 2))
        self.python_coverage = self.root / "coverage.json"
        lines = list(range(1, branchy("f", 2).count("\n") + 2))
        self.python_coverage.write_text(json.dumps({"files": {str(self.python): {"executed_lines": [],
                                                                                   "missing_lines": lines}}}))
        self.write_second()

    def gate(self, language, *extra):
        given = self.python_run() if language == "python" else self.second_run()
        return self.called([*given, "--baseline", str(self.file), *extra])

    def called(self, argv):
        return call(crap.main, argv, self.root)

    def python_run(self):
        return ["--lang", "python", str(self.python), "--coverage-json", str(self.python_coverage)]


class CrapPythonWithTypescriptSharedBaselineTest(CrapSharedBaseline, unittest.TestCase):
    second = "typescript"

    def write_second(self):
        self.typescript = self.root / "b.ts"
        self.typescript.write_text(TYPESCRIPT_BRANCHY)
        self.istanbul = self.root / "coverage-final.json"
        statements = {"statementMap": {str(n): {"start": {"line": n + 1}} for n in range(4)},
                      "s": {str(n): 0 for n in range(4)}}
        self.istanbul.write_text(json.dumps({str(self.typescript): {"fnMap": {}, "branchMap": {}, "b": {},
                                                                     **statements}}))

    def second_run(self):
        return ["--lang", "typescript", str(self.typescript), "--istanbul-json", str(self.istanbul)]


class CrapPythonWithSwiftSharedBaselineTest(CrapSharedBaseline, unittest.TestCase):
    second = "swift"
    second_entry = {"App.swift::g": 12.0}

    def write_second(self):
        self.swift = self.root / "App.swift"
        self.swift.write_text(SWIFT_BRANCHY)

    def second_run(self):
        return ["--lang", "swift", str(self.swift), "--xcresult", str(self.root / "r.xcresult")]

    def called(self, argv):
        report = {"targets": [{"files": [{"path": str(self.swift), "functions": [
            {"name": "g(x:)", "lineNumber": 1, "lineCoverage": 0.0}]}]}]}
        listed = subprocess.CompletedProcess([], 0, stdout=json.dumps(report).encode("utf-8"), stderr=b"")
        with mock.patch.object(xccov_reader, "run", return_value=listed):
            return super().called(argv)


class EmptyBaselineFlagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.module = self.root / "mod.py"
        self.module.write_text(branchy("f", 2))
        self.coverage = self.root / "coverage.json"
        self.coverage.write_text(json.dumps({"files": {}}))

    def test_crap_refuses_an_empty_or_whitespace_only_baseline_naming_the_flag(self):
        for value in ("", "  "):
            with self.subTest(value=value):
                argv = ["--lang", "python", str(self.module), "--coverage-json", str(self.coverage), "--baseline", value]
                code, out = call(crap.main, argv, self.root)
                self.assertEqual(code, 2)
                self.assertIn("[crap] --baseline was given an empty path", out)

    def test_cc_check_refuses_an_empty_or_whitespace_only_baseline_naming_the_flag(self):
        for value in ("", "  "):
            with self.subTest(value=value):
                code, out = call(qc.main, [str(self.module), "--baseline", value], self.root)
                self.assertEqual(code, 2)
                self.assertIn("ERROR: --baseline was given an empty path", out)


class RunGateTest(unittest.TestCase):
    def test_the_exit_code_of_the_result_a_gate_returns_is_passed_through(self):
        failed = ratchet.Result((ratchet.Verdict(ratchet.Location("a.py"), ratchet.Outcome.FAILED),))
        self.assertEqual(ratchet.run_gate(lambda argv, root: failed, ["x"], None, "[t] "), 1)

    def test_a_tool_error_is_printed_after_the_tag_and_becomes_exit_code_2(self):
        def gate(argv, root):
            raise ToolError("path not found: x")

        err = io.StringIO()
        with redirect_stderr(err):
            code = ratchet.run_gate(gate, [], None, "[t] ")
        self.assertEqual((code, err.getvalue()), (2, "[t] path not found: x\n"))

    def test_an_untagged_tool_error_is_printed_without_the_tag(self):
        def gate(argv, root):
            raise Untagged("No Python files found.")

        err = io.StringIO()
        with redirect_stderr(err):
            code = ratchet.run_gate(gate, [], None, "[t] ")
        self.assertEqual((code, err.getvalue()), (2, "No Python files found.\n"))

    def test_an_error_that_is_not_a_tool_error_is_not_caught(self):
        def gate(argv, root):
            raise ValueError("bug")

        with self.assertRaises(ValueError):
            ratchet.run_gate(gate, [], None, "[t] ")


NOT_A_REPO = (
    "not inside a git repository: quality-gates looks at the files git would commit, "
    "so run it inside the project's repository, or run `git init` there first"
)
STALE_MTIME = 1_000_000_000


class CouldNotRunTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name))
        self.module = self.root / "m.py"
        self.module.write_text(branchy("f", 3))
        self.missing = self.root / "missing.json"
        self.report = self.root / "cov.json"
        self.report.write_text('{"files": {}}')

    def repo(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "add", "m.py"], check=True)

    def working_in_the_folder(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.root)

    def tried(self, run):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = run()
        outcomes = [v.outcome for v in result.verdicts]
        return outcomes, ratchet.exit_code(result), (out.getvalue(), err.getvalue())

    def assertDidNotRun(self, run, message):
        outcomes, code, streams = self.tried(run)
        self.assertEqual((outcomes, code), ([ratchet.Outcome.DID_NOT_RUN], 2))
        self.assertTrue(any(shown.endswith(message) for shown in streams), streams)

    def cc_check(self, *argv):
        return lambda: ratchet.result_of(qc.gate, list(argv), None, qc.ERROR_TAG)

    def crap(self, *argv):
        return lambda: ratchet.result_of(crap.gate, ["--lang", "python", *argv], None, crap.TAG)

    def comment_debt(self, *argv):
        return lambda: ratchet.result_of(functools.partial(cd.gate, out=sys.stdout), list(argv), None, cd.TAG, sys.stdout)

    def test_a_missing_baseline_did_not_run_in_cc_check(self):
        self.repo()
        self.assertDidNotRun(
            self.cc_check(str(self.module), "--baseline", str(self.missing)),
            f"No baseline at {self.missing}. Run with --update to create one.\n",
        )

    def test_a_missing_baseline_did_not_run_in_crap(self):
        self.repo()
        self.assertDidNotRun(
            self.crap(str(self.module), "--coverage-json", str(self.report), "--baseline", str(self.missing)),
            f"No baseline at {self.missing}. Run with --update to create one.\n",
        )

    def test_a_missing_baseline_did_not_run_in_comment_debt(self):
        self.repo()
        self.working_in_the_folder()
        self.assertDidNotRun(
            self.comment_debt("--baseline", str(self.missing)),
            f"No baseline at {self.missing}. Run with --update to create one.\n",
        )

    def test_an_empty_baseline_path_did_not_run_in_comment_debt(self):
        self.assertDidNotRun(self.comment_debt("--baseline", ""), "--baseline was given an empty path\n")

    def test_a_directory_that_is_not_a_git_repository_did_not_run_in_cc_check(self):
        self.working_in_the_folder()
        self.assertDidNotRun(self.cc_check("m.py"), f"ERROR: {NOT_A_REPO}\n")

    def test_a_directory_that_is_not_a_git_repository_did_not_run_in_crap(self):
        self.working_in_the_folder()
        self.assertDidNotRun(self.crap("m.py", "--no-coverage"), f"[crap] {NOT_A_REPO}\n")

    def test_a_directory_that_is_not_a_git_repository_did_not_run_in_comment_debt(self):
        self.working_in_the_folder()
        self.assertDidNotRun(self.comment_debt(), f"comment-debt: {NOT_A_REPO}\n")

    def test_a_missing_coverage_report_did_not_run_in_crap(self):
        self.repo()
        self.assertDidNotRun(
            self.crap(str(self.module), "--coverage-json", str(self.missing)),
            f"[crap] cannot open coverage file: [Errno 2] No such file or directory: '{self.missing}'\n",
        )

    def test_a_stale_coverage_report_with_strict_freshness_did_not_run_in_crap(self):
        self.repo()
        os.utime(self.report, (STALE_MTIME, STALE_MTIME))
        self.assertDidNotRun(
            self.crap(str(self.module), "--coverage-json", str(self.report), "--strict-freshness"),
            "[crap] ⚠️  coverage file may be stale: cov.json is older than the newest source file\n",
        )

    def test_nothing_to_scan_did_not_run_in_cc_check(self):
        self.repo()
        (self.root / "empty").mkdir()
        self.assertDidNotRun(self.cc_check(str(self.root / "empty")), "No Python files found.\n")

    def test_nothing_to_scan_did_not_run_in_crap(self):
        self.repo()
        (self.root / "empty").mkdir()
        self.assertDidNotRun(
            self.crap(str(self.root / "empty"), "--no-coverage"),
            "  Use --allow-empty to suppress this error.\n",
        )


if __name__ == "__main__":
    unittest.main()
