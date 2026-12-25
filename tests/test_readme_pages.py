import re
import tempfile
import unittest
from pathlib import Path

from doc_pages import FRONT_AND_PAGES, README, ROOT, text_of
from quality_gates.fences import Fences

HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
LINK = re.compile(r"\]\(([^)\s]+)\)")
INLINE_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
SLUG_DROPS = re.compile(r"[^\w\- ]")
OUTSIDE = ("http://", "https://", "mailto:")


def prose(text):
    fences = Fences()
    return "\n".join(line for line in text.splitlines() if not fences.inside(line))


def slug(heading):
    plain = INLINE_LINK.sub(r"\1", heading).replace("`", "").replace("*", "")
    return SLUG_DROPS.sub("", plain.lower()).replace(" ", "-")


def anchors(path):
    seen = {}
    found = set()
    for heading in HEADING.findall(prose(text_of(path))):
        base = slug(heading)
        found.add(base if base not in seen else f"{base}-{seen[base]}")
        seen[base] = seen.get(base, 0) + 1
    return found


def broken_links(path):
    broken = []
    for link in LINK.findall(prose(text_of(path))):
        if link.startswith(OUTSIDE):
            continue
        target, _, anchor = link.partition("#")
        found = (path.parent / target).resolve() if target else path
        if not found.exists():
            broken.append(f"{link}: no such file")
        elif anchor and anchor not in anchors(found):
            broken.append(f"{link}: no such heading")
    return broken


class SlugsFollowGitHub(unittest.TestCase):
    def test_a_heading_with_code_and_a_colon_becomes_a_hyphenated_lower_case_slug(self):
        self.assertEqual(slug("`comment-debt`: no new comments"), "comment-debt-no-new-comments")

    def test_a_second_heading_with_the_same_text_gets_a_numbered_slug(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.md"
            page.write_text("# Same\n\n## Same\n", encoding="utf-8")
            self.assertEqual(anchors(page), {"same", "same-1"})

    def test_a_hash_line_inside_a_code_fence_is_not_a_heading(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "page.md"
            page.write_text("# Real\n\n```bash\n# not a heading\n```\n", encoding="utf-8")
            self.assertEqual(anchors(page), {"real"})


class LinkCheckFindsBrokenLinks(unittest.TestCase):
    def page_with(self, folder, text):
        page = Path(folder) / "page.md"
        page.write_text(text, encoding="utf-8")
        return page

    def test_a_link_to_a_missing_file_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            page = self.page_with(folder, "See [gone](missing.md).\n")
            self.assertEqual(broken_links(page), ["missing.md: no such file"])

    def test_a_link_to_a_missing_heading_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            page = self.page_with(folder, "# Here\n\nSee [there](#nowhere).\n")
            self.assertEqual(broken_links(page), ["#nowhere: no such heading"])

    def test_a_link_to_a_heading_in_another_file_resolves(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "other.md").write_text("## Other part\n", encoding="utf-8")
            page = self.page_with(folder, "See [it](other.md#other-part) and [web](https://example.com/x#y).\n")
            self.assertEqual(broken_links(page), [])


class EveryLinkInTheReadmeAndItsPagesResolves(unittest.TestCase):
    def test_the_readme_and_the_four_pages_exist(self):
        for path in FRONT_AND_PAGES:
            self.assertTrue(path.is_file(), path.relative_to(ROOT).as_posix())

    def test_every_relative_link_and_anchor_in_the_readme_and_the_four_pages_reaches_a_file_and_a_heading(self):
        for path in FRONT_AND_PAGES:
            with self.subTest(page=path.relative_to(ROOT).as_posix()):
                self.assertEqual(broken_links(path), [])

    def test_every_relative_link_and_anchor_in_the_compendium_its_decision_log_and_the_adapted_pages_resolves(self):
        docs = ROOT / "docs"
        for path in (*sorted((docs / "adr").glob("*.md")), docs / "adr/archive/decision-log.md", *sorted((docs / "adapted").glob("*.md"))):
            with self.subTest(page=path.relative_to(ROOT).as_posix()):
                self.assertEqual(broken_links(path), [])

    def test_the_readme_links_the_cloud_session_setup_by_its_anchor(self):
        self.assertIn("(docs/setup.md#from-a-cloud-session)", text_of(README))


if __name__ == "__main__":
    unittest.main()
