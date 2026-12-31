import fnmatch
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from doc_pages import SKILLS_PAGE, text_of  # noqa: E402
from quality_gates import comment_debt  # noqa: E402
from quality_gates import manifest  # noqa: E402
from quality_gates import quality_check  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src/quality_gates"
SKILLS = PACKAGE / "skills"
MANIFEST = manifest.load_components()
SOURCES = manifest.load_sources()
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
TESTS_WORKFLOW = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
LIZARD_WORKFLOW = (ROOT / ".github/workflows/lizard.yml").read_text(encoding="utf-8")

HOOK_SECTION = "\n## 4. Hooks\n"
UPSTREAM_LABELS = {"mattpocock/skills": "Pocock", "cursor/plugins": "pstack"}
SKILLS_PREFIX = "src/quality_gates/skills/"
EXPLAINER_GAPS = frozenset({"core", "complexity-python", "complexity-typescript",
                            "complexity-swift", "complexity-rust", "session-helpers"})


def admissions_of(kind):
    return {a.name: a for a in MANIFEST.admissions if a.kind == kind}


def version_tuple(version):
    return tuple(int(number) for number in version.split("."))


EXACT_PIN = re.compile(r"^([\w-]+)==([\d.]+)$")


ARRAY = r"""\[((?:"[^"]*"|'[^']*'|\#[^\n]*|[^\]"'\#])*)\]"""
DEPENDENCIES = re.compile(rf"(?m)^dependencies[ \t]*=[ \t]*{ARRAY}")
EXTRA = re.compile(rf"(?m)^[\w.-]+[ \t]*=[ \t]*{ARRAY}[ \t]*(?:\#.*)?$")
ARRAY_PIECE = re.compile(r""""([^"]*)"|'([^']*)'|(\#[^\n]*|[\s,]+)|(.)""")
UNREAD_EXTRA = "the requirement reader cannot read {!r}"


def quoted_entries(listed, whole):
    pieces = ARRAY_PIECE.findall(listed)
    if any(stray for _, _, _, stray in pieces):
        raise ValueError(UNREAD_EXTRA.format(whole))
    return [double or single for double, single, between, _ in pieces if not between]


def extras_table(pyproject):
    extras = re.search(r"(?ms)^\[project\.optional-dependencies\]\n(.*?)(?=^\[|\Z)", pyproject)
    return extras.group(1) if extras else ""


def requirement_entries(pyproject):
    listed = DEPENDENCIES.search(pyproject)
    entries = quoted_entries(listed.group(1), listed.group())
    table = extras_table(pyproject)
    for extra in EXTRA.finditer(table):
        entries.extend(quoted_entries(extra.group(1), extra.group()))
    unread = [line for line in EXTRA.sub("", table).splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if unread:
        raise ValueError(UNREAD_EXTRA.format(unread[0]))
    return entries


def exact_pins(pyproject):
    return {match.group(1): match.group(2) for match in map(EXACT_PIN.match, requirement_entries(pyproject)) if match}


def pyproject_requirements():
    return exact_pins(PYPROJECT)


def parts(kind=None):
    for component in MANIFEST.components:
        for part in component.parts:
            if kind is None or part.kind == kind:
                yield component, part


def languages_of(component, part):
    return component.languages if part.languages is None else part.languages


def shipped_skills():
    return sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md"))


def upstream_repos_by_skill():
    found = {}
    for source in SOURCES:
        for local in source.files.values():
            if local.startswith(SKILLS_PREFIX):
                found.setdefault(local[len(SKILLS_PREFIX):].split("/")[0], set()).add(source.repo)
    return found


def skill_md_is_adapted(skill):
    local = f"{SKILLS_PREFIX}{skill}/SKILL.md"
    return any(local in source.files.values() and source.kind == "adapted" for source in SOURCES)


def expected_origin(component, ours, leaders):
    return ours if component.core or ours in leaders else next(iter(leaders))


def skills_page_from_column():
    skills_section = text_of(SKILLS_PAGE).split("\n## Skills\n", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| `/?([\w-]+)` \| ([^|]+?) \|", skills_section, re.MULTILINE)
    return dict(rows), [name for name, _ in rows]


def origin_of(component, part):
    return part.origin or component.origin


def expected_from_label(component, part):
    origin = origin_of(component, part)
    if origin.type == "ours":
        return "ours"
    label = UPSTREAM_LABELS[origin.name]
    return f"{label}, changed" if origin.changed else label


class ComponentManifest(unittest.TestCase):
    def test_every_shipped_skill_is_in_exactly_one_component(self):
        listed = Counter(part.id for _, part in parts("skill"))
        self.assertEqual({skill: listed.get(skill, 0) for skill in shipped_skills()}, {skill: 1 for skill in shipped_skills()})

    def test_every_skill_a_component_names_ships(self):
        self.assertEqual(sorted(part.id for _, part in parts("skill")), shipped_skills())

    def test_the_core_lists_every_shipped_agent_and_no_other_component_lists_one(self):
        listed = sorted((component.id, part.id) for component, part in parts("agent"))
        shipped = sorted(path.stem for path in (PACKAGE / "agents").glob("*.md"))
        self.assertEqual(listed, [("core", name) for name in shipped])

    def test_every_hook_a_component_names_ships(self):
        for _, part in parts("hook"):
            self.assertTrue((PACKAGE / "hooks" / part.id).is_file(), part.id)

    def test_the_core_lists_every_shipped_hook(self):
        listed = sorted(part.id for component, part in parts("hook") if component.id == "core")
        self.assertEqual(listed, sorted(path.name for path in (PACKAGE / "hooks").glob("*.py")))

    def test_every_command_a_component_names_is_installed_by_the_package(self):
        for _, part in parts("command"):
            self.assertRegex(PYPROJECT, rf'(?m)^{re.escape(part.id)} = "quality_gates\.', part.id)

    def test_every_dependency_a_component_names_is_a_requirement_at_the_stated_version(self):
        for _, part in parts("dependency"):
            self.assertIn(f'"{part.id}{part.origin.version}"', PYPROJECT, part.id)
            self.assertEqual(part.origin.name, part.id)

    def test_every_ci_step_marker_appears_in_the_ci_example_it_points_to(self):
        for _, part in parts("ci_step"):
            self.assertIn(part.marker, (SKILLS / part.file.split("skills/", 1)[1]).read_text(encoding="utf-8"), part.id)

    def test_a_ci_step_marker_is_a_line_the_example_puts_in_a_workflow_or_in_the_file_it_names(self):
        for _, part in parts("ci_step"):
            example = (SKILLS / part.file.split("skills/", 1)[1]).read_text(encoding="utf-8")
            if part.found_in is not None:
                self.assertIn(f"Save as `{part.found_in}`", example, part.id)
            else:
                runs = [line for line in example.splitlines() if part.marker in line]
                self.assertTrue(any(re.match(r"^\s*(- run: )?" + re.escape(part.marker), line) for line in runs), part.id)

    def test_a_part_names_only_languages_its_component_has(self):
        for component, part in parts():
            self.assertLessEqual(set(part.languages or ()), set(component.languages), part.id)

    def test_every_language_a_component_has_gets_a_ci_step(self):
        for component in MANIFEST.components:
            steps = [part for part in component.parts if part.kind == "ci_step"]
            covered = {language for part in steps for language in languages_of(component, part)}
            self.assertEqual(covered, set(component.languages), component.id)

    def test_every_baseline_and_config_file_a_component_names_is_named_by_a_shipped_skill(self):
        skill_text = " ".join(path.read_text(encoding="utf-8") for path in SKILLS.glob("*/SKILL.md"))
        for kind in ("baseline", "config"):
            for _, part in parts(kind):
                self.assertIn(part.id, skill_text, part.id)

    def test_every_precommit_step_marker_is_in_the_hook_step_of_the_setup_guide(self):
        guide = (SKILLS / "setup-standards" / "SKILL.md").read_text(encoding="utf-8")
        hook_step = guide.split(HOOK_SECTION, 1)[1].split("\n## ", 1)[0]
        for _, part in parts("precommit_step"):
            self.assertIn(f"`{part.marker}", hook_step, part.id)

    def test_every_language_a_fast_gate_component_has_gets_a_precommit_step(self):
        for component in MANIFEST.components:
            steps = [part for part in component.parts if part.kind == "precommit_step"]
            covered = {language for part in steps for language in languages_of(component, part)}
            self.assertTrue(not steps or covered == set(component.languages), component.id)

    def test_a_component_names_cc_check_only_for_languages_cc_check_counts(self):
        for component, _ in (pair for pair in parts("command") if pair[1].id == "cc-check"):
            self.assertLessEqual(set(component.languages), set(quality_check.LANGUAGES), component.id)

    def test_each_comment_gate_component_names_exactly_the_languages_comment_debt_checks_under_it(self):
        named = {component.id: set(component.languages) for component, part in parts("command") if part.id == "comment-debt"}
        checked = {}
        for language, row in comment_debt.LANGUAGES.items():
            checked.setdefault(row.component, set()).add(language)
        self.assertEqual(named, checked)

    def test_the_swift_and_rust_complexity_gates_list_their_lint_config_and_ci_step(self):
        for component_id, config in (("complexity-swift", ".swiftlint.yml"), ("complexity-rust", "clippy.toml")):
            component = next(c for c in MANIFEST.components if c.id == component_id)
            kinds = {(part.kind, part.id) for part in component.parts}
            self.assertIn(("config", config), kinds, component_id)
            self.assertTrue(any(kind == "ci_step" for kind, _ in kinds), component_id)

    def test_only_the_core_component_is_core(self):
        self.assertEqual([c.id for c in MANIFEST.components if c.core], ["core"])

    def test_the_core_is_ours_and_another_component_has_the_origin_most_of_its_parts_have(self):
        ours = ("ours", None)
        for component in MANIFEST.components:
            counts = Counter((o.type, o.name) for o in (origin_of(component, p) for p in component.parts))
            top_count = max(counts.values())
            leaders = {origin for origin, count in counts.items() if count == top_count}
            self.assertTrue(ours in leaders or len(leaders) == 1, component.id)
            expected = expected_origin(component, ours, leaders)
            self.assertEqual((component.origin.type, component.origin.name), expected, component.id)


class ComponentManifestAgreesWithTheUpstreamRecord(unittest.TestCase):
    def test_a_skill_has_upstream_files_exactly_when_the_manifest_says_it_comes_from_or_adapts_that_upstream(self):
        recorded = upstream_repos_by_skill()
        for component, part in parts("skill"):
            origin = origin_of(component, part)
            named = set(origin.adapts or ())
            if origin.type == "upstream":
                named.add(origin.name)
            self.assertEqual(recorded.get(part.id, set()), named, part.id)

    def test_an_upstream_skill_is_marked_changed_exactly_when_its_skill_file_is_adapted(self):
        for component, part in parts("skill"):
            origin = origin_of(component, part)
            if origin.type == "upstream":
                self.assertEqual(bool(origin.changed), skill_md_is_adapted(part.id), part.id)


class AdmissionsAgreeWithWhatShips(unittest.TestCase):
    def test_every_source_in_the_upstream_record_has_an_upstream_admission(self):
        upstreams = admissions_of("upstream")
        for source in SOURCES:
            self.assertIn(source.repo, upstreams)

    def test_every_upstream_admission_is_a_source_in_the_upstream_record(self):
        self.assertEqual(set(admissions_of("upstream")), {source.repo for source in SOURCES})

    def test_every_python_requirement_of_the_package_is_written_as_a_name_double_equals_and_a_version_and_nothing_else(self):
        for entry in requirement_entries(PYPROJECT):
            self.assertRegex(entry, EXACT_PIN, entry)
        self.assertEqual(sorted(f"{name}=={version}" for name, version in pyproject_requirements().items()),
                         sorted(set(requirement_entries(PYPROJECT))))

    def test_every_python_requirement_of_the_package_has_a_dependency_admission_naming_the_same_version_as_minimum_and_tested(self):
        dependencies = admissions_of("dependency")
        requirements = pyproject_requirements()
        self.assertEqual(sorted(requirements), sorted(dependencies))
        for name, version in requirements.items():
            self.assertEqual((dependencies[name].minimum_version, dependencies[name].tested_version), (version, version), name)

    def test_the_tests_workflow_installs_coverage_through_the_extra_and_never_by_name(self):
        installs = re.findall(r"(?m)^\s*- run: pip install (.*)$", TESTS_WORKFLOW)
        self.assertEqual(installs, ['-e ".[coverage]"'])

    def test_the_lizard_workflow_has_looked_at_a_release_no_older_than_the_one_pinned(self):
        seen = re.search(r'LAST_SEEN: "([\d.]+)"', LIZARD_WORKFLOW).group(1)
        self.assertGreaterEqual(version_tuple(seen), version_tuple(pyproject_requirements()["lizard"]))

    def test_every_test_only_tool_has_a_licence_and_no_part_installs_it(self):
        named = {origin_of(c, p).name for c, p in parts()}
        for name, admission in admissions_of("test-only").items():
            self.assertTrue(admission.licence, name)
            self.assertNotIn(name, named)


class ExactPinRule(unittest.TestCase):
    def pinned(self, *entries):
        return "dependencies = [" + ", ".join(f'"{entry}"' for entry in entries) + "]\n"

    def with_extras(self, **extras):
        lines = "".join(f'{name} = [{", ".join(entries)}]\n' for name, entries in extras.items())
        return self.pinned("radon==6.0.1") + "\n[project.optional-dependencies]\n" + lines

    def test_an_entry_with_no_version_is_not_an_exact_pin(self):
        self.assertEqual(exact_pins(self.pinned("pyyaml")), {})

    def test_a_spaced_or_ranged_entry_is_not_an_exact_pin(self):
        for entry in ("foo >= 1", "foo == 1.0", "foo>=1", "foo==1.0,<2", "foo~=1.0", "foo==1.*"):
            self.assertEqual(exact_pins(self.pinned(entry)), {}, entry)

    def test_an_entry_with_an_environment_marker_is_not_an_exact_pin(self):
        self.assertEqual(exact_pins(self.pinned("foo==1.0; python_version < '3.10'")), {})

    def test_a_single_quoted_entry_is_read_like_a_double_quoted_one(self):
        listed = "dependencies = ['radon==6.0.1', 'pyyaml', \"lizard==1.26.1\"]\n"
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "pyyaml", "lizard==1.26.1"])
        self.assertEqual(exact_pins(listed), {"radon": "6.0.1", "lizard": "1.26.1"})

    def test_an_entry_is_read_whole_so_one_bad_entry_among_good_ones_shows_in_the_entry_list(self):
        listed = self.pinned("radon==6.0.1", "pyyaml", "lizard==1.26.1")
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "pyyaml", "lizard==1.26.1"])
        self.assertEqual(exact_pins(listed), {"radon": "6.0.1", "lizard": "1.26.1"})


    def test_an_entry_of_an_extras_table_is_read_like_one_of_dependencies_quoted_either_way(self):
        listed = self.with_extras(coverage=['"coverage==7.10.7"', "'pyyaml'"], dev=['"coverage==7.10.7"'])
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "coverage==7.10.7", "pyyaml", "coverage==7.10.7"])
        self.assertEqual(exact_pins(listed), {"radon": "6.0.1", "coverage": "7.10.7"})

    def test_a_ranged_entry_of_an_extras_table_shows_in_the_entry_list_and_is_not_an_exact_pin(self):
        listed = self.with_extras(coverage=['"coverage>=7.10"'])
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "coverage>=7.10"])
        self.assertEqual(exact_pins(listed), {"radon": "6.0.1"})

    def test_a_ranged_entry_of_a_multi_line_extra_shows_in_the_entry_list_and_is_not_an_exact_pin(self):
        listed = self.pinned("radon==6.0.1") + '\n[project.optional-dependencies]\ndev = [\n    "coverage>=7",\n    \'pyyaml==6.0\',\n]\n'
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "coverage>=7", "pyyaml==6.0"])
        self.assertEqual(exact_pins(listed), {"radon": "6.0.1", "pyyaml": "6.0"})

    def test_a_multi_line_dependencies_array_is_read_entry_by_entry(self):
        listed = 'dependencies = [\n    "radon==6.0.1",  # counts Python\n    "lizard>=1",\n]\n'
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "lizard>=1"])

    def test_an_extra_the_reader_cannot_read_fails_loudly_naming_its_line(self):
        for extra in ("dev = coverage==7.10.7", 'dev = [coverage==7.10.7]', 'dev = ["coverage==7.10.7"'):
            with self.subTest(extra=extra):
                listed = self.pinned("radon==6.0.1") + "\n[project.optional-dependencies]\n" + extra + "\n"
                with self.assertRaises(ValueError) as raised:
                    requirement_entries(listed)
                self.assertIn("dev = ", str(raised.exception))

    def test_a_table_after_the_extras_table_is_not_read_as_extras(self):
        listed = self.with_extras(coverage=['"coverage==7.10.7"']) + '\n[project.scripts]\nqg = ["not-a-requirement"]\n'
        self.assertEqual(requirement_entries(listed), ["radon==6.0.1", "coverage==7.10.7"])


class ComponentManifestAgreesWithTheSkillsPage(unittest.TestCase):
    def test_the_skills_page_from_column_agrees_with_the_manifest_for_every_skill(self):
        from_column, _ = skills_page_from_column()
        expected = {part.id: expected_from_label(component, part) for component, part in parts("skill")}
        self.assertEqual(from_column, expected)

    def test_the_skills_page_lists_every_shipped_skill_once(self):
        _, names = skills_page_from_column()
        self.assertEqual(sorted(names), shipped_skills())


class HelperSkillsInTheCore(unittest.TestCase):
    def test_every_design_and_session_helper_is_core_except_wizard(self):
        by_id = {component.id: [part.id for part in component.parts] for component in MANIFEST.components}
        helpers = {"codebase-design", "improve-codebase-architecture", "domain-modeling", "handoff", "retro",
                   "triage", "writing-for-agents", "grill-me", "wait-what"}
        self.assertEqual(helpers - set(by_id["core"]), set())
        self.assertNotIn("design-helpers", by_id)
        self.assertEqual(by_id["session-helpers"], ["wizard"])


class ComponentExplainers(unittest.TestCase):
    def test_every_component_without_an_explainer_is_on_the_known_gap_list(self):
        missing = [c.id for c in MANIFEST.components if c.explainer is None and c.id not in EXPLAINER_GAPS]
        self.assertEqual(missing, [])

    def test_every_known_gap_names_a_component_that_still_has_no_explainer(self):
        explained = {c.id for c in MANIFEST.components if c.explainer is not None}
        self.assertEqual(EXPLAINER_GAPS & explained, set())
        self.assertLessEqual(EXPLAINER_GAPS, {c.id for c in MANIFEST.components})

    def test_every_explainer_a_component_names_is_a_file_in_the_package(self):
        for component in MANIFEST.components:
            if component.explainer is not None:
                self.assertTrue(MANIFEST.explainer_path(component).is_file(), component.id)


class ComponentManifestShips(unittest.TestCase):
    def test_the_manifest_is_listed_in_the_package_data(self):
        package_data = re.search(r"(?m)^quality_gates = \[(.*)\]$", PYPROJECT).group(1)
        self.assertIn('"components.json"', package_data)

    def test_every_explainer_a_component_names_matches_a_pattern_in_the_package_data(self):
        patterns = re.findall(r'"([^"]+)"', re.search(r"(?m)^quality_gates = \[(.*)\]$", PYPROJECT).group(1))
        for component in MANIFEST.components:
            if component.explainer is not None:
                self.assertTrue(any(fnmatch.fnmatch(component.explainer, pattern) for pattern in patterns), component.id)


if __name__ == "__main__":
    unittest.main()
