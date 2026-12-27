import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "src" / "quality_gates" / "hooks"
WRITES_BYTECODE = sys.dont_write_bytecode
sys.path.insert(0, str(HOOKS))
try:
    import label_guard
finally:
    sys.path.remove(str(HOOKS))
    sys.dont_write_bytecode = WRITES_BYTECODE

LABELS = ("tolerated-growth", "loosening")
SCRIPT_ADVICE = "If this is text inside a script, write it to a file with the Write tool."
ISSUE = "repos/o/r/issues/5"


def verdict(command):
    stderr = io.StringIO()
    payload = io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
    return label_guard.main(payload, stderr), stderr.getvalue()


def run_script(folder, payload):
    return subprocess.run([sys.executable, str(folder / "label_guard.py")], input=payload, capture_output=True,
                          text=True, timeout=20)


class Verdicts(unittest.TestCase):
    def assert_refused(self, *commands):
        for command in commands:
            with self.subTest(command):
                self.assertEqual(verdict(command)[0], 2)

    def assert_passes(self, *commands):
        for command in commands:
            with self.subTest(command):
                self.assertEqual(verdict(command), (0, ""))


class AddingABuildersLabelIsRefused(Verdicts):
    def test_editing_a_pull_request_to_add_either_label_is_refused(self):
        for label in LABELS:
            self.assert_refused(f"gh pr edit 5 --add-label {label}", f"gh pr edit 5 --add-label={label}",
                                f'gh pr edit 5 --add-label "{label}"', f"gh pr edit --add-label {label} 5")

    def test_creating_a_pull_request_with_either_label_is_refused(self):
        for label in LABELS:
            self.assert_refused(*(f"gh pr {verb} --title x {option}" for verb in ("create", "new")
                                  for option in (f"--label {label}", f"--label={label}", f"-l {label}", f"-l{label}",
                                                 f"-l={label}", f"-dl {label}")))

    def test_editing_an_issue_to_add_either_label_is_refused_because_a_pull_request_has_an_issue_number(self):
        for label in LABELS:
            self.assert_refused(f"gh issue edit 5 --add-label {label}", f"gh issue edit 5 6 --add-label={label}")

    def test_a_label_in_a_comma_list_or_a_repeated_option_is_refused(self):
        self.assert_refused("gh pr edit 5 --add-label bug,loosening", 'gh pr edit 5 --add-label "bug, loosening"',
                            "gh pr edit 5 --add-label bug --add-label loosening",
                            "gh pr create -l bug -l loosening", "gh pr edit 5 --add-label 'bug,\"loosening\"'")

    def test_a_label_in_other_letter_case_is_refused(self):
        self.assert_refused("gh pr edit 5 --add-label Loosening", "gh pr create -l TOLERATED-GROWTH")

    def test_adding_one_of_the_labels_while_removing_the_other_is_refused(self):
        self.assert_refused("gh pr edit 5 --remove-label loosening --add-label tolerated-growth")

    def test_an_api_call_that_posts_or_puts_the_labels_of_an_issue_is_refused(self):
        for method in ("--method POST", "--method=POST", "-X POST", "-XPOST", "-X PUT", "-X put"):
            self.assert_refused(f"gh api {method} {ISSUE}/labels -f 'labels[]=loosening'",
                                f"gh api {ISSUE}/labels {method} -f 'labels[]=loosening'")

    def test_an_api_call_with_a_label_field_and_no_method_is_refused_because_gh_then_posts(self):
        for field in ("-f", "-F", "--raw-field", "--field"):
            self.assert_refused(f"gh api {ISSUE}/labels {field} 'labels[]=loosening'")
        self.assert_refused(f"gh api {ISSUE}/labels -f'labels[]=loosening'",
                            f"gh api {ISSUE}/labels --field='labels[]=loosening'",
                            f"gh api {ISSUE}/labels -f 'labels[]=bug' -f 'labels[]=tolerated-growth'",
                            "gh api /repos/{owner}/{repo}/issues/5/labels -f 'labels[]=loosening'",
                            "gh api https://api.github.com/repos/o/r/issues/5/labels -f 'labels[]=loosening'")

    def test_an_api_patch_of_an_issue_that_sets_its_labels_is_refused(self):
        self.assert_refused(f"gh api -X PATCH {ISSUE} -f 'labels[]=loosening'",
                            f"gh api --method PATCH {ISSUE} -f title=x -f 'labels[]=tolerated-growth'")

    def test_any_other_api_write_to_an_issue_that_sets_its_labels_is_refused(self):
        self.assert_refused(*(f"gh api {method} {ISSUE} -f 'labels[]=loosening'" for method in ("", "-X POST", "-X PUT")))
        self.assert_refused(f"gh api -X PATCH {ISSUE}/labels -f 'labels[]=loosening'")


class TheCommandAroundTheCallDoesNotHideIt(Verdicts):
    def test_a_call_chained_after_another_command_is_refused(self):
        self.assert_refused("git push && gh pr edit 5 --add-label loosening", "ls; gh pr edit 5 --add-label loosening",
                            "false || gh pr create -l loosening", "git push\ngh pr edit 5 --add-label loosening",
                            "(cd . && (gh pr edit 5 --add-label loosening)); ls")

    def test_a_call_over_several_lines_is_refused(self):
        self.assert_refused("gh pr create \\\n  --title x \\\n  --label loosening",
                            f"gh api \\\n  --method POST \\\n  {ISSUE}/labels \\\n  -f 'labels[]=loosening'")

    def test_a_call_whose_pull_request_number_comes_from_another_command_is_refused(self):
        self.assert_refused("gh pr edit $(gh pr view --json number -q .number) --add-label loosening",
                            "git push; gh pr edit $(gh pr view -q .number) --add-label loosening && ls",
                            'gh pr edit "$(gh pr view -q .number)" --add-label loosening',
                            "gh api repos/o/r/issues/$N/labels -f 'labels[]=loosening'",
                            "gh api repos/o/r/issues/$(gh pr view -q .number)/labels -f 'labels[]=loosening'",
                            'gh api "repos/o/r/issues/$(gh pr view -q .number)/labels" -f "labels[]=loosening"',
                            'gh api "repos/$(gh repo view -q .name)/issues/5/labels" -f "labels[]=loosening"')

    def test_a_call_inside_brackets_is_refused(self):
        self.assert_refused("echo $(gh pr edit 5 --add-label loosening)", "(gh pr edit 5 --add-label loosening)")

    def test_a_repository_option_or_a_full_path_to_gh_does_not_hide_the_call(self):
        self.assert_refused("gh -R o/r pr edit 5 --add-label loosening", "gh pr --repo o/r edit 5 --add-label loosening",
                            "gh pr --repo=o/r edit 5 --add-label loosening",
                            "/opt/homebrew/bin/gh pr edit 5 --add-label loosening",
                            "GH_TOKEN=x gh pr edit 5 --add-label loosening")

    def test_an_earlier_gh_call_or_word_does_not_hide_the_call(self):
        self.assert_refused("env -u gh gh pr edit 5 --add-label loosening",
                            "gh pr view 5 && gh pr edit 5 --add-label loosening")

    def test_a_multi_line_body_before_the_label_does_not_hide_it(self):
        self.assert_refused("gh pr create --body \"$(cat <<'EOF'\n## Summary\n\nIt is (done).\nEOF\n)\" --label loosening",
                            "gh pr create --body 'one\ntwo' --label loosening")

    def test_an_apostrophe_in_an_earlier_heredoc_does_not_hide_the_call(self):
        self.assert_refused("cat > a.md <<'EOF'\ndon't\nEOF\ngh pr edit 5 --add-label loosening")

    def test_a_redirection_joined_to_the_label_does_not_hide_it(self):
        self.assert_refused("gh pr edit 5 --add-label loosening>/dev/null", "gh pr edit 5 --add-label=loosening>out.txt")

    def test_text_that_reads_as_the_call_is_refused_though_nothing_is_labelled(self):
        self.assert_refused("echo gh pr edit 5 --add-label loosening", "ls # gh pr edit 5 --add-label loosening",
                            "cat > a.sh <<'EOF'\ngh pr edit 5 --add-label loosening\nEOF",
                            "false && gh pr edit 5 --add-label loosening",
                            "gh pr create --dry-run --label loosening")


class OtherCommandsPass(Verdicts):
    def test_reading_pull_requests_and_issues_by_label_passes(self):
        self.assert_passes("gh pr view 5 --json labels", "gh issue list --label loosening",
                           "gh pr list -l tolerated-growth", "gh search prs --label loosening",
                           "gh pr view 5 | grep loosening")

    def test_a_comment_or_a_body_that_mentions_the_label_passes(self):
        self.assert_passes("gh pr comment 5 --body 'please add loosening'",
                           "gh pr comment 5 --body 'run gh pr edit 5 --add-label loosening'",
                           "gh pr create --title 'about the loosening label' --body loosening",
                           "gh issue edit 232 --body-file loosening.md", "git commit -m 'the loosening label'",
                           "echo 'gh pr edit 5 --add-label loosening'")

    def test_removing_the_label_passes(self):
        self.assert_passes("gh pr edit 5 --remove-label loosening", "gh pr edit 5 --remove-label=tolerated-growth",
                           "gh pr edit 5 --add-label bug --remove-label loosening",
                           f"gh api -X DELETE {ISSUE}/labels/loosening")

    def test_adding_another_label_passes(self):
        self.assert_passes("gh issue edit 5 --add-label ready-for-agent", "gh pr create -l no-consumer-change",
                           "gh pr edit 5 --add-label not-loosening", f"gh api {ISSUE}/labels -f 'labels[]=bug'",
                           "gh pr edit $(gh pr list --label loosening -q .number) --add-label bug")

    def test_an_api_call_that_only_reads_passes(self):
        self.assert_passes(f"gh api {ISSUE}/labels", f"gh api --method GET {ISSUE}/labels -f 'labels[]=loosening'",
                           "gh api -X GET repos/o/r/issues -f labels=loosening")

    def test_an_api_call_that_writes_something_other_than_an_issues_labels_passes(self):
        self.assert_passes("gh api repos/o/r/labels -f name=loosening", "gh label create loosening",
                           f"gh api -X PATCH {ISSUE} -f title=loosening",
                           f"gh api {ISSUE}/comments -f body=loosening")

    def test_a_label_read_from_a_file_or_sent_through_graphql_is_a_known_miss(self):
        self.assert_passes(f"gh api {ISSUE}/labels --input labels.json", f"gh api {ISSUE}/labels -F 'labels[]=@a.txt'",
                           "gh api graphql -f query='mutation { addLabelsToLabelable(input: {}) { clientMutationId } }'")

    def test_a_call_the_shell_builds_from_a_variable_a_string_or_backticks_is_a_known_miss(self):
        self.assert_passes("L=loosening; gh pr edit 5 --add-label $L",
                           "bash -c 'gh pr edit 5 --add-label loosening'",
                           'echo "$(gh pr edit 5 --add-label loosening)"',
                           "`gh pr edit 5 --add-label loosening`")

    def test_a_label_after_a_value_that_is_only_a_separator_or_after_a_joined_error_stream_is_a_known_miss(self):
        self.assert_passes('gh pr create --title ";" --label loosening', 'gh pr create --title "(" --label loosening',
                           "gh pr create --title x 2>&1 --label loosening")

    def test_a_label_after_a_heredoc_body_with_a_quoted_separator_and_an_apostrophe_is_a_known_miss(self):
        self.assert_passes("gh pr create --body \"$(cat <<'EOF'\nsay \"yes; no\" then don't\nEOF\n)\" --label loosening")

    def test_a_quoted_api_path_whose_substitution_holds_brackets_of_its_own_is_a_known_miss(self):
        self.assert_passes("gh api \"repos/o/r/issues/$(gh pr list -q 'map(.number)')/labels\" -f 'labels[]=loosening'")

    def test_input_that_is_not_json_is_refused(self):
        self.assertEqual(label_guard.main(io.StringIO("not json"), io.StringIO()), 2)

    def test_input_that_is_not_a_bash_call_passes(self):
        for text in ('{"tool_input": {}}', "[1]"):
            with self.subTest(text):
                self.assertEqual(label_guard.main(io.StringIO(text), io.StringIO()), 0)

    def test_an_unbalanced_quote_does_not_crash_the_guard(self):
        self.assertEqual(verdict("gh pr edit 5 --add-label loosening 'oops")[0], 2)
        self.assertEqual(verdict("echo 'oops")[0], 0)


class TheRefusalSaysWhatToDoInstead(unittest.TestCase):
    def test_editing_says_to_ask_the_builder_who_adds_the_label_and_names_the_pull_request(self):
        for command in ("gh pr edit 5 --add-label loosening", "gh issue edit 5 --add-label loosening"):
            with self.subTest(command):
                self.assertEqual(verdict("git push && " + command), (2, (
                    f"Blocked by the label guard: `{command}` adds the builder's `loosening` label. Ask the builder; "
                    f"when they agree, they add it on the pull request's GitHub page. {SCRIPT_ADVICE}\n")))

    def test_creating_says_to_create_without_the_label_and_then_ask(self):
        self.assertEqual(verdict("gh pr create -l tolerated-growth"), (2, (
            "Blocked by the label guard: `gh pr create -l tolerated-growth` adds the builder's `tolerated-growth` label. "
            "Create the pull request without the label, then ask the builder, who adds it on its GitHub page. "
            f"{SCRIPT_ADVICE}\n")))

    def test_a_long_body_is_cut_in_the_message(self):
        _, message = verdict(f"gh pr create --body '{'long text ' * 500}' --label loosening")
        self.assertIn("…", message)
        self.assertIn("--label loosening", message)
        self.assertLess(len(message), 500)


class TheShippedScript(unittest.TestCase):
    def copied(self, *names):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        for name in names:
            shutil.copy(HOOKS / name, folder)
        return folder

    def test_beside_the_stage_guard_it_exits_2_on_a_refused_command_and_leaves_no_other_file(self):
        folder = self.copied("label_guard.py", "stage_guard.py")
        result = run_script(folder, json.dumps({"tool_input": {"command": "gh pr edit 1 --add-label loosening"}}))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Blocked by the label guard", result.stderr)
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["label_guard.py", "stage_guard.py"])

    def test_it_exits_0_and_prints_nothing_on_a_command_that_only_reads(self):
        folder = self.copied("label_guard.py", "stage_guard.py")
        result = run_script(folder, json.dumps({"tool_input": {"command": "gh issue list --label loosening"}}))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_without_the_stage_guard_beside_it_it_exits_1_so_the_command_runs(self):
        folder = self.copied("label_guard.py")
        result = run_script(folder, json.dumps({"tool_input": {"command": "gh pr edit 1 --add-label loosening"}}))
        self.assertEqual(result.returncode, 1)

    def test_a_command_that_names_gh_thousands_of_times_is_judged_in_seconds(self):
        folder = self.copied("label_guard.py", "stage_guard.py")
        result = run_script(folder, json.dumps({"tool_input": {"command": "gh pr edit a " * 30000}}))
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
