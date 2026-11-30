import contextlib
import datetime
import io
import json
import tempfile
import os
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from quality_gates import manifest, upstream

OLD, NEW = "a" * 40, "b" * 40


class FakeGitHub:
    def __init__(self, head, files, fail=False):
        self.head, self.files, self.fail = head, files, fail

    def __call__(self, url, accept=None):
        if self.fail:
            raise upstream.FetchError("network down")
        if url.endswith("/commits/HEAD"):
            return self.head
        for (ref, path), text in self.files.items():
            if url.endswith(f"/{ref}/{path}"):
                return text
        return None


COPY = {"repo": "someone/skills", "commit": OLD, "kind": "copy",
        "files": {"skills/domain.md": "src/domain.md", "skills/labels.md": "src/labels.md"}}
ADAPTED = {"repo": "someone/skills", "commit": OLD, "kind": "adapted",
           "files": {"skills/tdd/SKILL.md": "src/skills/tdd/SKILL.md", "skills/tdd/tests.md": "src/skills/tdd/tests.md"}}
TDD_CHANGED = {(OLD, "skills/tdd/SKILL.md"): "red\n", (NEW, "skills/tdd/SKILL.md"): "red\ngreen\n",
               (OLD, "skills/tdd/tests.md"): "t", (NEW, "skills/tdd/tests.md"): "t"}
DOMAIN_CHANGED = {(OLD, "skills/domain.md"): "one\n", (NEW, "skills/domain.md"): "one\ntwo\n",
                  (OLD, "skills/labels.md"): "l", (NEW, "skills/labels.md"): "l"}


class Upstream(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.record = self.root / "record.json"
        self.recorded(COPY)

    def recorded(self, *sources):
        self.record.write_text(json.dumps({"sources": list(sources)}))

    def check(self, github, argv=()):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            upstream.main(list(argv), self.record, github, root=self.root)
        return stop.exception.code, out.getvalue() + err.getvalue()

    def test_a_missing_record_exits_3_with_one_plain_line_naming_the_file(self):
        self.record.unlink()
        self.assertEqual(self.check(FakeGitHub(OLD, {})), (3, f"qg-upstream: {self.record}: not found\n"))

    def test_an_upstream_at_the_recorded_commit_reports_nothing(self):
        code, out = self.check(FakeGitHub(OLD, {}))
        self.assertEqual((code, out), (0, "No watched upstream file has changed.\n"))

    def test_upstream_commits_that_leave_our_files_alone_report_nothing(self):
        same = {(OLD, "skills/domain.md"): "d", (NEW, "skills/domain.md"): "d",
                (OLD, "skills/labels.md"): "l", (NEW, "skills/labels.md"): "l"}
        self.assertEqual(self.check(FakeGitHub(NEW, same))[0], 0)

    def test_a_changed_copy_is_reported_under_replace_with_its_diff_and_how_to_replace_it(self):
        code, out = self.check(FakeGitHub(NEW, DOMAIN_CHANGED))
        self.assertEqual(code, 1)
        self.assertIn("## Replace: someone/skills: 1 watched file(s) changed, aaaaaaa → bbbbbbb", out)
        self.assertIn("### `skills/domain.md` → `src/domain.md`", out)
        self.assertIn("+two", out)
        self.assertNotIn("labels.md", out)
        self.assertIn(upstream.REPLACE, out)
        self.assertNotIn(upstream.CONSIDER, out)

    def test_a_change_upstream_of_an_adapted_skill_is_reported_under_consider_with_borrow_or_skip_and_nothing_to_redo(self):
        self.recorded(ADAPTED)
        code, out = self.check(FakeGitHub(NEW, TDD_CHANGED))
        self.assertEqual(code, 1)
        self.assertIn("## Consider: someone/skills: 1 watched file(s) changed, aaaaaaa → bbbbbbb", out)
        self.assertIn("+green", out)
        self.assertIn(upstream.CONSIDER, out)
        self.assertIn("*borrow* or *skip*", upstream.CONSIDER)
        self.assertNotIn(upstream.REPLACE, out)

    def test_replace_comes_before_consider_when_both_kinds_changed(self):
        self.recorded(ADAPTED, COPY)
        _, out = self.check(FakeGitHub(NEW, {**TDD_CHANGED, **DOMAIN_CHANGED}))
        self.assertLess(out.index("## Replace:"), out.index("## Consider:"))
        self.assertLess(out.index(upstream.REPLACE), out.index(upstream.CONSIDER))

    def test_the_instructions_come_before_the_diffs_so_cutting_a_long_report_keeps_them(self):
        self.recorded(ADAPTED, COPY)
        _, out = self.check(FakeGitHub(NEW, {**TDD_CHANGED, **DOMAIN_CHANGED}))
        self.assertLess(out.index(upstream.CONSIDER), out.index("## Replace:"))

    def test_replace_says_how_to_decline_an_update_and_consider_asks_for_a_one_line_summary_of_each_change(self):
        self.assertIn("decline an update, move `commit` alone in a PR that says why", upstream.REPLACE)
        self.assertIn("sum it up in one line", upstream.CONSIDER)

    def test_compare_prints_each_file_of_an_adapted_skill_from_upstream_head_to_ours(self):
        self.recorded(COPY, ADAPTED)
        (self.root / "src/skills/tdd").mkdir(parents=True)
        (self.root / "src/skills/tdd/SKILL.md").write_text("red\nrefactor\n")
        (self.root / "src/skills/tdd/tests.md").write_text("t")
        code, out = self.check(FakeGitHub(NEW, TDD_CHANGED), ["--compare", "tdd"])
        self.assertEqual(code, 0)
        self.assertIn("--- skills/tdd/SKILL.md@bbbbbbb (upstream)", out)
        self.assertIn("+++ src/skills/tdd/SKILL.md (ours)", out)
        self.assertIn("-green", out)
        self.assertIn("+refactor", out)
        self.assertIn("`skills/tdd/tests.md`: the same as upstream", out)

    def test_compare_of_a_skill_that_is_not_adapted_exits_4_naming_it(self):
        self.recorded(COPY, ADAPTED)
        code, out = self.check(FakeGitHub(NEW, {}), ["--compare", "domain"])
        self.assertEqual((code, out), (4, "qg-upstream: 'domain' is not an adapted skill in record.json\n"))

    def test_compare_names_a_file_upstream_has_deleted(self):
        self.recorded(ADAPTED)
        (self.root / "src/skills/tdd").mkdir(parents=True)
        (self.root / "src/skills/tdd/SKILL.md").write_text("red\n")
        (self.root / "src/skills/tdd/tests.md").write_text("t")
        code, out = self.check(FakeGitHub(NEW, {(NEW, "skills/tdd/SKILL.md"): "red\n"}), ["--compare", "tdd"])
        self.assertEqual(code, 0)
        self.assertIn("`skills/tdd/tests.md`: removed upstream", out)

    def test_compare_outside_a_checkout_names_each_missing_file_instead_of_crashing(self):
        self.recorded(ADAPTED)
        code, out = self.check(FakeGitHub(NEW, TDD_CHANGED), ["--compare", "tdd"])
        self.assertEqual(code, 0)
        self.assertIn("`src/skills/tdd/SKILL.md`: not found here; run `--compare` from a checkout of quality-gates", out)

    def test_compare_of_an_empty_name_exits_4_rather_than_printing_the_whole_report(self):
        self.recorded(ADAPTED)
        code, out = self.check(FakeGitHub(NEW, TDD_CHANGED), ["--compare", ""])
        self.assertEqual((code, out), (4, "qg-upstream: '' is not an adapted skill in record.json\n"))

    def test_an_agent_doc_template_belongs_to_setup_standards(self):
        self.assertEqual(upstream.skill_of("src/quality_gates/agent_doc_templates/domain.md"), "setup-standards")

    def test_a_file_deleted_upstream_is_reported_as_removed(self):
        files = {(OLD, "skills/domain.md"): "d", (OLD, "skills/labels.md"): "l", (NEW, "skills/labels.md"): "l"}
        code, out = self.check(FakeGitHub(NEW, files))
        self.assertEqual(code, 1)
        self.assertIn("removed upstream", out)

    def test_github_unreachable_exits_2_rather_than_reporting_no_change(self):
        code, out = self.check(FakeGitHub(NEW, {}, fail=True))
        self.assertEqual(code, 2)
        self.assertIn("network down", out)

    def test_the_shipped_record_names_only_files_that_exist_here(self):
        repo = Path(__file__).resolve().parents[1]
        for source in manifest.load_sources():
            for local in source.files.values():
                self.assertTrue((repo / local).is_file(), local)


REPO = Path(__file__).resolve().parents[1]


def skills_of(kind):
    return {upstream.skill_of(local) for source in manifest.load_sources() if source.kind == kind
            for local in source.files.values()} - {None}


class ShippedRecord(unittest.TestCase):
    def test_a_skill_is_either_a_copy_or_adapted_never_both(self):
        self.assertEqual(skills_of("copy") & skills_of("adapted"), set())

    def test_every_skill_we_have_edited_is_adapted(self):
        self.assertTrue({"implement", "implement-spec", "tdd", "review-against-spec", "to-tickets", "retro",
                         "setup-standards", "standards"} <= skills_of("adapted"))

    def test_the_edited_github_issue_tracker_template_is_adapted_so_an_update_cannot_overwrite_it(self):
        adapted = {local for source in manifest.load_sources() if source.kind == "adapted" for local in source.files.values()}
        self.assertIn("src/quality_gates/agent_doc_templates/issue-tracker-github.md", adapted)

    def test_every_adapted_skill_has_a_differences_page_naming_the_upstream_commit_it_was_last_compared_against(self):
        for source in manifest.load_sources():
            if source.kind != "adapted":
                continue
            for skill in {upstream.skill_of(local) for local in source.files.values()} - {None}:
                page = REPO / "docs" / "adapted" / f"{skill}.md"
                self.assertTrue(page.is_file(), skill)
                self.assertIn(f"`{source.commit[:upstream.SHORT_SHA]}`", page.read_text(encoding="utf-8"), skill)


TODAY = datetime.date(2026, 11, 1)


def admission(name, **fields):
    return dict({"name": name, "kind": "dependency", "licence": "MIT", "practice": "Maintained by one person."}, **fields)


class Upkeep(unittest.TestCase):
    def setUp(self):
        self.components = Path(tempfile.mkdtemp()) / "outside-sources.json"

    def check(self, *admissions):
        self.components.write_text(json.dumps({"format_version": 2, "admissions": list(admissions), "components": []}))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            upstream.main(["--upkeep"], components_path=self.components, today=TODAY)
        return stop.exception.code, out.getvalue() + err.getvalue()

    def test_a_source_whose_last_release_is_13_months_old_and_not_stable_is_reported_with_how_to_renew_it(self):
        code, out = self.check(admission("radon", last_release="2025-10-01"))
        self.assertEqual(code, 1)
        self.assertIn("radon: no release recorded since 2025-10-01 (13 months)", out)
        self.assertIn("mark it stable with the reason", out)

    def test_the_upkeep_report_says_it_read_the_recorded_date_and_not_the_source(self):
        _, out = self.check(admission("radon", last_release="2025-10-01"))
        self.assertIn("This check reads the `last_release` recorded in `components.json`; it does not ask the source.", out)

    def test_a_source_marked_stable_is_not_reported(self):
        code, out = self.check(admission("radon", stable="A finished algorithm."))
        self.assertEqual((code, out), (0, "No outside source has gone quiet.\n"))

    def test_a_source_released_11_months_ago_is_not_reported(self):
        code, _ = self.check(admission("radon", last_release="2025-12-01"))
        self.assertEqual(code, 0)

    def test_only_the_quiet_sources_among_several_are_reported(self):
        code, out = self.check(admission("radon", last_release="2025-10-01"), admission("lizard", last_release="2026-10-24"))
        self.assertEqual(code, 1)
        self.assertIn("radon", out)
        self.assertNotIn("lizard", out)

    def test_a_malformed_manifest_exits_3_with_one_plain_line_naming_the_file(self):
        self.components.write_text("{")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            upstream.main(["--upkeep"], components_path=self.components, today=TODAY)
        self.assertEqual(stop.exception.code, 3)
        self.assertTrue(err.getvalue().startswith(f"qg-upstream: {self.components}: not valid JSON"))


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class GitHubFetch(unittest.TestCase):
    def fetch(self, outcome, url="https://api.github.com/repos/a/b/commits/HEAD", token=None):
        seen = []

        def urlopen(request, timeout):
            seen.append(request)
            if isinstance(outcome, Exception):
                raise outcome
            return Reply(outcome)

        env = {"GITHUB_TOKEN": token} if token else {}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch("urllib.request.urlopen", urlopen):
            return upstream.github_fetch(url), seen[0]

    def test_a_reply_is_returned_as_text(self):
        self.assertEqual(self.fetch(b"abc\n")[0], "abc\n")

    def test_a_token_is_sent_to_the_api_only(self):
        api = self.fetch(b"", token="t")[1]
        raw = self.fetch(b"", url="https://raw.githubusercontent.com/a/b/c/f", token="t")[1]
        self.assertEqual(api.get_header("Authorization"), "Bearer t")
        self.assertIsNone(raw.get_header("Authorization"))

    def test_a_missing_file_is_none(self):
        error = urllib.error.HTTPError("u", upstream.NOT_FOUND, "Not Found", {}, None)
        self.assertIsNone(self.fetch(error)[0])

    def test_any_other_http_error_is_a_fetch_error(self):
        error = urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
        with self.assertRaisesRegex(upstream.FetchError, "HTTP 403"):
            self.fetch(error)

    def test_a_caught_http_error_is_closed_so_nothing_is_left_to_warn_when_it_is_collected(self):
        for code in (upstream.NOT_FOUND, 403):
            with self.subTest(code=code):
                body = io.BytesIO()
                error = urllib.error.HTTPError("u", code, "reason", {}, body)
                with contextlib.suppress(upstream.FetchError):
                    self.fetch(error)
                self.assertTrue(body.closed)

    def test_no_network_is_a_fetch_error(self):
        with self.assertRaisesRegex(upstream.FetchError, "offline"):
            self.fetch(urllib.error.URLError("offline"))


if __name__ == "__main__":
    unittest.main()
