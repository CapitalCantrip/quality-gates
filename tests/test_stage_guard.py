import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "src" / "quality_gates" / "hooks" / "stage_guard.py"
spec = importlib.util.spec_from_file_location("stage_guard", HOOK)
stage_guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage_guard)


def verdict(command, changed=(), cwd="/start", asked=None):
    stderr = io.StringIO()
    payload = io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}))

    def status(directory):
        if asked is not None:
            asked.append(directory)
        return list(changed)

    return stage_guard.main(payload, stderr, status=status), stderr.getvalue()


def directory_listed(command, cwd="/start"):
    asked = []
    verdict(command, cwd=cwd, asked=asked)
    return asked[0]


class BulkStagingIsBlocked(unittest.TestCase):
    def assertBlocked(self, command):
        code, message = verdict(command)
        self.assertEqual(code, 2, command)
        self.assertIn("Stage the files this change touched, by name", message)

    def test_the_message_says_what_to_do_when_the_command_is_text_inside_a_script(self):
        _, message = verdict("git add .")
        self.assertIn("If this is text inside a script, write it to a file with the Write tool.", message)

    def test_git_add_all_in_every_spelling_is_blocked(self):
        for subcommand in ("add", "stage"):
            for everything in ("-A", "--all", "-u", "--update", "--no-ignore-removal", ".", "./", ":/", ":.", "*",
                               "-Av", "-uv"):
                with self.subTest(subcommand=subcommand, everything=everything):
                    self.assertBlocked(f"git {subcommand} {everything}")

    def test_git_commit_all_in_every_spelling_is_blocked(self):
        for command in ["git commit -a", "git commit --all -m done", "git commit -am done",
                        'git commit -a -m "fix"']:
            self.assertBlocked(command)

    def test_a_bulk_stage_hidden_in_a_chain_is_blocked(self):
        for command in ["cd src && git add -A", "make test; git add .", "true || git commit -am x",
                        "echo $(git add -A)", "git status\ngit add ."]:
            self.assertBlocked(command)

    def test_git_options_before_the_subcommand_do_not_hide_it(self):
        for command in ["git -C ../other add -A", "git -c core.x=y add .", "/usr/bin/git add -A",
                        "git --no-pager commit -a"]:
            self.assertBlocked(command)

    def test_text_that_reads_as_a_bulk_stage_is_blocked_though_nothing_is_staged(self):
        for command in ["echo git add .", "ls # git add .", after_heredoc("git add .", "ls"),
                        "false && git add .", "git add -n ."]:
            with self.subTest(command=command):
                self.assertBlocked(command)

    def test_the_message_names_the_command_that_was_blocked(self):
        _, message = verdict("cd src && git add -A")
        self.assertIn("`git add -A`", message)


class NamedStagingIsAllowed(unittest.TestCase):
    def assertAllowed(self, command):
        self.assertEqual(verdict(command), (0, ""), command)

    def test_staging_named_files_is_allowed(self):
        for command in ["git add src/a.py tests/test_a.py", "git add ./src/a.py", "git add -p src/a.py",
                        "git add -- src/a.py", "git stage README.md"]:
            self.assertAllowed(command)

    def test_a_commit_of_what_is_already_staged_is_allowed(self):
        for command in ["git commit -m 'add all the things'", 'git commit -m "-a is blocked"',
                        "git commit --amend --no-edit", "git commit -ma", "git commit -F msg.txt -- a.py"]:
            self.assertAllowed(command)

    def test_a_heredoc_commit_message_mentioning_bulk_staging_is_allowed(self):
        self.assertAllowed('git commit -m "$(cat <<\'EOF\'\nStop using git add -A\n\nBody\nEOF\n)"')

    def test_commands_that_only_mention_git_add_are_allowed(self):
        for command in ["echo 'git add -A'", "grep -r 'git add .' docs", "ls -A", "git status -u"]:
            self.assertAllowed(command)

    def test_input_that_is_not_json_is_refused(self):
        self.assertEqual(stage_guard.main(io.StringIO("not json"), io.StringIO()), 2)

    def test_input_that_is_not_a_bash_call_is_allowed(self):
        self.assertEqual(stage_guard.main(io.StringIO('{"tool_input": {}}'), io.StringIO()), 0)
        self.assertEqual(stage_guard.main(io.StringIO("[1]"), io.StringIO()), 0)

    def test_an_unbalanced_quote_does_not_crash_the_guard(self):
        self.assertEqual(verdict("git add -A 'oops")[0], 2)
        self.assertEqual(verdict("echo 'oops")[0], 0)


HEREDOC_BODIES = ("plain", "don't")
AFTER_A_HEREDOC = (
    ("git add a.py; ls .", None),
    ('git add a.py b.py; echo "x . y"', None),
    ("git add .; ls", "git add ."),
    ("git add .&& ls", "git add ."),
    ("(git add .)", "git add ."),
    ("git add .", "git add ."),
    ("git add -A; ls", "git add -A"),
    ("git commit -a; ls", "git commit -a"),
    ('git commit -m "it is a change" -a', "git commit -m it is a change -a"),
    ("git add a.py && ls .", None),
    ("git add a.py; git commit -m x", None),
    ('git add a.py; echo "x; git add ."', None),
)


def after_heredoc(body, command):
    return f"cat <<'EOF' > notes.txt\n{body}\nEOF\n{command}"


def expected_verdict(blocked):
    return (0, "") if blocked is None else (2, stage_guard.MESSAGE.format(segment=blocked) + "\n")


class AnUnmatchedQuoteDoesNotHideASeparator(unittest.TestCase):
    def test_a_command_after_a_heredoc_gets_the_same_verdict_with_or_without_an_apostrophe_in_the_body(self):
        for command, blocked in AFTER_A_HEREDOC:
            for body in HEREDOC_BODIES:
                with self.subTest(command=command, body=body):
                    self.assertEqual(verdict(after_heredoc(body, command)), expected_verdict(blocked))

    def test_a_separator_on_the_line_that_holds_the_unmatched_quote_still_ends_the_command(self):
        for command, blocked in (("git add .; echo 'oops", "git add ."), ("git add a.py; ls . 'oops", None),
                                 ("(git add -A) 'oops", "git add -A")):
            with self.subTest(command=command):
                self.assertEqual(verdict(command), expected_verdict(blocked))

    def test_a_bulk_stage_between_a_line_with_matched_quotes_and_a_heredoc_with_one_apostrophe_is_blocked(self):
        self.assertEqual(verdict("echo 'ok'; git add .; ls\n" + after_heredoc("don't", "ls")),
                         expected_verdict("git add ."))

    def test_a_quoted_dot_after_an_unmatched_quote_is_still_a_bulk_stage(self):
        self.assertEqual(verdict(after_heredoc("don't", 'git add "."; ls')), expected_verdict("git add ."))

    def test_a_separator_inside_matched_quotes_on_the_line_of_the_unmatched_quote_does_not_split_the_command(self):
        for command in ('git commit -m "fix(guard): x" -a # don\'t push', "git commit -m 'x (y)' -a # don't",
                        'git add "a;b" . # don\'t', "git add a\\;b . # don't",
                        after_heredoc("don't", 'git commit -m "fix(x): t" -a -m "body\nmore"'),
                        after_heredoc("don't", 'git commit -m "one; two" -a \\\n && ls')):
            with self.subTest(command=command):
                self.assertEqual(verdict(command)[0], 2)

    def test_separators_written_together_end_the_command_with_or_without_an_unmatched_quote(self):
        for command, blocked in (("V=$(git describe); git add .", "git add ."),
                                 ("(git status); git commit -am x", "git commit -am x"),
                                 ("(git status); git add .", "git add ."),
                                 ("(git status)&& git add .", "git add ."),
                                 ("git status;(git add .)", "git add ."),
                                 ("(git add .); ls", "git add ."),
                                 ("(git add a.py); ls .", None)):
            for body in HEREDOC_BODIES:
                with self.subTest(command=command, body=body):
                    self.assertEqual(verdict(after_heredoc(body, command)), expected_verdict(blocked))

    def test_an_argument_that_holds_brackets_does_not_hide_a_later_bulk_argument(self):
        for command in ("git commit -m v$((n+1)) -a", "git add part$((n+1)).py .",
                        'git commit -m "$(printf "%s" "fix foo() now")" -a',
                        'git commit -m "$(printf "%s" "fix foo(); now")" -a'):
            for body in HEREDOC_BODIES:
                with self.subTest(command=command, body=body):
                    self.assertEqual(verdict(after_heredoc(body, command))[0], 2)

    def test_a_commit_message_from_a_heredoc_that_quotes_a_call_does_not_hide_a_commit_all(self):
        command = 'git commit -m "$(cat <<\'EOF\'\nfix: call "foo()" now\nEOF\n)" -a'
        self.assertEqual(verdict(command)[0], 2)

    def test_doubled_closing_brackets_do_not_hide_the_bulk_stage_in_the_next_command(self):
        for first in ("D=$(basename $(git rev-parse HEAD));", "D=$(basename $(git rev-parse HEAD))&&",
                      "(cd . && (git status));", "git tag v$((n+1));"):
            for body in HEREDOC_BODIES:
                with self.subTest(first=first, body=body):
                    self.assertEqual(verdict(after_heredoc(body, first + " git add .")),
                                     expected_verdict("git add ."))

    def test_a_command_that_names_git_thousands_of_times_is_judged_in_seconds(self):
        payload = json.dumps({"tool_input": {"command": "git add a " * 60000}})
        result = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0)

    def test_arithmetic_brackets_in_a_nested_message_do_not_hide_a_commit_all(self):
        self.assertEqual(verdict('git commit -m "$(printf "%s" "x ((1)); y")" -a')[0], 2)

    def test_an_escaped_apostrophe_in_a_dollar_quoted_string_does_not_end_the_string(self):
        for command in ("git commit -m $'don\\'t (x)' -a", "git commit -m $'don\\'t split; block' -a",
                        "git add $'it\\'s (x).py' ."):
            for body in HEREDOC_BODIES:
                with self.subTest(command=command, body=body):
                    self.assertEqual(verdict(after_heredoc(body, command))[0], 2)

    def test_a_quoted_message_of_joined_separators_or_nothing_does_not_hide_a_commit_all(self):
        for message in ('"()"', '");"', '""'):
            for body in HEREDOC_BODIES:
                with self.subTest(message=message, body=body):
                    self.assertEqual(verdict(after_heredoc(body, f"git commit -m {message} -a"))[0], 2)

    def test_a_value_attached_to_a_commit_option_does_not_hide_a_commit_all_whatever_its_last_letter(self):
        for option in ('-m"fix it"', "-m'new format'", '-F"my list.txt"', '-qm"fix it"'):
            for body in HEREDOC_BODIES:
                with self.subTest(option=option, body=body):
                    self.assertEqual(verdict(after_heredoc(body, f"git commit {option} -a"))[0], 2)

    def test_a_trailing_backslash_does_not_crash_the_guard(self):
        self.assertEqual(verdict("git add .; ls \\"), expected_verdict("git add ."))
        self.assertEqual(verdict("git add a.py; ls . \\"), expected_verdict(None))


class TheShippedScriptRunsOnItsOwn(unittest.TestCase):
    def test_run_as_a_script_it_exits_2_on_git_add_all(self):
        payload = json.dumps({"tool_input": {"command": "git add -A"}})
        result = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("stage guard", result.stderr)



CHANGED = ["ops/tasks.md", "ops/build.py", "docs/a.md", "src/x.py"]


class RefusalListsTheChangedFiles(unittest.TestCase):
    def test_a_blocked_folder_add_lists_the_changed_files_under_that_folder_only(self):
        _, message = verdict("git add -A ops docs/", CHANGED)
        self.assertIn("  ops/tasks.md", message)
        self.assertIn("  docs/a.md", message)
        self.assertNotIn("src/x.py", message)

    def test_a_blocked_whole_repo_commit_lists_every_changed_file(self):
        _, message = verdict('git commit -am "msg"', CHANGED)
        for path in CHANGED:
            self.assertIn("  " + path, message)

    def test_a_long_listing_is_cut_and_says_how_many_more(self):
        many = [f"ops/f{n}.md" for n in range(stage_guard.LISTED_FILES + 4)]
        _, message = verdict("git add -A", many)
        self.assertIn("and 4 more", message)
        self.assertNotIn(f"ops/f{stage_guard.LISTED_FILES}.md", message)

    def test_a_clean_tree_leaves_the_plain_message(self):
        code, message = verdict("git add -A")
        self.assertEqual(code, stage_guard.BLOCK_EXIT)
        self.assertNotIn("Changed files", message)

    def test_the_listing_reads_the_session_directory_when_the_command_stays_put(self):
        self.assertEqual(directory_listed("git add -A"), "/start")

    def test_the_listing_follows_a_cd_earlier_in_the_command(self):
        self.assertEqual(directory_listed("cd /other/repo && git add -A"), "/other/repo")

    def test_a_relative_cd_is_read_against_the_session_directory(self):
        self.assertEqual(directory_listed("cd sub; git add -A"), "/start/sub")

    def test_a_cd_after_the_blocked_add_does_not_move_the_listing(self):
        self.assertEqual(directory_listed("git add -A && cd /elsewhere"), "/start")

    def test_the_listing_follows_git_dash_c(self):
        self.assertEqual(directory_listed("git -C /other/repo add -A"), "/other/repo")

    def test_status_outside_a_repo_is_an_empty_listing_not_a_crash(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(stage_guard.git_status(folder), [])


if __name__ == "__main__":
    unittest.main()
