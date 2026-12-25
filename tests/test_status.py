import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from quality_gates import comment_debt, languages, manifest as manifests, project_files, skills_sync, status


def git_init(folder):
    subprocess.run(["git", "init", "-q", str(folder)], check=True)

OURS = {"type": "ours"}
POCOCK = {"type": "upstream", "name": "mattpocock/skills"}
ADMISSIONS = [{"name": "mattpocock/skills", "kind": "upstream", "licence": "MIT", "practice": "Tagged releases.",
               "last_release": "2026-10-29"}]


def admitted(manifest):
    return dict(manifest, admissions=ADMISSIONS)

MANIFEST = {
    "format_version": 2,
    "components": [
        {
            "id": "core",
            "name": "Core",
            "description": "The workflow.",
            "core": True,
            "languages": [],
            "origin": POCOCK,
            "parts": [
                {"kind": "skill", "id": "tdd"},
                {"kind": "hook", "id": "stage_guard.py"},
                {"kind": "hook", "id": "label_guard.py"},
                {"kind": "hook", "id": "no_background.py"},
                {"kind": "agent", "id": "reviewer", "origin": {"type": "ours"}},
                {"kind": "claude_md_line", "id": "asking-rule"},
                {"kind": "command", "id": "qg-skills"},
            ],
        },
        {
            "id": "risk",
            "name": "Risk gate",
            "description": "Flags tangled, untested code.",
            "core": False,
            "languages": ["python", "swift"],
            "origin": OURS,
            "parts": [
                {"kind": "skill", "id": "crap"},
                {"kind": "baseline", "id": "crap-baseline.json"},
                {"kind": "ci_step", "id": "crap-python", "marker": "crap --lang python", "languages": ["python"]},
                {"kind": "ci_step", "id": "crap-swift", "marker": "crap --lang swift", "languages": ["swift"]},
                {"kind": "dependency", "id": "radon"},
            ],
        },
        {
            "id": "rust-lint",
            "name": "Rust lint",
            "description": "Lints Rust.",
            "core": False,
            "languages": ["rust"],
            "origin": OURS,
            "parts": [{"kind": "skill", "id": "cc-rust"}],
        },
    ],
}


def component(report, component_id):
    return next(c for c in report["components"] if c["id"] == component_id)


def attention(table, component_id):
    lines = table.splitlines()
    start = next(at for at, line in enumerate(lines) if line.startswith(f"  {component_id} "))
    block = lines[start + 1:start + 3]
    return [line for line in block if "Needs attention" in line]


def part(report, component_id, kind, part_id):
    return next(p for p in component(report, component_id)["parts"] if p["kind"] == kind and p["id"] == part_id)


class Status(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.source = self.tmp / "shipped"
        for name in ("tdd", "crap", "cc-rust"):
            self.write(self.source / name / "SKILL.md", f"{name} v1")
        self.hooks = self.tmp / "shipped-hooks"
        self.write(self.hooks / "stage_guard.py", "guard")
        self.write(self.hooks / "label_guard.py", "label guard")
        self.write(self.hooks / "no_background.py", "refuse")
        self.agents = self.tmp / "shipped-agents"
        self.write(self.agents / "reviewer.md", "reviewer v1")
        self.repo = self.tmp / "repo"
        git_init(self.repo)
        self.write(self.repo / "CLAUDE.md", "# Repo\n")
        self.write(self.repo / "pyproject.toml", "[project]\nname = 'consumer'\n")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def set_up(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            skills_sync.main(["--dest", str(self.repo / ".claude" / "skills")], self.source, self.hooks, self.agents)
        self.write(self.repo / "crap-baseline.json", "{}")
        self.write(self.repo / ".github" / "workflows" / "tests.yml", "steps:\n  - run: crap --lang python src\n")

    def test_a_hook_that_is_a_link_that_loops_is_said_to_loop_not_to_be_missing(self):
        self.set_up()
        for name in ("stage_guard.py", "no_background.py"):
            with self.subTest(name):
                hook = self.repo / ".claude/hooks" / name
                kept = hook.read_bytes()
                hook.unlink()
                hook.symlink_to(name)
                code, table = self.run_status()
                self.assertEqual(code, 0)
                self.assertIn(f"hook {name}: a link that loops", table)
                self.assertNotIn(f"hook {name}: missing", table)
                report = json.loads(self.run_status("--json")[1])
                self.assertEqual(part(report, "core", "hook", name)["status"], "a link that loops")
                self.assertEqual(component(report, "core")["status"], "partly installed")
                self.assertEqual(os.readlink(hook), name)
                hook.unlink()
                hook.write_bytes(kept)

    def run_status(self, *flags, manifest=MANIFEST):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = status.main([*flags], root=self.repo, source=self.source, hooks=self.hooks, agents=self.agents,
                               manifest=manifests.components_from(admitted(manifest)))
        return code, out.getvalue()

    def report(self, manifest=MANIFEST):
        code, out = self.run_status("--json", manifest=manifest)
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_a_freshly_set_up_project_shows_every_applicable_component_installed(self):
        self.set_up()
        report = self.report()
        self.assertEqual(component(report, "core")["status"], "installed")
        self.assertEqual(component(report, "risk")["status"], "installed")

    def test_json_carries_the_manifest_format_version_and_the_installed_version(self):
        report = self.report()
        self.assertEqual(report["format_version"], 2)
        self.assertEqual(report["installed_version"], skills_sync.installed_version())

    def test_json_carries_each_components_id_description_origin_and_core_flag(self):
        self.set_up()
        core = component(self.report(), "core")
        self.assertEqual(core["description"], "The workflow.")
        self.assertEqual(core["origin"], POCOCK)
        self.assertTrue(core["core"])
        self.assertFalse(component(self.report(), "risk")["core"])

    def test_a_skill_the_project_lacks_is_missing(self):
        self.set_up()
        shutil.rmtree(self.repo / ".claude" / "skills" / "crap")
        report = self.report()
        self.assertEqual(part(report, "risk", "skill", "crap")["status"], "missing")
        self.assertEqual(component(report, "risk")["status"], "partly installed")

    def test_a_hand_edited_skill_copy_is_different(self):
        self.set_up()
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "edited")
        report = self.report()
        self.assertEqual(part(report, "core", "skill", "tdd")["status"], "different")
        self.assertEqual(component(report, "core")["status"], "different")

    def test_an_agent_the_project_lacks_is_missing(self):
        self.set_up()
        (self.repo / ".claude" / "agents" / "reviewer.md").unlink()
        report = self.report()
        self.assertEqual(part(report, "core", "agent", "reviewer")["status"], "missing")
        self.assertEqual(component(report, "core")["status"], "partly installed")

    def test_a_hand_edited_agent_copy_is_different(self):
        self.set_up()
        self.write(self.repo / ".claude" / "agents" / "reviewer.md", "edited")
        self.assertEqual(part(self.report(), "core", "agent", "reviewer")["status"], "different")

    def test_an_agent_the_release_does_not_ship_is_unknown(self):
        self.set_up()
        (self.agents / "reviewer.md").unlink()
        self.assertEqual(part(self.report(), "core", "agent", "reviewer")["status"], "unknown")

    def test_a_project_agent_claiming_a_shipped_name_makes_that_agent_different(self):
        self.set_up()
        self.write(self.repo / ".claude" / "agents" / "code-reviewer.md", "---\nname: reviewer\n---\n")
        self.assertEqual(part(self.report(), "core", "agent", "reviewer")["status"], "different")

    def test_an_agent_the_release_stopped_shipping_still_needs_attention_under_the_core(self):
        self.write(self.agents / "diagnoser.md", "diagnoser v1")
        self.set_up()
        (self.agents / "diagnoser.md").unlink()
        report = self.report()
        self.assertEqual(part(report, "core", "agent", "diagnoser")["status"], "different")
        self.assertIn("agent diagnoser: different", component(report, "core")["needs_attention"])

    def test_an_unreadable_shipped_agent_list_makes_the_agents_unknown_without_a_crash(self):
        self.set_up()
        (self.repo / ".claude" / "agents" / ".shipped-by-quality-gates").write_bytes(b"\xff\xfe")
        self.assertEqual(part(self.report(), "core", "agent", "reviewer")["status"], "unknown")

    def test_status_agrees_with_qg_skills_check_on_a_copied_file(self):
        self.set_up()
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "edited")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            skills_sync.main(["--dest", str(self.repo / ".claude" / "skills"), "--check"], self.source, self.hooks,
                             self.agents)
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("tdd/SKILL.md: differs", out.getvalue())
        self.assertEqual(part(self.report(), "core", "skill", "tdd")["status"], "different")

    def test_an_edited_stage_guard_is_different(self):
        self.set_up()
        self.write(self.repo / ".claude" / "hooks" / "stage_guard.py", "edited")
        self.assertEqual(part(self.report(), "core", "hook", "stage_guard.py")["status"], "different")

    def test_the_no_background_hook_is_installed_after_qg_skills(self):
        self.set_up()
        self.assertEqual(part(self.report(), "core", "hook", "no_background.py")["status"], "installed")

    def test_a_no_background_hook_that_was_never_copied_is_missing(self):
        self.set_up()
        (self.repo / ".claude" / "hooks" / "no_background.py").unlink()
        self.assertEqual(part(self.report(), "core", "hook", "no_background.py")["status"], "missing")

    def test_an_edited_no_background_hook_is_different(self):
        self.set_up()
        self.write(self.repo / ".claude" / "hooks" / "no_background.py", "edited")
        self.assertEqual(part(self.report(), "core", "hook", "no_background.py")["status"], "different")

    def test_a_stage_guard_that_is_not_registered_is_missing(self):
        self.set_up()
        (self.repo / ".claude" / "settings.json").unlink()
        self.assertEqual(part(self.report(), "core", "hook", "stage_guard.py")["status"], "missing")

    def test_a_copied_label_guard_is_missing_until_it_is_registered(self):
        self.set_up()
        self.assertEqual(part(self.report(), "core", "hook", "label_guard.py")["status"], "installed")
        settings = self.repo / ".claude" / "settings.json"
        self.write(settings, settings.read_text(encoding="utf-8").replace("label_guard.py", "another.py"))
        self.assertEqual(part(self.report(), "core", "hook", "label_guard.py")["status"], "missing")
        self.assertEqual(part(self.report(), "core", "hook", "stage_guard.py")["status"], "installed")

    def test_a_missing_baseline_is_missing(self):
        self.set_up()
        (self.repo / "crap-baseline.json").unlink()
        self.assertEqual(part(self.report(), "risk", "baseline", "crap-baseline.json")["status"], "missing")

    def test_a_baseline_that_is_not_a_readable_file_is_unknown(self):
        self.set_up()
        (self.repo / "crap-baseline.json").unlink()
        (self.repo / "crap-baseline.json").mkdir()
        self.assertEqual(part(self.report(), "risk", "baseline", "crap-baseline.json")["status"], "unknown")

    def test_a_ci_step_is_unknown_when_a_workflow_file_cannot_be_read(self):
        self.set_up()
        (self.repo / ".github" / "workflows" / "tests.yml").write_bytes(b"\xff\xfe\x00bad")
        self.assertEqual(part(self.report(), "risk", "ci_step", "crap-python")["status"], "unknown")

    def test_a_ci_step_is_installed_when_a_workflow_runs_the_gate(self):
        self.set_up()
        self.assertEqual(part(self.report(), "risk", "ci_step", "crap-python")["status"], "installed")

    def test_a_ci_step_is_missing_when_no_workflow_runs_the_gate(self):
        self.set_up()
        self.write(self.repo / ".github" / "workflows" / "tests.yml", "steps:\n  - run: pytest\n")
        self.assertEqual(part(self.report(), "risk", "ci_step", "crap-python")["status"], "missing")

    def test_a_ci_step_is_not_found_in_a_longer_command_name(self):
        self.set_up()
        self.write(self.repo / ".github" / "workflows" / "tests.yml", "steps:\n  - run: echo my-crap\n")
        self.assertEqual(part(self.report(), "risk", "ci_step", "crap-python")["status"], "missing")

    def test_a_ci_step_is_judged_only_by_its_own_marker(self):
        self.set_up()
        self.write(self.repo / ".github" / "workflows" / "tests.yml", "steps:\n  - run: crap --lang typescript src\n")
        self.assertEqual(part(self.report(), "risk", "ci_step", "crap-python")["status"], "missing")

    def test_a_ci_step_that_runs_inside_a_named_file_is_installed_when_that_file_has_its_marker(self):
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], parts=[
            {"kind": "ci_step", "id": "cc-check-python", "marker": "quality_check.main",
             "found_in": "tests/test_quality_gates.py"}])]}
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "missing")
        self.write(self.repo / "tests" / "test_quality_gates.py", "self.exit_code(quality_check.main, argv)\n")
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "installed")

    def test_a_precommit_step_is_installed_when_the_pre_commit_hook_runs_its_marker(self):
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], parts=[
            {"kind": "precommit_step", "id": "comment-debt", "marker": "comment-debt"}])]}
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "missing")
        self.write(self.repo / ".githooks" / "pre-commit", "#!/bin/sh\ncomment-debt-report\n")
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "missing")
        self.write(self.repo / ".githooks" / "pre-commit", "#!/bin/sh\ncomment-debt || exit 1\n")
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "installed")

    def test_a_precommit_step_is_not_found_in_a_ci_workflow(self):
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], parts=[
            {"kind": "precommit_step", "id": "crap", "marker": "crap --lang python"}])]}
        self.set_up()
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "missing")

    def test_a_config_file_is_installed_when_present_and_missing_when_absent(self):
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], parts=[
            {"kind": "config", "id": ".swiftlint.yml"}])]}
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "missing")
        self.write(self.repo / ".swiftlint.yml", "cyclomatic_complexity:\n  error: 8\n")
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "installed")

    def test_a_part_for_a_language_the_project_does_not_use_is_not_applicable_and_left_out_of_the_roll_up(self):
        self.set_up()
        report = self.report()
        self.assertEqual(part(report, "risk", "ci_step", "crap-swift")["status"], "not applicable")
        self.assertEqual(component(report, "risk")["status"], "installed")

    def test_a_set_up_swift_project_shows_a_gate_with_a_swift_ci_step_installed(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "Package.swift", "// package")
        self.set_up()
        self.write(self.repo / ".github" / "workflows" / "tests.yml", "steps:\n  - run: crap --lang swift Sources/\n")
        report = self.report()
        self.assertEqual(part(report, "risk", "ci_step", "crap-python")["status"], "not applicable")
        self.assertEqual(component(report, "risk")["status"], "installed")

    def test_a_missing_asking_rule_line_is_missing(self):
        self.set_up()
        self.write(self.repo / "CLAUDE.md", "# Repo\n")
        self.assertEqual(part(self.report(), "core", "claude_md_line", "asking-rule")["status"], "missing")

    def test_an_unreadable_instruction_file_is_unknown(self):
        self.set_up()
        (self.repo / "CLAUDE.md").write_bytes(b"\xff\xfe\x00bad")
        report = self.report()
        self.assertEqual(part(report, "core", "claude_md_line", "asking-rule")["status"], "unknown")
        self.assertEqual(component(report, "core")["status"], "unknown")

    def test_a_settings_file_that_is_not_json_makes_the_stage_guard_unknown(self):
        self.set_up()
        self.write(self.repo / ".claude" / "settings.json", "{not json")
        self.assertEqual(part(self.report(), "core", "hook", "stage_guard.py")["status"], "unknown")

    def test_different_outranks_unknown_in_the_roll_up(self):
        self.set_up()
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "edited")
        (self.repo / "CLAUDE.md").write_bytes(b"\xff\xfe\x00bad")
        self.assertEqual(component(self.report(), "core")["status"], "different")

    def test_a_component_with_nothing_installed_is_missing(self):
        self.assertEqual(component(self.report(), "core")["status"], "missing")

    def test_commands_and_dependencies_are_shown_as_provided_by_quality_gates_not_as_installed(self):
        report = self.report()
        self.assertEqual(part(report, "core", "command", "qg-skills")["status"], "provided by quality-gates")
        self.assertEqual(part(report, "risk", "dependency", "radon")["status"], "provided by quality-gates")

    def test_a_skill_the_release_does_not_ship_is_unknown(self):
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][2], parts=[
            {"kind": "skill", "id": "not-shipped"}])]}
        self.write(self.repo / "Cargo.toml", "[package]\n")
        self.assertEqual(self.report(manifest)["components"][0]["parts"][0]["status"], "unknown")

    def test_a_python_project_shows_a_rust_component_as_not_applicable(self):
        self.assertEqual(component(self.report(), "rust-lint")["status"], "not applicable")

    def test_a_rust_project_shows_the_rust_component_as_applicable(self):
        self.write(self.repo / "Cargo.toml", "[package]\n")
        self.assertEqual(component(self.report(), "rust-lint")["status"], "missing")

    def test_a_swift_only_project_shows_a_python_only_component_as_not_applicable(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "Package.swift", "// package")
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], languages=["python"])]}
        self.assertEqual(self.report(manifest)["components"][0]["status"], "not applicable")

    def test_an_xcode_project_counts_as_a_swift_project(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "App.xcodeproj" / "project.pbxproj", "// project")
        self.assertEqual(component(self.report(), "risk")["status"], "missing")

    def test_a_component_is_applicable_when_any_one_of_its_languages_is_used(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "Sources" / "App.swift", "let a = 1")
        self.assertEqual(component(self.report(), "risk")["status"], "missing")

    def test_source_files_inside_an_ignored_virtual_environment_do_not_count_as_a_language(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / ".gitignore", ".venv/\n")
        self.write(self.repo / ".venv" / "lib" / "dep.py", "x = 1")
        self.assertEqual(component(self.report(), "risk")["status"], "not applicable")

    def test_the_copied_skills_and_hooks_do_not_make_a_project_use_their_languages(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / ".claude" / "skills" / "diagnosing-bugs" / "scripts" / "loop.sh", "#!/bin/sh\n")
        self.write(self.repo / ".claude" / "hooks" / "session_start.sh", "#!/bin/sh\n")
        self.write(self.repo / ".claude" / "hooks" / "stage_guard.py", "x = 1\n")
        self.assertEqual(self.used(), set())

    def test_the_pre_commit_hook_setup_keeps_does_not_make_a_project_a_shell_project(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / ".githooks" / "pre-commit", "#!/bin/sh\ncomment-debt\n")
        self.assertEqual(self.used(), set())

    def test_the_copied_stage_guard_does_not_make_a_project_a_python_project(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "src" / "app.ts", "export {}")
        self.set_up()
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], languages=["python"])]}
        self.assertEqual(self.report(manifest)["components"][0]["status"], "not applicable")

    def test_source_files_in_ignored_build_and_vendored_output_do_not_count_as_a_language(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / ".gitignore", "dist/\nbuild/\ntarget/\nPods/\nDerivedData/\n.tox/\nsite-packages/\n.build/\n"
                   "node_modules/\n.cache/\n")
        for folder in ("dist", "build", "target", "Pods", "DerivedData", ".tox", "lib/site-packages", ".build",
                       "node_modules", ".cache"):
            self.write(self.repo / folder / "vendored.py", "x = 1")
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], languages=["python"])]}
        self.assertEqual(self.report(manifest)["components"][0]["status"], "not applicable")

    def test_a_project_with_source_in_every_language_gets_every_language_component(self):
        (self.repo / "pyproject.toml").unlink()
        for name in ("app.py", "App.swift", "app.ts"):
            self.write(self.repo / name, "x")
        self.write(self.repo / "src" / "more" / "deeper.py", "x = 1")
        components = [dict(MANIFEST["components"][1], id=language, languages=[language])
                      for language in ("python", "swift", "typescript")]
        report = self.report({"format_version": 2, "components": components})
        self.assertEqual([c["status"] for c in report["components"]], ["missing", "missing", "missing"])

    def used(self, root=None):
        return set(project_files.detected_languages(root or self.repo))

    def test_rust_and_shell_source_files_make_a_project_use_rust_and_shell(self):
        (self.repo / "pyproject.toml").unlink()
        for name in ("src/main.rs", "run.sh", "build.bash", "env.zsh"):
            self.write(self.repo / name, "x")
        self.assertEqual(self.used(), {"rust", "shell"})

    def test_a_cargo_manifest_makes_a_project_use_rust(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "Cargo.toml", "[package]\n")
        self.assertEqual(self.used(), {"rust"})

    def test_every_marker_the_registry_lists_makes_a_project_use_its_language(self):
        (self.repo / "pyproject.toml").unlink()
        for language in languages.REGISTERED:
            for marker in language.markers:
                with self.subTest(marker), tempfile.TemporaryDirectory() as folder:
                    git_init(folder)
                    (Path(folder) / marker).write_text("x")
                    self.assertEqual(self.used(Path(folder)), {language.name})

    def test_a_project_with_source_in_every_registered_language_uses_exactly_those(self):
        (self.repo / "pyproject.toml").unlink()
        for name in ("app.py", "App.swift", "app.ts", "Cargo.toml", "main.rs", "run.sh"):
            self.write(self.repo / name, "x")
        self.assertEqual(self.used(), {"python", "swift", "typescript", "rust", "shell"})

    def test_an_extensionless_script_with_a_shell_shebang_makes_a_project_use_shell(self):
        (self.repo / "pyproject.toml").unlink()
        for first_line in ("#!/bin/sh", "#!/usr/bin/env bash", "#! /bin/zsh -e", "#!/usr/bin/env -S bash -eu"):
            with self.subTest(first_line):
                self.write(self.repo / "bin" / "run", first_line + "\necho hi\n")
                self.assertEqual(self.used(), {"shell"})

    def test_a_script_with_another_shebang_or_none_uses_no_language(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "bin" / "tool", "#!/usr/bin/env node\n")
        self.write(self.repo / "bin" / "notes", "sh is mentioned\n")
        self.write(self.repo / "bin" / "blob", b"\x00\xff".decode("latin-1"))
        self.assertEqual(self.used(), set())

    def test_files_the_gitignore_lists_make_no_language_used(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / ".gitignore", "node_modules/\n")
        self.write(self.repo / "node_modules" / "dep" / "index.ts", "x")
        self.assertEqual(self.used(), set())

    def test_source_files_inside_a_fixtures_folder_make_no_language_used(self):
        (self.repo / "pyproject.toml").unlink()
        for name in ("tests/fixtures/typescript/a.ts", "tests/fixtures/swift/A.swift", "spec/fixture/b.ts"):
            self.write(self.repo / name, "x")
        self.assertEqual(self.used(), set())

    def test_a_fixtures_folder_name_is_matched_whatever_its_case(self):
        (self.repo / "pyproject.toml").unlink()
        for name in ("Tests/AppTests/Fixtures/A.swift", "spec/TestData/b.ts", "web/__FIXTURES__/c.ts"):
            self.write(self.repo / name, "x")
        self.assertEqual(self.used(), set())
        self.assertEqual(project_files.scope_of(self.repo).excluded,
                         ("Tests/AppTests/Fixtures/", "spec/TestData/", "web/__FIXTURES__/"))

    def test_detection_leaves_out_what_the_choice_file_excludes(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / "vendor" / "lib.ts", "x")
        self.write(self.repo / "tests" / "fixtures" / "a.swift", "x")
        choice = project_files.Choice(languages=(), exclude=("vendor/",))
        project_files.write_kept(self.repo, project_files.CHOICE_FILE, project_files.choice_text(choice))
        self.assertEqual(self.used(), {"swift"})

    def test_detection_names_the_files_that_made_each_language_used(self):
        self.write(self.repo / "src" / "app.py", "x")
        self.write(self.repo / "bin" / "run", "#!/bin/sh\n")
        self.assertEqual(project_files.detected_languages(self.repo),
                         {"python": ["pyproject.toml", "src/app.py"], "shell": ["bin/run"]})

    def test_a_language_component_is_applicable_to_a_project_with_typescript_files(self):
        (self.repo / "pyproject.toml").unlink()
        manifest = {"format_version": 2, "components": [dict(MANIFEST["components"][1], languages=["typescript"])]}
        self.write(self.repo / "src" / "app.tsx", "export {}")
        self.assertEqual(self.report(manifest)["components"][0]["status"], "missing")

    def choose(self, languages=("python",), chosen=(), declined=()):
        choice = project_files.Choice(languages=tuple(languages), chosen=tuple(chosen), declined=tuple(declined))
        project_files.write_kept(self.repo, project_files.CHOICE_FILE, project_files.choice_text(choice))

    def test_the_choice_files_languages_replace_detection(self):
        self.set_up()
        self.write(self.repo / "App.swift", "x")
        self.choose(languages=("rust",), chosen=("risk", "rust-lint"))
        report = self.report()
        self.assertEqual((report["languages"], report["languages_from"]), (["rust"], "choice file"))
        self.assertEqual(component(report, "risk")["status"], "not applicable")
        self.assertEqual(component(report, "rust-lint")["status"], "installed")

    def test_without_a_choice_file_the_languages_come_from_detection(self):
        report = self.report()
        self.assertEqual((report["languages"], report["languages_from"]), (["python"], "detection"))
        self.assertEqual(report["unrecorded_languages"], {})

    def test_a_declined_component_shows_offered_declined(self):
        self.set_up()
        self.choose(declined=("risk",))
        self.assertEqual(component(self.report(), "risk")["status"], "offered, declined")

    def test_a_component_the_choice_file_does_not_list_shows_not_yet_offered(self):
        self.choose()
        self.assertEqual(component(self.report(), "risk")["status"], "not yet offered")

    def test_an_installed_component_the_choice_file_does_not_list_stays_not_yet_offered_and_shows_its_install_state(self):
        self.set_up()
        self.choose()
        found = component(self.report(), "risk")
        self.assertEqual((found["status"], found["install_status"]), ("not yet offered", "installed"))
        self.assertIn("not yet offered (installed)", self.run_status()[1])
        (self.repo / "crap-baseline.json").unlink()
        found = component(self.report(), "risk")
        self.assertEqual((found["status"], found["install_status"]), ("not yet offered", "partly installed"))
        _, out = self.run_status()
        self.assertIn("not yet offered (partly installed)", out)
        self.assertIn("Needs attention: baseline crap-baseline.json: missing", out)

    def test_a_declined_component_with_files_present_stays_declined_and_shows_its_install_state(self):
        self.set_up()
        (self.repo / "crap-baseline.json").unlink()
        self.choose(declined=("risk",))
        found = component(self.report(), "risk")
        self.assertEqual((found["status"], found["install_status"]), ("offered, declined", "partly installed"))
        _, out = self.run_status()
        self.assertIn("offered, declined (partly installed)", out)
        self.assertIn("Needs attention: baseline crap-baseline.json: missing", out)

    def test_needs_attention_never_shows_for_a_declined_or_offered_component_with_nothing_installed(self):
        for declined in ((), ("risk",)):
            with self.subTest(declined=declined):
                self.choose(declined=declined)
                self.assertEqual(attention(self.run_status()[1], "risk"), [])

    def test_needs_attention_shows_for_a_chosen_component_with_nothing_installed(self):
        self.choose(chosen=("risk",))
        self.assertEqual(attention(self.run_status()[1], "risk"),
                         ["    Needs attention: skill crap: missing; baseline crap-baseline.json: missing; ci_step crap-python: missing"])

    def test_a_chosen_component_shows_whether_it_is_installed(self):
        self.set_up()
        self.choose(chosen=("risk",))
        self.assertEqual(component(self.report(), "risk")["status"], "installed")
        (self.repo / "crap-baseline.json").unlink()
        self.assertEqual(component(self.report(), "risk")["status"], "partly installed")

    def test_core_components_are_reported_whatever_the_choice_file_lists(self):
        self.set_up()
        self.choose()
        self.assertEqual(component(self.report(), "core")["status"], "installed")

    def test_code_in_a_language_the_choice_file_does_not_record_is_warned_about_with_its_files(self):
        self.write(self.repo / "bin" / "run", "#!/bin/sh\n")
        self.choose()
        self.assertEqual(self.report()["unrecorded_languages"], {"shell": ["bin/run"]})
        _, out = self.run_status()
        self.assertIn("Code in a language quality-gates.json does not record: shell (bin/run).", out)

    def test_declined_components_do_not_count_as_nothing_installed(self):
        self.choose(declined=("risk",))
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "tdd v1")
        _, out = self.run_status()
        self.assertNotIn("No quality-gates parts found", out)

    def test_a_broken_choice_file_exits_3_with_one_plain_line(self):
        self.write(self.repo / project_files.CHOICE_FILE, "{")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = status.main([], root=self.repo, source=self.source, hooks=self.hooks,
                               manifest=manifests.components_from(admitted(MANIFEST)))
        self.assertEqual((code, out.getvalue()), (3, ""))
        self.assertTrue(err.getvalue().startswith("qg status: "), err.getvalue())
        self.assertEqual(len(err.getvalue().splitlines()), 1)

    def test_the_pin_is_read_from_the_python_dev_dependencies(self):
        self.write(self.repo / "pyproject.toml", (
            '[project.optional-dependencies]\ndev = ["quality-gates @ git+https://github.com/CapitalCantrip/quality-gates@v0.11.1"]\n'))
        self.assertEqual(self.report()["pin"], "v0.11.1")

    def test_a_pin_found_in_pyproject_stops_the_search_before_any_workflow_is_read(self):
        self.write(self.repo / "pyproject.toml", (
            '[project.optional-dependencies]\ndev = ["quality-gates @ git+https://github.com/CapitalCantrip/quality-gates@v0.11.1"]\n'))
        self.write(self.repo / ".github" / "workflows" / "ci.yml", "steps: []\n")
        project = status.Project(self.repo, self.source, self.hooks, frozenset(), self.agents)
        read = Path.read_text
        with mock.patch.object(Path, "read_text", autospec=True, side_effect=read) as reads:
            self.assertEqual(status.read_pin(project), "v0.11.1")
        self.assertEqual([call.args[0].name for call in reads.call_args_list], ["pyproject.toml"])

    def test_the_pin_is_read_from_the_install_line_in_a_ci_workflow(self):
        (self.repo / "pyproject.toml").unlink()
        self.write(self.repo / ".github" / "workflows" / "ci.yml", (
            '      - run: pip install "quality-gates @ git+https://github.com/CapitalCantrip/quality-gates@v0.12.0"\n'))
        self.assertEqual(self.report()["pin"], "v0.12.0")

    def test_no_pin_is_reported_as_pin_not_found_never_a_guess(self):
        report = self.report()
        self.assertIsNone(report["pin"])
        self.assertIn("pin not found", self.run_status()[1])

    def test_the_table_shows_the_pin_beside_the_installed_version(self):
        self.write(self.repo / "pyproject.toml", 'dev = ["quality-gates @ git+https://x/quality-gates@v9.9.9"]\n')
        _, out = self.run_status()
        self.assertIn("v9.9.9", out)
        self.assertIn(skills_sync.installed_version(), out)
        self.assertIn("differs", out)

    def test_the_pin_is_marked_matching_when_it_equals_the_installed_version(self):
        installed = skills_sync.installed_version()
        self.write(self.repo / "pyproject.toml", f'dev = ["quality-gates @ git+https://x/quality-gates@v{installed}"]\n')
        self.assertTrue(self.report()["pin_matches"])
        self.assertIn("matches", self.run_status()[1])

    def test_a_pin_is_neither_matching_nor_differing_when_the_installed_version_cannot_be_read(self):
        self.write(self.repo / "pyproject.toml", 'dev = ["quality-gates @ git+https://x/quality-gates@v0.12.0"]\n')
        with mock.patch.object(skills_sync, "installed_version", return_value="unknown"):
            report = self.report()
            _, out = self.run_status()
        self.assertIsNone(report["pin_matches"])
        self.assertNotIn("differs", out)
        self.assertIn("could not tell whether it matches", out)

    def test_the_shipped_skills_are_listed_once_per_report(self):
        self.set_up()
        with mock.patch.object(skills_sync, "skill_names", wraps=skills_sync.skill_names) as listing:
            self.report()
        self.assertEqual(listing.call_count, 1)

    def test_core_components_are_listed_first_and_marked_core(self):
        _, out = self.run_status()
        self.assertLess(out.index("core"), out.index("risk"))
        self.assertIn("Core", out)

    def test_not_applicable_components_are_listed_apart_from_the_rest(self):
        _, out = self.run_status()
        self.assertIn("Not applicable to this project", out)
        self.assertGreater(out.index("rust-lint"), out.index("Not applicable to this project"))

    def test_the_table_and_json_agree_on_every_components_status(self):
        self.set_up()
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "edited")
        _, table = self.run_status()
        for item in self.report()["components"]:
            line = next(l for l in table.splitlines() if l.strip().startswith(item["id"]))
            self.assertIn(item["status"], line)

    def test_the_table_shows_each_description_and_origin(self):
        _, out = self.run_status()
        self.assertIn("The workflow.", out)
        self.assertIn("mattpocock/skills", out)

    def test_the_table_names_the_parts_that_need_attention(self):
        self.set_up()
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "edited")
        self.assertIn("skill tdd: different", self.run_status()[1])

    def test_needs_attention_lists_only_parts_that_count_toward_status(self):
        self.set_up()
        (self.repo / "crap-baseline.json").unlink()
        _, out = self.run_status()
        attention = [line for line in out.splitlines() if "Needs attention" in line]
        self.assertEqual(attention, ["    Needs attention: baseline crap-baseline.json: missing"])

    def test_an_empty_folder_gets_a_plain_report_and_exit_0(self):
        empty = self.tmp / "empty"
        git_init(empty)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = status.main([], root=empty, source=self.source, hooks=self.hooks,
                               manifest=manifests.components_from(admitted(MANIFEST)))
        self.assertEqual(code, 0)
        self.assertIn("No quality-gates parts found", out.getvalue())

    def test_status_exits_0_even_when_everything_is_different(self):
        self.set_up()
        self.write(self.repo / ".claude" / "skills" / "tdd" / "SKILL.md", "edited")
        self.assertEqual(self.run_status()[0], 0)

    def test_a_broken_component_list_exits_3_with_one_plain_line_naming_the_problem(self):
        broken = self.tmp / "broken.json"
        self.write(broken, "{")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = status.main([], root=self.repo, source=self.source, hooks=self.hooks, components_path=broken)
        self.assertEqual((code, out.getvalue()), (3, ""))
        self.assertEqual(len(err.getvalue().splitlines()), 1)
        self.assertTrue(err.getvalue().startswith(f"qg status: {broken}: not valid JSON: "), err.getvalue())

    def test_an_unreadable_language_marker_exits_2_with_one_plain_line_naming_it(self):
        marker = self.repo / "pyproject.toml"
        real_stat = Path.stat

        def stat_file(candidate, *args, **kwargs):
            if candidate == marker:
                raise PermissionError(13, "Permission denied", str(marker))
            return real_stat(candidate, *args, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(Path, "stat", stat_file), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = status.main([], root=self.repo, source=self.source, hooks=self.hooks, agents=self.agents)
        self.assertEqual((code, out.getvalue()), (2, ""))
        self.assertEqual(err.getvalue(), "qg status: pyproject.toml: cannot be read: Permission denied\n")

    def test_status_leaves_the_project_unchanged(self):
        self.set_up()
        before = sorted(p.relative_to(self.repo).as_posix() for p in self.repo.rglob("*"))
        self.run_status()
        self.run_status("--json")
        after = sorted(p.relative_to(self.repo).as_posix() for p in self.repo.rglob("*"))
        self.assertEqual(before, after)

    def test_the_real_manifest_reports_every_component_with_a_status(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = status.main(["--json"], root=self.repo)
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(report["format_version"], manifests.load_components().format_version)
        self.assertEqual(len(report["components"]), len(manifests.load_components().components))


class CommentLanguagesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        git_init(self.repo)
        for name, text in (("app.py", "x = 1\n"), ("main.rs", "fn main() {}\n"), ("comment-debt.json", "{}\n"),
                           (".githooks/pre-commit", "#!/bin/sh\ncomment-debt\n")):
            self.write(name, text)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        subprocess.run(["git", "add", name], cwd=self.repo, check=True)

    def with_ci_step(self):
        self.write(".github/workflows/ci.yml", "steps:\n  - run: comment-debt\n")

    def choose(self, chosen=(), declined=()):
        choice = project_files.Choice(languages=("python", "rust"), chosen=tuple(chosen), declined=tuple(declined))
        project_files.write_kept(self.repo, project_files.CHOICE_FILE, project_files.choice_text(choice))

    def rust(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(status.main(["--json"], root=self.repo), 0)
        return component(json.loads(out.getvalue()), "no-comments-rust")

    def table_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status.main([], root=self.repo)
        return next(line for line in out.getvalue().splitlines() if line.strip().startswith("no-comments-rust"))

    def test_without_a_choice_file_python_comments_are_checked_so_their_missing_parts_need_attention(self):
        bare = Path(self.tmp.name) / "bare"
        bare.mkdir()
        git_init(bare)
        (bare / "app.py").write_text("x = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=bare, check=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(status.main(["--json"], root=bare), 0)
        self.assertIn("precommit_step comment-debt: missing", component(json.loads(out.getvalue()), "no-comments")["needs_attention"])

    def test_without_a_choice_file_the_parts_rust_shares_with_python_do_not_make_it_installed(self):
        self.assertEqual((self.rust()["status"], self.rust()["install_status"]), ("missing", "missing"))
        self.assertEqual(self.rust()["needs_attention"], [])

    def test_a_ci_step_running_comment_debt_does_not_make_rust_installed(self):
        self.with_ci_step()
        self.assertEqual(self.rust()["status"], "missing")

    def test_a_declined_rust_shows_offered_declined_without_a_partly_installed_suffix(self):
        self.choose(chosen=("no-comments",), declined=("no-comments-rust",))
        self.assertEqual(self.table_line().split()[1:3], ["offered,", "declined"])
        self.assertNotIn("installed", self.table_line())

    def test_a_rust_the_choice_file_does_not_list_shows_not_yet_offered_without_a_suffix(self):
        self.choose(chosen=("no-comments",))
        self.with_ci_step()
        self.assertEqual(self.rust()["status"], "not yet offered")
        self.assertNotIn("installed", self.table_line())

    def test_a_chosen_rust_is_judged_by_its_parts_like_any_component(self):
        self.choose(chosen=("no-comments", "no-comments-rust"))
        self.assertEqual(self.rust()["status"], "partly installed")
        self.with_ci_step()
        self.assertEqual(self.rust()["status"], "installed")

    def test_python_comments_are_still_judged_by_their_parts_without_a_choice_file(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status.main(["--json"], root=self.repo)
        self.assertEqual(component(json.loads(out.getvalue()), "no-comments")["install_status"], "partly installed")


def detected_by(part):
    return part.marker or part.id


def owners_of(loaded):
    owners = {}
    for c in loaded.components:
        for p in c.parts:
            owners.setdefault(detected_by(p), set()).add(c.id)
    return owners


def counted(component):
    return [p for p in component.parts if p.kind not in status.PROVIDED_BY_PACKAGE]


def wholly_shared(loaded):
    owners = owners_of(loaded)
    return {c.id for c in loaded.components
            if counted(c) and all(owners[detected_by(p)] - {c.id} for p in counted(c))}


class EveryComponentHasAPartOfItsOwn(unittest.TestCase):
    def test_a_component_whose_parts_all_belong_to_others_too_is_switched_on_only_by_the_choice_file(self):
        shared = wholly_shared(manifests.load_components())
        self.assertIn("no-comments-rust", shared)
        self.assertLessEqual(shared, comment_debt.chosen_only_on_asking())

    def test_the_check_flags_a_new_component_built_only_from_another_components_parts(self):
        loaded = manifests.components_from(admitted({"format_version": 2, "components": [
            {"id": "a", "name": "A", "description": "A.", "core": False, "languages": ["python"], "origin": OURS,
             "parts": [{"kind": "skill", "id": "tdd"}, {"kind": "baseline", "id": "a.json"}]},
            {"id": "b", "name": "B", "description": "B.", "core": False, "languages": ["python"], "origin": OURS,
             "parts": [{"kind": "command", "id": "x"}, {"kind": "baseline", "id": "a.json"}]},
        ]}))
        self.assertEqual(wholly_shared(loaded), {"b"})


if __name__ == "__main__":
    unittest.main()
