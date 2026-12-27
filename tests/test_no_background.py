import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from quality_gates import project_files  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "src" / "quality_gates" / "hooks" / "no_background.py"
spec = importlib.util.spec_from_file_location("no_background", HOOK)
no_background = importlib.util.module_from_spec(spec)
spec.loader.exec_module(no_background)

AGENTS = ROOT / "src" / "quality_gates" / "agents"
SHIPPED_AGENTS = ["debt-payer", "diagnoser", "implementer", "reviewer"]
SCRIPT_PATH = ".claude/hooks/no_background.py"
HOOKS_HEAD = "hooks:\n  PreToolUse:\n    - matcher: Bash\n      hooks:\n"
COMMAND_HEAD = "        - type: command\n          command: |-\n"
COMMAND_INDENT = " " * 12
REFUSAL = "run it in the foreground with a longer timeout; a subagent that ends its turn does not wake for it"
NOISY_VARIABLES = ("PYTHON", "COVERAGE")


def quiet_environment(**added):
    kept = {name: value for name, value in os.environ.items() if not name.startswith(NOISY_VARIABLES)}
    return {**kept, **added}


def verdict(payload):
    stderr = io.StringIO()
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return no_background.main(io.StringIO(text), stderr), stderr.getvalue()


def bash(**fields):
    return {"tool_name": "Bash", "tool_input": {"command": "sleep 600", **fields}}


class ABackgroundBashCallIsRefused(unittest.TestCase):
    def test_a_bash_call_with_run_in_background_true_is_refused_with_the_foreground_message(self):
        code, message = verdict(bash(run_in_background=True))
        self.assertEqual(code, 2)
        self.assertEqual(message, REFUSAL + "\n")

    def test_a_bash_call_with_run_in_background_false_is_allowed(self):
        self.assertEqual(verdict(bash(run_in_background=False)), (0, ""))

    def test_a_bash_call_without_the_field_is_allowed(self):
        self.assertEqual(verdict(bash()), (0, ""))

    def test_a_call_with_no_tool_input_is_allowed(self):
        self.assertEqual(verdict({"tool_name": "Bash"}), (0, ""))

    def test_input_that_is_not_json_is_refused(self):
        self.assertEqual(verdict("not json")[0], 2)
        self.assertEqual(verdict("")[0], 2)

    def test_json_that_is_not_a_call_is_allowed(self):
        self.assertEqual(verdict("[1, 2]"), (0, ""))

    def test_a_string_that_says_true_in_any_case_is_refused(self):
        for text in ("true", "True", "TRUE"):
            with self.subTest(text):
                code, message = verdict(bash(run_in_background=text))
                self.assertEqual(code, 2)
                self.assertEqual(message, REFUSAL + "\n")

    def test_a_string_that_says_false_or_anything_else_is_allowed(self):
        for text in ("false", "", "yes"):
            with self.subTest(text):
                self.assertEqual(verdict(bash(run_in_background=text)), (0, ""))


class TheShippedScriptRunsOnItsOwn(unittest.TestCase):
    def test_run_as_a_script_it_exits_2_on_a_background_call_and_0_on_a_foreground_one(self):
        for fields, code, message in (({"run_in_background": True}, 2, REFUSAL + "\n"), ({}, 0, "")):
            with self.subTest(fields):
                result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(bash(**fields)),
                                        capture_output=True, text=True, env=quiet_environment())
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stderr, message)
                self.assertEqual(result.stdout, "")


def frontmatter(name):
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]


def hooks_block(name):
    tail = (frontmatter(name) + "\n").split(HOOKS_HEAD, 1)[1]
    lines = tail.split("\n")[:-1]
    block = []
    for line in lines:
        if line and not line.startswith(" "):
            break
        block.append(line)
    return block


def hook_commands(name):
    entries = ("\n".join(hooks_block(name)) + "\n").split(COMMAND_HEAD)[1:]
    return [entry.rstrip("\n").removeprefix(COMMAND_INDENT) for entry in entries]


def run_command(command, project, payload):
    env = quiet_environment(CLAUDE_PROJECT_DIR=str(project))
    return subprocess.run(["sh", "-c", command], input=json.dumps(payload), capture_output=True, text=True, env=env)


class EveryShippedAgentCarriesTheHookInItsOwnFrontmatter(unittest.TestCase):
    def test_the_shipped_agents_are_the_four_this_ticket_covers(self):
        self.assertEqual(project_files.agent_names(AGENTS), SHIPPED_AGENTS)

    def test_each_agent_declares_a_pre_tool_use_hook_for_bash_with_two_commands_of_one_shell_line_each(self):
        for name in SHIPPED_AGENTS:
            with self.subTest(name):
                text = frontmatter(name) + "\n"
                self.assertIn(HOOKS_HEAD + COMMAND_HEAD + COMMAND_INDENT, text)
                self.assertEqual(len(hooks_block(name)), 6)
                self.assertEqual(len(hook_commands(name)), 2)
                for command in hook_commands(name):
                    self.assertNotIn("\n", command)

    def test_every_agent_runs_the_same_two_commands(self):
        self.assertEqual(len({tuple(hook_commands(name)) for name in SHIPPED_AGENTS}), 1)

    def test_the_command_that_can_refuse_says_nothing_about_a_missing_script(self):
        for name in SHIPPED_AGENTS:
            with self.subTest(name):
                blocking = hook_commands(name)[0]
                self.assertNotIn("missing", blocking.lower())
                self.assertNotIn("systemMessage", blocking)

    def test_no_agent_points_its_hook_at_the_source_tree(self):
        for name in SHIPPED_AGENTS:
            with self.subTest(name):
                self.assertNotIn("src/", frontmatter(name))

    def test_after_the_hooks_are_installed_the_command_in_each_agent_names_a_file_that_exists(self):
        with tempfile.TemporaryDirectory() as project:
            project_files.sync_hooks(project_files.hooks_dir(Path(project) / ".claude"))
            for name in SHIPPED_AGENTS:
                with self.subTest(name):
                    path = re.search(r'"\$CLAUDE_PROJECT_DIR/([^"]+)"', frontmatter(name)).group(1)
                    self.assertTrue((Path(project) / path).is_file(), path)


class TheFrontmatterCommandsRunThroughShellInAProject(unittest.TestCase):
    def setUp(self):
        self.project = Path(tempfile.mkdtemp())
        self.blocking, self.notice = hook_commands("implementer")

    def install(self):
        project_files.sync_hooks(project_files.hooks_dir(self.project / ".claude"))

    def test_with_the_script_missing_the_blocking_command_lets_the_call_through_with_no_output(self):
        result = run_command(self.blocking, self.project, bash(run_in_background=True))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_with_the_script_missing_the_notice_command_exits_0_and_a_system_message_says_what_to_do(self):
        result = run_command(self.notice, self.project, bash(run_in_background=True))
        self.assertEqual(result.returncode, 0)
        message = json.loads(result.stdout)["systemMessage"]
        for fact in (SCRIPT_PATH, "qg-skills", "commit", ".claude/hooks/"):
            self.assertIn(fact, message)

    def test_with_the_script_present_the_notice_command_exits_0_and_says_nothing(self):
        self.install()
        for fields in ({"run_in_background": True}, {}):
            with self.subTest(fields):
                result = run_command(self.notice, self.project, bash(**fields))
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_with_the_script_present_a_background_call_is_still_refused_with_exit_2_and_only_the_refusal_on_stderr(self):
        self.install()
        result = run_command(self.blocking, self.project, bash(run_in_background=True))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, REFUSAL + "\n")
        self.assertEqual(result.stdout, "")

    def test_with_the_script_present_a_foreground_call_goes_through_the_blocking_command_silently(self):
        self.install()
        result = run_command(self.blocking, self.project, bash())
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
