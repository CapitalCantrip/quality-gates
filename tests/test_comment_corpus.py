import re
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


def check(case):
    def test(self):
        reading = cd.LANGUAGES[case.parent.name].reading(case.read_text(encoding="utf-8"), ())
        self.assertEqual(len(reading.debt), expected_count(case), case.relative_to(CORPUS).as_posix())
    return unittest.expectedFailure(test) if is_expected_failure(case) else test


class CommentCorpus(unittest.TestCase):

    def test_every_comment_language_has_a_corpus_folder(self):
        self.assertEqual(sorted(folder.name for folder in CORPUS.iterdir() if folder.is_dir()), sorted(cd.LANGUAGES))


def add_cases(suite_class):
    for case in corpus_cases():
        setattr(suite_class, method_name(case), check(case))


add_cases(CommentCorpus)
