import errno
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch

from quality_gates import comment_debt, project_files, setup_choices
from quality_gates.errors import ToolError
from quality_gates.manifest import BrokenFileError


@contextmanager
def deny_stat(path):
    stat = Path.stat

    def stat_file(candidate, *args, **kwargs):
        if candidate == path:
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return stat(candidate, *args, **kwargs)

    with patch.object(Path, "stat", stat_file):
        yield


class InaccessiblePaths(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_choice_reports_an_unreadable_file(self):
        choice = self.root / project_files.CHOICE_FILE
        with deny_stat(choice), self.assertRaisesRegex(BrokenFileError, "cannot be read.*Permission denied"):
            project_files.read_choice(self.root)

    def test_status_distinguishes_inaccessible_and_missing_files(self):
        with deny_stat(self.root / "blocked.py"):
            self.assertEqual(project_files.file_state(self.root, "blocked.py"), project_files.UNREADABLE)
            self.assertEqual(project_files.file_state(self.root, "deleted.py"), project_files.MISSING)

    def test_comment_debt_keeps_an_inaccessible_file_unmeasured(self):
        with deny_stat(self.root / "blocked.py"):
            measured = comment_debt.measure(self.root, {"blocked.py": str, "deleted.py": str})
        self.assertEqual(measured, {"blocked.py": None})

    def test_setup_does_not_treat_an_inaccessible_silencer_baseline_as_new(self):
        baseline = project_files.silencer_baseline(self.root)
        with deny_stat(baseline), self.assertRaisesRegex(ToolError, "Permission denied"):
            setup_choices.silencer_names(self.root, SimpleNamespace(choice=None), {"python"})

    def test_an_inaccessible_explicit_path_is_not_reported_missing(self):
        blocked = self.root / "blocked.py"
        with deny_stat(blocked), self.assertRaisesRegex(ToolError, "Permission denied"):
            project_files.files_in_scope([blocked], self.root)

    def test_an_inaccessible_template_file_is_reported_unreadable(self):
        name = PurePosixPath(".github/ISSUE_TEMPLATE/escaped.md")
        with deny_stat(self.root / name):
            self.assertEqual(project_files.unusable_file(self.root, name), f"{name} cannot be read as text")

    def test_an_inaccessible_template_folder_is_reported_unreadable(self):
        folder = PurePosixPath(".github/ISSUE_TEMPLATE")
        with deny_stat(self.root / folder):
            self.assertEqual(project_files.not_a_folder(self.root, folder), f"{folder} cannot be read")

    def test_an_inaccessible_planned_path_is_reported_unresolvable(self):
        name = PurePosixPath(".github/pull_request_template.md")
        with deny_stat(self.root / name):
            self.assertEqual(project_files.leads_outside(self.root, name), f"{name} cannot be resolved")

    def test_an_inaccessible_marker_stops_detection_with_a_tool_error_naming_it(self):
        marker = "pyproject.toml"
        scope = SimpleNamespace(listed={marker}, excluded=())
        with deny_stat(self.root / marker), \
                self.assertRaisesRegex(ToolError, "^pyproject.toml: cannot be read: Permission denied$"):
            project_files.marker_files(self.root, scope)
