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
COMMAND_HEAD = "hooks:\n  PreToolUse:\n    - matcher: Bash\n      hooks:\n        - type: command\n          command: |-\n"
COMMAND_INDENT = " " * 12
REFUSAL = "run it in the foreground with a longer timeout; a subagent that ends its turn does not wake for it"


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
        self.assertEqual(message.strip(), REFUSAL)

    def test_a_bash_call_with_run_in_background_false_is_allowed(self):
        self.assertEqual(verdict(bash(run_in_background=False)), (0, ""))

    def test_a_bash_call_without_the_field_is_allowed(self):
        self.assertEqual(verdict(bash()), (0, ""))

    def test_a_call_with_no_tool_input_is_allowed(self):
        self.assertEqual(verdict({"tool_name": "Bash"}), (0, ""))

    def test_input_that_is_not_json_is_allowed(self):
        self.assertEqual(verdict("not json"), (0, ""))
        self.assertEqual(verdict(""), (0, ""))
        self.assertEqual(verdict("[1, 2]"), (0, ""))

    def test_a_string_that_says_true_in_any_case_is_refused_because_claude_code_reads_it_as_true(self):
        for text in ("true", "True", "TRUE"):
            with self.subTest(text):
                code, message = verdict(bash(run_in_background=text))
                self.assertEqual(code, 2)
                self.assertEqual(message.strip(), REFUSAL)

    def test_a_string_that_says_false_or_anything_else_is_allowed(self):
        for text in ("false", "", "yes"):
            with self.subTest(text):
                self.assertEqual(verdict(bash(run_in_background=text)), (0, ""))


class TheShippedScriptRunsOnItsOwn(unittest.TestCase):
    def test_run_as_a_script_it_exits_2_on_a_background_call_and_0_on_a_foreground_one(self):
        for fields, code in (({"run_in_background": True}, 2), ({}, 0)):
            result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(bash(**fields)),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, code)
        self.assertEqual(result.stderr, "")


def frontmatter(name):
    return (AGENTS / f"{name}.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]


def hook_command(name):
    tail = (frontmatter(name) + "\n").split(COMMAND_HEAD, 1)[1]
    return tail.rstrip("\n").removeprefix(COMMAND_INDENT)


def run_command(command, project, payload):
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    return subprocess.run(["sh", "-c", command], input=json.dumps(payload), capture_output=True, text=True, env=env)


class EveryShippedAgentCarriesTheHookInItsOwnFrontmatter(unittest.TestCase):
    def test_the_shipped_agents_are_the_four_this_ticket_covers(self):
        self.assertEqual(project_files.agent_names(AGENTS), SHIPPED_AGENTS)

    def test_each_agent_declares_a_pre_tool_use_hook_for_bash_that_runs_one_shell_line(self):
        for name in SHIPPED_AGENTS:
            with self.subTest(name):
                text = frontmatter(name) + "\n"
                self.assertIn(COMMAND_HEAD + COMMAND_INDENT, text)
                tail = text.split(COMMAND_HEAD, 1)[1]
                self.assertEqual(tail.count("\n"), 1)

    def test_every_agent_runs_the_same_command(self):
        self.assertEqual(len({hook_command(name) for name in SHIPPED_AGENTS}), 1)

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


class TheFrontmatterCommandRunThroughShellInAProject(unittest.TestCase):
    def setUp(self):
        self.project = Path(tempfile.mkdtemp())
        self.command = hook_command("implementer")

    def test_with_the_script_missing_the_call_goes_through_and_a_system_message_says_what_to_do(self):
        result = run_command(self.command, self.project, bash(run_in_background=True))
        self.assertEqual(result.returncode, 0)
        message = json.loads(result.stdout)["systemMessage"]
        for fact in (SCRIPT_PATH, "qg-skills", "commit", ".claude/hooks/"):
            self.assertIn(fact, message)

    def test_with_the_script_present_a_background_call_is_still_refused_with_exit_2(self):
        project_files.sync_hooks(project_files.hooks_dir(self.project / ".claude"))
        result = run_command(self.command, self.project, bash(run_in_background=True))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), REFUSAL)
        self.assertEqual(result.stdout, "")

    def test_with_the_script_present_a_foreground_call_goes_through_silently(self):
        project_files.sync_hooks(project_files.hooks_dir(self.project / ".claude"))
        result = run_command(self.command, self.project, bash())
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
