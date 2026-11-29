import builtins
import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from quality_gates import comment_debt as cd
from quality_gates import code_reader, ratchet, setup_choices
from test_project_files import recorded_convention_ids

REPO = Path(__file__).resolve().parents[1]


def python_debt(source):
    return cd.LANGUAGES['python'].reading(source, ()).debt


def comment_findings_of(root):
    return cd.comment_findings(cd.measure(root, cd.checked_files(root)))


class CountingTest(unittest.TestCase):

    def test_a_hash_comment_on_its_own_line_is_debt(self):
        self.assertEqual(list(python_debt('x = 1\n# why\ny = 2\n')), [2])

    def test_a_trailing_comment_is_debt(self):
        self.assertEqual(list(python_debt('x = 1  # why\n')), [1])

    def test_every_line_of_a_docstring_is_debt(self):
        source = 'def f():\n    """One.\n\n    Two.\n    """\n    return 1\n'
        self.assertEqual(list(python_debt(source)), [2, 3, 4, 5])

    def test_a_bare_string_used_as_a_comment_is_debt(self):
        source = 'def f():\n    x = 1\n    "why"\n    return x\n'
        self.assertEqual(list(python_debt(source)), [3])

    def test_a_hash_inside_a_string_is_not_a_comment(self):
        self.assertEqual(list(python_debt('url = "a#b"\ncolour = "#fff"\n')), [])

    def test_a_string_that_is_assigned_is_not_debt(self):
        self.assertEqual(list(python_debt('HELP = """usage"""\n')), [])

    def test_a_shebang_and_a_coding_cookie_are_exempt(self):
        source = '#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nx = 1\n'
        self.assertEqual(list(python_debt(source)), [])

    def test_a_shebang_after_line_one_is_debt(self):
        self.assertEqual(list(python_debt('x = 1\n#!/bin/sh\n')), [2])

    def test_a_bare_pragma_is_exempt(self):
        source = (
            'import a  # noqa: E402\n'
            'import b  # noqa: E402, F401\n'
            'x = 1  # type: ignore[valid-type]\n'
            'if y:  # prag' 'ma: no cover\n'
            '    pass\n'
        )
        self.assertEqual(list(python_debt(source)), [])

    def test_a_pragma_that_carries_prose_is_debt(self):
        self.assertEqual(list(python_debt('import a  # noqa: E402  (path set above)\n')), [1])


def rust_lines(source, conventions=()):
    return list(cd.LANGUAGES['rust'].reading(source, conventions).debt)


SILENCERS_TO_COME = (
    '# prag' 'ma: no cover', '# prag' 'ma: no branch',
    '#[allow(clippy::cognitive_complexity)]', '', 'x = 1',
)


class SilencerKindTest(unittest.TestCase):

    def test_every_language_of_the_comment_gate_has_a_silencer_reader(self):
        for name, row in cd.LANGUAGES.items():
            with self.subTest(name):
                self.assertTrue(callable(row.silencer))

    def test_no_other_language_silences_anything_yet(self):
        for name, row in cd.LANGUAGES.items():
            if name in ('python', 'typescript', 'swift', 'rust'):
                continue
            for line in SILENCERS_TO_COME:
                with self.subTest(name=name, line=line):
                    self.assertEqual(cd.LANGUAGES[name].reading(line + '\n', ()).silencers, ())


class RustCountingTest(unittest.TestCase):

    def test_doc_comments_count_on_every_line(self):
        source = '//! Crate.\n/// Item.\n/** Block\n    doc. */\n/*! Inner. */\nfn f() {}\n'
        self.assertEqual(rust_lines(source), [1, 2, 3, 4, 5])

    def test_a_block_comment_counts_once_per_line(self):
        source = 'fn f() -> i32 {\n    /* this whole\n       block is a comment */\n    4\n}\n'
        self.assertEqual(rust_lines(source), [2, 3])

    def test_a_nested_block_comment_counts_until_its_outer_comment_closes(self):
        self.assertEqual(rust_lines('/* a\n/* b */\nc */\nfn f() {}\n'), [1, 2, 3])

    def test_a_raw_string_holding_slashes_is_not_a_comment(self):
        source = 'let a = r#"path "a//b" and // here"#;\nlet b = br#"x "//" y"#;\nlet c = r"/* x";\nlet d = cr#"x "//" y"#;\n'
        self.assertEqual(rust_lines(source), [])

    def test_slashes_in_strings_byte_strings_and_char_literals_are_not_comments(self):
        source = ('let a = "https://example.com";\nlet b = b"//";\nlet c = format!("{}//{}", 1, 2);\n'
                  "let d = '\"'; let e = \"//\";\nlet f = b'\"'; let g = b\"//\";\n"
                  "let h = '\\''; let i = \"'//'\";\nlet j = '\\\"'; let k = \"//\";\n")
        self.assertEqual(rust_lines(source), [])

    def test_a_lifetime_is_not_the_start_of_a_char_literal(self):
        source = "struct S<'a> { t: &'a str }\nfn f<'a>(s: &'a str) -> &'a str { s } // it's why\n"
        self.assertEqual(rust_lines(source), [2])

    def test_a_trailing_comment_counts(self):
        self.assertEqual(rust_lines('let x = 1; // why\n'), [1])

    def test_a_bare_generated_marker_is_exempt_and_one_that_carries_prose_counts(self):
        self.assertEqual(rust_lines('// @generated\nfn f() {}\n'), [])
        self.assertEqual(rust_lines('// @generated by build.rs, edit it freely\nfn f() {}\n'), [1])


SAFETY = ['rust-safety']


class RustSafetyTest(unittest.TestCase):

    def test_a_safety_comment_and_its_following_lines_above_an_unsafe_block_are_allowed_only_when_switched_on(self):
        source = 'fn f() {\n    // SAFETY: the pointer is live.\n    // It came from a reference.\n    unsafe {\n    }\n}\n'
        self.assertEqual(rust_lines(source, SAFETY), [])
        self.assertEqual(rust_lines(source), [2, 3])

    def test_a_safety_comment_above_a_line_holding_an_unsafe_block_is_allowed(self):
        self.assertEqual(rust_lines('// SAFETY: from AppKit.\nlet ev = unsafe { event.as_ref() };\n', SAFETY), [])

    def test_a_safety_comment_above_an_unsafe_impl_is_allowed(self):
        self.assertEqual(rust_lines('// SAFETY: no shared state.\nunsafe impl Send for S {}\n', SAFETY), [])

    def test_a_safety_comment_above_anything_else_counts(self):
        for below in ('pub unsafe fn f() {}', 'let value = 1;', '', '// SAFETY: again', 'let s = "unsafe {";'):
            with self.subTest(below=below):
                self.assertIn(1, rust_lines(f'// SAFETY: why.\n{below}\nfn g() {{}}\n', SAFETY))

    def test_a_comment_above_the_safety_comment_still_counts(self):
        self.assertEqual(rust_lines('// note\n// SAFETY: why.\nunsafe {}\n', SAFETY), [1])

    def test_a_safety_comment_that_is_not_a_plain_line_comment_on_its_own_line_counts(self):
        for comment in ('let a = 1; // SAFETY: why.', '/// SAFETY: why.', '/* SAFETY: why. */'):
            with self.subTest(comment=comment):
                self.assertEqual(rust_lines(f'{comment}\nunsafe {{}}\n', SAFETY), [1])

    def test_the_conventions_the_gate_allows_are_exactly_those_the_conventions_page_records(self):
        allowed = {name for row in cd.LANGUAGES.values() if row.syntax for name in row.syntax.conventions}
        self.assertEqual(sorted(allowed), sorted(recorded_convention_ids()))

    def test_a_doc_or_block_comment_ends_the_lines_that_follow_a_safety_comment(self):
        for follower in ('/// more', '/* more */'):
            with self.subTest(follower=follower):
                self.assertEqual(rust_lines(f'// SAFETY: why.\n{follower}\nunsafe {{}}\n', SAFETY), [1, 2])


RUST_FIXTURES = REPO / 'tests' / 'fixtures' / 'rust'


class LocalBarRustFixturesTest(unittest.TestCase):

    def fixture(self, name):
        return (RUST_FIXTURES / name).read_text(encoding='utf-8')

    def test_each_localbar_fixture_passes_or_fails_as_its_name_says_with_rust_safety_on(self):
        names = sorted(path.name for path in RUST_FIXTURES.glob('*.rs'))
        self.assertEqual(len(names), 10)
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(rust_lines(self.fixture(name), SAFETY) == [], name.startswith('pass_'))

    def test_the_multiline_safety_fixture_passes_only_with_rust_safety_on(self):
        self.assertEqual(rust_lines(self.fixture('pass_safety_multiline.rs'), SAFETY), [])
        self.assertEqual(rust_lines(self.fixture('pass_safety_multiline.rs')), [2, 3, 4])

    def test_a_stray_comment_after_a_safety_comment_fails_even_with_rust_safety_on(self):
        self.assertEqual(rust_lines(self.fixture('fail_stray_after_safety.rs'), SAFETY), [2, 4])


def typescript_lines(source):
    return list(cd.LANGUAGES['typescript'].reading(source, ()).debt)


class TypeScriptCountingTest(unittest.TestCase):

    def test_a_doc_comment_counts_on_every_line(self):
        source = '/**\n * Adds.\n */\nexport function add(a: number, b: number) { return a + b }\n'
        self.assertEqual(typescript_lines(source), [1, 2, 3])
        self.assertEqual([c.kind for c in code_reader.read(source, cd.TYPESCRIPT.syntax).comments], ['doc'])

    def test_a_triple_slash_reference_directive_counts_as_a_doc_comment(self):
        source = '/// <reference types="node" />\nconst a = 1\n'
        self.assertEqual(typescript_lines(source), [1])
        self.assertEqual([c.kind for c in code_reader.read(source, cd.TYPESCRIPT.syntax).comments], ['doc'])

    def test_slashes_in_a_regex_literal_are_not_a_comment(self):
        source = ('const a = /a\\/\\/b/\nconst b = [/https?:\\/\\//g, /[/]/]\nif (/x\\/\\//.test(s)) {}\n'
                  'return /\\/\\/ x/i\nconst c = x / 2 // half\n')
        self.assertEqual(typescript_lines(source), [5])

    def test_a_slash_after_an_increment_a_decrement_or_a_name_spelled_like_a_keyword_divides(self):
        for line in ('let y = x++ / 2; // c /', 'let y = i-- / 2; // c /', 'const y = i++ / 2 // half',
                     'let of = 4; let y = of / 2; // c /', 'let y = a.return / 2; // c /',
                     'let y = $typeof / 2; // c /', 'let y = a?.delete / 2; // c /', 'let y = this.#in / 2; // c /'):
            with self.subTest(line=line):
                self.assertEqual(typescript_lines(f'{line}\n'), [1])

    def test_a_slash_after_a_keyword_that_takes_a_value_opens_a_regex(self):
        for line in ('return /\\/\\/ x/i', 'x = typeof /a\\/\\//', 'yield /\\/\\//g', 'if (a) {} else /\\/\\//.test(s)',
                     'let y = a + /\\/\\//.source.length', 'let y = a - /\\/\\//.source.length'):
            with self.subTest(line=line):
                self.assertEqual(typescript_lines(f'{line}\n'), [])

    def test_a_slash_after_a_for_of_head_or_a_spaced_less_than_opens_a_regex(self):
        for line in ('for (const m of /a\\/\\//g.exec(s)) {} // c', 'for (let [k, v] of /a\\/\\//g.exec(s)) {} // c',
                     'x = a < /\\/\\//.source.length // c'):
            with self.subTest(line=line):
                comments = code_reader.read(f'{line}\n', cd.TYPESCRIPT.syntax).comments
                self.assertEqual([comment.text for comment in comments], ['// c'])

    def test_a_closing_jsx_tag_does_not_open_a_regex_so_a_comment_after_it_counts(self):
        for line in ('const a = <b>x</b>; // note', '<a href="/x">link</a>; // why'):
            with self.subTest(line=line):
                self.assertEqual(typescript_lines(f'{line}\n'), [1])

    def test_slashes_in_strings_and_template_literals_are_not_a_comment_however_deep_the_interpolation(self):
        source = ("const a = 'it\\'s // here', b = \"// \\\" //\"\n"
                  "const c = `http://${host}:${port}/api // not a comment`\n"
                  "const d = `${items.map((i) => `${i.name} // ${ {k: '}'}.k }`)} //`\n"
                  "const e = `one\n// two ${'`'} \\` // three\n` // four\n")
        self.assertEqual(typescript_lines(source), [6])

    def test_a_comment_inside_an_interpolation_counts(self):
        self.assertEqual(typescript_lines('const a = `x ${ /* why */ y } z`\n'), [1])

    def test_a_bare_pragma_is_exempt(self):
        for pragma in ('// eslint-disable-next-line no-console', '/* eslint-disable */',
                       '/* eslint-disable no-alert, @typescript-eslint/no-explicit-any */',
                       '// eslint-disable-line', '/* eslint-enable no-alert */', '// @ts-expect-error',
                       '// @ts-ignore', '// prettier-ignore'):
            with self.subTest(pragma=pragma):
                self.assertEqual(typescript_lines(f'{pragma}\nconst a = 1\n'), [])

    def test_a_pragma_that_carries_prose_counts(self):
        for pragma in ('// eslint-disable-next-line no-console -- the CLI prints', '// @ts-expect-error: wrong types',
                       '// @ts-ignore because the types lag', '// prettier-ignore the table'):
            with self.subTest(pragma=pragma):
                self.assertEqual(typescript_lines(f'{pragma}\nconst a = 1\n'), [1])


TYPESCRIPT_FIXTURES = REPO / 'tests' / 'fixtures' / 'typescript'


class LocalBarTypeScriptFixturesTest(unittest.TestCase):

    def test_each_localbar_fixture_passes_or_fails_as_its_name_says(self):
        paths = sorted(TYPESCRIPT_FIXTURES.glob('pass_*.ts')) + sorted(TYPESCRIPT_FIXTURES.glob('fail_*.ts'))
        self.assertEqual([path.name for path in paths], ['pass_template_literal.ts', 'pass_ts_regex.ts'])
        for path in paths:
            with self.subTest(name=path.name):
                self.assertEqual(typescript_lines(path.read_text(encoding='utf-8')) == [], path.name.startswith('pass_'))


def swift_lines(source):
    return list(cd.LANGUAGES['swift'].reading(source, ()).debt)


class SwiftCountingTest(unittest.TestCase):

    def test_a_mark_comment_counts(self):
        self.assertEqual(swift_lines('// MARK: - Layout\nfunc layout() {}\n'), [1])

    def test_a_nested_block_comment_counts_once_per_line_until_its_outer_comment_closes(self):
        self.assertEqual(swift_lines('/* a\n/* b */\nc */\nlet x = 1 /* d /* e */ f */\n'), [1, 2, 3, 4])

    def test_doc_comments_count_on_every_line(self):
        self.assertEqual(swift_lines('/// Adds.\n/** Block\n doc. */\nfunc add() {}\n'), [1, 2, 3])

    def test_a_bare_swiftlint_enable_is_exempt_and_one_that_carries_prose_counts(self):
        for pragma in ('// swiftlint:enable force_cast', '// swiftlint:enable', '// swiftlint:enable force_cast line_length'):
            with self.subTest(pragma=pragma):
                self.assertEqual(swift_lines(f'{pragma}\nlet a = 1\n'), [])
        self.assertEqual(swift_lines('// swiftlint:enable force_cast, the API returns Any\nlet a = 1\n'), [1])

    def test_slashes_in_strings_and_interpolations_are_not_a_comment(self):
        source = ('let a = "https://x // \\" //"\nlet b = "\\(dict["k // v"] ?? "//") // \\(f(g(1)))" // why\n'
                  'let c = """\n  // inside\n  \\(x) "// still"\n  """\nlet d = #"raw \\(no) // "quoted" "#\n'
                  'let e = "\\( /* inner */ x)"\nlet f = "\\(g(1)) // not \\(x)"\n')
        self.assertEqual(swift_lines(source), [2, 8])

    def test_a_comment_inside_a_raw_string_interpolation_counts_and_one_after_the_string_counts_once(self):
        source = ('let a = #"x \\#(y /* inner */) // not a comment"# // why\n'
                  'let b = ##"""\n  \\##(z // inner\n  ) "// still"\n  """## // also why\n'
                  'let c = #"x \\(y /* not an interpolation */) z"#\n')
        self.assertEqual(swift_lines(source), [1, 3, 5])


def shell_lines(source):
    return list(cd.LANGUAGES['shell'].reading(source, ()).debt)


class ShellCountingTest(unittest.TestCase):

    def test_a_hash_comment_counts_on_its_own_line_and_after_code(self):
        self.assertEqual(shell_lines('# why\necho hi # also why\nls;# and\n'), [1, 2, 3])

    def test_a_hash_in_quotes_or_inside_a_word_is_not_a_comment(self):
        source = ("echo 'a # b' \"c # d \\\" # e\" $'f\\' # g'\n"
                  "echo it\\'s # one 'x'\nurl=http://x/#top\n")
        self.assertEqual(shell_lines(source), [2])

    def test_the_argument_count_and_a_length_expansion_are_not_comments(self):
        self.assertEqual(shell_lines('echo $# ${#x} ${#arr[@]} ${x#pre} $((16#ff))\n'), [])

    def test_a_heredoc_body_is_not_a_comment_and_what_follows_it_is_read_again(self):
        source = ("cat <<EOF\n# not a comment\nEOF\n# counted\ncat <<-'END'\n\t# no\n\tEND\n"
                  "cat <<< \"# no\"\nx=$((1<<2)) # counted\n")
        self.assertEqual(shell_lines(source), [4, 9])

    def test_a_comment_after_a_heredoc_opener_counts_because_the_body_starts_on_the_next_line(self):
        for source in ('cat <<EOF # note\nhi\nEOF\n', 'cat > "$f" <<EOF  # write config\nk=v\nEOF\n',
                       "cat <<-'END' # note\n\t# no\n\tEND\n"):
            with self.subTest(source=source):
                self.assertEqual(shell_lines(source), [1])

    def test_two_heredocs_opened_on_one_line_read_their_bodies_one_after_the_other(self):
        source = 'cmd <<A <<B # note\n# in a\nA\n# in b\nB\n# counted\n'
        self.assertEqual(shell_lines(source), [1, 6])

    def test_a_shift_inside_arithmetic_is_not_a_heredoc(self):
        for source in ('echo $(( x << y )) # note\n# another\ny\n', '(( x << y )) # note\n# another\ny\n',
                       'echo $(( (a << b) + c )) # note\n# another\nb\n',
                       'x=$(( (1 + (2 * (3 << y))) )) # note\n# another\ny\n'):
            with self.subTest(source=source):
                self.assertEqual(shell_lines(source), [1, 2])

    def test_double_brackets_that_close_singly_are_subshells_and_their_comments_count(self):
        self.assertEqual(shell_lines('((cd a && make # why\n) || echo no) # and\n'), [1, 2])

    def test_a_command_substitution_inside_double_quotes_nests_its_own_quotes(self):
        for source, lines in (('x="$(echo "a # b")"\n', []), ('x="$(f "$(g "# c")" "# d")" # e\n', [1]),
                              ('x="$((1 + 2)) # f"\n', []), ('x="$(echo "a # b")\n# g"\n', [])):
            with self.subTest(source=source):
                self.assertEqual(shell_lines(source), lines)

    def test_a_comment_inside_a_command_substitution_inside_double_quotes_counts(self):
        self.assertEqual(shell_lines('x="$(echo hi # why\n)"\n'), [1])

    def test_a_heredoc_body_starts_after_the_lines_its_opener_joins_with_a_backslash(self):
        self.assertEqual(shell_lines('cat <<EOF \\\n  | grep x # why\nbody\nEOF\n'), [2])

    def test_a_heredoc_in_a_file_with_crlf_line_ends_closes_at_its_delimiter(self):
        self.assertEqual(shell_lines('cat <<EOF\r\n# body\r\nEOF\r\n# counted\r\n'), [4])

    def test_a_heredoc_delimiter_may_hold_a_dash_or_a_dot_quoted_or_not(self):
        for opener, delimiter in (("<<'END-SQL'", 'END-SQL'), ('<<"v1.2"', 'v1.2'), ('<<END-SQL', 'END-SQL'),
                                  ('<<-END.x', '\tEND.x'), ('<<\\END-SQL', 'END-SQL')):
            with self.subTest(opener=opener):
                self.assertEqual(shell_lines(f'cat {opener}\n# not a comment\n{delimiter}\n# counted\n'), [4])

    def test_a_heredoc_whose_delimiter_never_comes_is_read_as_code(self):
        self.assertEqual(shell_lines('cat <<EOF\n# counted\n'), [2])

    def test_the_shebang_on_line_one_is_exempt_and_anywhere_else_counts(self):
        self.assertEqual(shell_lines('#!/usr/bin/env bash\necho hi\n'), [])
        self.assertEqual(shell_lines('echo hi\n#!/bin/sh\n'), [2])

    def test_a_bare_shellcheck_directive_is_exempt_and_one_that_carries_prose_counts(self):
        for pragma in ('# shellcheck disable=SC2034', '# shellcheck disable=SC2034,SC2086', 'x=1 # shellcheck disable=SC2154'):
            with self.subTest(pragma=pragma):
                self.assertEqual(shell_lines(f'{pragma}\necho hi\n'), [])
        self.assertEqual(shell_lines('# shellcheck disable=SC2034 because it is exported\necho hi\n'), [1])


class RatchetTest(unittest.TestCase):

    def judged(self, counts, baseline):
        found = [ratchet.Finding(ratchet.Location(path), n, cd.FINDING_KIND, '') for path, n in counts.items()]
        return ratchet.judge(found, baseline)

    def outcomes(self, counts, baseline):
        return {v.location.key: (v.outcome, v.now, v.allowed) for v in self.judged(counts, baseline).verdicts}

    def test_a_new_file_with_a_comment_is_over(self):
        self.assertEqual(self.outcomes({'new.py': 1}, {}), {'new.py': (ratchet.Outcome.FAILED, 1, None)})

    def test_a_file_at_its_baseline_passes(self):
        self.assertEqual(self.outcomes({'a.py': 2}, {'a.py': 2}), {'a.py': (ratchet.Outcome.PASSED, 2, 2)})

    def test_a_file_below_its_baseline_is_reported_as_paid(self):
        self.assertEqual(self.outcomes({'a.py': 1}, {'a.py': 2}), {'a.py': (ratchet.Outcome.BEHIND, 1, 2)})

    def test_a_baseline_entry_for_a_deleted_file_is_stale(self):
        self.assertEqual(self.outcomes({}, {'gone.py': 4}), {'gone.py': (ratchet.Outcome.BEHIND, None, 4)})

    def test_lowering_never_raises_a_count(self):
        self.assertEqual(ratchet.lowered(self.judged({'a.py': 2}, {'a.py': 3}), {'a.py': 3}), {'a.py': 2})

    def test_lowering_drops_files_that_reach_zero(self):
        self.assertEqual(ratchet.lowered(self.judged({'a.py': 0, 'b.py': 1}, {'a.py': 3, 'b.py': 1}), {'a.py': 3, 'b.py': 1}), {'b.py': 1})


class RepositoryTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.file = self.root / 'comment-debt.json'
        (self.root / 'silencer-baseline.json').write_text('{}\n')

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        (self.root / name).write_text(text)
        subprocess.run(['git', 'add', name], cwd=self.root, check=True)

    def run_gate(self, *argv):
        out = io.StringIO()
        return cd.main(list(argv), root=self.root, baseline=self.file, out=out), out.getvalue()

    def baseline(self):
        return json.loads(self.file.read_text())

    def test_the_check_refuses_to_run_without_a_baseline(self):
        self.assertEqual(self.run_gate()[0], 2)

    def test_the_first_update_records_existing_debt_and_the_check_then_passes(self):
        self.put('a.py', '# one\n# two\nx = 1\n')
        self.assertEqual(self.run_gate('--update')[0], 0)
        self.assertEqual(self.baseline(), {'a.py': 2})
        self.assertEqual(self.run_gate()[0], 0)

    def test_adding_a_comment_fails_the_check_and_names_the_lines(self):
        self.put('a.py', '# one\nx = 1\n')
        self.run_gate('--update')
        self.put('a.py', '# one\nx = 1  # two\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn('a.py: 2 comment lines, baseline allows 1 — lines 1, 2', out)

    def test_update_will_not_record_a_new_comment(self):
        self.put('a.py', 'x = 1\n')
        self.run_gate('--update')
        self.put('a.py', '# new\nx = 1\n')
        self.assertEqual(self.run_gate('--update')[0], 1)
        self.assertEqual(self.baseline(), {})

    def test_paid_debt_fails_the_check_until_the_baseline_is_lowered(self):
        self.put('a.py', '# one\n# two\nx = 1\n')
        self.run_gate('--update')
        self.put('a.py', '# one\nx = 1\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn('PAID a.py', out)
        self.run_gate('--update')
        self.assertEqual(self.baseline(), {'a.py': 1})
        self.assertEqual(self.run_gate()[0], 0)

    def test_the_baseline_defaults_to_comment_debt_json_at_the_repo_root(self):
        self.put('a.py', '# one\nx = 1\n')
        out = io.StringIO()
        self.assertEqual(cd.main(['--update'], root=self.root, out=out), 0)
        self.assertEqual(self.baseline(), {'a.py': 1})

    def test_the_baseline_flag_chooses_another_file(self):
        other = self.root / 'tools' / 'debt.json'
        other.parent.mkdir()
        self.put('a.py', '# one\nx = 1\n')
        out = io.StringIO()
        self.assertEqual(cd.main(['--update', '--baseline', str(other)], root=self.root, out=out), 0)
        self.assertEqual(json.loads(other.read_text()), {'a.py': 1})

    def test_an_empty_or_whitespace_only_baseline_flag_is_refused_naming_the_flag(self):
        self.put('a.py', '# one\nx = 1\n')
        for value in ('', '  '):
            for mode in ([], ['--update']):
                with self.subTest(value=value, mode=mode):
                    out = io.StringIO()
                    self.assertEqual(cd.main([*mode, '--baseline', value], root=self.root, out=out), 2)
                    self.assertIn('--baseline was given an empty path', out.getvalue())
        self.assertFalse(self.file.exists())

    def choose(self, chosen=('no-comments',), exclude=(), comment_gate_exclude=(), conventions=()):
        (self.root / 'quality-gates.json').write_text(json.dumps({
            'format_version': 1,
            'languages': ['python'],
            'exclude': list(exclude),
            'components': {'chosen': list(chosen), 'declined': []},
            'commit_time_limit_seconds': 2,
            'settings': {'no-comments': {'exclude': list(comment_gate_exclude), 'conventions': list(conventions)}},
        }))

    def keep_untracked(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_a_tracked_file_under_the_choice_files_exclude_is_not_checked(self):
        self.choose(exclude=['vendor'])
        self.keep_untracked('vendor/v.py', '# vendored\n')
        subprocess.run(['git', 'add', 'vendor/v.py'], cwd=self.root, check=True)
        self.assertEqual(self.run_gate('--update')[0], 0)
        self.assertEqual(self.baseline(), {})
        self.assertEqual(self.run_gate()[0], 0)

    def test_a_file_in_a_default_fixture_folder_is_not_checked_without_a_choice_file(self):
        self.keep_untracked('tests/fixtures/f.py', '# fixture\n')
        subprocess.run(['git', 'add', 'tests/fixtures/f.py'], cwd=self.root, check=True)
        self.assertEqual(self.run_gate('--update')[0], 0)
        self.assertEqual(self.baseline(), {})

    def test_the_comment_gates_own_exclude_skips_whole_path_segments_only(self):
        self.choose(comment_gate_exclude=['build'])
        self.keep_untracked('build/x.py', '# built\n')
        self.keep_untracked('buildscripts/x.py', '# scripted\n')
        self.run_gate('--update')
        self.assertEqual(self.baseline(), {'buildscripts/x.py': 1})

    def test_an_untracked_file_that_git_would_commit_is_checked(self):
        self.keep_untracked('new.py', '# new\n')
        self.run_gate('--update')
        self.assertEqual(self.baseline(), {'new.py': 1})

    def test_an_untracked_file_the_gitignore_lists_is_not_checked(self):
        self.put('.gitignore', 'gen/\n')
        self.keep_untracked('gen/g.py', '# generated\n')
        self.run_gate('--update')
        self.assertEqual(self.baseline(), {})

    def test_an_untracked_python_file_that_does_not_parse_fails_the_gate_as_unmeasured_and_is_named(self):
        self.put('a.py', 'x = 1\n')
        self.file.write_text('{}\n')
        self.keep_untracked('scratch.py', 'def f(:\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn(f'UNMEASURED scratch.py: {cd.UNREAD}\n', out)
        self.assertIn(cd.UNREAD_ADVICE, out)

    def test_the_report_names_a_file_that_does_not_parse_under_its_unchanged_total(self):
        self.put('a.py', '# one\n')
        self.keep_untracked('scratch.py', '# two\ndef f(:\n')
        code, out = self.run_gate('--report', 'python')
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[:2], ['# Python comment debt: 1 lines in 1 files',
                                                '# 1 file could not be read: scratch.py'])

    def test_the_status_names_a_file_that_does_not_parse_under_its_unchanged_total(self):
        self.put('a.py', '# one\n')
        self.keep_untracked('scratch.py', '# two\ndef f(:\n')
        code, out = self.run_gate('--status')
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[:2], ['# Comment debt: 1 lines in 1 files',
                                                '# 1 file could not be read: scratch.py'])

    def test_the_report_names_every_file_it_could_not_read_including_one_that_is_not_utf8(self):
        self.put('a.py', '# one\n')
        self.keep_untracked('scratch.py', 'def f(:\n')
        (self.root / 'latin.py').write_bytes(b'x = "\xff"\n')
        code, out = self.run_gate('--report', 'python')
        self.assertEqual(out.splitlines()[1], '# 2 files could not be read: latin.py, scratch.py')

    def test_the_report_and_the_status_add_no_line_when_every_file_reads(self):
        self.put('a.py', '# one\n')
        self.assertNotIn('could not be read', self.run_gate('--report', 'python')[1])
        self.assertNotIn('could not be read', self.run_gate('--status')[1])

    def test_the_report_for_one_language_names_only_that_languages_unread_files(self):
        self.choose()
        self.keep_untracked('scratch.py', 'def f(:\n')
        (self.root / 'latin.rs').write_bytes(b'// \xff\n')
        self.assertEqual(self.run_gate('--report', 'rust')[1].splitlines()[1], '# 1 file could not be read: latin.rs')

    def test_the_report_shows_totals_counts_by_kind_and_area_and_culprits_in_order(self):
        self.choose()
        self.keep_untracked('a.py', '# python is not in the rust report\n')
        self.keep_untracked('src/core/a.rs', '// TODO fix\nfn a() {}\n// a workaround for now\n// plain\n')
        self.keep_untracked('src/core/b.rs', '// one\n')
        self.keep_untracked('src/ui/v.rs', 'fn v() {} // hack\n')
        self.keep_untracked('tools/t.rs', '// two\n// three\n')
        self.keep_untracked('clean.rs', 'fn c() {}\n')
        self.assertEqual(self.run_gate('--report', 'rust'), (0, (
            '# Rust comment debt: 7 lines in 4 files\n'
            '\n## By kind\n'
            '    7  line\n'
            '\n## By area: lines, of which rationale (workaround, deliberately, for now, TODO ...)\n'
            '    4    2  src/core\n'
            '    2    0  tools\n'
            '    1    1  src/ui\n'
            '\n## Most comment lines\n'
            '    3  src/core/a.rs\n'
            '    2  tools/t.rs\n'
            '    1  src/core/b.rs\n'
            '    1  src/ui/v.rs\n'
            '\n## Most rationale lines\n'
            '    2  src/core/a.rs\n'
            '    1  src/ui/v.rs\n'
            '\n## Areas with most rationale lines\n'
            '    2  src/core\n'
            '    1  src/ui\n'
            '\n## Every file: lines, of which rationale (workaround, deliberately, for now, TODO ...)\n'
            '    3    2  src/core/a.rs\n'
            '    2    0  tools/t.rs\n'
            '    1    0  src/core/b.rs\n'
            '    1    1  src/ui/v.rs\n'
        )))

    def test_status_lists_an_areas_files_by_rationale_then_most_comment_lines_then_path(self):
        self.choose()
        self.keep_untracked('src/c.py', '# one\n')
        self.keep_untracked('src/b.py', '# one\n')
        self.keep_untracked('src/a.py', '# one\n# two\n# three\n')
        self.keep_untracked('src/d.py', '# TODO\n')
        listed = [line.split()[-1] for line in self.run_gate('--status')[1].splitlines() if line.endswith('.py')]
        self.assertEqual(listed, ['src/d.py', 'src/a.py', 'src/b.py', 'src/c.py'])

    def test_status_lists_areas_with_equal_totals_by_name(self):
        self.choose(chosen=('no-comments', 'no-comments-rust'))
        self.keep_untracked('src/a.py', '# one\n')
        self.keep_untracked('app/b.rs', '// one\n')
        headings = [line for line in self.run_gate('--status')[1].splitlines() if line.startswith('## ')]
        self.assertEqual(headings, ['## app — 1 lines', '## src — 1 lines'])

    def test_changing_how_many_files_the_report_lists_leaves_the_area_list_alone(self):
        self.choose()
        self.keep_untracked('one/a.rs', '// TODO\n')
        self.keep_untracked('two/b.rs', '// TODO\n')
        with mock.patch.object(cd, 'TOP_FILES', 1):
            out = self.run_gate('--report', 'rust')[1]
        self.assertIn('\n## Areas with most rationale lines\n    1  one\n    1  two\n\n', out)

    def test_a_form_feed_or_line_separator_does_not_move_a_rationale_onto_another_line(self):
        self.choose()
        self.keep_untracked('a.rs', '// plain\n\x0c\nlet s = "\u2028";\n// TODO\n')
        out = self.run_gate('--report', 'rust')[1]
        self.assertIn('\n## Most rationale lines\n    1  a.rs\n', out)

    def test_the_report_counts_a_python_docstring_or_bare_string_as_a_string_comment(self):
        self.put('a.py', '"""A docstring."""\n# a comment\nx = 1\n"why"\n')
        self.assertIn('\n## By kind\n    1  line\n    2  string\n', self.run_gate('--report', 'python')[1])

    def test_the_report_lists_at_most_five_files_in_each_culprit_list(self):
        self.choose()
        for n in range(7):
            self.keep_untracked(f'f{n}.rs', '// todo\n' * (n + 1))
        out = self.run_gate('--report', 'rust')[1]
        culprits = out.split('## Most comment lines\n')[1].split('\n\n')[0].splitlines()
        self.assertEqual(culprits, ['    7  f6.rs', '    6  f5.rs', '    5  f4.rs', '    4  f3.rs', '    3  f2.rs'])

    def test_the_report_ends_with_every_file_with_debt_most_lines_first_then_by_path(self):
        self.choose()
        for n in range(7):
            self.keep_untracked(f'f{n}.rs', '// plain\n' * (n % 3) + '// todo\n')
        self.keep_untracked('clean.rs', 'fn c() {}\n')
        out = self.run_gate('--report', 'rust')[1]
        self.assertTrue(out.endswith(
            '\n## Every file: lines, of which rationale (workaround, deliberately, for now, TODO ...)\n'
            '    3    1  f2.rs\n'
            '    3    1  f5.rs\n'
            '    2    1  f1.rs\n'
            '    2    1  f4.rs\n'
            '    1    1  f0.rs\n'
            '    1    1  f3.rs\n'
            '    1    1  f6.rs\n'), out)

    def test_the_report_of_a_language_without_comments_is_its_total_alone(self):
        self.choose()
        self.keep_untracked('clean.rs', 'fn c() {}\n')
        self.assertEqual(self.run_gate('--report', 'rust'), (0, '# Rust comment debt: 0 lines in 0 files\n'))

    def test_a_file_that_is_not_utf8_fails_the_gate_as_unmeasured_in_either_language(self):
        self.choose(chosen=['no-comments', 'no-comments-rust'])
        self.file.write_text('{}\n')
        (self.root / 'latin.py').write_bytes(b'x = "\xff"\n')
        (self.root / 'latin.rs').write_bytes(b'// \xff\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn(f'UNMEASURED latin.py: {cd.UNREAD}\n', out)
        self.assertIn(f'UNMEASURED latin.rs: {cd.UNREAD}\n', out)

    def test_a_code_file_name_that_points_at_a_folder_fails_the_gate_as_unmeasured_without_a_traceback(self):
        self.put('a.py', 'x = 1\n')
        self.file.write_text('{}\n')
        (self.root / 'folder').mkdir()
        (self.root / 'gen.py').symlink_to(self.root / 'folder')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn(f'UNMEASURED gen.py: {cd.UNREAD}\n', out)

    @unittest.skipIf(hasattr(os, 'geteuid') and os.geteuid() == 0, 'root reads any file')
    def test_a_file_the_gate_may_not_open_fails_the_gate_as_unmeasured_without_a_traceback(self):
        self.put('a.py', 'x = 1\n')
        self.file.write_text('{}\n')
        self.keep_untracked('locked.py', '# hidden\n')
        locked = self.root / 'locked.py'
        locked.chmod(0)
        try:
            code, out = self.run_gate()
        finally:
            locked.chmod(0o644)
        self.assertEqual(code, 1)
        self.assertIn(f'UNMEASURED locked.py: {cd.UNREAD}\n', out)

    def test_update_keeps_the_entry_of_a_file_that_no_longer_parses_and_records_none_for_a_new_one(self):
        self.put('a.py', '# one\nx = 1\n')
        self.run_gate('--update')
        self.put('a.py', '# one\ndef f(:\n')
        self.keep_untracked('scratch.py', '# two\ndef g(:\n')
        code, _ = self.run_gate('--update')
        self.assertEqual(code, 1)
        self.assertEqual(self.baseline(), {'a.py': 1})

    def test_python_is_not_checked_when_the_choice_file_does_not_choose_no_comments(self):
        self.choose(chosen=[])
        self.put('a.py', '# one\n')
        self.run_gate('--update')
        self.assertEqual(self.baseline(), {})

    def test_an_entry_of_a_language_that_is_not_chosen_is_not_judged_and_update_keeps_it(self):
        self.choose(chosen=[])
        self.put('a.py', '# one\n# two\n')
        self.file.write_text('{"a.py": 2}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 0 lines in 0 files, none new\n'))
        self.assertEqual(self.run_gate('--update')[0], 0)
        self.assertEqual(self.baseline(), {'a.py': 2})

    def test_a_rust_entry_is_kept_while_only_python_is_chosen(self):
        self.choose()
        self.put('a.py', '# one\n')
        self.file.write_text('{"a.py": 1, "main.rs": 3}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 1 lines in 1 files, none new\n'))
        self.put('a.py', 'x = 1\n')
        self.assertEqual(self.run_gate('--update')[0], 0)
        self.assertEqual(self.baseline(), {'main.rs': 3})

    def test_an_entry_of_a_chosen_language_whose_file_left_the_scope_is_gone_no_longer_in_scope(self):
        self.choose(comment_gate_exclude=['old'])
        self.put('a.py', 'x = 1\n')
        (self.root / 'old').mkdir()
        self.put('old/b.py', '# kept out\n')
        self.file.write_text('{"old/b.py": 1}\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn('GONE old/b.py: in the baseline but no longer in scope\n', out)

    def test_python_is_checked_when_the_choice_file_chooses_no_comments(self):
        self.choose()
        self.put('a.py', '# one\n')
        self.run_gate('--update')
        self.assertEqual(self.baseline(), {'a.py': 1})

    def test_rust_is_checked_when_the_choice_file_chooses_no_comments_rust(self):
        self.choose(chosen=['no-comments', 'no-comments-rust'])
        self.put('main.rs', 'fn main() {\n    // a comment\n}\n')
        self.file.write_text('{"main.rs": 1}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 1 lines in 1 files, none new\n'))

    def test_a_tsx_file_is_checked_when_no_comments_typescript_is_chosen_and_a_comment_after_a_closing_tag_fails(self):
        self.choose(chosen=['no-comments-typescript'])
        self.put('view.tsx', 'export const View = () => <div>x</div>; // why\n')
        self.file.write_text('{}\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn('FAIL view.tsx: 1 comment lines, baseline allows 0 — lines 1\n', out)

    def test_rust_is_not_checked_when_the_choice_file_does_not_choose_no_comments_rust(self):
        self.choose()
        self.put('main.rs', 'fn main() {\n    // a comment\n}\n')
        self.file.write_text('{}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 0 lines in 0 files, none new\n'))

    def test_shell_files_named_by_suffix_or_by_a_shell_shebang_are_checked_when_no_comments_shell_is_chosen(self):
        self.choose(chosen=['no-comments-shell'])
        (self.root / 'bin').mkdir()
        self.put('setup.zsh', '# one\n')
        self.put('bin/deploy', '#!/usr/bin/env bash\n# two\necho hi\n')
        self.put('bin/tool', '#!/usr/bin/env python3\n# not shell\n')
        self.put('notes.txt', '#!/bin/sh\n# not code\n')
        self.file.write_text('{}\n')
        code, out = self.run_gate()
        self.assertEqual(code, 1)
        self.assertIn('FAIL bin/deploy: 1 comment lines, baseline allows 0 — lines 2\n', out)
        self.assertIn('FAIL setup.zsh: 1 comment lines, baseline allows 0 — lines 1\n', out)
        self.assertNotIn('bin/tool', out)
        self.assertNotIn('notes.txt', out)

    def test_an_entry_for_a_shell_file_named_only_by_its_shebang_is_judged_and_kept_by_update(self):
        self.choose(chosen=['no-comments-shell'])
        self.put('deploy', '#!/bin/sh\n# one\n# two\n')
        self.file.write_text('{"deploy": 2}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 2 lines in 1 files, none new\n'))
        self.put('deploy', '#!/bin/sh\n# one\n')
        self.assertEqual(self.run_gate('--update')[0], 0)
        self.assertEqual(self.baseline(), {'deploy': 1})

    def test_a_choice_without_shell_opens_no_suffix_less_file_to_learn_its_language(self):
        self.choose(chosen=['no-comments-typescript'])
        self.put('deploy', '#!/bin/sh\n# one\n')
        self.put('a.ts', '// one\n')
        opened, original = [], builtins.open

        def recording_open(file, *args, **kwargs):
            opened.append(Path(str(file)).name)
            return original(file, *args, **kwargs)

        with mock.patch('builtins.open', recording_open):
            found = comment_findings_of(self.root)
        self.assertEqual([finding.location.key for finding in found], ['a.ts'])
        self.assertNotIn('deploy', opened)

    def test_the_baseline_cover_of_a_choice_without_shell_opens_no_suffix_less_file(self):
        self.put('deploy', '#!/bin/sh\n# one\n')
        opened, original = [], builtins.open

        def recording_open(file, *args, **kwargs):
            opened.append(Path(str(file)).name)
            return original(file, *args, **kwargs)

        with mock.patch('builtins.open', recording_open):
            covered = cd.written_in(self.root, frozenset({'typescript', 'python'}))('deploy')
        self.assertFalse(covered)
        self.assertNotIn('deploy', opened)
        self.assertTrue(cd.written_in(self.root, frozenset({'shell'}))('deploy'))

    def test_shell_is_not_checked_when_no_comments_shell_is_not_chosen(self):
        self.choose()
        self.put('run.sh', '# one\n')
        self.file.write_text('{}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 0 lines in 0 files, none new\n'))

    def test_rust_is_not_checked_without_a_choice_file(self):
        self.put('main.rs', 'fn main() {\n    // a comment\n}\n')
        self.file.write_text('{}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 0 lines in 0 files, none new\n'))

    def test_rust_safety_switched_on_in_the_choice_file_allows_a_safety_comment_above_unsafe_in_the_gate_and_report(self):
        self.put('main.rs', 'fn f() {\n    // SAFETY: why.\n    unsafe {}\n    // stray\n}\n')
        self.choose(chosen=['no-comments-rust'], conventions=['rust-safety'])
        self.file.write_text('{"main.rs": 1}\n')
        self.assertEqual(self.run_gate(), (0, 'comment debt: 1 lines in 1 files, none new\n'))
        code, out = self.run_gate('--report', 'rust')
        self.assertEqual((code, out.splitlines()[0]), (0, '# Rust comment debt: 1 lines in 1 files'))
        self.choose(chosen=['no-comments-rust'])
        code, out = self.run_gate('--report', 'rust')
        self.assertEqual((code, out.splitlines()[0]), (0, '# Rust comment debt: 2 lines in 1 files'))
        self.assertEqual(self.run_gate()[0], 1)

    def test_update_still_refuses_to_add_an_entry_for_a_chosen_language(self):
        self.choose(chosen=['no-comments', 'no-comments-rust'])
        self.put('main.rs', 'fn main() {\n    // a comment\n}\n')
        self.file.write_text('{}\n')
        code, out = self.run_gate('--update')
        self.assertEqual(code, 1)
        self.assertIn('FAIL main.rs: 1 comment lines, baseline allows 0', out)
        self.assertIn(cd.UPDATE_REFUSAL, out)
        self.assertEqual(self.file.read_text(), '{}\n')

    def test_the_report_totals_one_languages_comments_before_it_is_chosen_and_judges_nothing(self):
        self.choose()
        self.put('a.py', '# one\n')
        self.put('main.rs', '// one\nfn main() {\n    // two\n}\n')
        self.put('lib.rs', '// three\n')
        self.put('plain.rs', 'fn f() {}\n')
        code, out = self.run_gate('--report', 'rust')
        self.assertEqual((code, out.splitlines()[0]), (0, '# Rust comment debt: 3 lines in 2 files'))
        self.assertFalse(self.file.exists())

    def test_the_exclude_flag_is_refused_and_names_setup_standards(self):
        self.put('a.py', 'x = 1\n')
        for argv in (['--exclude', 'x'], ['--exclude=x'], ['--status', '--exclude', 'x'], ['--update', '--exclude', 'x']):
            with self.subTest(argv=argv):
                code, out = self.run_gate(*argv)
                self.assertEqual(code, 2)
                self.assertIn('/setup-standards', out)
                self.assertIn('--exclude', out)
        self.assertFalse(self.file.exists())

    def test_each_tracked_file_is_one_finding_with_its_comment_count_and_line_numbers(self):
        self.put('a.py', '# one\nx = 1\ny = 2  # two\n')
        self.put('b.py', 'x = 1\n')
        self.assertEqual(comment_findings_of(self.root), [
            ratchet.Finding(ratchet.Location('a.py'), 2, 'comment lines', '1, 3'),
            ratchet.Finding(ratchet.Location('b.py'), 0, 'comment lines', ''),
        ])

    def test_comment_debt_keeps_no_ratchet_or_baseline_code_of_its_own(self):
        self.assertIs(cd.ratchet, ratchet)
        for name in ('lowered', 'load_baseline', 'write_baseline', 'check', 'update'):
            with self.subTest(name=name):
                self.assertFalse(hasattr(cd, name))

    def test_status_lists_each_file_under_its_area(self):
        self.put('a.py', '# a workaround for now\nx = 1\n')
        code, out = self.run_gate('--status')
        self.assertEqual(code, 0)
        self.assertIn('# Comment debt: 1 lines in 1 files', out)
        self.assertIn('    1    1  a.py', out)

    def test_a_file_named_only_by_its_suffix_is_counted_as_git_lists_it(self):
        (self.root / 'pkg').mkdir()
        self.put('pkg/.py', '# a workaround for now\nx = 1\n')
        code, out = self.run_gate('--status')
        self.assertEqual(code, 0)
        self.assertIn('## pkg — 1 lines', out)


class SetupAndGate:

    def run_setup(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup_choices.main(list(argv), root=self.root)
        self.assertEqual(code, 0, err.getvalue())
        return out.getvalue()

    def gate(self, *argv):
        out = io.StringIO()
        return cd.main(list(argv), root=self.root, out=out), out.getvalue()


class AcceptingRustEndToEndTest(SetupAndGate, unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.file = self.root / 'comment-debt.json'
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'app.py').write_text('# why\nx = 1\n')
        (self.root / 'main.rs').write_text('fn main() {\n    // a comment\n}\n')

    def tearDown(self):
        self.tmp.cleanup()

    def offered(self):
        rows = json.loads(self.run_setup('--json'))['components']
        return next(row['choice'] for row in rows if row['id'] == 'no-comments-rust')

    def test_setup_offers_rust_shows_its_total_and_choosing_it_adds_rust_entries_beside_pythons_unchanged(self):
        self.run_setup('--go', '--choose', 'no-comments')
        python_only = self.file.read_text()

        self.assertEqual(self.offered(), 'offered')
        code, out = self.gate('--report', 'rust')
        self.assertEqual((code, out.splitlines()[0]), (0, '# Rust comment debt: 1 lines in 1 files'))
        self.assertEqual(self.file.read_text(), python_only)

        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(self.file.read_text().replace('  "main.rs": 1,\n', ''), python_only)

    def test_the_example_counts_one_comment_line_and_a_new_comment_then_fails(self):
        (self.root / 'main.rs').write_text('fn main() {\n    // a comment\n    let s = "// not a comment";\n}\n')
        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(json.loads(self.file.read_text())['main.rs'], 1)
        self.assertEqual(self.gate()[0], 0)
        (self.root / 'main.rs').write_text('fn main() {\n    // a comment\n    let s = "// not a comment"; // new\n}\n')
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn('FAIL main.rs: 2 comment lines, baseline allows 1 — lines 2, 3', out)

    def test_choosing_rust_records_its_comments_with_the_conventions_the_choice_file_switches_on(self):
        self.run_setup('--go', '--choose', 'no-comments')
        choice = json.loads((self.root / 'quality-gates.json').read_text())
        choice['settings']['no-comments']['conventions'] = ['rust-safety']
        (self.root / 'quality-gates.json').write_text(json.dumps(choice))
        (self.root / 'main.rs').write_text('fn main() {\n    // SAFETY: why.\n    unsafe {}\n    // stray\n}\n')
        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(json.loads(self.file.read_text())['main.rs'], 1)

    def switch_rust_safety_on_after_a_first_setup(self):
        (self.root / 'main.rs').write_text('fn main() {\n    // SAFETY: why.\n    unsafe {}\n    // stray\n}\n')
        self.run_setup('--go')
        choice = json.loads((self.root / 'quality-gates.json').read_text())
        choice['settings']['no-comments']['conventions'] = ['rust-safety']
        (self.root / 'quality-gates.json').write_text(json.dumps(choice))

    def test_a_convention_added_by_hand_after_a_first_setup_is_kept_when_rust_is_chosen(self):
        self.switch_rust_safety_on_after_a_first_setup()
        self.run_setup('--go', '--choose', 'no-comments-rust')
        choice = json.loads((self.root / 'quality-gates.json').read_text())
        self.assertEqual(choice['settings']['no-comments']['conventions'], ['rust-safety'])
        self.assertIn('no-comments-rust', choice['components']['chosen'])

    def test_choosing_rust_after_adding_rust_safety_by_hand_leaves_the_safety_lines_unrecorded(self):
        self.switch_rust_safety_on_after_a_first_setup()
        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(json.loads(self.file.read_text()), {'main.rs': 1})
        self.assertEqual(self.gate(), (0, 'comment debt: 1 lines in 1 files, none new\n'))

    def test_both_reports_leave_out_safety_lines_once_rust_safety_is_added_by_hand(self):
        self.switch_rust_safety_on_after_a_first_setup()
        total = '# Rust comment debt: 1 lines in 1 files\n'
        self.assertTrue(json.loads(self.run_setup('--json'))['debt_reports']['rust'].startswith(total))
        self.assertTrue(self.gate('--report', 'rust')[1].startswith(total))

    def test_setup_shows_an_offered_languages_report_and_both_choices_before_asking(self):
        self.run_setup('--go', '--choose', 'no-comments')
        out = self.run_setup()
        report, offer, asking = (out.index('# Rust comment debt: 1 lines in 1 files\n'),
                                 out.index(setup_choices.OFFER_CHOICES.format('no-comments-rust')),
                                 out.index('Not yet answered: no-comments-rust'))
        self.assertLess(report, offer)
        self.assertLess(offer, asking)
        self.assertIn('\n## By kind\n    1  line\n', out)

    def test_setup_json_carries_each_offered_languages_report(self):
        self.run_setup('--go', '--choose', 'no-comments')
        reports = json.loads(self.run_setup('--json'))['debt_reports']
        self.assertEqual(list(reports), ['rust'])
        self.assertTrue(reports['rust'].startswith('# Rust comment debt: 1 lines in 1 files\n'))

    def test_setup_shows_no_report_for_a_language_chosen_or_declined(self):
        self.run_setup('--go', '--choose', 'no-comments')
        self.assertNotIn('Rust comment debt', self.run_setup('--choose', 'no-comments-rust'))
        self.assertNotIn('Rust comment debt', self.run_setup('--decline', 'no-comments-rust'))
        self.assertEqual(json.loads(self.run_setup('--json', '--decline', 'no-comments-rust'))['debt_reports'], {})

    def test_choosing_rust_replaces_every_rust_entry_and_leaves_every_other_nonzero_entry_as_it_was(self):
        self.run_setup('--go', '--choose', 'no-comments')
        self.file.write_text('{\n  "old.py": 4,\n  "old.rs": 2,\n  "src/app.py": 1\n}\n')
        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(self.file.read_text(), '{\n  "main.rs": 1,\n  "old.py": 4,\n  "src/app.py": 1\n}\n')

    def test_setup_without_go_lists_the_baseline_among_its_planned_changes_and_writes_nothing(self):
        self.run_setup('--go', '--choose', 'no-comments')
        before = self.file.read_text(), (self.root / 'quality-gates.json').read_text()
        out = self.run_setup('--choose', 'no-comments-rust')
        self.assertIn('  comment-debt.json: will change\n', out)
        self.assertEqual((self.file.read_text(), (self.root / 'quality-gates.json').read_text()), before)

    def test_choosing_rust_again_once_it_is_chosen_never_raises_its_entries(self):
        self.run_setup('--go', '--choose', 'no-comments', '--choose', 'no-comments-rust')
        recorded = self.file.read_text()
        (self.root / 'main.rs').write_text('fn main() {\n    // a comment\n    // another\n}\n')
        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(self.file.read_text(), recorded)
        self.assertEqual(self.gate()[0], 1)

    def test_choosing_rust_records_only_the_files_the_gate_checks_after_the_exclusions_setup_moves_in_the_same_run(self):
        self.run_setup('--go', '--choose', 'no-comments')
        (self.root / 'vendor').mkdir()
        (self.root / 'vendor' / 'v.rs').write_text('// vendored\n')
        (self.root / '.githooks').mkdir()
        (self.root / '.githooks' / 'pre-commit').write_text('#!/bin/sh\ncomment-debt --exclude vendor/\n')
        self.assertIn('# Rust comment debt: 1 lines in 1 files\n', self.run_setup())
        self.assertEqual(self.gate('--report', 'rust')[1].splitlines()[0], '# Rust comment debt: 1 lines in 1 files')
        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(json.loads(self.file.read_text()), {'main.rs': 1, 'src/app.py': 1})
        self.assertEqual(self.gate(), (0, 'comment debt: 2 lines in 2 files, none new\n'))

    def test_comment_debt_report_and_setups_report_agree_after_a_hook_exclusion(self):
        self.run_setup('--go', '--choose', 'no-comments')
        (self.root / 'vendor').mkdir()
        (self.root / 'vendor' / 'v.rs').write_text('// vendored\n')
        (self.root / '.githooks').mkdir()
        (self.root / '.githooks' / 'pre-commit').write_text('#!/bin/sh\ncomment-debt --exclude vendor/\n')
        report, setups = self.gate('--report', 'rust')[1], json.loads(self.run_setup('--json'))['debt_reports']['rust']
        self.assertTrue(report.startswith(setups), (report, setups))
        self.assertNotIn('## Every file', setups)

    def test_a_malformed_baseline_stops_setup_choosing_rust_and_nothing_is_written(self):
        self.run_setup('--go', '--choose', 'no-comments')
        choice = (self.root / 'quality-gates.json').read_text()
        self.file.write_text('[]')
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = setup_choices.main(['--go', '--choose', 'no-comments-rust'], root=self.root)
        self.assertEqual(code, 2)
        self.assertIn('comment-debt.json', err.getvalue())
        self.assertEqual(((self.root / 'quality-gates.json').read_text(), self.file.read_text()), (choice, '[]'))

    def test_choosing_rust_in_setup_records_its_comments_so_the_gate_passes_and_a_new_rust_comment_fails(self):
        self.run_setup('--go', '--choose', 'no-comments')
        self.gate('--update')
        self.assertEqual(self.gate(), (0, 'comment debt: 1 lines in 1 files, none new\n'))

        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(json.loads(self.file.read_text()), {'main.rs': 1, 'src/app.py': 1})
        self.assertEqual(self.gate(), (0, 'comment debt: 2 lines in 2 files, none new\n'))

        (self.root / 'main.rs').write_text('fn main() {\n    // a comment\n    // another\n}\n')
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn('FAIL main.rs: 2 comment lines, baseline allows 1 — lines 2, 3', out)

    def install_the_comment_gate_without_a_choice_file(self):
        (self.root / 'src' / 'app.py').write_text('x = 1\n')
        self.file.write_text('{}\n')
        (self.root / 'silencer-baseline.json').write_text('{}\n')
        (self.root / '.githooks').mkdir()
        (self.root / '.githooks' / 'pre-commit').write_text('#!/bin/sh\ncomment-debt\n')
        (self.root / '.github' / 'workflows').mkdir(parents=True)
        (self.root / '.github' / 'workflows' / 'ci.yml').write_text('steps:\n  - run: comment-debt\n')

    def test_without_a_choice_file_a_workflow_running_the_comment_gate_leaves_rust_offered_and_the_gate_passing(self):
        self.install_the_comment_gate_without_a_choice_file()
        self.run_setup('--go')
        self.assertEqual(self.offered(), 'offered')
        self.assertEqual(json.loads((self.root / 'quality-gates.json').read_text())['components']['chosen'],
                         ['no-comments'])
        self.assertEqual(self.file.read_text(), '{}\n')
        self.assertEqual(self.gate(), (0, 'comment debt: 0 lines in 0 files, none new\n'))

    def test_without_a_choice_file_declining_rust_that_was_never_chosen_is_not_loosening(self):
        self.install_the_comment_gate_without_a_choice_file()
        self.run_setup('--go', '--decline', 'no-comments-rust')
        self.assertEqual(json.loads((self.root / 'quality-gates.json').read_text())['components']['declined'],
                         ['no-comments-rust'])


class CleaningFirstEndToEndTest(SetupAndGate, unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.file = self.root / 'comment-debt.json'
        self.kept = [f'kept/f{n}.rs' for n in range(cd.TOP_FILES + 1)]
        (self.root / 'paid').mkdir()
        (self.root / 'kept').mkdir()
        (self.root / 'paid' / 'lib.rs').write_text('fn a() {\n    // one\n}\n')
        for path in self.kept:
            (self.root / path).write_text('fn b() {\n    // two\n    // three\n}\n')

    def tearDown(self):
        self.tmp.cleanup()

    def test_paying_one_folder_down_first_leaves_a_report_naming_every_file_left_and_choosing_records_only_those(self):
        before = self.gate('--report', 'rust')[1]
        self.assertEqual(before.splitlines()[0], '# Rust comment debt: 13 lines in 7 files')
        self.assertIn('paid/lib.rs', before)

        (self.root / 'paid' / 'lib.rs').write_text('fn a() {}\n')
        code, remainder = self.gate('--report', 'rust')
        self.assertEqual(code, 0)
        self.assertEqual(remainder.splitlines()[0], '# Rust comment debt: 12 lines in 6 files')
        heading = '\n## Every file: lines, of which rationale (workaround, deliberately, for now, TODO ...)\n'
        self.assertTrue(remainder.endswith(heading + ''.join(f'    2    0  {path}\n' for path in self.kept)), remainder)
        self.assertNotIn('paid', remainder)

        self.run_setup('--go', '--choose', 'no-comments-rust')
        self.assertEqual(json.loads(self.file.read_text()), {path: 2 for path in self.kept})
        self.assertIn('no-comments-rust', json.loads((self.root / 'quality-gates.json').read_text())['components']['chosen'])
        self.assertEqual(self.gate(), (0, 'comment debt: 12 lines in 6 files, none new\n'))

    def test_setups_offer_names_both_choices_and_points_clean_first_to_the_no_comments_skill(self):
        out = ' '.join(self.run_setup().split())
        for part in ('record its comments as debt with `qg setup --go --choose no-comments-rust`',
                     'or clean first: pay down a scope you pick',
                     "(the no-comments skill's Clean first)",
                     'then choose it to record the rest'):
            self.assertIn(part, out)


class AcceptingShellEndToEndTest(SetupAndGate, unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        self.file = self.root / 'comment-debt.json'
        (self.root / 'bin').mkdir()
        (self.root / 'bin' / 'deploy').write_text('#!/usr/bin/env bash\n# one\necho "# not one"\n')
        (self.root / 'bin' / 'clean').write_text('#!/bin/sh\necho ok\n')
        (self.root / 'setup.zsh').write_text('# two\n# three\n')

    def tearDown(self):
        self.tmp.cleanup()

    def test_choosing_shell_replaces_every_shell_files_entry_so_the_gate_passes_and_a_new_comment_fails(self):
        self.file.write_text('{\n  "bin/clean": 3,\n  "bin/deploy": 7\n}\n')
        self.run_setup('--go', '--choose', 'no-comments-shell')
        self.assertEqual(json.loads(self.file.read_text()), {'bin/deploy': 1, 'setup.zsh': 2})
        self.assertEqual(self.gate(), (0, 'comment debt: 3 lines in 2 files, none new\n'))
        (self.root / 'bin' / 'deploy').write_text('#!/usr/bin/env bash\n# one\necho hi # new\n')
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertIn('FAIL bin/deploy: 2 comment lines, baseline allows 1 — lines 2, 3', out)


class LiveRepositoryTest(unittest.TestCase):

    def test_this_repository_adds_no_comments_beyond_its_baseline(self):
        out = io.StringIO()
        code = cd.main([], root=REPO, out=out)
        self.assertEqual(code, 0, out.getvalue())

    def test_update_on_this_repository_leaves_its_baseline_byte_for_byte_the_same(self):
        original = (REPO / 'comment-debt.json').read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'comment-debt.json'
            copy.write_bytes(original)
            code = cd.main(['--update'], root=REPO, baseline=copy, out=io.StringIO())
            self.assertEqual((code, copy.read_bytes()), (0, original))


if __name__ == '__main__':
    unittest.main()
