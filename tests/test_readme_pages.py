import os
import re
import tempfile
import unittest
from pathlib import Path

from doc_pages import FRONT_AND_PAGES, README, ROOT, text_of
from quality_gates.fences import Fences

HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
LINK = re.compile(r"""\]\(([^)\s]+)(?:\s+(?:"[^"]*"|'[^']*'))?\)""")
REFERENCE_LINK = re.compile(r"^ {0,3}\[[^\]^][^\]]*\]:[ \t]*(\S+)", re.MULTILINE)
LINE_ANCHOR = re.compile(r"L(\d+)(?:-L(\d+))?")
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


def spelled_exactly(folder, target):
    found = folder.resolve()
    for part in Path(target).parts:
        if part == "..":
            found = found.parent
        elif found.is_dir() and part in os.listdir(found):
            found = found / part
        else:
            return None
    return found


def lines_exist(path, anchor):
    match = LINE_ANCHOR.fullmatch(anchor)
    if not match:
        return False
    return all(1 <= int(number) <= len(text_of(path).splitlines()) for number in match.groups() if number)


def anchor_fault(found, anchor):
    if found.is_dir():
        return "a folder has no headings"
    if found.suffix == ".md":
        return "" if anchor in anchors(found) else "no such heading"
    return "" if lines_exist(found, anchor) else "no such line"


def link_fault(path, link):
    target, _, anchor = link.partition("#")
    found = spelled_exactly(path.parent, target) if target else path
    if found is None:
        return "no such file"
    return anchor_fault(found, anchor) if anchor else ""


def broken_links(path):
    text = prose(text_of(path))
    links = [link for link in (*LINK.findall(text), *REFERENCE_LINK.findall(text)) if not link.startswith(OUTSIDE)]
    faults = ((link, link_fault(path, link)) for link in links)
    return [f"{link}: {fault}" for link, fault in faults if fault]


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

    def test_a_link_to_a_line_of_a_source_file_resolves_only_when_the_line_exists(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "code.py").write_text("one\ntwo\n", encoding="utf-8")
            page = self.page_with(folder, "See [a](code.py#L2), [b](code.py#L1-L2), [c](code.py#L3) and [d](code.py#two).\n")
            self.assertEqual(broken_links(page), ["code.py#L3: no such line", "code.py#two: no such line"])

    def test_a_link_to_a_folder_with_an_anchor_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "part").mkdir()
            page = self.page_with(folder, "See [it](part/) and [there](part#top).\n")
            self.assertEqual(broken_links(page), ["part#top: a folder has no headings"])

    def test_a_link_with_a_title_is_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            page = self.page_with(folder, "See [a](gone.md \"Gone\") and [b](lost.md 'Lost').\n")
            self.assertEqual(broken_links(page), ["gone.md: no such file", "lost.md: no such file"])

    def test_the_target_of_a_reference_style_link_is_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            page = self.page_with(folder, "See [it][home] and [web][site].\n\n[home]: gone.md\n[site]: https://example.com\n")
            self.assertEqual(broken_links(page), ["gone.md: no such file"])

    def test_a_link_whose_path_differs_only_in_case_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "Other.md").write_text("# Other\n", encoding="utf-8")
            page = self.page_with(folder, "See [it](other.md).\n")
            self.assertEqual(broken_links(page), ["other.md: no such file"])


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
