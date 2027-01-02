import re
import unittest

from doc_pages import ROOT, text_of

PAGE = ROOT / "docs/agents/wording-pairs.md"
LINK = "[wording pair](docs/agents/wording-pairs.md)"
LINK_TO_SEVERAL = "[wording pairs](docs/agents/wording-pairs.md)"
MOST_PAIRS = 10
AGREED_PAIRS = 7
COLUMNS = 4
PARTS = ("number", "rejected sentence", "accepted sentence", "reason", "issue number")
ISSUE_AT_END = re.compile(r"^(.*?)\s*(\(#\d+\))?$")
REASONS = {
    12: f"Reason: reviews rejected sentences like these; compare each new or changed sentence with every {LINK}. Source:",
    13: f"Reason: a change left sentences like {LINK_TO_SEVERAL} 4 and 6 behind. Source:",
    14: f"Reason: {LINK} 1 took three review rounds (#393). Source:",
}


def pairs(text):
    rows = [line for line in text.splitlines() if line.startswith("|")][2:]
    return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]


def faults_of(pair):
    if len(pair) != COLUMNS:
        return [f"{len(pair)} columns, not {COLUMNS}"]
    *sentences, why = pair
    return [f"no {part}" for part, text in zip(PARTS, [*sentences, *ISSUE_AT_END.match(why).groups()]) if not text]


def problems(text):
    found = pairs(text)
    too_many = [f"{len(found)} pairs, at most {MOST_PAIRS}: replace one"] if len(found) > MOST_PAIRS else []
    return too_many + [f"pair {pair[0]}: {fault}" for pair in found for fault in faults_of(pair)]


def page_of(*rows):
    return "\n".join(["| # | Rejected | Accepted | Why |", "|---|---|---|---|", *rows])


class WordingPairs(unittest.TestCase):
    def test_the_page_holds_the_agreed_pairs_and_every_pair_is_whole(self):
        text = text_of(PAGE)
        self.assertGreaterEqual(len(pairs(text)), AGREED_PAIRS)
        self.assertEqual(problems(text), [])

    def test_ten_pairs_pass_and_an_eleventh_fails(self):
        row = "| 1 | old | new | why (#1) |"
        self.assertEqual(problems(page_of(*[row] * 10)), [])
        self.assertEqual(problems(page_of(*[row] * 11)), ["11 pairs, at most 10: replace one"])

    def test_a_pair_without_one_of_its_parts_is_named(self):
        for row, missing in (("| 3 |  | new | why (#1) |", ["rejected sentence"]), ("| 3 | old |  | why (#1) |", ["accepted sentence"]),
                             ("| 3 | old | new |  |", ["reason", "issue number"]), ("| 3 | old | new | why |", ["issue number"]),
                             ("| 3 | old | new | (#1) |", ["reason"])):
            with self.subTest(row=row):
                self.assertEqual(problems(page_of(row)), [f"pair 3: no {part}" for part in missing])

    def test_a_pair_with_a_column_left_out_or_added_is_named(self):
        for row in ("| 3 | old | why (#1) |", "| 3 | why (#1) |", "| 3 | old | new | why (#1) | more |"):
            with self.subTest(row=row):
                self.assertEqual(problems(page_of(row)), [f"pair 3: {row.count('|') - 1} columns, not 4"])

    def test_rules_12_to_14_give_a_wording_pair_as_their_reason(self):
        standards = " ".join(text_of(ROOT / "CODING_STANDARDS.md").split())
        for number, reason in REASONS.items():
            with self.subTest(rule=number):
                rule = standards.split(f" {number}. **", 1)[1].split(f" {number + 1}. **", 1)[0]
                self.assertIn(reason, rule)


if __name__ == "__main__":
    unittest.main()
