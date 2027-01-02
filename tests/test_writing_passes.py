import re
import unittest

from doc_pages import RELEASING, ROOT, text_of
from quality_gates import skills_sync

SHIPPED_SKILLS = ROOT / "src/quality_gates/skills"
UNSLOP = SHIPPED_SKILLS / "unslop"
COMPENDIUM_PAGE = ROOT / "docs/adr/how-standards-are-made.md"

PASS_RULE = (
    "17. **New prose gets the pass for its reader before review.** Text in a skill, an agent, `CLAUDE.md`, "
    "`CODING_STANDARDS.md`, the glossary or the compendium gets `writing-for-agents`. Text in the README or a docs page "
    "it links, compendium pages aside, gets `unslop`. Wording the builder is asked to agree gets its pass first. Apart from the "
    "whole-file review below, a pass covers only the text the branch adds or rewrites, and changes no fact, exit code, "
    "message a command prints or sentence the builder agreed. A style point alone never blocks a merge."
)
WHOLE_FILE_RULE = (
    "**A change that adds to a skill, an agent, this file or a compendium page also gets one `writing-for-agents` review "
    "of the whole file,** once per pull request, after its last ticket and before its first review round, and not again "
    "in fix rounds. The review asks: - Does something already say this? - Does the addition make anything else outdated "
    "or unnecessary? - Should some of it move to a page read only when needed? The pull request's Evidence section says "
    "what was removed or merged, or why nothing was. The review cuts or merges a sentence the builder agreed only when "
    "another sentence still says the same thing; any other change to it goes to the builder. A clean-up of text the "
    "addition does not touch, repeat or outdate is filed as its own issue. Word-for-word copies are left alone: skills "
    "copied unchanged from upstream, generated `references/` pages, and sentences a test holds the same in several files."
)
WHOLE_FILE_RECORD = (
    "A change that adds to a skill, an agent, `CODING_STANDARDS.md` or a compendium page also gets one "
    "`writing-for-agents` review of the whole file, as rule 17 says."
)
RELEASE_PASS = (
    "Before you tag, read the version's CHANGELOG section as one text and give it a `writing-for-agents` pass, then an "
    "`unslop` pass. State the pin steps once, at the top, and link to detail another page holds. The release page uses "
    "the same text, with full links. If a tag went out without the passes, leave the tag and correct the CHANGELOG on "
    "`main` and the release page."
)
DASH_RULE = (
    "Use a period or a comma. A dash stays only where a fixed format or an exact quote already has one, such as a "
    "CHANGELOG version heading or a command's output. Give a new format a colon or a period instead."
)
TERM_RULE = 'Use the concrete word. A word this repo uses as a term, such as "ratchet", stays.'


def flat(path):
    return " ".join(text_of(path).split())


def unslop_rule(number):
    return re.search(rf"^{number}\. (.+)$", text_of(UNSLOP / "SKILL.md"), re.MULTILINE).group(1)


class WritingPasses(unittest.TestCase):
    def test_the_coding_standards_give_new_prose_the_pass_for_its_reader(self):
        self.assertIn(PASS_RULE, flat(ROOT / "CODING_STANDARDS.md"))

    def test_rule_17_gives_a_file_a_change_adds_to_one_whole_file_review(self):
        rule_17 = flat(ROOT / "CODING_STANDARDS.md").split(" 17. ", 1)[1].split(" ## Tests", 1)[0]
        self.assertIn(WHOLE_FILE_RULE, rule_17)

    def test_the_compendium_records_the_whole_file_review(self):
        self.assertIn(WHOLE_FILE_RECORD, flat(COMPENDIUM_PAGE))

    def test_the_release_steps_give_the_changelog_section_both_passes_before_the_tag(self):
        page = flat(RELEASING)
        self.assertIn(RELEASE_PASS, page)
        self.assertIn("give the CHANGELOG section its writing passes, tag `vX.Y.Z`", page)

    def test_the_compendium_points_at_the_rule_and_the_release_step(self):
        page = flat(COMPENDIUM_PAGE)
        self.assertIn("Which text gets which pass is rule 17 of [`CODING_STANDARDS.md`](../../CODING_STANDARDS.md)", page)
        self.assertIn("a release note gets both before the tag, as [the releasing page](../releasing.md#releasing) says", page)

    def test_an_agent_can_start_unslop(self):
        header = text_of(UNSLOP / "SKILL.md").split("---")[1]
        self.assertIn("name: unslop", header)
        self.assertIn("Use on release notes, the README and its docs pages", header)
        self.assertNotIn("disable-model-invocation", header)

    def test_unslop_keeps_a_dash_only_in_a_fixed_format_or_an_exact_quote(self):
        self.assertTrue(unslop_rule(13).endswith(DASH_RULE))

    def test_unslop_keeps_a_word_the_repo_uses_as_a_term(self):
        self.assertTrue(unslop_rule(26).endswith(TERM_RULE))

    def test_unslop_names_its_source_and_carries_its_licence(self):
        self.assertIn("Lauren Tan, MIT; LICENSE-pstack", text_of(UNSLOP / "SKILL.md"))
        self.assertEqual(text_of(UNSLOP / "LICENSE-pstack"), text_of(SHIPPED_SKILLS / "standards/LICENSE-pstack"))

    def test_consumers_receive_unslop(self):
        self.assertIn("unslop", skills_sync.skill_names(skills_sync.SHIPPED))


if __name__ == "__main__":
    unittest.main()
