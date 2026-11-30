import re
import tempfile
import unittest
from pathlib import Path

from quality_gates import comment_debt as cd

CORPUS = Path(__file__).resolve().parent / "fixtures" / "comments"
EXPECTED_FAILURE = "xfail"
LINES_MARK = "lines-"
NO_LINES = "none"
HIDDEN = "."
NO_FINAL_NEWLINE_CASE = "an-empty-delimiter-heredoc-with-no-final-newline-runs-to-the-end-of-the-file.lines-none.sh"


def name_marks(case):
    return case.name.split(".")[1:-1]


def expected_lines(case):
    marks = [mark for mark in name_marks(case) if mark.startswith(LINES_MARK)]
    if len(marks) != 1:
        raise ValueError(f"{case.name}: name it <what>.{LINES_MARK}<comment lines, dash between>|{NO_LINES}[.{EXPECTED_FAILURE}].<extension>")
    lines = marks[0][len(LINES_MARK):]
    numbers = [] if lines == NO_LINES else [int(line) for line in lines.split("-")]
    if any(later <= earlier for earlier, later in zip(numbers, numbers[1:])):
        raise ValueError(f"{case.name}: comment lines go in increasing order, none twice")
    return numbers


def is_expected_failure(case):
    return EXPECTED_FAILURE in name_marks(case)


def corpus_cases():
    folders = sorted(folder for folder in CORPUS.iterdir() if folder.is_dir())
    return [case for folder in folders for case in sorted(folder.iterdir())
            if case.is_file() and not case.name.startswith(HIDDEN)]


def method_name(case):
    return "test_" + re.sub(r"\W", "_", f"{case.parent.name}_{case.name}")


def check(case, root=CORPUS):
    def test(self):
        reading = cd.LANGUAGES[case.parent.name].reading(case.read_text(encoding="utf-8"), ())
        self.assertEqual(sorted(reading.debt), expected_lines(case), case.relative_to(root).as_posix())
    return unittest.expectedFailure(test) if is_expected_failure(case) else test


def corpus_tests(cases):
    owners = {}
    for case in cases:
        name = method_name(case)
        if name in owners:
            raise ValueError(f"{owners[name]} and {case.name} both become the test {name}")
        owners[name] = case.name
    return {method_name(case): check(case) for case in cases}


class CommentCorpus(unittest.TestCase):

    def test_every_comment_language_has_a_corpus_folder(self):
        self.assertEqual(sorted(folder.name for folder in CORPUS.iterdir() if folder.is_dir()), sorted(cd.LANGUAGES))

    def test_the_empty_delimiter_heredoc_file_has_no_final_newline_because_that_is_the_case(self):
        case = CORPUS / "shell" / NO_FINAL_NEWLINE_CASE
        self.assertFalse(case.read_bytes().endswith(b"\n"))


def run_case(file_name, source):
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root) / "shell"
        folder.mkdir()
        case = folder / file_name
        case.write_text(source, encoding="utf-8")
        scratch = type("Scratch", (unittest.TestCase,), {"test_case": check(case, Path(root))})
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(scratch).run(result)
    return result


class CorpusMarks(unittest.TestCase):

    def test_a_file_whose_comment_lines_match_its_name_passes(self):
        result = run_case("a-comment.lines-2-3.sh", "echo hi\n# why\n# and\n")
        self.assertEqual((result.wasSuccessful(), result.testsRun), (True, 1))

    def test_a_file_with_no_comment_lines_passes_when_its_name_says_none(self):
        result = run_case("a-comment.lines-none.sh", "echo hi\n")
        self.assertEqual((result.wasSuccessful(), result.testsRun), (True, 1))

    def test_a_file_with_more_comment_lines_than_its_name_says_fails(self):
        result = run_case("a-comment.lines-1.sh", "# why\n# and\n")
        self.assertEqual((len(result.failures), result.wasSuccessful()), (1, False))

    def test_a_file_with_fewer_comment_lines_than_its_name_says_fails(self):
        result = run_case("a-comment.lines-1-2.sh", "# why\n")
        self.assertEqual((len(result.failures), result.wasSuccessful()), (1, False))

    def test_a_file_with_the_right_number_of_comment_lines_on_the_wrong_lines_fails(self):
        result = run_case("a-comment.lines-2.sh", "# why\necho hi\n")
        self.assertEqual((len(result.failures), result.wasSuccessful()), (1, False))

    def test_a_file_named_none_that_holds_a_comment_fails(self):
        result = run_case("a-comment.lines-none.sh", "# why\n")
        self.assertEqual((len(result.failures), result.wasSuccessful()), (1, False))

    def test_an_expected_failure_that_still_reads_wrong_is_reported_as_an_expected_failure(self):
        result = run_case("a-comment.lines-2.xfail.sh", "# why\n")
        self.assertEqual((len(result.expectedFailures), result.wasSuccessful()), (1, True))

    def test_an_expected_failure_that_now_reads_right_is_reported_as_an_unexpected_success(self):
        result = run_case("a-comment.lines-1.xfail.sh", "# why\n")
        self.assertEqual((len(result.unexpectedSuccesses), result.wasSuccessful()), (1, False))

    def test_a_file_name_without_comment_lines_is_refused(self):
        result = run_case("a-comment.sh", "# why\n")
        self.assertEqual(len(result.errors), 1)

    def test_a_file_name_with_two_comment_line_marks_is_refused(self):
        result = run_case("a-comment.lines-1.lines-2.sh", "# why\n")
        self.assertEqual(len(result.errors), 1)

    def test_a_file_name_with_a_comment_line_mark_that_is_not_numbers_is_refused(self):
        result = run_case("a-comment.lines-one.sh", "# why\n")
        self.assertEqual(len(result.errors), 1)

    def test_a_file_name_with_comment_lines_out_of_order_is_refused(self):
        result = run_case("a-comment.lines-5-2.sh", "# why\n\n\n\n# and\n")
        self.assertEqual(len(result.errors), 1)

    def test_a_file_name_with_the_same_comment_line_twice_is_refused(self):
        result = run_case("a-comment.lines-2-2.sh", "echo hi\n# why\n")
        self.assertEqual(len(result.errors), 1)

    def test_a_count_in_a_file_name_is_refused_because_it_names_no_lines(self):
        result = run_case("a-comment.1.sh", "# why\n")
        self.assertEqual(len(result.errors), 1)

    def test_two_files_whose_names_differ_only_in_punctuation_are_refused(self):
        cases = [CORPUS / "rust" / "a-b.lines-none.rs", CORPUS / "rust" / "a_b.lines-none.rs"]
        with self.assertRaises(ValueError):
            corpus_tests(cases)

    def test_two_files_with_different_names_become_two_tests(self):
        cases = [CORPUS / "rust" / "a-b.lines-none.rs", CORPUS / "rust" / "a-c.lines-none.rs"]
        self.assertEqual(len(corpus_tests(cases)), 2)

    def test_two_files_with_one_name_in_different_folders_become_two_tests(self):
        cases = [CORPUS / "rust" / "a-b.lines-none.rs", CORPUS / "swift" / "a-b.lines-none.rs"]
        self.assertEqual(len(corpus_tests(cases)), 2)


for name, test in corpus_tests(corpus_cases()).items():
    setattr(CommentCorpus, name, test)
