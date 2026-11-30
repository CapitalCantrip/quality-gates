import re
import tempfile
import unittest
from pathlib import Path

from quality_gates import comment_debt as cd

CORPUS = Path(__file__).resolve().parent / "fixtures" / "comments"
EXPECTED_FAILURE = "xfail"
HIDDEN = "."


def name_marks(case):
    return case.name.split(".")[1:-1]


def expected_count(case):
    counts = [mark for mark in name_marks(case) if mark.isdigit()]
    if len(counts) != 1:
        raise ValueError(f"{case.name}: name it <what>.<expected comment lines>[.{EXPECTED_FAILURE}].<extension>")
    return int(counts[0])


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
        self.assertEqual(len(reading.debt), expected_count(case), case.relative_to(root).as_posix())
    return unittest.expectedFailure(test) if is_expected_failure(case) else test


class CommentCorpus(unittest.TestCase):

    def test_every_comment_language_has_a_corpus_folder(self):
        self.assertEqual(sorted(folder.name for folder in CORPUS.iterdir() if folder.is_dir()), sorted(cd.LANGUAGES))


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

    def test_a_file_whose_count_matches_its_name_passes(self):
        result = run_case("a-comment.1.sh", "# why\n")
        self.assertEqual((result.wasSuccessful(), result.testsRun), (True, 1))

    def test_a_file_whose_count_differs_from_its_name_fails(self):
        result = run_case("a-comment.2.sh", "# why\n")
        self.assertEqual((len(result.failures), result.wasSuccessful()), (1, False))

    def test_an_expected_failure_that_still_reads_wrong_is_reported_as_an_expected_failure(self):
        result = run_case("a-comment.2.xfail.sh", "# why\n")
        self.assertEqual((len(result.expectedFailures), result.wasSuccessful()), (1, True))

    def test_an_expected_failure_that_now_reads_right_is_reported_as_an_unexpected_success(self):
        result = run_case("a-comment.1.xfail.sh", "# why\n")
        self.assertEqual((len(result.unexpectedSuccesses), result.wasSuccessful()), (1, False))

    def test_a_file_name_without_a_count_is_refused(self):
        result = run_case("a-comment.sh", "# why\n")
        self.assertEqual(len(result.errors), 1)

    def test_a_file_name_with_two_counts_is_refused(self):
        result = run_case("a-comment.1.2.sh", "# why\n")
        self.assertEqual(len(result.errors), 1)


def add_cases(suite_class):
    for case in corpus_cases():
        setattr(suite_class, method_name(case), check(case))


add_cases(CommentCorpus)
