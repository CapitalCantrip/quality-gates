import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from doc_pages import FRONT_AND_PAGES, GATES, README, SETUP, SKILLS_PAGE, PAGES, RELEASING, text_of
from quality_gates import amendments, references, skills_sync
from test_readme_pages import broken_links

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "src/quality_gates/skills"
SETUP_STANDARDS = (SKILLS / "setup-standards/SKILL.md").read_text(encoding="utf-8")
CC_SWIFT = (SKILLS / "cc-swift/SKILL.md").read_text(encoding="utf-8")

NO_TEST_TARGET_PHRASES = (
    "no `.testTarget` in its `Package.swift`",
    "Report CRAP as **not done**",
    "reports no tests found",
    "add a test target with tests",
)
TEST_TARGET_COMMANDS = "In a SwiftPM package with a test target, run `swift test --enable-code-coverage`"
CI_WITH_TEST_TARGET = "A SwiftPM package with a test target also gets a CRAP step"
CI_WITHOUT_TEST_TARGET_PHRASES = (
    "A SwiftPM package with no test target gets no CRAP step",
    "report CRAP as **not done**, as step 3 says",
)
COMMENT_GATE_ON = "with any comment row chosen (`no-comments` for Python, or any `no-comments-<language>`)"
COMMENT_GATE_ONCE = "`comment-debt` once"
BASELINES_CAN_FINISH = "except a CRAP gate step 2 or 3 says to report as not done, which is reported not done with its reason"
CLOSURE_RULE = (
    "a new or changed closure (including a trailing closure or a nested `func`) "
    "that contains a branch has a test that runs it"
)
NESTED_FUNC_REASON = (
    "A nested `func`: the CRAP gate scores it on its own and fails an untested one with two or more branches. "
    "A small one (a single branch, CRAP 6) can still pass untested, which is why the rule asks for a test for it too."
)
EXPLAINER_LINE = "Ask me about any row, or run `qg explain <name>`."
MOVE_RULES_TRIGGER = "When step 3's output says `CODING_STANDARDS.md: created`"
MOVE_RULES_ADVICE = "move the rules only a review checks out of `CLAUDE.md` into `CODING_STANDARDS.md`"
EXPLAINER_RULES = ("run `qg explain <name>`, read the explainer", "Never write an explanation fresh")

PROVE_THE_HOOKS = (
    "4. The stage guard, the label guard and the no-background hook came with `qg-skills` in step 2. Prove they work: pipe "
    "`{\"tool_input\":{\"command\":\"git add -A\"}}` to `python3 .claude/hooks/stage_guard.py` and see exit code 2, "
    "then pipe `{\"tool_input\":{\"command\":\"true\",\"run_in_background\":true}}` to "
    "`python3 .claude/hooks/no_background.py` and see exit code 2. The second proves the script refuses; "
    "the agents run it only in a trusted project folder. "
    "Pipe `{\"tool_input\":{\"command\":\"gh pr edit 1 --add-label loosening\"}}` to "
    "`python3 .claude/hooks/label_guard.py` and see exit code 2."
)
HOOKS_DONE_WHEN = (
    "Done when a commit runs the fast gates, the stage guard blocks `git add -A`, the label guard blocks adding `loosening`, "
    "the no-background script refuses a background call, and the hook path is set for local and cloud sessions."
)
PIN = re.compile(r"quality-gates@v(\d+\.\d+\.\d+)")
INSTALL_COMMAND = '"quality-gates[coverage] @ git+'
PIN_HOMES = ("setup-standards/SKILL.md", "setup-standards/ci-typescript.md")
PYPROJECT_VERSION = re.compile(r'^version = "([^"]+)"', re.MULTILINE)


def flat(text):
    return " ".join(text.split())


def section(case, text, heading, next_heading):
    case.assertIn(heading, text, f"the skill has no heading {heading!r}")
    after_heading = text.split(heading, 1)[1]
    case.assertIn(next_heading, after_heading, f"no heading {next_heading!r} after {heading!r}")
    return flat(after_heading.split(next_heading, 1)[0])


SCAN_SKILLS = ("cc-python", "cc-swift", "cc-typescript", "crap")
KEY_RULE_SKILLS = ("cc-python", "cc-typescript", "crap")
SCOPE_SENTENCE = (
    "looks only at the [files in scope](references/files-in-scope.md), the files git would commit less the "
    "choice file's exclusions, and follows symlinked folders by the [symlink rule](references/symlinked-folders.md)."
)
REAL_PATH_REFERENCE = "](references/baseline-keys.md)"
PYPROJECT = ROOT / "pyproject.toml"
COVERAGE_EXTRA = re.compile(r'(?m)^coverage = \["coverage==([\d.]+)"\]$')
COVERAGE_PIN_MENTION = re.compile(r"coverage==([\w.]+)")
COVERAGE_INSTALL_LINES = ("uv pip install coverage==", ".venv/bin/pip install coverage==")
BARE_PIP3_INSTALL = "pip3 install"
ADR_DIR = ROOT / "docs/adr"
ADR_MENTION = re.compile(r"\bADR-\d{3}\b")
ADR_FILE = re.compile(r"ADR-\d{3}-[a-z]")
CITED_BY_NUMBER = re.compile(r"\b[Rr]ules? \d+")
QUOTED_NUMBER_EXAMPLES = {
    "agents/reviewer.md": '"rule 12"',
    "skills/standards/review-checks.md": '"rule 12"',
    "skills/to-tickets/SKILL.md": '"rules 2, 3 and 13"',
}
CITED_BY_DATE = re.compile(r"ADR-001's 20\d\d-\d\d-\d\d addendum")


def skill_text(name):
    return flat((SKILLS / name / "SKILL.md").read_text(encoding="utf-8"))


def hand_written_skill_files():
    return [path for path in SKILLS.rglob("*.md") if "references" not in path.relative_to(SKILLS).parts]


def paragraphs(path):
    return [flat(block) for block in path.read_text(encoding="utf-8").split("\n\n")]


def reference_links(path):
    found = [references.link_target(match.group(1)) for match in references.LINK.finditer(path.read_text(encoding="utf-8"))]
    return [target for target in found if target is not None]


class ScanSkillsLinkTheirRules(unittest.TestCase):
    def test_each_scan_skill_links_the_files_in_scope_and_symlink_rule_in_one_sentence(self):
        for name in SCAN_SKILLS:
            self.assertIn(SCOPE_SENTENCE, skill_text(name), name)

    def test_each_skill_that_gives_baseline_keys_links_the_real_path_key_rule(self):
        for name in KEY_RULE_SKILLS:
            self.assertIn(REAL_PATH_REFERENCE, skill_text(name), name)

    def test_no_shipped_skill_cites_an_adr_addendum_by_its_date(self):
        for path in SKILLS.glob("*/SKILL.md"):
            self.assertIsNone(CITED_BY_DATE.search(flat(path.read_text(encoding="utf-8"))), path.parent.name)

    def test_the_readme_and_its_pages_cite_no_adr_addendum_by_its_date(self):
        for path in FRONT_AND_PAGES:
            self.assertIsNone(CITED_BY_DATE.search(flat(text_of(path))), path.name)


class ShippedFilesCiteNoRuleByNumber(unittest.TestCase):
    def test_no_shipped_skill_or_agent_cites_a_coding_standards_rule_by_its_number_outside_a_quoted_example(self):
        shipped = list(SKILLS.rglob("*.md")) + list((SKILLS.parent / "agents").glob("*.md"))
        for path in shipped:
            text = flat(path.read_text(encoding="utf-8"))
            example = QUOTED_NUMBER_EXAMPLES.get(path.relative_to(SKILLS.parent).as_posix())
            if example:
                text = text.replace(example, "")
            self.assertIsNone(CITED_BY_NUMBER.search(text), path.name)


class TheCrapSkillInstallsThePinnedCoverage(unittest.TestCase):
    def pin(self):
        found = COVERAGE_EXTRA.search(PYPROJECT.read_text(encoding="utf-8"))
        self.assertIsNotNone(found, "pyproject.toml has no coverage extra with one exact pin")
        return found.group(1)

    def test_the_crap_skill_names_the_version_the_coverage_extra_pins(self):
        mentioned = COVERAGE_PIN_MENTION.findall(skill_text("crap"))
        self.assertTrue(mentioned, "the crap skill names no coverage==<version>")
        self.assertEqual(set(mentioned), {self.pin()})

    def test_the_crap_skill_gives_an_install_line_with_uv_and_one_without(self):
        for line in COVERAGE_INSTALL_LINES:
            self.assertIn(line, skill_text("crap"))

    def test_no_shipped_skill_tells_agents_to_run_a_bare_pip3_install(self):
        for path in SKILLS.rglob("*.md"):
            self.assertNotIn(BARE_PIP3_INSTALL, path.read_text(encoding="utf-8"), str(path.relative_to(SKILLS)))


class ReferenceFiles(unittest.TestCase):
    def test_every_shipped_reference_file_matches_its_tagged_adr_section(self):
        self.assertEqual(references.check(ADR_DIR, SKILLS), [])

    def test_every_tagged_rule_stands_alone_in_a_consumer_repo(self):
        rules, _ = references.read_rules(ADR_DIR)
        self.assertEqual([pointer for rule in rules.values() for pointer in references.outside_pointers(rule)], [])

    def test_every_adr_links_each_amendment_and_the_text_it_amends_both_ways(self):
        self.assertEqual([problem for path in sorted(ADR_DIR.glob("archive/ADR-*.md")) for problem in amendments.problems(path)], [])

    def test_no_shipped_skill_names_an_adr_file_by_path(self):
        for path in SKILLS.rglob("*.md"):
            self.assertIsNone(ADR_FILE.search(path.read_text(encoding="utf-8")), path.relative_to(SKILLS))

    def test_every_adr_mention_in_a_shipped_skill_links_the_reference_file_beside_it(self):
        for path in hand_written_skill_files():
            for paragraph in paragraphs(path):
                if ADR_MENTION.search(paragraph):
                    self.assertRegex(paragraph, references.LINK, f"{path.relative_to(SKILLS)}: {paragraph[:80]}")

    def test_after_qg_skills_every_skill_link_to_a_reference_file_resolves_in_a_consumer_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "CLAUDE.md").write_text("# Consumer\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stop:
                skills_sync.main(["--dest", str(repo / ".claude" / "skills")])
            self.assertEqual(stop.exception.code, 0)
            checked = 0
            for path in (repo / ".claude" / "skills").rglob("*.md"):
                for link in reference_links(path):
                    self.assertTrue((path.parent / link).is_file(), f"{path.relative_to(repo)} -> {link}")
                    checked += 1
        self.assertGreater(checked, 20)


PAGE_REFERENCE_LINK = re.compile(r"\]\(\.\./(src/quality_gates/skills/[a-z-]+/references/[a-z0-9-]+\.md)\)")
SHARED_RUN = 8


def word_runs(text):
    words = text.replace("`", "").replace("*", "").split()
    return {tuple(words[start:start + SHARED_RUN]) for start in range(len(words) - SHARED_RUN + 1)}


def readme_prose():
    paragraphs = []
    for path in FRONT_AND_PAGES:
        lines = text_of(path).splitlines()
        paragraphs += "\n".join(line for line in lines if not line.lstrip().startswith("|")).split("\n\n")
    return paragraphs


class ReadmeLinksRules(unittest.TestCase):
    def test_no_paragraph_of_the_readme_or_its_pages_repeats_eight_words_of_a_tagged_adr_rule(self):
        rules, problems = references.read_rules(ADR_DIR)
        self.assertEqual(problems, [])
        for paragraph in readme_prose():
            for name, rule in rules.items():
                shared = word_runs(paragraph) & word_runs(rule.text)
                self.assertFalse(shared, f"the README or a page repeats rule:{name}: {' '.join(sorted(shared)[0]) if shared else ''}")

    def test_every_gate_reference_page_link_to_a_reference_file_reaches_a_shipped_file(self):
        found = PAGE_REFERENCE_LINK.findall(text_of(GATES))
        self.assertGreaterEqual(len(found), 7)
        for link in found:
            self.assertTrue((ROOT / link).is_file(), link)

    def test_the_gate_reference_page_links_the_naming_rules_and_neither_the_readme_nor_its_four_pages_restate_them(self):
        self.assertIn("references/function-names.md)", text_of(GATES))
        for path in FRONT_AND_PAGES:
            for example in ("path::outer.inner", "path::K.Inner.deep", "path::(anonymous)#2"):
                self.assertNotIn(example, text_of(path), path.name)


STANDARDS = SKILLS / "standards"
INDEX_LINK = re.compile(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)")
INDEX_ITEM = re.compile(r"^- ", re.MULTILINE)
NEW_STANDARDS_PAGES = {
    "principles/fix-order.md": "when a function fails `cc-check` or `crap`",
    "review-checks.md": "when reviewing a change",
}
INDEX_SITUATIONS = [
    "Starting work", "Before a build", "During a build", "Reviewing", "Reporting", "Asking the builder", "Changing the standards",
]


def index_entries():
    index = (STANDARDS / "SKILL.md").read_text(encoding="utf-8")
    listed = {}
    for item in INDEX_ITEM.split(index)[1:]:
        entry = flat(item.split("\n\n", 1)[0])
        for link in INDEX_LINK.findall(entry):
            listed[link] = f"{listed.get(link, '')} {entry}".strip()
    return listed


class StandardsIndex(unittest.TestCase):
    def test_every_page_of_the_standards_skill_is_listed_in_its_index(self):
        pages = {page.relative_to(STANDARDS).as_posix() for page in STANDARDS.rglob("*.md")} - {"SKILL.md"}
        self.assertEqual(sorted(pages - set(index_entries())), [], "not linked from the standards index")

    def test_every_link_in_the_standards_index_reaches_a_file_and_a_heading(self):
        self.assertEqual(broken_links(STANDARDS / "SKILL.md"), [])

    def test_the_standards_index_is_grouped_by_situation(self):
        index = (STANDARDS / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^## (.+)$", index, re.MULTILINE), INDEX_SITUATIONS)

    def test_the_fix_order_and_review_checks_pages_are_listed_with_their_triggers(self):
        listed = index_entries()
        for page, trigger in NEW_STANDARDS_PAGES.items():
            self.assertTrue(page in listed, f"{page} is not linked from the standards index")
            self.assertIn(trigger, listed[page].lower())
            self.assertTrue((STANDARDS / page).read_text(encoding="utf-8").startswith("# "), page)


class SetupStandards(unittest.TestCase):
    def baselines(self):
        return section(self, SETUP_STANDARDS, "## 3. Baselines", "## 4. Hooks")

    def ci(self):
        return section(self, SETUP_STANDARDS, "## 5. CI", "## 6. The asking rule")

    def test_a_swiftpm_package_with_no_test_target_reports_crap_as_not_done_with_the_reason(self):
        for phrase in NO_TEST_TARGET_PHRASES:
            self.assertIn(phrase, self.baselines())

    def test_the_swiftpm_coverage_commands_are_scoped_to_a_package_with_a_test_target(self):
        self.assertIn(TEST_TARGET_COMMANDS, self.baselines())

    def test_the_ci_crap_step_is_scoped_to_a_swiftpm_package_with_a_test_target(self):
        self.assertIn(CI_WITH_TEST_TARGET, self.ci())
        for phrase in CI_WITHOUT_TEST_TARGET_PHRASES:
            self.assertIn(phrase, self.ci())

    def hooks(self):
        return section(self, SETUP_STANDARDS, "## 4. Hooks", "## 5. CI")

    def test_the_hook_and_ci_run_the_comment_gate_once_for_any_chosen_comment_row(self):
        for step in (self.hooks(), self.ci()):
            with self.subTest(step=step[:20]):
                self.assertIn(COMMENT_GATE_ON, step)
                self.assertIn(COMMENT_GATE_ONCE, step)
                self.assertNotIn("for Rust with `no-comments-rust` chosen", step)
                self.assertNotIn("With `no-comments-rust` chosen and no Python test file", step)

    def test_the_hooks_step_proves_the_stage_guard_the_label_guard_and_the_no_background_script_each_exit_2(self):
        self.assertIn(PROVE_THE_HOOKS, flat(self.hooks()))

    def test_the_hooks_step_is_done_only_when_the_no_background_script_refuses_a_background_call(self):
        self.assertIn(HOOKS_DONE_WHEN, flat(self.hooks()))

    def test_the_baselines_step_can_finish_with_crap_reported_not_done(self):
        self.assertIn(BASELINES_CAN_FINISH, self.baselines())

    def agent_docs_step(self):
        return section(self, SETUP_STANDARDS, "## 1. Agent docs and the glossary", "## 2. Languages and components")

    def test_the_setup_guide_tells_the_builder_to_move_review_only_rules_out_of_claude_md_when_the_file_is_created(self):
        step = self.agent_docs_step()
        self.assertIn(MOVE_RULES_TRIGGER, step)
        self.assertIn(MOVE_RULES_ADVICE, step)

    def test_the_move_advice_is_given_once_in_the_guide_and_only_on_the_run_that_creates_the_file(self):
        self.assertEqual(flat(SETUP_STANDARDS).count(MOVE_RULES_ADVICE), 1)
        self.assertEqual(flat(SETUP_STANDARDS).count(MOVE_RULES_TRIGGER), 1)

    def test_the_setup_guide_leaves_the_moving_to_the_builder(self):
        self.assertIn("Move none yourself", self.agent_docs_step())

    def test_the_setup_guide_has_the_agent_read_the_explainer_and_never_write_one(self):
        intro = section(self, SETUP_STANDARDS, "Keep a running list", "## 1. Agent docs and the glossary")
        for phrase in EXPLAINER_RULES:
            self.assertIn(phrase, intro)

    def test_the_setup_guide_puts_the_explainer_line_under_the_table_and_in_the_report(self):
        self.assertIn(EXPLAINER_LINE, section(self, SETUP_STANDARDS, "## 2. Languages and components", "## 3. Baselines"))
        self.assertIn(EXPLAINER_LINE, flat(SETUP_STANDARDS.split("## 7. Report", 1)[1]))


class ClosureReviewRule(unittest.TestCase):
    def test_the_closure_rule_sits_under_its_own_review_rule_heading_in_cc_swift(self):
        self.assertIn(CLOSURE_RULE, section(self, CC_SWIFT, "## Review rule", "## Dependencies"))

    def test_a_small_nested_func_the_gate_passes_untested_still_needs_a_test_in_the_review_rule(self):
        self.assertIn(NESTED_FUNC_REASON, section(self, CC_SWIFT, "## Review rule", "## Dependencies"))

    def test_the_closure_rule_appears_once_across_the_shipped_skills(self):
        occurrences = sum(flat(path.read_text(encoding="utf-8")).count(CLOSURE_RULE) for path in SKILLS.rglob("*.md"))
        self.assertEqual(occurrences, 1)

    def test_a_consumer_repo_gets_the_closure_rule_in_its_cc_swift_skill_after_a_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "skills"
            skills_sync.sync(dest)
            copied = flat((dest / "cc-swift" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn(CLOSURE_RULE, copied)


class VersionPin(unittest.TestCase):
    def pins(self):
        found = {}
        for path in SKILLS.rglob("*"):
            if path.is_file() and path.suffix == ".md":
                for version in PIN.findall(path.read_text(encoding="utf-8")):
                    found.setdefault(path.relative_to(SKILLS).as_posix(), []).append(version)
        return found

    def test_every_pin_in_the_shipped_skills_matches_the_version_in_pyproject(self):
        project = PYPROJECT_VERSION.search((ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)
        readme = PIN.findall(text_of(README))
        mismatched = {name: versions for name, versions in self.pins().items() if set(versions) != {project}}
        self.assertEqual((mismatched, set(readme)), ({}, {project}))

    def test_no_page_repeats_the_readme_install_line(self):
        for path in PAGES:
            self.assertEqual(PIN.findall(text_of(path)), [], path.name)
            self.assertNotIn(INSTALL_COMMAND, text_of(path), path.name)

    def test_only_setup_standards_carries_the_install_pin(self):
        self.assertEqual(sorted(self.pins()), sorted(PIN_HOMES))


GATE_SKILLS = ("crap", "cc-python", "cc-typescript", "cc-swift", "cc-rust")
FIX_ORDER_LINK = "](../standards/principles/fix-order.md)"
SPLIT_IN_ADVANCE = re.compile(
    r"before writing the main function body|plan the branching paths first|extract sub-functions|extract named|extract helper|extract private helper|extract functions along",
    re.IGNORECASE,
)
FIX_ORDER_STEPS = (
    "delete branches",
    "one rule, one home",
    "check input once",
    "write the missing test",
    "deletion test",
)
DODGE_SIGNS = ("`_handle_rest`", "`_step_two`", "one caller", "long argument list", "read in order")
TWO_ROUNDS = "two review rounds"
RETRO_AFTER_THE_PR = "`/retro` is the builder's to start after the pull request, never a step in the loop."
RETRO_USED_TO_BE_THE_CHECK = (
    "The check used to send the agent to `/retro` instead, which an agent cannot start; "
    "on one build the loop ran on after a retro until the builder stepped in, "
    "and two hard rounds in a row happen on most builds, so the questions are ones the agent answers from its own round reports."
)
RETRO_NAMES = ("/retro", "retro skill")
STOP_AND_REPORT_ENTRY = "*Stop and report when a loop runs on*"
GENERATED_RULE = "standards/references/principles-from-use.md"
RULE_BLOCK_END = "did not stop a loop before)."
NEXT_PRINCIPLE = re.compile(r" - \*[A-Z]")
PRINCIPLES_TAGS = ("<!-- rule:principles-from-use -->", "<!-- /rule:principles-from-use -->")
RULE_STEP_BACK_CHECK = (
    "When two review rounds in a row end with hard findings, a commit or not, the agent runs the step-back check in its round report: "
    "where each hard finding came from (the original change, a fix made in an earlier round, or a gap in the agreed spec); "
    "whether any paragraph, or in code any function, is being reworked for the second time; "
    "and whether a different approach would end it, such as going back to the agreed sentence, splitting off part of the change "
    "or asking the builder about the spec. "
    "When most hard findings came from earlier fixes or a spec gap, or a paragraph or function is being reworked again, "
    "the agent stops, leaves the pull request in draft (or the ticket paused) and asks the builder, recommending one of those approaches; "
    "otherwise it carries on without waiting. "
    "A commit does not reset that count, and the round-4 stop still applies. "
    "`/retro` is the builder's to start after the pull request, never a step in the loop."
)
RULE_TURNED_DOWN_RETRO_OPTIONS = (
    "asking the builder to run `/retro` at two hard rounds and waiting (unattended runs would stall on most builds); "
    "letting agents start `/retro` themselves (it costs usage mid-run and did not stop a loop before)."
)
TURNED_DOWN_RETRO_OPTIONS = 2
IN_EVERY_ROUND = "in every"
OLD_ROUND_3_TRIGGER = "round 3,"
HARD_FINDINGS_ONLY = "hard findings only"
ROUND_4 = "round 4"
STEP_BACK_CHECK = "step-back check"
REWORK_QUESTION = "Is any paragraph, or in code any function, being reworked for the second time?"
STEP_BACK_STOP = (
    "When most hard findings came from earlier fixes or a spec gap, or a paragraph or function is being reworked again, "
    "stop: leave the pull request in draft (or the ticket paused) and ask the builder, in the form *ask the builder* sets out, "
    "recommending one of those approaches."
)
CARRY_ON_OTHERWISE = "Otherwise carry on without waiting"
REPORT_HEADING = "**The report, for the hour stop, the round-4 stop and a step-back check that stops:**"
EACH_STOP_ASKS = (
    "After the hour stop, ask whether to continue. The round-4 stop and the step-back stop end with their own question, "
    "set out above. Every question takes the form *ask the builder* sets out."
)
NO_RESET_OF_THE_COUNT = "A commit does not reset the two-rounds count"
TWO_ROUNDS_HOMES = (
    "standards/principles/stop-and-report.md",
    GENERATED_RULE,
)


def principles_blocks():
    opened, closed = PRINCIPLES_TAGS
    page = (ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8")
    return {"the rule block": flat(page.split(opened, 1)[1].split(closed, 1)[0]), GENERATED_RULE: skill_page(GENERATED_RULE)}


def skill_page(name):
    return flat((SKILLS / name).read_text(encoding="utf-8"))


class FixOrder(unittest.TestCase):
    def test_no_shipped_skill_or_agent_tells_an_agent_to_extract_helpers_in_advance_or_as_the_first_fix(self):
        for path in (*SKILLS.rglob("*.md"), *AGENTS.rglob("*.md")):
            found = SPLIT_IN_ADVANCE.search(flat(path.read_text(encoding="utf-8")))
            self.assertIsNone(found, f"{path.relative_to(ROOT)}: {found and found.group(0)}")

    def test_each_gate_skill_points_at_the_fix_order_for_its_refactor_advice(self):
        for name in GATE_SKILLS:
            self.assertIn(FIX_ORDER_LINK, skill_text(name), name)

    def test_the_fix_order_gives_its_five_steps_in_order(self):
        page = skill_page("standards/principles/fix-order.md").lower()
        positions = [page.find(step) for step in FIX_ORDER_STEPS]
        self.assertNotIn(-1, positions, dict(zip(FIX_ORDER_STEPS, positions)))
        self.assertEqual(positions, sorted(positions))

    def test_the_fix_order_names_the_signs_of_a_split_made_to_pass_a_gate(self):
        page = skill_page("standards/principles/fix-order.md")
        for sign in DODGE_SIGNS:
            self.assertIn(sign, page)

    def test_the_fix_order_is_written_once_in_the_shipped_skills(self):
        holders = [
            path.relative_to(SKILLS).as_posix()
            for path in SKILLS.rglob("*.md")
            if "one rule, one home" in path.read_text(encoding="utf-8").lower()
        ]
        self.assertEqual(holders, ["standards/principles/fix-order.md"])

    def test_the_gate_skills_that_list_constraints_for_new_code_say_to_write_the_function_then_apply_the_fix_order(self):
        for name in ("cc-python", "cc-rust", "cc-swift"):
            constraints = skill_text(name).split("Architectural constraints", 1)[1]
            self.assertIn(f"Write the function, then apply the [fix order]{FIX_ORDER_LINK[1:]} if it fails the gate", constraints, name)

    def test_the_debt_payer_fixes_complexity_by_the_fix_order(self):
        steps = flat((AGENTS / "debt-payer.md").read_text(encoding="utf-8").split("## Steps", 1)[1].split("## Rules", 1)[0])
        complexity = steps.split("**complexity**", 1)[1].split("**coverage**", 1)[0]
        self.assertIn("*fix order*", complexity)
        self.assertIn("preserve every branch", complexity)

    def test_the_gate_skills_keep_their_advice_that_is_not_a_split(self):
        self.assertIn("replace long if/elif chains with dispatch dicts", skill_text("cc-python"))
        self.assertIn("lookup object", skill_text("cc-typescript"))
        self.assertIn("`switch` bodies", skill_text("cc-swift"))


class StopAndReportTriggers(unittest.TestCase):
    def test_the_principle_names_the_every_round_and_round_4_rule_and_the_step_back_check(self):
        text = skill_page("standards/principles/stop-and-report.md")
        self.assertIn(IN_EVERY_ROUND, text.lower())
        self.assertNotIn(OLD_ROUND_3_TRIGGER, text.lower())
        self.assertIn(HARD_FINDINGS_ONLY, text)
        self.assertIn(ROUND_4, text)
        self.assertIn(TWO_ROUNDS, text)
        self.assertIn(STEP_BACK_CHECK, text)

    def test_the_index_sends_an_agent_to_the_principle_after_an_hour_without_a_commit_and_in_every_review_round(self):
        entry = index_entries()["principles/stop-and-report.md"]
        self.assertIn("when an hour has passed without a commit", entry)
        self.assertIn("in every review round", entry)
        self.assertNotIn(OLD_ROUND_3_TRIGGER, entry.lower())

    def rule_text(self, home):
        page = skill_page(home)
        if home != GENERATED_RULE:
            return page.split("Turned down", 1)[0].replace(RETRO_AFTER_THE_PR, "")
        entry = page.split(STOP_AND_REPORT_ENTRY, 1)[1]
        entry = NEXT_PRINCIPLE.split(entry, 1)[0]
        self.assertTrue(entry.endswith(RULE_BLOCK_END), "the cut entry stops short of its last sentence")
        rule, turned_down = entry.split("**Turned down:**", 1)
        self.assertEqual(sum(turned_down.count(name) for name in RETRO_NAMES), TURNED_DOWN_RETRO_OPTIONS)
        self.assertEqual(rule.count(RETRO_USED_TO_BE_THE_CHECK), 1)
        return rule.replace(RETRO_USED_TO_BE_THE_CHECK, "").replace(RETRO_AFTER_THE_PR, "")

    def test_no_two_rounds_page_makes_retro_a_mid_run_trigger(self):
        for home in TWO_ROUNDS_HOMES:
            rule = self.rule_text(home)
            self.assertIn(TWO_ROUNDS, rule.lower(), home)
            for name in RETRO_NAMES:
                self.assertNotIn(name, rule, home)
        for home in ("standards/principles/stop-and-report.md", GENERATED_RULE):
            self.assertIn(RETRO_AFTER_THE_PR, skill_page(home), home)

    def test_the_principle_asks_the_builder_only_when_the_step_back_check_shows_a_loop(self):
        page = skill_page("standards/principles/stop-and-report.md")
        self.assertIn(STEP_BACK_STOP, page)
        self.assertIn(CARRY_ON_OTHERWISE, page)

    def test_the_step_back_check_asks_about_a_function_reworked_for_the_second_time_as_well_as_a_paragraph(self):
        self.assertIn(REWORK_QUESTION, skill_page("standards/principles/stop-and-report.md"))

    def test_the_step_back_stop_leaves_the_pull_request_in_draft_the_same_as_the_round_4_stop(self):
        page = skill_page("standards/principles/stop-and-report.md")
        draft = "leave the pull request in draft (or the ticket paused) and ask the builder"
        self.assertEqual(page.lower().count(draft), 2)

    def test_the_rule_block_and_its_shipped_copy_give_the_whole_step_back_check_the_round_4_stop_and_both_turned_down_retro_options(self):
        for home, block in principles_blocks().items():
            self.assertIn(RULE_STEP_BACK_CHECK, block, home)
            self.assertIn(RULE_TURNED_DOWN_RETRO_OPTIONS, block, home)

    def test_the_report_heading_names_the_three_stops_it_covers(self):
        self.assertIn(REPORT_HEADING, skill_page("standards/principles/stop-and-report.md"))

    def test_only_the_hour_stop_asks_whether_to_continue_and_the_other_two_stops_end_with_their_own_question(self):
        page = skill_page("standards/principles/stop-and-report.md")
        self.assertIn(EACH_STOP_ASKS, page)
        self.assertEqual(page.count("ask whether to continue"), 1)

    def test_both_implement_spec_copies_closing_comment_suggests_retro_past_two_review_rounds(self):
        for root in (ROOT / "src/quality_gates/skills", ROOT / ".claude/skills"):
            text = flat((root / "implement-spec/SKILL.md").read_text(encoding="utf-8"))
            bullet = text.split("**The cost of not preventing.**", 1)[1]
            self.assertIn("When the review rounds number more than two, the comment also suggests the builder run `/retro`.", bullet, root.as_posix())

    def test_no_shipped_skill_still_stops_after_three_re_checks_or_three_review_rounds(self):
        for path in (*SKILLS.rglob("*.md"), *AGENTS.rglob("*.md"), *ADR_DIR.glob("*.md")):
            text = flat(path.read_text(encoding="utf-8")).lower()
            self.assertNotIn("three review rounds", text, path.name)
            self.assertNotIn("after three re-checks that still report", text, path.name)

    def test_a_commit_does_not_reset_the_two_rounds_count(self):
        page = skill_page("standards/principles/stop-and-report.md")
        self.assertIn(NO_RESET_OF_THE_COUNT, page)

    def test_only_the_principle_and_the_generated_reference_state_the_two_rounds_rule(self):
        holders = sorted(
            path.relative_to(SKILLS).as_posix()
            for path in SKILLS.rglob("*.md")
            if TWO_ROUNDS in flat(path.read_text(encoding="utf-8")).lower()
        )
        self.assertEqual(holders, sorted(TWO_ROUNDS_HOMES))

    def test_encode_lessons_in_structure_keeps_the_same_correction_a_second_time(self):
        page = skill_page("standards/principles/encode-lessons-in-structure.md")
        self.assertIn("When the same correction arrives a second time", page)
        self.assertNotIn(TWO_ROUNDS, page)


AGENTS = ROOT / "src/quality_gates/agents"
REVIEW_CHECKS_PAGE = "`.claude/skills/standards/review-checks.md`"
REVIEW_CHECKS_NAME = "*review checks*"
WEAKENED_SHAPES = ("an exact value replaced by a type check", "an assertion removed", "a case dropped")
NO_WEAKENED_LINE = "no test got weaker"
NO_SPLIT_LINE = "no split to pass a gate"
REVIEW_CHECK_LINES = ("weakened tests", "gate-dodging splits", "reviewable principles", "the project's rules")
PRINCIPLES_CHECK = "The reviewable principles"
PROJECT_RULES_CHECK = "The project's rules"
REVIEW_CHECK_NAMES = ("A test got weaker", "Split to pass a gate", PRINCIPLES_CHECK, PROJECT_RULES_CHECK)
REVIEWABLE_PRINCIPLES = (
    "test-behaviour-not-implementation",
    "boundary-discipline",
    "subtract-before-you-add",
    "explain-the-number",
    "make-operations-idempotent",
    "minimise-reader-load",
)
FORMAT_SENTENCE = "each numbered, with its **Reason** and its **Source**"


def review_checks_checks():
    page = (STANDARDS / "review-checks.md").read_text(encoding="utf-8")
    return {flat(block.split("\n", 1)[0]): flat(block) for block in page.split("\n## ")[1:]}


def step_seven():
    text = (SKILLS / "implement-spec/SKILL.md").read_text(encoding="utf-8")
    return flat(text.split("\n7. ", 1)[1].split("\n8. ", 1)[0])


FINDING_KINDS = (
    "1. *Broken now.*",
    "2. *An update this branch missed.*",
    "3. *A disagreement with no clear right side.*",
    "4. *A stale doc unrelated to the branch.*",
    "5. *A minor error with no real effect.*",
)
REVIEW_ROUNDS_POINTER = "*Review rounds*"


def step_eight():
    return skill_text("implement-spec").split("8. **Re-check the fixes.**", 1)[1].split(" 9. ", 1)[0]


OLD_SORT_PHRASES = ("never counts as hard", "a nit is a judgement call", "a nit is", "made true")


def glossary_review_entries():
    glossary = flat((ROOT / "GLOSSARY.md").read_text(encoding="utf-8"))
    hard = glossary.split("**Hard finding**:", 1)[1].split("**Judgement call**:", 1)[0]
    judgement = glossary.split("**Judgement call**:", 1)[1].split("**Implementer**:", 1)[0]
    return {"hard": hard, "judgement": judgement}


def changelog_312_entry():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    return flat(next(line for line in changelog.splitlines() if "(#312).**" in line))


def sort_rule_copies():
    entries = glossary_review_entries()
    return {
        "glossary hard finding": entries["hard"],
        "glossary judgement call": entries["judgement"],
        "reviewer description": agent_page("reviewer.md").split("description: ", 1)[1].split(" tools: ", 1)[0],
        "reviewer step 6": agent_steps("reviewer.md")[5],
        "reviewer report": agent_report("reviewer.md"),
        "step 8": step_eight(),
        "changelog #312": changelog_312_entry(),
    }


def shipped_review_texts():
    texts = {path.relative_to(ROOT).as_posix(): flat(path.read_text(encoding="utf-8")) for path in (*SKILLS.rglob("*.md"), *AGENTS.rglob("*.md"))}
    texts["GLOSSARY.md"] = flat((ROOT / "GLOSSARY.md").read_text(encoding="utf-8"))
    texts["docs/adapted/implement-spec.md"] = flat((ROOT / "docs/adapted/implement-spec.md").read_text(encoding="utf-8"))
    texts["changelog #312"] = changelog_312_entry()
    return texts


def review_rounds_rule():
    text = skill_text("implement-spec")
    return text.split("- **Review rounds.** ", 1)[1].split(" - **Fix briefs.**", 1)[0]


KIND_1_ITEMS = (
    "Code that does the wrong thing with a real effect",
    "a failing test or gate",
    "a test that got weaker",
    "an unmet acceptance criterion",
    "a broken repo rule",
    "a threshold or gate-scope change beyond the brief",
    "code in a module the map does not name or in the wrong mapped module",
    "a doc edit a fix made outside the **Fix briefs** doc scope",
    "a skill, agent, `CODING_STANDARDS.md` or GLOSSARY sentence the branch adds or changes with no `file:line` behind it",
    "a CHANGELOG, README or compendium sentence the branch adds or changes that is wrong, or has no `file:line` behind it",
)
KIND_5_ITEMS = (
    "a naming, wording, style or design point",
    "a code smell",
    "a split made only to pass a gate",
)
JUDGEMENT_CALL_FIX_PERMISSIONS = (
    "may fix a judgement call",
    "fix or file each judgement call",
    "when one may be fixed",
    "unless it is a wording fix",
    "except a wording fix",
    "bar a one-sentence wording fix",
    "fix all issues",
)


def kind_text(number):
    rule = review_rounds_rule()
    start = FINDING_KINDS[number - 1]
    end = FINDING_KINDS[number] if number < len(FINDING_KINDS) else "A **hard finding** is"
    return rule.split(start, 1)[1].split(end, 1)[0]


class ReviewRoundsRule(unittest.TestCase):
    def test_the_review_rounds_bullet_sorts_every_finding_into_five_kinds_by_its_effect(self):
        rule = review_rounds_rule()
        for kind in FINDING_KINDS:
            self.assertIn(kind, rule)
        self.assertIn("A finding's effect decides what happens to it", rule)

    def test_kinds_1_and_2_are_hard_findings_kind_3_waits_on_the_builder_and_kinds_4_and_5_are_judgement_calls(self):
        rule = review_rounds_rule()
        self.assertIn("A **hard finding** is kind 1 or 2", rule)
        self.assertIn("a kind 3 finding blocks only while the builder's answer is awaited", rule)
        self.assertIn("kinds 4 and 5 are **judgement calls**", rule)
        self.assertIn("in every round, rounds 1 and 2 included", rule)

    def test_in_every_round_a_fix_round_fixes_hard_findings_only_and_files_each_judgement_call(self):
        rule = review_rounds_rule()
        self.assertIn("In every round, a fix round fixes hard findings only", rule)
        self.assertIn("file each judgement call as an issue", rule)
        self.assertIn("a fix round never fixes one", rule)

    def test_no_shipped_text_lets_a_fix_round_fix_a_kind_4_or_5_finding(self):
        texts = shipped_review_texts()
        texts["docs/adr/how-standards-are-made.md"] = flat((ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8"))
        for name, text in texts.items():
            for permission in JUDGEMENT_CALL_FIX_PERMISSIONS:
                self.assertNotIn(permission, text.lower(), name)

    def test_kind_1_names_each_way_a_finding_is_broken_now(self):
        kind_1 = kind_text(1)
        for item in KIND_1_ITEMS:
            self.assertIn(item, kind_1)

    def test_kind_1_counts_a_changelog_readme_or_compendium_sentence_only_when_it_is_wrong_about_one_of_four_things(self):
        kind_1 = kind_text(1)
        self.assertIn(
            "or a CHANGELOG, README or compendium sentence the branch adds or changes that is wrong, or has no `file:line` behind it, "
            "about an exit code, whether files get written, message text a script may match, or the steps on bumping the pin.",
            kind_1,
        )
        self.assertNotIn("a current-policy sentence the branch adds or changes with no `file:line` behind it", kind_1)
        self.assertIn("A doc line the branch did not touch is never kind 1 for being stale.", kind_1)

    def test_kind_1_takes_a_skill_agent_standards_or_glossary_sentence_the_branch_adds_or_changes_with_no_file_line_behind_it(self):
        kind_1 = flat(kind_text(1))
        self.assertIn(
            "a skill, agent, `CODING_STANDARDS.md` or GLOSSARY sentence the branch adds or changes with no `file:line` behind it, "
            "or a CHANGELOG, README or compendium sentence the branch adds or changes that is wrong",
            kind_1,
        )

    def test_kind_2_counts_a_changelog_readme_or_compendium_sentence_only_when_wrong_in_kind_1s_four_ways_and_stale_skill_text_whatever_it_says(self):
        self.assertIn(
            "A CHANGELOG, README or compendium sentence counts here only when it is wrong in one of kind 1's four ways; "
            "a skill, agent, `CODING_STANDARDS.md` or GLOSSARY sentence that still states the old rule counts whatever it says.",
            kind_text(2),
        )

    def test_kind_5_takes_any_other_wrong_or_imprecise_changelog_readme_or_compendium_sentence(self):
        self.assertIn(
            "a naming, wording, style or design point, or any other wrong or imprecise CHANGELOG, README or compendium sentence, a code smell",
            kind_text(5),
        )

    def test_review_rounds_tells_the_builder_in_one_line_what_each_wording_finding_would_mislead_before_its_closing_pointer(self):
        self.assertTrue(review_rounds_rule().endswith(
            "and the per-PR pause after three. For each wording finding, tell the builder in one line what it would mislead and whether it blocks or is filed. "
            + STEP_BACK_POINTER
        ))

    def test_the_fix_briefs_bullet_ends_by_letting_the_fixer_change_the_changelog_only_when_a_consumer_sees_or_does_something_different(self):
        text = skill_text("implement-spec")
        fix_briefs = text.split("- **Fix briefs.** ", 1)[1].split(" - **Hard failures.**", 1)[0]
        self.assertTrue(fix_briefs.endswith("A CHANGELOG line joins the doc scope only when a fix changes what a consumer sees or does."))

    def test_the_reviewer_makes_a_sentence_with_no_such_line_hard_only_for_skill_agent_standards_glossary_or_the_four_things(self):
        step_6 = agent_steps("reviewer.md")[5]
        self.assertIn(
            "a sentence with no such line is a **hard** finding when it is a skill, agent, `CODING_STANDARDS.md` or GLOSSARY sentence, "
            "or is about one of the four things kind 1 of *Review rounds* names; any other is kind 5.",
            step_6,
        )
        self.assertNotIn("a sentence with no such line is a **hard** finding.", step_6)

    def test_the_reviewers_line_naming_duty_covers_skill_agent_standards_glossary_changelog_readme_and_current_policy_sentences(self):
        step_6 = flat(agent_steps("reviewer.md")[5])
        self.assertIn(
            "For every sentence the diff adds or changes in a skill, agent, `CODING_STANDARDS.md` or GLOSSARY file, a CHANGELOG, a README (as *Review rounds* defines it) or a current-policy doc, name the `file:line` that makes it true;",
            step_6,
        )
        self.assertNotIn("in a current-policy doc, name the `file:line`", step_6)

    def test_coding_standards_rule_1_says_an_entry_names_old_behaviour_only_inside_a_step_that_needs_it(self):
        rule_1 = flat((ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8").split("\n1. ", 1)[1].split("\n11. ", 1)[0])
        self.assertIn(
            "An entry says what a consumer sees now and what to do on bumping the pin. "
            "It names old behaviour only inside a step that needs it: old message text a script may match, or a leftover to move or delete.",
            rule_1,
        )

    def test_coding_standards_rule_12_says_a_missing_line_blocks_review_only_as_kind_1_says(self):
        rule_12 = flat((ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8").split("\n12. ", 1)[1].split("\n13. ", 1)[0])
        self.assertIn("A missing line blocks review only as kind 1 of `/implement-spec` *Review rounds* says.", rule_12)
        self.assertIn("names, in the report, the code line or test that makes it true.", rule_12)

    def test_the_review_rules_say_readme_covers_the_docs_pages_it_links(self):
        rule_12 = flat((ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8").split("\n12. ", 1)[1].split("\n13. ", 1)[0])
        named = rule_12.split("In rules 12 and 13, README means ", 1)[1].split(". Reason", 1)[0]
        self.assertEqual(re.findall(r"`([^`]+)`", named), [path.relative_to(ROOT).as_posix() for path in FRONT_AND_PAGES])
        self.assertIn(
            "In these kinds, README means the project's README and the docs pages in the repo it links, compendium pages and ADRs aside. "
            "Sort each finding the reviews report into one of five kinds:",
            flat(skill_text("implement-spec")),
        )

    def test_coding_standards_rule_10_binds_its_tests_to_every_gate_and_every_baseline_a_gate_writes(self):
        rule_10 = flat((ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8").split("\n10. ", 1)[1].split("\n12. ", 1)[0])
        self.assertIn(
            "The rules hold, and its tests run them, for every gate and every baseline a gate writes, a merged sibling's included:",
            rule_10,
        )

    def test_the_compendium_and_its_shipped_copy_block_a_changelog_readme_or_compendium_sentence_only_when_wrong_about_one_of_four_things(self):
        new = (
            "a changelog, readme or compendium sentence the branch adds or changes blocks only when it is wrong about an exit code, "
            "whether files get written, message text a script may match or the pin steps, while skill, agent, standards and glossary text "
            "that still states an old rule blocks as a missed update, and a skill, agent, standards or glossary sentence the branch adds or changes "
            "with no `file:line` behind it blocks as broken now"
        )
        old = "a doc sentence is broken now for want of a `file:line` only when the branch adds or changes it"
        for path in (ADR_DIR / "how-standards-are-made.md", SKILLS / "standards/references/principles-from-use.md"):
            page = flat(path.read_text(encoding="utf-8"))
            self.assertIn(new, page, path.name)
            self.assertNotIn(old, page, path.name)

    def test_the_compendium_gives_why_and_turned_down_for_the_wording_rule_with_no_issue_numbers(self):
        page = flat((ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8"))
        block = page.split("<!-- rule:principles-from-use -->", 1)[1].split("<!-- /rule:principles-from-use -->", 1)[0]
        self.assertIn("One build's rounds 3 and 4 went on one changelog paragraph no consumer would act on differently.", block)
        self.assertIn("blocking on every wording error (spends rounds on prose); letting skill and agent text through too (agents would run on a stale rule);", block)
        self.assertIn("A newly added skill sentence that no code made true had no kind to block it.", block)
        self.assertNotIn("#", block)

    def test_a_disagreement_waits_on_the_builder_only_when_it_changes_the_branch_and_is_fixed_or_filed_as_the_builder_answers(self):
        new = "waits on the builder only when it changes the branch, and is fixed or filed as the builder answers"
        old = "and is fixed once answered"
        for path in (ADR_DIR / "how-standards-are-made.md", SKILLS / "standards/references/principles-from-use.md"):
            page = flat(path.read_text(encoding="utf-8"))
            self.assertIn(new, page, path.name)
            self.assertNotIn(old, page, path.name)

    def test_the_compendium_gives_why_and_turned_down_for_the_whole_round_revert_with_no_issue_numbers(self):
        page = flat((ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8"))
        block = page.split("<!-- rule:principles-from-use -->", 1)[1].split("<!-- /rule:principles-from-use -->", 1)[0]
        self.assertIn("On one build a whole-round revert would have undone three good fixes along with the one that caused the regression.", block)
        self.assertIn("reverting the whole fix round (it undoes good fixes with the bad one);", block)

    def test_a_weakened_test_is_broken_now(self):
        self.assertIn("a test that got weaker (the `standards` skill's *review checks* page, *A test got weaker*)", kind_text(1))

    def test_splits_to_pass_a_gate_smells_and_design_points_are_kind_5(self):
        kind_5 = kind_text(5)
        for item in KIND_5_ITEMS:
            self.assertIn(item, kind_5)
        self.assertNotIn("shape-check finding", kind_5)

    def test_every_shape_check_finding_during_a_build_is_drift_fixed_before_the_frontier_resumes(self):
        text = skill_text("implement-spec")
        shape_checks = text.split("- **Shape checks.**", 1)[1].split("- **Review placement.**", 1)[0]
        self.assertIn("Shape checks of the integration branch are not review rounds: every finding one reports is drift, fixed under **Shape checks**.", review_rounds_rule())
        self.assertIn("Resume the frontier only when a shape check reports no drift.", shape_checks)
        self.assertIn("report in under 200 words in place of *Report*: every finding a shape check reports is drift, each with `file:line` and no kind.", agent_steps("reviewer.md")[3])
        self.assertIn("In a review round, code in a module the map does not name, or in the wrong mapped module, is **hard** and the rest are judgement calls.", agent_steps("reviewer.md")[3])
        page = flat((ADR_DIR / "shaping-a-build.md").read_text(encoding="utf-8"))
        self.assertIn("Every finding a shape check of the integration branch reports is drift, the module findings and the rest alike; the five kinds of review findings sort review rounds only.", page)
        self.assertIn("filing non-module shape findings of the integration branch as kind 5 during a build", page)
        self.assertNotIn("shape-check finding", glossary_review_entries()["judgement"])

    def test_the_compendium_files_only_a_stale_doc_unrelated_to_the_branch_and_blocks_an_update_the_branch_missed(self):
        principle = flat((ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8")).split("*Stop and report when a loop runs on*", 1)[1]
        self.assertIn("something broken now or an update the branch missed is a hard finding", principle)
        self.assertIn("anything else, a stale doc unrelated to the branch included, is filed", principle)
        self.assertNotIn("the branch did not touch", principle)

    def test_an_answered_kind_3_that_changes_the_branch_becomes_kind_2_and_is_fixed_in_any_round(self):
        self.assertIn(
            "Once the builder answers a kind 3 whose choice changes the branch, it becomes kind 2: fix it in the branch to match the answer, in any round.",
            kind_text(3),
        )

    def test_a_regression_reverts_only_the_fix_commits_that_brought_it_files_the_regression_and_sends_the_chased_finding_to_the_next_round(self):
        step_8 = step_eight()
        self.assertIn(
            "When it reports a regression the fixes brought in, revert only the fix commits that brought it, file the regression as an issue, and send the hard finding they chased to the next round, where it blocks like any other.",
            step_8,
        )
        self.assertNotIn("revert that fix round", skill_text("implement-spec"))
        self.assertNotIn("file an issue for the finding it chased", step_8)
        self.assertNotIn("file an issue for the finding they chased", step_8)
        self.assertNotIn("and treat the re-check as clean. When that finding is a kind 3", step_8)

    def test_a_regression_from_the_fix_for_an_answered_kind_3_goes_to_the_builder_to_fix_now_or_revert_and_the_chased_finding_goes_to_the_next_round_either_way(self):
        self.assertIn(
            "When that finding is a kind 3 the builder answered, ask the builder instead whether to fix the regression in the branch now or revert those commits; on \"now\", fix it as a blocking finding below, and either way the chased finding goes to the next round.",
            step_eight(),
        )
        self.assertNotIn("revert those commits and file the finding as above", step_eight())

    def test_the_glossary_says_review_rounds_alone_sorts_the_findings_and_says_when_a_hard_finding_may_be_filed(self):
        hard = glossary_review_entries()["hard"]
        self.assertIn("sorts every finding into five kinds and says when a hard finding may be filed instead.", hard)
        self.assertNotIn("it and step 8 say", hard)

    def test_a_revert_that_conflicts_with_a_later_fix_commit_reverts_both_files_the_one_regression_and_sends_both_chased_findings_to_the_next_round(self):
        self.assertIn(
            "When reverting a fix commit conflicts with a later one, revert both, file the regression and send both chased findings to the next round.",
            step_eight(),
        )
        self.assertNotIn("file both regressions", step_eight())
        self.assertNotIn("revert both and file both findings", step_eight())

    def test_each_step_8_re_check_is_given_every_finding_still_open_the_chased_findings_carried_over_included(self):
        step_8 = step_eight()
        self.assertIn(
            "the range `<fix base>..<integration branch tip>`, and every finding still open, the chased findings carried over from an earlier round included.",
            step_8,
        )
        self.assertNotIn("and every finding from step 7", step_8)

    def test_step_9_marks_the_draft_pr_ready_only_when_the_latest_re_check_is_clean_and_no_finding_is_open(self):
        text = skill_text("implement-spec")
        step_9 = text.split(" 9. ", 1)[1].split(" 10. ", 1)[0]
        self.assertIn(
            "Once the latest re-check comes back clean and no finding is open, mark the draft PR ready for review, if one exists.",
            step_9,
        )
        self.assertNotIn("Once a re-check comes back clean, mark the draft PR ready", text)

    def test_the_per_pr_re_checks_follow_step_8s_rules_including_its_revert_of_a_regression_with_no_difference_claimed(self):
        text = skill_text("implement-spec")
        re_checks = text.split("- **Re-checks.**", 1)[1].split("- **Merge.**", 1)[0]
        self.assertIn("Rounds after the first are re-checks under step 8's rules, its revert of a regression included (see **Agents**);", re_checks)
        self.assertNotIn("with one difference", re_checks)
        self.assertNotIn("the fix commits that brought a regression are reverted (see **Agents**) and the regression is filed as an issue", re_checks)
        self.assertNotIn("and the hard finding the fix chased goes to a new round", re_checks)
        self.assertNotIn("and the finding they chased is filed as an issue", re_checks)
        self.assertNotIn("a regression the fixes brought in is reverted (see **Agents**) and filed as an issue", text)

    def test_agents_reverts_the_fix_commits_that_brought_a_regression_on_a_new_fix_branch_or_on_the_ticket_branch(self):
        text = skill_text("implement-spec")
        agents = text.split("- **Agents.**", 1)[1].split("A per-PR round fixer", 1)[0]
        self.assertIn(
            "To revert a regression, revert the fix commits that brought it (`git revert <commit>…`) on a new fix branch cut from the integration branch tip, merged by step 5; for a per-PR round, revert those fix commits on the ticket branch",
            agents,
        )
        self.assertIn("never the merge of the base's tip", agents)
        for old in ("To revert a fix round", "git revert -m 1", "git rev-list --no-merges --first-parent <fix base>..HEAD"):
            self.assertNotIn(old, text)

    def test_the_kind_3_question_weighs_fixing_in_the_branch_against_filing_for_after_the_merge(self):
        self.assertIn(
            "ask the builder now (`standards` skill, *ask the builder*) and wait. The question weighs fixing in the branch against filing for after the merge, so one answer settles both.",
            kind_text(3),
        )

    def test_after_round_4_with_a_hard_finding_open_the_run_asks_the_builder_to_merge_with_findings_filed_or_keep_going(self):
        rule = review_rounds_rule()
        self.assertIn("After round 4, when a hard finding is still open", rule)
        self.assertIn("*ask the builder*", rule)
        self.assertIn("whether to merge with the remaining findings filed and listed in the PR body, or to keep going", rule)

    def test_the_builder_question_gives_what_the_open_findings_risk_and_a_recommendation(self):
        self.assertIn("Give what the open findings risk and a recommendation", review_rounds_rule())

    def test_step_8_and_the_per_pr_rounds_and_re_checks_point_to_the_one_rule(self):
        text = skill_text("implement-spec")
        step_8 = text.split("8. **Re-check the fixes.**", 1)[1].split(" 9. ", 1)[0]
        placement = text.split("- **Review placement.**", 1)[1].split("- **Review rounds.**", 1)[0]
        self.assertIn("**Review rounds**", step_8)
        for part, next_part in (("- **Rounds.**", "- **Re-checks.**"), ("- **Re-checks.**", "- **Merge.**"), ("- **Merge.**", "- **Review rounds.**")):
            self.assertIn("**Review rounds**", text.split(part, 1)[1].split(next_part, 1)[0], part)

    def test_the_glossary_the_reviewer_step_8_and_the_changelog_point_to_the_review_rounds_bullet_and_restate_no_old_sort(self):
        for name, text in sort_rule_copies().items():
            self.assertIn(REVIEW_ROUNDS_POINTER, text, name)
            for old in OLD_SORT_PHRASES:
                self.assertNotIn(old, text, name)

    def test_the_glossary_defines_a_hard_finding_and_a_judgement_call_by_whether_they_block(self):
        entries = glossary_review_entries()
        self.assertIn("A review finding that blocks the merge: something broken now, or an update the branch missed.", entries["hard"])
        self.assertIn("A review finding that does not block the merge: a stale doc unrelated to the branch, or a minor error with no real effect.", entries["judgement"])

    def test_no_shipped_text_maps_a_code_review_label_straight_to_a_verdict(self):
        label_verdict = re.compile(
            r"\b(an? )?(nit|nits|important|pre-existing)( findings?)? (is|are|counts?|never|blocks?|goes)\b|\bonly nits\b|\bis a nit\b|whatever label",
            re.IGNORECASE,
        )
        for name, text in shipped_review_texts().items():
            self.assertIsNone(label_verdict.search(text), name)

    def test_the_per_pr_merge_step_allows_the_builders_merge_after_round_4_with_each_remaining_finding_filed_and_listed(self):
        text = skill_text("implement-spec")
        merge = text.split("- **Merge.**", 1)[1].split("- **Review rounds.**", 1)[0]
        self.assertIn("or when the builder, asked after round 4 under **Review rounds**, says merge", merge)
        self.assertIn("each remaining finding filed and listed in the PR body", merge)

    def test_in_every_round_a_round_with_no_blocking_finding_is_clean_once_each_of_its_findings_is_filed(self):
        rule = review_rounds_rule()
        self.assertIn("A round with no blocking finding is clean once each of its findings is filed.", rule)
        self.assertNotIn("From round 3, a round whose findings are all judgement calls is clean", rule)

    def test_a_round_in_which_a_wording_fix_was_made_is_not_clean_until_it_is_re_checked(self):
        self.assertNotIn("for that wording fix, made", review_rounds_rule())

    def test_step_8_files_a_re_check_with_no_blocking_finding_by_review_rounds_and_treats_it_as_clean(self):
        step_8 = step_eight()
        self.assertIn(
            "When no finding it reports blocks under **Review rounds** below (a judgement call, or a kind 3 finding filed for after the merge), file them, the nits as one issue, and treat the re-check as clean.",
            step_8,
        )
        self.assertIn("Done when a re-check reports no blocking finding.", step_8)
        for old in ("every finding it reports is a nit", "only nits", "From round 3, **Review rounds** below overrides"):
            self.assertNotIn(old, step_8)

    def test_neither_the_code_review_label_nor_where_a_finding_sits_decides_its_kind(self):
        rule = review_rounds_rule()
        self.assertIn(
            "neither the label `code-review` gave it (important, nit or pre-existing) nor where in the code or docs it sits decides",
            rule,
        )
        self.assertNotIn("**hard** labels", rule)

    def test_a_disagreement_with_no_clear_right_side_goes_to_the_builder_now_only_when_it_changes_this_branch(self):
        rule = review_rounds_rule()
        self.assertIn("a fix round picks no side", rule)
        self.assertIn(
            "When the choice changes what this branch's code or rules do, ask the builder now (`standards` skill, *ask the builder*) and wait. The question weighs fixing in the branch against filing for after the merge, so one answer settles both. Otherwise file it as an issue",
            rule,
        )

    def test_a_stale_doc_unrelated_to_the_branch_is_filed_and_does_not_block(self):
        kind_4 = review_rounds_rule().split("4. *A stale doc unrelated to the branch.*", 1)[1].split("5. ", 1)[0]
        self.assertIn("File it as an issue; it does not block.", kind_4)

    def test_an_update_the_branch_missed_is_fixed_to_match_the_branch_without_asking_the_builder(self):
        kind_2 = review_rounds_rule().split("2. *An update this branch missed.*", 1)[1].split("3. ", 1)[0]
        self.assertIn("fix it in the branch to match what the branch set, with no question to the builder", kind_2)

    def test_the_sort_rule_has_no_blanket_answer_for_a_code_review_label(self):
        rule = review_rounds_rule()
        for blanket in ("in code the branch did not change", "a nit is a judgement call", "an important finding is sorted by"):
            self.assertNotIn(blanket, rule)

    def test_the_per_pr_rounds_re_checks_and_merge_count_blocking_findings_as_review_rounds_sorts_them(self):
        text = skill_text("implement-spec")
        rounds = text.split("- **Rounds.**", 1)[1].split("- **Re-checks.**", 1)[0]
        re_checks = text.split("- **Re-checks.**", 1)[1].split("- **Merge.**", 1)[0]
        merge = text.split("- **Merge.**", 1)[1].split("- **Review rounds.**", 1)[0]
        self.assertIn("Settle each blocking finding as **Review rounds** sorts it", rounds)
        self.assertIn("As in step 8, a round with no blocking finding under **Review rounds** is clean once its findings are filed.", re_checks)
        self.assertIn("only when the latest round reports no blocking finding under **Review rounds** and none is open", merge)
        self.assertNotIn("A round that reports only judgement calls is clean", re_checks)

    def test_the_per_pr_rounds_file_each_judgement_call_in_every_round_not_only_from_round_3(self):
        rounds = skill_text("implement-spec").split("- **Rounds.**", 1)[1].split("- **Re-checks.**", 1)[0]
        self.assertIn("File each judgement call as an issue, as **Review rounds** says.", rounds)
        self.assertNotIn("from round 3, **Review rounds** applies", rounds)

    def test_a_finding_filed_in_one_round_counts_as_settled_in_the_next_rounds_earlier_findings_check(self):
        sentence = "A finding filed as an issue counts as settled in the next round's earlier-findings check."
        self.assertIn(sentence, skill_text("implement-spec").split("- **Re-checks.**", 1)[1].split("- **Merge.**", 1)[0])
        self.assertIn("fixed, or filed where *Review rounds*", agent_steps("reviewer.md")[6])

    def test_on_a_keep_going_answer_the_open_hard_findings_are_fixed_before_the_next_round(self):
        self.assertIn(
            "When the builder says keep going, fix each open hard finding, a regression's chased finding included, run one more round",
            review_rounds_rule(),
        )

    def test_the_re_checks_rule_names_no_difference_from_step_8_and_sends_a_chased_finding_to_the_next_round_after_a_keep_going_answer(self):
        text = skill_text("implement-spec")
        re_checks = text.split("- **Re-checks.**", 1)[1].split("- **Merge.**", 1)[0]
        self.assertNotIn("with one difference:", re_checks)
        self.assertNotIn("two differences", re_checks)
        self.assertNotIn("unless round 4 has run", re_checks)
        self.assertIn("after round 4 a regression's chased finding counts as open, and on a keep-going answer the next round fixes it", re_checks)


def shape_check_when():
    page = skill_page("implement-spec/references/shaping-a-build.md")
    return flat(page.split("- **When:** ", 1)[1].split(" - **What the `reviewer` compares:**", 1)[0])


class ShapeCheckCadence(unittest.TestCase):
    def test_a_shape_check_runs_after_the_skeleton_merges_and_after_every_four_merged_tickets_in_any_run(self):
        when = shape_check_when()
        self.assertIn("after the skeleton ticket merges", when)
        self.assertIn("after every four tickets merged since the last shape check, whatever the run's concurrency", when)

    def test_a_drift_fix_merge_does_not_count_toward_the_four(self):
        self.assertIn("a drift fix's merge does not count toward the four", shape_check_when())

    def test_a_shape_check_also_runs_whenever_the_map_changes(self):
        self.assertIn("and whenever the map changes", shape_check_when())

    def test_the_cadence_gives_its_why_and_what_was_turned_down(self):
        when = shape_check_when()
        self.assertIn("**Why:**", when)
        self.assertIn("**Turned down:** a check every three tickets", when)

    def test_no_shipped_skill_or_agent_or_the_page_ties_a_shape_check_to_a_parallel_batch(self):
        paths = [*SKILLS.rglob("*.md"), *(ROOT / "src/quality_gates/agents").glob("*.md"), ADR_DIR / "shaping-a-build.md"]
        for path in paths:
            self.assertNotIn("parallel batch", flat(path.read_text(encoding="utf-8")).lower(), path.name)


class ReviewChecks(unittest.TestCase):
    def test_the_page_has_four_checks_each_saying_what_to_compare_and_its_output_line(self):
        checks = review_checks_checks()
        self.assertEqual(sorted(checks), sorted(REVIEW_CHECK_NAMES))
        for name, text in checks.items():
            self.assertIn("**Compare:**", text, name)
            self.assertIn("**Output line:**", text, name)

    def test_the_weakened_test_check_compares_each_changed_test_with_its_previous_version_and_names_three_shapes(self):
        text = review_checks_checks()["A test got weaker"]
        self.assertIn("previous version", text)
        for shape in WEAKENED_SHAPES:
            self.assertIn(shape, text)

    def test_the_weakened_test_check_has_one_output_line_for_no_weakening_or_which_test_and_why(self):
        text = review_checks_checks()["A test got weaker"]
        self.assertIn(f'"{NO_WEAKENED_LINE}"', text)
        self.assertIn("which test got weaker and why", text)

    def test_the_weakened_test_check_covers_each_accepted_planted_bug_whose_reason_does_not_hold(self):
        text = review_checks_checks()["A test got weaker"]
        self.assertIn("accepted planted bug (equivalent mutant)", text)
        self.assertIn("a test needs writing", text)

    def test_the_split_check_is_a_judgement_call_that_applies_the_fix_orders_deletion_test(self):
        text = review_checks_checks()["Split to pass a gate"]
        self.assertIn("one caller", text)
        self.assertIn("deletion test", text)
        self.assertIn("](principles/fix-order.md)", text)
        self.assertIn("judgement call", text)
        self.assertIn(f'"{NO_SPLIT_LINE}"', text)

    def test_the_split_check_leaves_the_fix_orders_steps_and_signs_to_the_fix_order(self):
        text = review_checks_checks()["Split to pass a gate"]
        for phrase in ("one rule, one home", "`_handle_rest`", "long argument list"):
            self.assertNotIn(phrase, text)

    def test_the_review_checks_are_written_once_in_the_shipped_skills_and_agents(self):
        holders = sorted(
            path.relative_to(ROOT / "src/quality_gates").as_posix()
            for path in (ROOT / "src/quality_gates").rglob("*.md")
            if WEAKENED_SHAPES[0] in flat(path.read_text(encoding="utf-8"))
        )
        self.assertEqual(holders, ["skills/standards/review-checks.md"])

    def test_the_reviewer_agent_names_the_review_checks_page_as_a_standards_source_for_its_review(self):
        steps = flat((AGENTS / "reviewer.md").read_text(encoding="utf-8").split("## Steps", 1)[1].split("## Rules", 1)[0])
        review_step = steps.split(" 2. ", 1)[1].split(" 3. ", 1)[0]
        self.assertIn("`review-against-spec`", review_step)
        self.assertIn(REVIEW_CHECKS_NAME, review_step)
        self.assertIn(REVIEW_CHECKS_PAGE, review_step)

    def test_the_reviewer_report_carries_each_review_checks_output_line(self):
        report = flat((AGENTS / "reviewer.md").read_text(encoding="utf-8").split("## Report", 1)[1])
        self.assertIn(REVIEW_CHECKS_NAME, report)
        self.assertIn("one per check", report)
        for check in REVIEW_CHECK_LINES:
            self.assertIn(check, report)

    def test_implement_spec_step_7_names_the_review_checks_page_for_its_review_against_spec_call(self):
        step = step_seven()
        before_code_review = step.split("Claude Code's own `code-review`", 1)[0]
        self.assertIn("`review-against-spec`", before_code_review)
        self.assertIn(REVIEW_CHECKS_NAME, before_code_review)
        self.assertIn(REVIEW_CHECKS_PAGE, before_code_review)

    def test_the_principles_check_links_each_reviewable_principle(self):
        text = review_checks_checks()[PRINCIPLES_CHECK]
        for principle in REVIEWABLE_PRINCIPLES:
            self.assertIn(f"](principles/{principle}.md)", text)
            self.assertTrue((STANDARDS / "principles" / f"{principle}.md").is_file(), principle)

    def test_the_project_rules_check_reads_coding_standards_and_cites_each_rule_by_number(self):
        text = review_checks_checks()[PROJECT_RULES_CHECK]
        self.assertIn("`CODING_STANDARDS.md`", text)
        self.assertIn("cites the rule's number", text)
        self.assertIn('"no `CODING_STANDARDS.md`"', text)

    def test_the_project_rules_check_states_the_coding_standards_format(self):
        text = review_checks_checks()[PROJECT_RULES_CHECK]
        self.assertIn(FORMAT_SENTENCE, text)
        self.assertIn("A rule keeps its number", text)
        self.assertIn("A rule a script can check is a gate and leaves the file", text)

    def test_the_coding_standards_format_is_written_once_in_the_shipped_skills_and_agents(self):
        holders = sorted(
            path.relative_to(ROOT / "src/quality_gates").as_posix()
            for path in (ROOT / "src/quality_gates").rglob("*.md")
            if FORMAT_SENTENCE in flat(path.read_text(encoding="utf-8"))
        )
        self.assertEqual(holders, ["skills/standards/review-checks.md"])

    def test_review_against_spec_is_not_edited_to_name_the_review_checks_page(self):
        for path in (SKILLS / "review-against-spec").rglob("*.md"):
            self.assertNotIn("review checks", flat(path.read_text(encoding="utf-8")).lower(), path.name)


def agent_steps(name):
    text = (AGENTS / name).read_text(encoding="utf-8")
    steps = text.split("## Steps", 1)[1].split("## Rules", 1)[0]
    return [flat(block) for block in re.split(r"\n(?=\d+\. )", steps) if re.match(r"\d+\. ", block)]


def agent_page(name):
    return flat((AGENTS / name).read_text(encoding="utf-8"))


def agent_report(name):
    return flat((AGENTS / name).read_text(encoding="utf-8").split("## Report", 1)[1])


class TheReviewerReadsTheProjectRules(unittest.TestCase):
    def test_the_reviewer_description_ends_the_rounds_when_no_blocking_finding_remains_or_the_builder_asked_after_round_4_says_merge(self):
        description = agent_page("reviewer.md").split("description: ", 1)[1].split(" tools: ", 1)[0]
        self.assertIn(
            "until no blocking finding remains (as the *Review rounds* bullet of `.claude/skills/implement-spec/SKILL.md` sorts findings) or the builder, asked after round 4, says merge",
            description,
        )

    def test_the_reviewer_labels_each_finding_by_the_five_kinds_of_review_rounds(self):
        report = agent_report("reviewer.md")
        self.assertIn("Each finding labelled with its kind, 1 to 5, from *Review rounds* in `.claude/skills/implement-spec/SKILL.md`", report)
        self.assertIn("Label each disagreement you find by the five kinds of *Review rounds*", agent_steps("reviewer.md")[5])
        self.assertNotIn("docs disagreeing with the current-policy docs or the code", agent_page("reviewer.md"))

    def test_the_reviewer_reports_a_kind_3_finding_as_a_question_for_the_builder_that_names_both_readings(self):
        self.assertIn("a kind 3 finding is a question for the builder that names both readings", agent_report("reviewer.md"))
        self.assertIn("report a kind 3 as a question for the builder that names both readings", agent_steps("reviewer.md")[5])

    def test_a_kind_4_or_5_finding_never_makes_the_reviewer_end_with_fix_first(self):
        report = agent_report("reviewer.md")
        self.assertIn("a kind 4 or 5 finding never makes it **fix first**", report)
        self.assertIn("**fix first** when a kind 1 or 2 finding is open", report)

    def test_the_reviewer_reads_coding_standards_glossary_and_the_review_checks_page_first(self):
        first = agent_steps("reviewer.md")[0]
        for source in ("`CODING_STANDARDS.md`", "GLOSSARY.md", REVIEW_CHECKS_PAGE):
            self.assertIn(source, first)

    def test_the_reviewer_reads_the_current_policy_docs_the_change_touches_not_the_archive(self):
        first = agent_steps("reviewer.md")[0]
        self.assertNotIn("the ADRs the issues touch", first)
        self.assertIn("its decisions compendium when it has one, else its ADRs", first)
        self.assertIn("Archived ADRs and a decision log are history, never a source of rules.", first)

    def test_the_reviewer_checks_the_docs_against_the_current_policy_docs_and_the_code(self):
        steps = agent_steps("reviewer.md")
        self.assertIn("Check that docs, skills, README, CHANGELOG and the current-policy docs agree with each other "
                      "and with the code", steps[5])
        self.assertNotIn("disagreeing with an ADR", agent_page("reviewer.md"))

    def test_the_implementer_records_a_standard_change_in_the_current_policy_docs_not_an_addendum(self):
        text = agent_page("implementer.md")
        self.assertNotIn("addendum", text)
        self.assertIn("edits the project's current-policy docs", text)

    def test_the_reviewer_takes_no_rules_from_claude_md(self):
        first = agent_steps("reviewer.md")[0]
        self.assertIn("CLAUDE.md is not a source of rules for the review", first)

    def test_the_reviewers_findings_cite_the_rule_number(self):
        self.assertIn("cites its number", agent_report("reviewer.md"))


def step_index(steps, phrase):
    found = [index for index, step in enumerate(steps) if phrase in step]
    if len(found) != 1:
        raise AssertionError(f"{phrase!r} is in steps {found}, not exactly one")
    return found[0]


WHOLE_DIFF_CHECK = (
    "When the project has a `CODING_STANDARDS.md`, read it whole once and check your whole diff from the base branch "
    "against every rule in `CODING_STANDARDS.md`."
)
WHOLE_DIFF_CHECK_HOLDERS = ["src/quality_gates/agents/implementer.md", "src/quality_gates/skills/implement/SKILL.md"]


def implement_step(phrase):
    steps = [flat(step) for step in (SKILLS / "implement/SKILL.md").read_text(encoding="utf-8").split("\n\n")]
    return steps, step_index(steps, phrase)


STEP_BACK_REPORT = (
    "From round 2 on, say which hard findings an earlier fix caused. When this round and the one before both have hard "
    "findings, answer the step-back check in `.claude/skills/standards/principles/stop-and-report.md`. Just before the "
    "final merge line, write `step back: yes` when that page says to stop and ask the builder, otherwise `step back: no`."
)


def coding_standards_rule(number, next_heading):
    text = (ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8")
    return flat(text.split(f"\n{number}. ", 1)[1].split(f"\n{next_heading}", 1)[0])


class ImplementChecksTheProjectRulesBeforeReview(unittest.TestCase):
    def test_implement_checks_its_whole_diff_between_the_full_test_suite_and_the_review(self):
        steps, check = implement_step(WHOLE_DIFF_CHECK)
        self.assertEqual(check, step_index(steps, "the full test suite once at the end") + 1)
        self.assertEqual(check + 1, step_index(steps, "use /review-against-spec"))

    def test_a_fix_for_a_broken_rule_goes_through_the_suite_and_the_gates_before_the_review_starts(self):
        steps, check = implement_step(WHOLE_DIFF_CHECK)
        self.assertIn(
            "If the diff breaks a rule, fix it, run the full test suite and the project's gates again, "
            "and fix what fails before the review starts. If it breaks none, go straight to the review.",
            steps[check],
        )

    def test_a_project_with_no_coding_standards_skips_the_step_and_is_asked_nothing(self):
        steps, check = implement_step(WHOLE_DIFF_CHECK)
        self.assertIn("When the project has no `CODING_STANDARDS.md`, skip this step and ask nothing.", steps[check])

    def test_the_whole_diff_check_is_word_for_word_the_same_in_every_file_that_holds_it(self):
        paths = [*(ROOT / "src").rglob("*.md"), *(ROOT / "docs").rglob("*.md"), *ROOT.glob("*.md")]
        holders = sorted(
            path.relative_to(ROOT).as_posix() for path in paths if WHOLE_DIFF_CHECK in flat(path.read_text(encoding="utf-8"))
        )
        self.assertEqual(holders, WHOLE_DIFF_CHECK_HOLDERS)

    def test_the_compendium_says_implement_checks_its_diff_against_the_review_rules(self):
        self.assertIn(
            "`/implement` checks its whole diff against the full file too, after the full test suite and before "
            "`/review-against-spec`, and skips the check when the project has no such file.",
            flat((ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8")),
        )


ODD_FORMS = (
    "- **the name:** one that differs only in case, and every other way the tool names the same thing",
    "- **the path:** one containing a folder separator or `..`, a link leading outside the project, leading nowhere or looping, "
    "and every other spelling of the same path;",
    "- **what is there:** a folder or special file where a file is expected, or a file or folder the process cannot read or write;",
    "- **the content:** unreadable bytes, or valid syntax with the wrong layout.",
)


class AnEscapeIsNotFiledForWhatReviewCaught(unittest.TestCase):
    def test_every_place_that_says_when_to_file_an_escape_states_the_exception(self):
        sentences = {
            SKILLS / "standards/SKILL.md": "when you fix a problem that a merged change introduced, unless review caught it "
            "before the merge and no release has had it;",
            SKILLS / "standards/principles/file-an-escape.md": "When you fix a problem that a merged change introduced, "
            "file an escape before you close the fix, unless review caught the problem before the merge and no release has had it.",
            ROOT / "docs/agents/escape-log.md": "when it fixes a problem a merged change introduced, unless review caught it "
            "before the merge and no release has had it.",
            ADR_DIR / "how-standards-are-made.md": "an agent files one when it fixes a problem a merged change introduced, "
            "unless review caught it before the merge and no release has had it,",
        }
        for page, sentence in sentences.items():
            with self.subTest(page=page.name):
                text = flat(page.read_text(encoding="utf-8"))
                self.assertIn(sentence, text)
                self.assertEqual(text.count("merged change introduced"), 1)


class TheReviewerReportsTheStepBackCheck(unittest.TestCase):
    def test_the_reviewer_reports_the_step_back_check_from_round_2_just_before_its_merge_line(self):
        report = agent_report("reviewer.md")
        self.assertIn(STEP_BACK_REPORT + " End with one line: **merge**, or **fix first**", report)

    def test_the_step_back_page_the_reviewer_names_ships_and_holds_the_check(self):
        page = STEP_BACK_REPORT.split("step-back check in `.claude/skills/", 1)[1].split("`", 1)[0]
        text = flat((SKILLS / page).read_text(encoding="utf-8"))
        self.assertIn("Is any paragraph, or in code any function, being reworked for the second time?", text)
        self.assertIn(
            "**Enforced by:** the `reviewer` agent reports the step-back check. A review without that agent, such as the "
            "one `/implement` runs, does not report it. The rest is a judgement call.",
            text,
        )

    def test_the_step_back_questions_stay_out_of_the_reviewer(self):
        self.assertNotIn("being reworked", agent_page("reviewer.md"))

    def test_the_compendium_says_where_the_step_back_check_is_reported(self):
        self.assertIn(
            "From round 2 on, the reviewer's report ends with a `step back: yes` or `step back: no` line before its merge "
            "line. `/implement` reviews without this agent, so nothing reports the check there.",
            flat((ADR_DIR / "components-and-setup.md").read_text(encoding="utf-8")),
        )


class ARefusalListHasOneHome(unittest.TestCase):
    def test_coding_standards_rule_16_asks_for_a_real_run_behind_each_weaker_verdict(self):
        rule_16 = coding_standards_rule(16, "17. ")
        self.assertIn(
            "**A change to code that allows or refuses something runs the old and new versions on the same inputs, and "
            "explains each verdict that got weaker with a real run.**",
            rule_16,
        )
        self.assertIn("Source: #434 retro (2026-12-25).", rule_16)
        self.assertIn(
            "rule 16, covers a change to code that allows or refuses something.",
            flat((ADR_DIR / "how-standards-are-made.md").read_text(encoding="utf-8")),
        )

    def test_coding_standards_rule_14_keeps_the_full_refusal_list_on_the_docs_page(self):
        rule_14 = coding_standards_rule(14, "15. ")
        self.assertIn(
            "The full list of what a command refuses lives only on its docs page, which lists each known untested case "
            "as `not checked yet` with its issue number. The CHANGELOG entry says what changed and what a consumer does, "
            "and links there. Each sentence it does hold about what a command prints, writes or exits with was run before "
            "review. The README names no refusal cases.",
            rule_14,
        )

    def test_coding_standards_rule_2_asks_for_one_test_that_compares_two_outputs_a_spec_says_match(self):
        self.assertIn(
            "When a spec says two outputs match, one test compares them for every form in its scenario table.",
            coding_standards_rule(2, "3. "),
        )

    def test_coding_standards_rule_2_names_every_odd_form_and_why_fixes_need_the_same_tests(self):
        rule_2 = coding_standards_rule(2, "3. ")
        for form in ODD_FORMS:
            self.assertIn(form, rule_2)
        self.assertIn("two of them data loss, and most round-2 findings were in round-1 fixes;", rule_2)

    def test_coding_standards_rule_14_lets_a_refusal_sentence_name_only_the_cases_a_test_covers(self):
        self.assertIn(
            "**A CHANGELOG or docs-page sentence about what a command refuses names only the cases a test covers.**",
            coding_standards_rule(14, "15. "),
        )


class TheImplementerChecksTheProjectRules(unittest.TestCase):
    def test_the_implementer_reads_the_rules_its_ticket_names_before_it_builds(self):
        steps = agent_steps("implementer.md")
        reads = step_index(steps, "the `CODING_STANDARDS.md` rules the ticket names")
        self.assertLess(reads, step_index(steps, "with the `tdd` skill"))

    def test_the_implementer_checks_its_whole_diff_against_coding_standards_between_the_gates_and_the_commit(self):
        steps = agent_steps("implementer.md")
        check = step_index(steps, "every rule in `CODING_STANDARDS.md`")
        self.assertEqual(check, step_index(steps, "every gate CLAUDE.md lists") + 1)
        self.assertEqual(check + 1, step_index(steps, "Commit with clear messages"))
        self.assertIn("your whole diff", steps[check])

    def test_the_implementer_repeats_the_coding_standards_check_on_the_merged_diff_after_it_merges_the_base_tip(self):
        steps = agent_steps("implementer.md")
        merge = steps[step_index(steps, "merge its tip into your branch")]
        self.assertIn("step 6", merge)
        self.assertIn("`CODING_STANDARDS.md`", merge)

    def test_the_implementer_reruns_the_suite_and_commits_a_fix_made_after_the_merge_before_reporting(self):
        steps = agent_steps("implementer.md")
        merge = steps[step_index(steps, "merge its tip into your branch")]
        self.assertIn("; fix what breaks a rule, re-run step 5, and commit any fix as in step 7 before reporting.", merge)

    def test_the_retro_skill_does_not_say_coding_standards_is_left_out_of_implementation(self):
        text = skill_page("retro/SKILL.md")
        self.assertNotIn("not implementation", text)
        self.assertIn("the implementer reads the rules its ticket names and checks its diff against the whole file", text)

    def test_the_retro_skill_says_the_reviewer_judges_the_standards_and_the_implementer_checks_its_own_diff(self):
        text = skill_page("retro/SKILL.md")
        self.assertNotIn("responsible for imposing coding standards", text)
        self.assertIn("the review agent judges the coding standards; the implementation agent checks its own diff "
                      "against them but does not own them.", text)

    def test_the_implementers_report_names_the_rules_it_checked_against(self):
        self.assertIn("The `CODING_STANDARDS.md` rules you checked your diff against", agent_report("implementer.md"))


def fix_rounds_section(name):
    text = (AGENTS / name).read_text(encoding="utf-8")
    return flat(text.split("## Fix rounds", 1)[1].split("## Report", 1)[0])


def fix_briefs_rule():
    text = skill_text("implement-spec")
    return flat(text.split("- **Fix briefs.** ", 1)[1].split("- **Hard failures.**", 1)[0])


DOC_SCOPE = "A fix's **doc scope** is the doc sentences a finding names and the ones the fix made false."
DOC_SCOPE_CHANGELOG = "A CHANGELOG line joins the doc scope only when a fix changes what a consumer sees or does."
DOC_SCOPE_PROPOSED = "The fixer lists any other doc change it thinks is needed in its report as a proposed change, and the orchestrator files it as an issue."
FIX_BRIEFS = "src/quality_gates/skills/implement-spec/SKILL.md"
IMPLEMENTER = "src/quality_gates/agents/implementer.md"
COMPENDIUM_PAGE = "docs/adr/components-and-setup.md"


def files_holding(sentence):
    paths = [*(ROOT / "src").rglob("*.md"), *ADR_DIR.glob("*.md"), *ROOT.glob("*.md")]
    return sorted(path.relative_to(ROOT).as_posix() for path in paths if sentence in flat(path.read_text(encoding="utf-8")))


class TheImplementerChecksItsFixes(unittest.TestCase):
    def test_each_doc_scope_sentence_is_held_word_for_word_by_exactly_its_named_files_in_the_repo(self):
        self.assertEqual(files_holding(DOC_SCOPE), sorted([COMPENDIUM_PAGE, IMPLEMENTER, FIX_BRIEFS]))
        self.assertEqual(files_holding(DOC_SCOPE_CHANGELOG), sorted([COMPENDIUM_PAGE, IMPLEMENTER, FIX_BRIEFS]))
        self.assertEqual(files_holding(DOC_SCOPE_PROPOSED), sorted([COMPENDIUM_PAGE, FIX_BRIEFS]))

    def test_the_fix_brief_lets_a_fix_change_a_doc_sentence_only_where_a_finding_names_it_or_the_fix_made_it_false(self):
        rule = fix_briefs_rule()
        self.assertIn(
            DOC_SCOPE + " " + DOC_SCOPE_PROPOSED + " "
            "A re-check reports as kind 1 any doc edit outside the doc scope. " + DOC_SCOPE_CHANGELOG,
            rule,
        )

    def test_step_8_hands_the_re_check_the_doc_scope_sentences_through_its_args(self):
        self.assertIn(
            "The args also carry the doc-edit check below with the two **Fix briefs** sentences that state the doc scope written out.",
            step_eight(),
        )

    def test_step_8_has_the_re_check_verify_that_each_fix_commit_doc_edit_is_one_a_finding_named_or_a_fix_made_false(self):
        step_8 = step_eight()
        self.assertIn("that each doc edit in the fix commits is one inside the **Fix briefs** doc scope, and that the fixes brought in no new issue.", step_8)

    def test_on_a_fix_round_the_implementer_edits_only_the_doc_sentences_a_finding_names_or_its_fix_made_false(self):
        section = fix_rounds_section("implementer.md")
        self.assertIn(
            "- **Edit docs only inside the doc scope.** " + DOC_SCOPE + " " + DOC_SCOPE_CHANGELOG + " "
            "List any other doc change you think is needed in your report as a proposed change; the orchestrator files it.",
            section,
        )
        self.assertIn("each proposed doc change: the sentence and why.", agent_report("implementer.md"))

    def test_on_a_fix_round_the_agent_making_the_fix_writes_the_changelog_line_the_doc_scope_includes(self):
        rules = flat(agent_page("implementer.md").split("## Rules", 1)[1].split("## Fix rounds", 1)[0])
        self.assertIn(
            "Leave version numbers, CHANGELOG, install lines and tags to the orchestrator; put suggested CHANGELOG text in your report. "
            "On a fix round, write the CHANGELOG line yourself when the doc scope includes one.",
            rules,
        )
        self.assertIn(
            DOC_SCOPE_CHANGELOG + " The agent making the fix writes that line,",
            flat((ROOT / COMPENDIUM_PAGE).read_text(encoding="utf-8")),
        )

    def test_on_round_2_and_later_the_reviewer_reports_as_kind_1_a_fix_commit_doc_edit_no_finding_named_and_no_fix_made_false(self):
        step_7 = flat(agent_steps("reviewer.md")[6])
        self.assertIn(
            "Check each doc edit in the fix commits against the doc scope in *Fix briefs* in `.claude/skills/implement-spec/SKILL.md`: "
            "report as kind 1 any edit outside it.",
            step_7,
        )

    def test_the_reviewer_feeds_links_folders_special_files_and_unreadable_paths_to_a_change_that_writes_into_a_project(self):
        step_5 = agent_steps("reviewer.md")[4]
        self.assertIn(
            "a link leading outside the project, one leading nowhere and one that loops; "
            "a folder or special file where a file is expected; a file or folder the process cannot read or write;",
            step_5,
        )

    def test_on_a_fix_round_the_implementer_searches_every_term_a_finding_names_and_marks_each_hit_changed_still_true_or_proposed(self):
        section = fix_rounds_section("implementer.md")
        self.assertIn("Search every term a finding names", section)
        self.assertIn(
            "the changed files and every doc that repeats it: the project's decisions compendium when it has one, else its ADRs, and its skills, glossary, README and changelog",
            section,
        )
        self.assertIn(
            "Decide each hit: *changed*, *still true* with the reason, or *proposed* when the sentence is stale but outside the doc scope.",
            section,
        )

    def test_on_a_fix_round_the_implementer_commits_each_findings_fix_on_its_own_as_the_last_bullet(self):
        section = fix_rounds_section("implementer.md")
        bullet = "- **Commit each finding's fix on its own,** so one fix can be reverted without the others."
        self.assertTrue(section.endswith(bullet))

    def test_on_a_fix_round_the_implementer_compares_each_moved_sentence_clause_by_clause(self):
        section = fix_rounds_section("implementer.md")
        self.assertIn("each sentence you move or restructure, clause by clause", section)
        self.assertIn("each clause still covers the same cases", section)

    def test_the_implementers_report_lists_the_search_hits_and_the_clause_comparison(self):
        report = agent_report("implementer.md")
        self.assertIn("each searched term with its hits marked *changed*, *still true* or, on a fix round, *proposed*", report.lower())
        self.assertIn("the clause-by-clause comparison", report)

    def test_the_implementers_report_lists_the_search_hits_on_a_fix_round_and_on_a_ticket_that_changes_a_rule_or_a_definition(self):
        report = agent_report("implementer.md")
        self.assertIn(
            "- Each searched term with its hits marked *changed*, *still true* or, on a fix round, *proposed*, on a fix round and on a ticket that changes a rule or a definition. "
            "On a fix round also, for each moved or restructured sentence, the clause-by-clause comparison.",
            report,
        )
        self.assertNotIn("- On a fix round: each searched term", report)

    def test_the_implementers_first_step_points_a_brief_with_findings_to_the_fix_rounds_section(self):
        self.assertIn("**Fix rounds** below", agent_steps("implementer.md")[0])

    def test_the_fix_brief_requires_the_report_and_passes_it_to_the_re_check(self):
        rule = fix_briefs_rule()
        self.assertIn("asks for the fix-round report", rule)
        self.assertIn("is given that report with the earlier findings and reads it", rule)

    def test_steps_7_and_8_and_the_per_pr_rounds_point_to_the_fix_briefs_rule(self):
        text = skill_text("implement-spec")
        step_7 = step_seven()
        step_8 = text.split("8. **Re-check the fixes.**", 1)[1].split(" 9. ", 1)[0]
        rounds = text.split("- **Rounds.**", 1)[1].split("- **Re-checks.**", 1)[0]
        for part in (step_7, step_8, rounds):
            self.assertIn("**Fix briefs**", part)

    def test_the_fix_round_rule_has_one_statement_and_one_compendium_description(self):
        paths = [*(ROOT / "src").rglob("*.md"), *ADR_DIR.glob("*.md")]
        statements = [
            path.relative_to(ROOT).as_posix()
            for path in paths
            if "clause by clause" in flat(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(
            sorted(statements), ["docs/adr/components-and-setup.md", "src/quality_gates/agents/implementer.md"]
        )

    def test_the_fix_round_checks_happen_after_the_build_and_before_step_5(self):
        section = fix_rounds_section("implementer.md")
        self.assertIn("after step 4 and before step 5, so the edits they cause go through steps 5 and 6", section)

    def test_the_fix_round_checks_run_again_for_any_sentence_a_step_6_or_step_8_fix_changes(self):
        section = fix_rounds_section("implementer.md")
        self.assertIn("and again for any sentence a step 6 or step 8 fix changes", section)

    def test_the_fix_round_search_names_the_compendium_or_adrs_in_the_steps_own_words(self):
        section = fix_rounds_section("implementer.md")
        self.assertIn("the project's decisions compendium when it has one, else its ADRs", section)

    def test_the_fix_rounds_name_a_changelog_only_in_the_search_bullet_and_the_doc_scope_sentence(self):
        section = fix_rounds_section("implementer.md").replace(DOC_SCOPE_CHANGELOG, "")
        bullets = section.split(" - **")
        outside_the_search = [bullet for bullet in bullets if not bullet.startswith("Search every term")]
        self.assertEqual(len(outside_the_search), len(bullets) - 1)
        self.assertNotIn("changelog", " ".join(outside_the_search).lower())

    def test_the_report_cap_leaves_out_the_term_search_and_fix_round_lists(self):
        page = agent_page("implementer.md")
        self.assertIn("## Report (under 350 words, not counting the term-search and fix-round lists)", page)
        self.assertNotIn("## Report (under 350 words, not counting the fix-round lists)", page)

    def test_a_ticket_that_changes_a_rule_or_a_definition_runs_the_term_search_with_no_findings_handed_over(self):
        first_step = flat(agent_steps("implementer.md")[0])
        self.assertTrue(first_step.endswith(
            "A ticket that changes a rule or a definition runs the term search in **Fix rounds** on each term it changes, "
            "and reports every hit as *changed* or *still true*."
        ))

    def test_the_implementer_fixes_the_problem_each_finding_names_and_takes_suggested_wording_as_a_hint(self):
        section = fix_rounds_section("implementer.md")
        hint = "Fix the problem each finding names, using any wording the brief suggests only as a hint."
        self.assertIn(": " + hint + " - **Search every term", section)

    def test_a_finding_about_an_absolute_claim_also_searches_the_claims_action_words(self):
        section = fix_rounds_section("implementer.md")
        first_bullet = section.split(" - **Compare each sentence", 1)[0]
        self.assertTrue(first_bullet.endswith(
            "For a finding about an absolute claim (\"must\", \"only\", \"blocks until\"), also search the claim's action "
            "words (merge, file, fix), since a sentence can state the same rule without the term."
        ))

    def test_the_commit_bullet_stays_the_last_bullet_after_the_term_search_additions(self):
        section = fix_rounds_section("implementer.md")
        self.assertTrue(section.endswith("so one fix can be reverted without the others."))

    def test_the_fix_brief_hands_over_each_finding_as_its_problem_and_failure_scenario_with_suggested_wording_marked_as_a_hint(self):
        rule = fix_briefs_rule()
        sentence = (
            "Each finding goes over as its problem and failure scenario, with any wording the reviewer suggested "
            "marked as a hint; the fixer's searches are in the agent's *Fix rounds*."
        )
        first, rest = rule.split(" The re-check", 1)
        self.assertTrue(first.endswith("*Fix rounds* and *Report* sections. " + sentence))
        self.assertTrue(rest.endswith("A CHANGELOG line joins the doc scope only when a fix changes what a consumer sees or does."))

    def test_the_compendium_bullet_lets_a_fix_that_changes_what_a_consumer_sees_add_a_changelog_line_to_the_doc_scope(self):
        text = flat((ADR_DIR / "components-and-setup.md").read_text(encoding="utf-8"))
        bullet = text.split("- **The implementer checks its own fixes on a fix round, and edits only the docs a finding names or its fix made false.**", 1)[1].split(" - **One implementer", 1)[0]
        self.assertIn(DOC_SCOPE, bullet)
        self.assertIn(DOC_SCOPE_CHANGELOG, bullet)
        self.assertIn(DOC_SCOPE_PROPOSED, bullet)

    def test_the_decision_log_records_the_limit_on_a_fixers_doc_edits(self):
        lines = (ADR_DIR / "archive/decision-log.md").read_text(encoding="utf-8").splitlines()
        recorded = [line for line in lines if line.startswith("- 2026-12-14 ") and line.endswith("quality-gates#397")]
        self.assertEqual(len(recorded), 1)
        self.assertIn("a fixer edits a doc sentence only where a finding names it or its fix made the sentence false", recorded[0])

    def test_the_compendium_says_a_ticket_that_changes_a_rule_or_a_definition_runs_the_same_term_search(self):
        text = flat((ADR_DIR / "components-and-setup.md").read_text(encoding="utf-8"))
        bullet = text.split("- **The implementer checks its own fixes on a fix round, and edits only the docs a finding names or its fix made false.**", 1)[1].split(" - **One implementer", 1)[0]
        self.assertIn("gives it to the re-check.", bullet)
        self.assertIn("A ticket that changes a rule or a definition runs the same term search. **Why:**", bullet)
        self.assertIn(
            "#312's two round-1 hard findings were sentences that still stated the changed rule and held its term (#346).",
            bullet,
        )

    def test_the_skills_page_says_the_implementer_runs_a_term_search_when_the_ticket_changes_a_rule_or_a_definition(self):
        text = flat(text_of(SKILLS_PAGE))
        self.assertIn(
            "- `implementer`: builds one ticket test-first on the branch it is given, checks its diff against "
            "`CODING_STANDARDS.md`, runs a term search when the ticket changes a rule or a definition, on a fix round "
            "also checks its own fixes against the findings, and commits without pushing.",
            text,
        )

    def test_the_adapted_fix_briefs_row_names_the_finding_hand_over_and_the_312_exception(self):
        text = (ROOT / "docs" / "adapted" / "implement-spec.md").read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if "*Fix briefs* bullet of ours" in line)
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        self.assertEqual(
            cells[0],
            "Every fix brief (steps 7 and 8, per-PR rounds) hands over each finding as its problem and failure scenario, "
            "suggested wording as a hint, and asks the implementer for its fix-round report, which the re-check reads, "
            "and limits the fixer's doc edits to sentences a finding names or its fix made false, "
            "plus a CHANGELOG line when the fix changes what a consumer sees or does, which the re-check checks, "
            "in a *Fix briefs* bullet of ours",
        )
        self.assertIn("On #312 suggested wording pasted as the fix missed a second filing exception (#346).", cells[2])
        self.assertTrue(cells[2].endswith("On #393 round 2's only hard finding came from a doc rewrite no finding asked for (#397)."))


RULES_TO_WATCH = "**Rules to watch"


class EachTicketNamesItsRules(unittest.TestCase):
    def test_to_tickets_shows_the_applying_rule_numbers_for_each_ticket_in_the_breakdown(self):
        text = (SKILLS / "to-tickets/SKILL.md").read_text(encoding="utf-8")
        breakdown = section(self, text, "### 4. Quiz the user", "Ask the user:")
        self.assertIn(RULES_TO_WATCH, breakdown)
        self.assertIn("`CODING_STANDARDS.md` rule numbers that apply to what the ticket touches", breakdown)

    def test_a_ticket_in_a_project_with_no_coding_standards_names_no_rules(self):
        text = (SKILLS / "to-tickets/SKILL.md").read_text(encoding="utf-8")
        breakdown = section(self, text, "### 4. Quiz the user", "Ask the user:")
        self.assertIn("none when the project has no `CODING_STANDARDS.md`", breakdown)

    def test_both_ticket_templates_carry_the_rules_to_watch_line(self):
        text = (SKILLS / "to-tickets/SKILL.md").read_text(encoding="utf-8")
        for template in ("local-ticket-template", "issue-template"):
            body = text.split(f"<{template}>", 1)[1].split(f"</{template}>", 1)[0]
            self.assertIn("Rules to watch", body, template)


BOLD_RULE = re.compile(r"^\s*(?:-|\d+\.) \*\*(.+?)\*\*", re.MULTILINE | re.DOTALL)


def bold_rules(path):
    return [flat(match.group(1)) for match in BOLD_RULE.finditer(path.read_text(encoding="utf-8"))]


BOUNDARY_HEADING = "## Boundary check: spec agreed"
BOUNDARY_CHECKS = (
    "every acceptance criterion can be checked as pass or fail",
    "every term the work brings in is defined in `GLOSSARY.md` or in the issue",
    "a change to a rule, a skill or other agent-facing prose has its new sentences written in the issue and agreed by the builder",
    "each ticket holds one concern",
    "a change to a standard names the page it edits: the decisions compendium when the project has one, else its ADRs",
)
CHECK_TEXT_LINE = (
    "write each new sentence bound for one to a file outside the working tree, such as a temporary folder, "
    "and run `qg-references --check-text <file>` before the builder agrees it"
)
AGREED_AGAIN_LINE = "Sentences agreed before this check are shown this way and agreed again."
SHOW_LEAD_IN = "Before the builder agrees new sentences for a rule, a skill or other agent-facing prose, show the builder:"
CLAUSES_STEP = "every clause, in each section or elsewhere in the repo, that a new sentence contradicts or leaves stale"


BULLET = re.compile(r"^- (.+)$", re.MULTILINE)


def boundary_section():
    text = (STANDARDS / "workflow.md").read_text(encoding="utf-8")
    if BOUNDARY_HEADING not in text:
        raise AssertionError(f"workflow.md has no heading {BOUNDARY_HEADING!r}")
    return text.split(BOUNDARY_HEADING, 1)[1].split("\n## ", 1)[0]


def boundary_check():
    return flat(boundary_section())


def boundary_bullets():
    return [flat(item).rstrip(";.") for item in BULLET.findall(boundary_section())]


class TheCompendiumListsEveryAdaptedSkill(unittest.TestCase):
    def test_the_copies_and_adapted_skills_entry_names_each_skill_that_has_an_adapted_page(self):
        listed = compendium_section("components-and-setup.md", "The adapted skills are").split("each has a page", 1)[0]
        pages = {path.stem for path in (ROOT / "docs/adapted").glob("*.md")} - {"README"}
        self.assertEqual(set(re.findall(r"`([a-z-]+)`", listed)), pages)


class ThisReposOwnCopies(unittest.TestCase):
    def test_the_claude_folder_of_this_repo_matches_the_shipped_skills_agents_and_hooks(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = skills_sync.check(ROOT / ".claude/skills")
        self.assertEqual(code, 0, out.getvalue())


class SpecAgreedBoundaryCheck(unittest.TestCase):
    def test_the_workflow_page_is_headed_workflow_the_glossary_term(self):
        text = (STANDARDS / "workflow.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Workflow\n"))
        self.assertNotIn("# The route", text)

    def test_the_shipped_boundary_check_runs_each_sentence_bound_for_a_tagged_rule_block_through_check_text(self):
        self.assertIn(BOUNDARY_HEADING, (STANDARDS / "workflow.md").read_text(encoding="utf-8"))
        boundary = boundary_check()
        self.assertIn("When the project keeps tagged rule blocks", boundary)
        self.assertIn(CHECK_TEXT_LINE, boundary)

    def test_the_shipped_boundary_check_names_the_three_steps_and_runs_the_search_before_agreement(self):
        boundary = boundary_check()
        self.assertIn("where each one sits: the page and section, and one line on what that section does", boundary)
        self.assertIn("each section as it will read after the edit, whole and under its heading, with the new words marked", boundary)
        self.assertIn(CLAUSES_STEP, boundary)
        self.assertIn("walk each scenario through the whole section, untouched clauses included", boundary)
        self.assertIn(SHOW_LEAD_IN, boundary)
        self.assertIn("For step 3's clauses elsewhere, search the repo for each term the new sentences change, and put every other place that states the same rule or uses the same term on the issue, each marked *changes* or *still true*.", boundary)
        self.assertIn("The build starts when the builder has agreed the sentences, seen that list and says go.", boundary)
        self.assertNotIn("Once the builder has agreed", boundary)

    def test_sentences_agreed_before_the_check_are_shown_and_agreed_again_after_step_3(self):
        boundary = boundary_check()
        self.assertIn(AGREED_AGAIN_LINE, boundary)
        self.assertLess(boundary.index(CLAUSES_STEP), boundary.index(AGREED_AGAIN_LINE))
        self.assertLess(boundary.index(AGREED_AGAIN_LINE), boundary.index("For step 3's clauses elsewhere"))

    def test_the_standards_description_names_the_boundary_check_and_the_trigger_that_matches_it(self):
        head = flat((STANDARDS / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[0])
        self.assertIn("the size rule and the *Boundary check: spec agreed* for agent-written code. Use when choosing where to start a piece of work, before a build starts, before declaring work done,", head)
        self.assertNotIn("spec-agreed", head)

    def test_implement_spec_step_0_and_the_first_step_of_implement_point_to_the_boundary_check_in_workflow_md(self):
        pointer = "the *Boundary check: spec agreed* in the `standards` skill's `workflow.md`"
        steps = skill_text("implement-spec").split("## Steps", 1)[1]
        self.assertTrue(steps.lstrip().startswith(f"0. Check the spec and tickets are ready: do {pointer} yourself, before step 1."))
        self.assertIn(f"Before the first test, check the issue or issues you are given against {pointer}, yourself.", skill_text("implement"))

    def test_the_boundary_checks_are_written_only_in_workflow_md(self):
        holders = sorted(
            path.relative_to(ROOT / "src/quality_gates").as_posix()
            for path in (*SKILLS.rglob("*.md"), *AGENTS.rglob("*.md"))
            if any(check in flat(path.read_text(encoding="utf-8")) for check in BOUNDARY_CHECKS)
        )
        self.assertEqual(holders, ["skills/standards/workflow.md"])

    def test_the_bullets_of_the_boundary_check_are_exactly_the_five_checks(self):
        bullets = boundary_bullets()
        self.assertEqual(len(bullets), len(BOUNDARY_CHECKS), bullets)
        for bullet, check in zip(bullets, BOUNDARY_CHECKS):
            self.assertTrue(bullet.startswith(check), bullet)


SHAPING_PAGE = ADR_DIR / "shaping-a-build.md"
SHIPPED_AGENTS_BULLET = (
    "**The shipped agents refuse a background `Bash` command.** Each declares, in its own frontmatter, a `PreToolUse` hook "
    "that runs `.claude/hooks/no_background.py`, which refuses a call whose `run_in_background` is true; `qg-skills` copies the "
    "script beside the stage guard. Claude Code runs a frontmatter hook only while that agent runs, as a subagent or as the "
    "session itself (`claude --agent`), and only in a trusted project folder. **Why:** a subagent that ends its turn does not "
    "wake for a background command, so it never reported (#304, #340). **Turned down:** a line in each agent file, which an "
    "agent can skip; a hook in `.claude/settings.json`, which would refuse the main session too."
)
INDEX_ROW_PHRASE = "you check a spec and its tickets before a build starts, cut tickets for a build of four or more,"


def compendium_section(page, heading):
    text = flat((ADR_DIR / page).read_text(encoding="utf-8"))
    return text.split(heading, 1)[1].split(" ## ", 1)[0]


class TheCompendiumNamesTheBoundaryCheckAndTheNoBackgroundHook(unittest.TestCase):
    def test_the_shaping_page_heads_the_check_boundary_check_spec_agreed_and_cites_all_three_issues(self):
        page = flat(SHAPING_PAGE.read_text(encoding="utf-8"))
        self.assertIn("## Boundary check: spec agreed Source: quality-gates#353, #380 and #379.", page)
        self.assertNotIn("The spec-agreed check", page)

    def test_the_shaping_page_calls_the_check_the_workflows_first_boundary_check(self):
        page = flat(SHAPING_PAGE.read_text(encoding="utf-8"))
        self.assertIn("as the workflow's first boundary check", page)
        self.assertNotIn("the route's first boundary check", page)

    def test_the_new_sentences_bullet_says_sentences_agreed_before_the_check_are_shown_and_agreed_again(self):
        section = compendium_section("shaping-a-build.md", "## Boundary check: spec agreed")
        bullet = section.split("**New sentences are agreed in context.**", 1)[1]
        self.assertIn("Sentences agreed before the check are shown and agreed again.", bullet)

    def test_the_shipped_agents_section_says_the_agents_refuse_a_background_bash_command_after_the_copier_bullet(self):
        section = compendium_section("components-and-setup.md", "## Shipped agents")
        self.assertIn(SHIPPED_AGENTS_BULLET, section)
        self.assertLess(section.index("**The copier touches only what it shipped,**"), section.index(SHIPPED_AGENTS_BULLET))
        self.assertLess(section.index(SHIPPED_AGENTS_BULLET), section.index("**`qg-skills --check` fails**"))

    def test_the_index_row_for_shaping_a_build_says_a_spec_and_its_tickets_are_checked_before_a_build_starts(self):
        row = next(line for line in (ADR_DIR / "README.md").read_text(encoding="utf-8").splitlines() if "[Shaping a build]" in line)
        self.assertIn(INDEX_ROW_PHRASE, flat(row))

    def test_the_decision_log_has_a_line_for_each_page_changed_on_2026_12_09(self):
        lines = [line for line in (ADR_DIR / "archive/decision-log.md").read_text(encoding="utf-8").splitlines() if line.startswith("- 2026-12-09 ")]
        pages = sorted(re.search(r"\]\(\.\./([a-z-]+\.md)#", line).group(1) for line in lines)
        self.assertEqual(pages, ["components-and-setup.md", "how-standards-are-made.md", "how-standards-are-made.md", "shaping-a-build.md"])


RESUME_REUSES_THE_BRANCH = (
    "Create the integration branch; on a resume from step 0, reuse the one already made and merge the current tip of main "
    "into it (pause when the merge conflicts)."
)
RECUT_RUNS_THE_CHECK_AGAIN = (
    "then resumes from step 0 with the new tickets: the boundary check runs again on them, "
    "and the build waits for the builder's go again."
)
STEP_BACK_POINTER = (
    "The `standards` skill's *stop and report when a loop runs on* principle adds the step-back check to these rounds; "
    "when it says stop, let running subagents finish and start nothing that depends on the branch or ticket."
)


class ImplementSpecResumesFromStepZero(unittest.TestCase):
    def test_step_3_reuses_the_integration_branch_and_merges_main_into_it_when_the_build_resumes_from_step_0(self):
        self.assertIn(RESUME_REUSES_THE_BRANCH, skill_text("implement-spec"))

    def test_a_re_cut_after_a_map_stop_runs_the_boundary_check_again_and_waits_for_the_builders_go_again(self):
        self.assertIn(RECUT_RUNS_THE_CHECK_AGAIN, skill_text("implement-spec"))

    def test_the_review_rounds_rule_ends_by_pointing_at_the_step_back_check_without_naming_the_two_rounds_trigger(self):
        rule = review_rounds_rule()
        self.assertTrue(rule.endswith(STEP_BACK_POINTER))
        self.assertNotIn(TWO_ROUNDS, rule.lower())


SCRATCH_PROJECTS_RULE = (
    "### Scratch projects When a brief has the agent build a scratch project with folders it cannot read, "
    "give the removal with the literal path: `chmod -R u+rwx /path/to/scratch && rm -rf /path/to/scratch`. "
    "Claude Code's safety check refuses `rm -rf` on a variable."
)


class TriageAgentBriefScratchProjects(unittest.TestCase):
    def test_the_agent_brief_guide_ends_its_principles_with_the_scratch_project_removal_given_as_a_literal_path(self):
        guide = flat((SKILLS / "triage/AGENT-BRIEF.md").read_text(encoding="utf-8"))
        principles = guide.split("## Principles", 1)[1].split(" ## Template", 1)[0]
        self.assertTrue(principles.endswith(SCRATCH_PROJECTS_RULE))


GLOSSARY_FILE = ROOT / "GLOSSARY.md"
BOUNDARY_CHECK_ENTRY = (
    "**Boundary check: spec agreed**: The checks the session that runs a build makes on its spec and tickets "
    "before the build starts, written once in the `standards` skill's `workflow.md`. "
    "_Avoid_: readiness check, spec-agreed check"
)
NO_BACKGROUND_ENTRY = (
    "**No-background hook**: The hook each shipped agent declares in its own frontmatter that refuses a `Bash` call "
    "asking to run in the background. _Avoid_: background guard"
)
LABEL_GUARD_ENTRY = (
    "**Label guard**: The hook that refuses an agent's command that adds the `tolerated-growth` or `loosening` label. "
    "_Avoid_: label lock"
)


def glossary_terms():
    return re.findall(r"^\*\*(.+?)\*\*:$", GLOSSARY_FILE.read_text(encoding="utf-8"), re.MULTILINE)


class GlossaryNamesTheBoundaryCheckAndTheHooks(unittest.TestCase):
    def test_the_boundary_check_entry_follows_the_size_rule(self):
        self.assertIn(BOUNDARY_CHECK_ENTRY, flat(GLOSSARY_FILE.read_text(encoding="utf-8")))
        terms = glossary_terms()
        self.assertEqual(terms[terms.index("Size rule") + 1], "Boundary check: spec agreed")

    def test_the_label_guard_entry_follows_the_stage_guard(self):
        self.assertIn(LABEL_GUARD_ENTRY, flat(GLOSSARY_FILE.read_text(encoding="utf-8")))
        terms = glossary_terms()
        self.assertEqual(terms[terms.index("Stage guard") + 1], "Label guard")

    def test_the_no_background_hook_entry_follows_the_label_guard(self):
        self.assertIn(NO_BACKGROUND_ENTRY, flat(GLOSSARY_FILE.read_text(encoding="utf-8")))
        terms = glossary_terms()
        self.assertEqual(terms[terms.index("Label guard") + 1], "No-background hook")


SUITE_LINE = ".venv/bin/python -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAIL|ERROR)'"
SUMMARY_NOTE = (
    "`unittest` prints its summary on stderr, after lines some tests print, so the result is grepped rather than tailed. "
    "The exit code is grep's: read `OK` or `FAILED` in the output."
)


class ClaudeMdRunSectionShowsHowToReadTheSuiteResult(unittest.TestCase):
    def run_section(self):
        return (ROOT / "CLAUDE.md").read_text(encoding="utf-8").split("## Run\n", 1)[1].split("\n## ", 1)[0]

    def test_the_suite_line_greps_the_summary_from_stdout_and_stderr(self):
        block = self.run_section().split("```bash\n", 1)[1].split("```", 1)[0]
        self.assertIn(f"\n{SUITE_LINE}\n", block)
        self.assertIn(".venv/bin/python -m unittest discover -s tests -p 'test_x.py'\n", block)

    def test_a_note_after_the_block_says_why_the_result_is_grepped_rather_than_tailed(self):
        after = self.run_section().split("\n```\n", 1)[1]
        self.assertTrue(flat(after).startswith(SUMMARY_NOTE))


PAGE_NO_BACKGROUND_SCOPE = (
    "so the main session is not affected unless the session itself runs as one of these agents (`claude --agent implementer`). "
    "Claude Code runs an agent's frontmatter hooks only in a project whose folder is trusted; the stage guard, registered in "
    "`.claude/settings.json`, runs either way. It refuses a `Bash` call with `run_in_background: true` "
    "(or the string `\"true\"` in any casing),"
)
PAGE_LABEL_GUARD = (
    "- The label guard is a hook in `.claude/hooks/`, registered in `.claude/settings.json`. "
    "It refuses a `Bash` command that adds the `tolerated-growth` or `loosening` label."
)
COMPENDIUM_LABEL_GUARD = (
    "An agent never applies either label: the label is the builder's yes on record. The label guard, a hook in "
    "`.claude/settings.json`, refuses a `Bash` command that adds either one with `gh pr create`, `gh pr edit`, "
    "`gh issue edit` or a `gh api` call that writes labels. It is not a lock: it does not stop another tool, "
    "`gh api graphql`, a `gh api` call that reads its fields from a file, or a workflow that sets `QG_PR_LABELS`. "
    "Why: agents run `gh` as the builder's own account. Turned down: refusing every `gh` command that mentions a label, "
    "which blocks harmless reads and comments."
)
PAGE_AGENTS_PARAGRAPH = (
    "Each agent's frontmatter declares two `PreToolUse` commands for `Bash`; the first runs the installed "
    "`.claude/hooks/no_background.py`, so a subagent cannot start a command with `run_in_background: true` "
    "and end its turn waiting for it (details in the no-background hook bullet of [Setup details](setup.md#setup-details))."
)
PAGE_ORIGIN_RULE = (
    "The core component is `ours`, however many of its parts come from elsewhere. "
    "Another component's origin is the one most of its parts have, and `ours` when `ours` ties with another; "
    "two upstream origins may not tie, and the manifest's own test fails a component where they do."
)
PAGE_WORKFLOW_PARAGRAPH = (
    "The size rule and the *Boundary check: spec agreed* (both in `workflow.md`) and the principles ship as the `standards` skill,"
)
PAGE_STANDARDS_ROW = (
    "| `standards` | ours | The size rule and the *Boundary check: spec agreed*, in `workflow.md`, and the principles, one file each; "
    "the agent opens one when its trigger matches |"
)
PAGE_RELEASE_PAGE = (
    "Then create the release page from that version's CHANGELOG section: "
    "`gh release create vX.Y.Z --verify-tag --title vX.Y.Z --notes-file <that section, with full links, saved to a file> --latest`. "
    "`gh release list` must then show the new version as Latest."
)
PAGE_TAG_PUSH = "Push the tag from a local session: a Claude Code cloud session's GitHub proxy refuses tag pushes and the API call that creates a tag."


def page_flat(path):
    return flat(text_of(path))


class PageWording(unittest.TestCase):
    def test_the_no_background_bullet_says_a_claude_agent_session_is_affected_and_only_a_trusted_folder_runs_the_hook(self):
        bullet = page_flat(SETUP).split("- The no-background hook is a second script", 1)[1].split(" - `/setup-standards` adopts", 1)[0]
        self.assertIn(PAGE_NO_BACKGROUND_SCOPE, bullet)
        self.assertNotIn("never affected", bullet)
        self.assertIn("`qg-skills` copies the script with the stage guard and the label guard,", bullet)

    def test_the_label_guard_bullet_follows_the_stage_guard_and_names_both_labels(self):
        self.assertIn(PAGE_LABEL_GUARD, page_flat(SETUP).split("- The stage guard is a hook", 1)[1])

    def test_the_compendium_says_what_the_label_guard_refuses_and_that_it_is_not_a_lock(self):
        self.assertIn(COMPENDIUM_LABEL_GUARD, page_flat(ROOT / "docs/adr/baselines-and-loosening.md"))

    def test_no_line_of_the_readme_or_its_pages_says_the_main_session_is_never_affected(self):
        for path in FRONT_AND_PAGES:
            self.assertNotIn("main session is never affected", page_flat(path), path.name)

    def test_the_agents_paragraph_says_each_agent_declares_two_commands_and_points_to_the_hook_details(self):
        self.assertIn(PAGE_AGENTS_PARAGRAPH, page_flat(SKILLS_PAGE))

    def test_the_origin_bullet_says_two_upstream_origins_may_not_tie(self):
        self.assertIn(PAGE_ORIGIN_RULE, page_flat(SETUP))

    def test_the_workflow_paragraph_and_the_standards_row_say_the_size_rule_and_the_check_share_workflow_md(self):
        text = page_flat(SKILLS_PAGE)
        self.assertIn(PAGE_WORKFLOW_PARAGRAPH, text)
        self.assertIn(PAGE_STANDARDS_ROW, text)

    def test_releasing_says_to_create_the_release_page_after_the_tag_push(self):
        text = page_flat(RELEASING)
        self.assertIn(f"{PAGE_TAG_PUSH} {PAGE_RELEASE_PAGE}", text)


class OneHomeForEachRule(unittest.TestCase):
    def test_no_rule_appears_in_both_this_repos_claude_md_and_coding_standards(self):
        claude = flat((ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
        standards = flat((ROOT / "CODING_STANDARDS.md").read_text(encoding="utf-8"))
        standards_rules = bold_rules(ROOT / "CODING_STANDARDS.md")
        claude_rules = bold_rules(ROOT / "CLAUDE.md")
        self.assertGreater(len(standards_rules), 10)
        self.assertGreater(len(claude_rules), 5)
        for rule in standards_rules:
            self.assertNotIn(rule, claude, "a CODING_STANDARDS.md rule is copied into CLAUDE.md")
        for rule in claude_rules:
            self.assertNotIn(rule, standards, "a CLAUDE.md rule is copied into CODING_STANDARDS.md")


def criteria_bullet():
    return skill_text("implement-spec").split("- **Criteria before a merge.**", 1)[1].split("- **Device checks.**", 1)[0]


def device_checks_bullet():
    return skill_text("implement-spec").split("- **Device checks.**", 1)[1].split("- **The map.**", 1)[0]


class CriteriaAreRealAndDeviceChecksComeEarly(unittest.TestCase):
    def test_a_criterion_only_invented_input_could_meet_is_a_question_for_the_builder(self):
        self.assertIn("A criterion that only invented input could meet, such as upgrading an older format version before any release has written one, is a question for the builder, not a criterion.", skill_text("to-tickets"))

    def test_to_tickets_tags_a_criterion_only_a_real_device_shows_and_asks_the_builder_about_the_tags(self):
        text = skill_text("to-tickets")
        self.assertIn("End a criterion that only a real device shows, such as a finger dragging on a phone, with `(real device)`.", text)
        self.assertIn("Is each `(real device)` criterion one that only a real device shows, and is any missing?", text)

    def test_the_implementer_leaves_a_criterion_only_invention_could_meet_unbuilt_and_builds_the_others(self):
        self.assertIn("When a criterion can be met only by inventing what the spec and the code do not have (a format version, data or a case nothing produces), leave that criterion unbuilt, build the others, and mark it *not met* with what meeting it would invent.", agent_page("implementer.md"))

    def test_the_implementer_marks_each_criterion_met_not_met_partly_met_or_awaiting_the_device_check(self):
        self.assertIn("Mark each criterion *met*, *not met* or *partly met*; for a `(real device)` criterion, *awaiting the device check*", agent_page("implementer.md"))

    def test_implement_spec_holds_a_merge_on_a_criterion_not_met_partly_met_or_without_evidence(self):
        bullet = criteria_bullet()
        self.assertIn("Before step 5 merges an implementer's work", bullet)
        self.assertIn("A criterion marked *not met* or *partly met*, or with no evidence, or a gap the report names against one (a case \"not handled\"), holds the merge.", bullet)

    def test_implement_spec_asks_for_the_device_check_when_tagged_work_merges_and_step_9_waits_for_the_pass(self):
        bullet = device_checks_bullet()
        self.assertIn("When work with a `(real device)` criterion merges", bullet)
        self.assertIn("Keep working the frontier meanwhile", bullet)
        self.assertIn("step 9 waits until every `(real device)` criterion of such a ticket has the builder's pass", bullet)

    def test_a_real_device_criterion_awaiting_its_check_is_not_an_unmet_criterion_in_review(self):
        self.assertIn("an unmet acceptance criterion (a `(real device)` criterion awaiting the builder's device check is not unmet, nor is one the builder dropped, as recorded on the ticket's issue)", skill_text("implement-spec"))
        self.assertIn("A `(real device)` criterion's verdict is *awaiting the device check* until the builder's pass is recorded as a comment on the ticket's issue, and again once a later comment records that the pass lapsed.", agent_page("reviewer.md"))

    def test_both_summaries_say_a_criterion_that_needs_a_decision_goes_to_the_builder(self):
        self.assertIn(
            "sends an unmet one back once, and asks the builder when it is still unmet or needs a decision",
            compendium_section("shaping-a-build.md", "## Acceptance criteria and device checks"),
        )
        self.assertIn(
            "sending an unmet one back once and asking the builder when it is still unmet or needs a decision",
            flat((ROOT / "docs/adapted/implement-spec.md").read_text(encoding="utf-8")),
        )

    def test_implement_spec_records_each_device_check_result_on_the_ticket_the_reviewer_reads(self):
        self.assertIn("Record each pass or failure the builder reports as a comment on the ticket's issue.", device_checks_bullet())

    def test_an_own_pr_ticket_is_checked_on_its_base_and_stays_open_until_the_builders_pass_or_acceptance_of_the_fault(self):
        bullet = device_checks_bullet()
        self.assertIn("put a build of the branch it merged into (the integration branch, or an own-PR ticket's base) on the builder's device", bullet)
        self.assertIn("is resolved on the builder's recorded pass, or their acceptance of the fault, recorded on the ticket's issue, not when its PR merges, so its PR names the ticket without a closing keyword", bullet)
        self.assertIn("a failed check is fixed on a new branch cut from that PR's base", bullet)
        self.assertIn("resolve each ticket when its PR merges (one with a `(real device)` criterion as **Device checks** says).", skill_text("implement-spec"))

    def test_the_builders_merge_after_round_4_covers_a_failed_device_check(self):
        self.assertIn("or until the builder, asked after round 4 under **Review rounds**, says merge, which covers a failed device check too", device_checks_bullet())

    def test_a_real_device_criterion_needs_a_test_only_where_one_can_be_emulated(self):
        self.assertIn("a `(real device)` criterion gets an emulated test only if one is possible.", agent_page("implementer.md"))
        self.assertIn("each has its own test (a `(real device)` criterion: its emulated test, if one is possible).", agent_page("reviewer.md"))

    def test_the_compendium_states_the_criteria_and_device_check_rules(self):
        rules = compendium_section("shaping-a-build.md", "## Acceptance criteria and device checks")
        for rule in (
            "`/to-tickets` takes one that only invented input could meet to the builder as a question, and an `implementer` that still meets one leaves it unbuilt, builds the others and marks it *not met*.",
            "sends an unmet one back once, and asks the builder when it is still unmet or needs a decision.",
            "**A criterion that is not met, is partly met or has no evidence holds the merge.**",
            "**A criterion only a real device shows is checked when its work merges.** It is tagged `(real device)`; it does not hold the merge once its code is complete",
            "the build is not done until the builder has passed it or, asked after review round 4, says merge.",
            "The builder's pass or failure is recorded on the ticket's issue.",
            "A ticket with its own pull request is checked on a build of that pull request's base and stays open until the pass, or the builder's acceptance of the fault, is recorded.",
            "A pass lapses when a later commit of the build changes the code it checked, and the check is asked again; a failure after a clean final review reopens that review.",
        ):
            self.assertIn(rule, rules)

    def test_to_tickets_writes_each_criterion_against_what_exists_or_what_this_ticket_or_an_earlier_one_builds(self):
        self.assertIn("Write each acceptance criterion against something that exists, or that this ticket or an earlier one builds.", skill_text("to-tickets"))

    def test_the_breakdown_shows_each_criterion_and_asks_the_builder_about_invented_input(self):
        breakdown = skill_text("to-tickets").split("### 4. Quiz the user", 1)[1].split("### 5.", 1)[0]
        self.assertIn("- **Acceptance criteria**: each one, with its `(real device)` tag when it has one", breakdown)
        self.assertIn("- Could any criterion be met only with invented input?", breakdown)

    def test_the_implementer_marks_a_half_built_device_criterion_partly_met_and_an_unbuilt_one_not_met(self):
        self.assertIn("Use *awaiting the device check* only when the criterion's code is complete and its emulated test, if one is possible, passes; otherwise mark it *partly met*, or *not met* when none of it is built.", agent_report("implementer.md"))

    def test_the_implementer_is_done_without_a_device_pass_and_with_an_invention_only_criterion_left_unbuilt(self):
        self.assertIn("Done when every acceptance criterion has a passing test and evidence (a `(real device)` criterion: its emulated test, if one is possible, and what the builder checks on the device; a criterion left unbuilt because only invention could meet it: its *not met* mark and what meeting it would invent), the suite and gates are green", agent_page("implementer.md"))

    def test_implement_spec_sends_an_unmet_criterion_back_once_and_then_asks_the_builder(self):
        bullet = criteria_bullet()
        self.assertIn("Send it back once, to the same branch, in one `implementer` subagent, with the criterion and what is missing; the docs the criterion needs are in its doc scope.", bullet)
        self.assertIn("When it is still not met, or meeting it needs a decision, ask the builder (`standards` skill, *ask the builder*), record the answer on the ticket's issue and send it back with that answer.", bullet)

    def test_a_criterion_the_builder_drops_no_longer_holds_the_merge(self):
        self.assertIn("When the answer drops the criterion, it no longer holds the merge and nothing is sent back for it.", criteria_bullet())

    def test_a_criterion_awaiting_the_device_check_does_not_hold_the_merge(self):
        self.assertIn("A `(real device)` criterion marked *awaiting the device check* goes to **Device checks** and does not hold the merge.", criteria_bullet())

    def test_a_device_pass_lapses_when_the_build_changes_its_code_and_is_asked_again_before_the_build_is_done(self):
        self.assertIn("A pass lapses when a later commit of this build changes the code it checked: record that on the ticket's issue and put the criterion in the next ask, made at the latest before the build is reported done.", device_checks_bullet())

    def test_a_device_failure_on_integration_branch_work_is_a_hard_finding_and_step_9_waits_for_that_work_only(self):
        self.assertIn("For a ticket merged into the integration branch, a problem that fails a criterion is a hard finding for the next fix round (step 7's or step 8's), and step 9 waits until every `(real device)` criterion of such a ticket has", device_checks_bullet())

    def test_a_failed_device_check_the_builder_merges_over_is_listed_in_the_pr_body(self):
        self.assertIn("which covers a failed device check too: its issue is listed in the PR body like any remaining finding.", device_checks_bullet())

    def test_the_round_4_question_names_each_device_check_still_awaiting(self):
        self.assertIn("The question names each device check still awaiting, and the PR body lists it.", device_checks_bullet())

    def test_a_device_failure_after_step_8_is_clean_reopens_step_8(self):
        self.assertIn("For such a ticket, a failure reported after step 8 is clean reopens step 8: fix it as a blocking finding, which adds a round, and one reported after the builder said merge", device_checks_bullet())

    def test_a_device_failure_after_the_builder_said_merge_reopens_nothing(self):
        self.assertIn("and one reported after the builder said merge is filed and reopens nothing.", device_checks_bullet())

    def test_a_failed_check_on_an_own_pr_ticket_is_fixed_in_its_own_pr_unless_the_builder_accepts_the_fault(self):
        self.assertIn("unless the builder accepts the fault, a failed check is fixed on a new branch cut from that PR's base, which ships as its own PR with its own review rounds, and is then checked again.", device_checks_bullet())

    def test_the_section_intro_and_the_compendium_list_criteria_before_a_merge_and_device_checks(self):
        self.assertIn("The concurrency setting, criteria before a merge, device checks, where reviews run and what a hard failure triggers follow.", skill_text("implement-spec"))
        self.assertIn("the concurrency setting (`serial` unless the kickoff says otherwise), criteria before a merge, device checks, review before merge", compendium_section("components-and-setup.md", "- **`implement-spec` ends with a section of ours,**"))


if __name__ == "__main__":
    unittest.main()
