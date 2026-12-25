import itertools
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from test_stage_guard import after_heredoc, expected_verdict, stage_guard, verdict

RECORDING_GIT = """#!/bin/sh
for argument in "$@"; do printf '%s\\0' "$argument"; done > "$GIT_CALLS/$$"
"""
UNPARSED = ("syntax error", "unexpected EOF")
WORKERS = 8

FIRST_COMMANDS = (
    "(cd . && (git status))",
    "D=$(echo $(git rev-parse HEAD))",
    "git tag v$((n+1))",
    "git log",
    "(git status)",
    'git log "$(git rev-parse HEAD)"',
    "git commit -m $'don\\'t (x)'",
    'git commit -m "$(printf "%s" "x ((1)); y")"',
    "diff <(git log) <(git status)",
    "for i in $(git ls-files); do git log; done",
)
JOINS = ("; ", "&& ", " && ", "\n")
BULK_COMMANDS = ("git add .", 'git commit -m "x" -a', "git add vendor/git .")
SAFE_COMMANDS = ("ls .", "git add a.py", "git grep -n git add .")


def generated(firsts, seconds):
    plain = [first + join + second for first, join, second in itertools.product(firsts, JOINS, seconds)]
    return {*plain, *(after_heredoc("don't", command) for command in plain)}


BULK_ROWS_JUDGED_RIGHT = {
    "(cd . && (git add .)); ls",
    "git log $((git add .) )",
    "x=$(git log $((git add .); ls))",
    "D=$(basename $(git rev-parse HEAD)); git add vendor/git .",
    'D=$(basename $(git rev-parse HEAD)); git commit -m "Move helpers to lib/git" -a',
}
SAFE_ROWS_JUDGED_RIGHT = {
    "git grep -n git add .",
    "git diff -- vendor/git add .",
    after_heredoc("The git hook blocks git add . by name", "ls"),
}
MISSED_AFTER_A_WORD_THAT_IS_GIT = {
    "GIT=/usr/bin/git git add .",
    "GIT_EDITOR=vendor/git git commit -a",
    "env -u git git add .",
    "echo x > git; < git git add .",
    "> git git add .",
}
KNOWN_MISSED_ROWS = {
    after_heredoc("don't", "git add .\n" + after_heredoc("won't", "")),
    after_heredoc("don't", 'git commit -m "title\n\nbody" -a'),
    after_heredoc("don't", 'git commit -m "title\nbody" -a'),
    "git add \\\n.",
    "`git add .`",
    'echo "$(git add .)"',
    "git commit -m v$(date +%F) -a",
    "git add $(git diff --name-only) .",
    'git commit -m "$(git log -1 --format="%s (x)")" -a',
    'git commit -m ";" -a',
    'git commit -m "&&" -a',
    "git commit -m \\; -a",
    "git commit -m x 2>&1 -a",
    "git add <(ls) .",
    "git commit -m v$((1+(1))) -a",
    "git commit -m '(' -a",
}
KNOWN_MISSES = KNOWN_MISSED_ROWS | MISSED_AFTER_A_WORD_THAT_IS_GIT
KNOWN_FALSE_BLOCKS = {
    "(cd . && (git add a.py)); ls .",
    "(cd . && (git add a.py)); ls *",
    "(cd . && (git add a.py)); ls -A",
    "(cd . && (git commit -m x)); ls -a",
}
BULK = BULK_ROWS_JUDGED_RIGHT | KNOWN_MISSES | generated(FIRST_COMMANDS, BULK_COMMANDS)
SAFE = SAFE_ROWS_JUDGED_RIGHT | KNOWN_FALSE_BLOCKS | generated(FIRST_COMMANDS, SAFE_COMMANDS)


def git_calls(command):
    with tempfile.TemporaryDirectory() as folder:
        stub, calls, work = (Path(folder, name) for name in ("bin", "calls", "work"))
        for path in (stub, calls, work):
            path.mkdir()
        (work / "a.py").touch()
        (stub / "git").write_text(RECORDING_GIT, encoding="utf-8")
        (stub / "git").chmod(0o755)
        environment = {**os.environ, "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}", "GIT_CALLS": str(calls)}
        result = subprocess.run(["bash", "-c", command], cwd=work, env=environment, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, errors="replace")
        if any(words in result.stderr for words in UNPARSED):
            raise ValueError(f"bash cannot read {command!r}: {result.stderr}")
        return [call.read_text(encoding="utf-8").split("\0")[:-1] for call in calls.iterdir()]


def bash_stages_everything(command):
    return any(stage_guard.stages_everything(["git", *arguments]) for arguments in git_calls(command))


def staged_in_bulk(commands):
    with ThreadPoolExecutor(WORKERS) as pool:
        return {command for command, bulk in zip(commands, pool.map(bash_stages_everything, commands)) if bulk}


def blocked(commands):
    return {command for command in commands if verdict(command)[0] == stage_guard.BLOCK_EXIT}


class TheGuardAgreesWithBash(unittest.TestCase):
    maxDiff = None

    def test_bash_stages_everything_in_each_bulk_command_and_in_no_safe_one(self):
        self.assertEqual(staged_in_bulk(sorted(BULK | SAFE)), BULK)

    def test_the_bulk_stages_the_guard_misses_are_exactly_the_known_ones(self):
        self.assertEqual(BULK - blocked(BULK), KNOWN_MISSES)

    def test_the_safe_commands_the_guard_blocks_are_exactly_the_known_ones(self):
        self.assertEqual(blocked(SAFE), KNOWN_FALSE_BLOCKS)

    def test_a_message_with_a_line_break_before_dash_a_is_recorded_as_a_bulk_stage(self):
        command = 'git commit -m "title\n\nbody" -a'
        self.assertEqual(git_calls(command), [["commit", "-m", "title\n\nbody", "-a"]])
        self.assertTrue(bash_stages_everything(command))

    def test_each_git_call_in_a_command_is_recorded_on_its_own(self):
        self.assertEqual(sorted(git_calls("git add a.py; git log")), [["add", "a.py"], ["log"]])

    def test_a_bulk_stage_that_git_itself_runs_is_a_known_miss_the_stub_cannot_show(self):
        for command in ("git submodule foreach git add .", "git bisect run git add ."):
            with self.subTest(command=command):
                self.assertEqual(verdict(command), expected_verdict(None))

    def test_a_bulk_stage_between_doubled_brackets_is_named_with_the_rest_of_its_command(self):
        self.assertEqual(verdict("(cd . && (git add .)); ls"), expected_verdict("git add . )); ls"))


if __name__ == "__main__":
    unittest.main()
