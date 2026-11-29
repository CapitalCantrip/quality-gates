#!/usr/bin/env python3
import argparse
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from quality_gates import complexity_scan, coverage_json, istanbul, json_report, languages, llvm_cov, project_files, ratchet, xccov
from quality_gates.errors import ToolError, given_path

if TYPE_CHECKING:
    from quality_gates.complexity_scan import Function

FAIL_THRESHOLD = 8.0
WARN_THRESHOLD = 5.0
LABEL_WIDTH = 50
TAG = "[crap] "
ASSUMED_ZERO = "assumed-zero"
FINDING_KIND = "crap"
UNMEASURED = "UNMEASURED"
NO_SCORE = "—"
UNMATCHED_REPORT = "no scored function got a figure from the coverage report; it may have been made elsewhere or hold no figures for the scanned files"

USAGE_WIDTH = 79
USAGE_INDENT = "  "
LANGUAGE_NAME_WIDTH = 12

CoverageOf = Callable[["Function"], Optional[float]]


@dataclass(frozen=True)
class CoverageFormat:
    flag: str
    source: str
    help: str
    read: Callable[[str], CoverageOf]

    @property
    def dest(self) -> str:
        return self.flag.lstrip("-").replace("-", "_")


@dataclass(frozen=True)
class Scored:
    coverage_from: str
    coverage: tuple


LANGUAGES = {
    "python": Scored(
        coverage_from="`coverage json`",
        coverage=(CoverageFormat(
            flag="--coverage-json",
            source="coverage-json",
            help="Python: output of `coverage json`",
            read=coverage_json.read,
        ),),
    ),
    "swift": Scored(
        coverage_from="an Xcode .xcresult bundle via xcrun xccov, or the llvm-cov export JSON a SwiftPM package's tests write",
        coverage=(CoverageFormat(
            flag="--xcresult",
            source="xcresult",
            help="Swift: .xcresult bundle from xcodebuild",
            read=xccov.read,
        ), CoverageFormat(
            flag="--llvm-cov-json",
            source="llvm-cov-json",
            help="Swift: llvm-cov export JSON from SwiftPM's `swift test --enable-code-coverage`"
                 " (path from `swift test --show-codecov-path`), measured in this checkout",
            read=llvm_cov.read,
        )),
    ),
    "typescript": Scored(
        coverage_from="Istanbul's coverage-final.json, written by Vitest and Jest",
        coverage=(CoverageFormat(
            flag="--istanbul-json",
            source="istanbul-json",
            help="TypeScript: Istanbul coverage-final.json from Vitest or Jest",
            read=istanbul.read,
        ),),
    ),
}

COVERAGE_FORMATS = [coverage for scored in LANGUAGES.values() for coverage in scored.coverage]


def _language_entry(name: str, scored: Scored) -> str:
    counter = complexity_scan.COUNTERS[name].tool
    detail = f"CC from {counter} ({languages.LANGUAGES[name].suffix_text}), coverage from {scored.coverage_from}"
    return textwrap.fill(
        detail,
        width=USAGE_WIDTH,
        initial_indent=f"{USAGE_INDENT}{name:<{LANGUAGE_NAME_WIDTH}}",
        subsequent_indent=" " * (len(USAGE_INDENT) + LANGUAGE_NAME_WIDTH),
        break_on_hyphens=False,
    )


def _languages_usage() -> str:
    entries = [_language_entry(name, scored) for name, scored in LANGUAGES.items()]
    return "Languages:\n" + "\n".join(entries)


USAGE = f"""\
A fully covered function scores its CC; an uncovered one scores CC² + CC.

{_languages_usage()}

Examples:
  coverage run -m unittest && coverage json
  crap --lang python src/ --coverage-json coverage.json

  xcodebuild test -scheme MyScheme -resultBundlePath /tmp/MyScheme.xcresult
  crap --lang swift Sources/ --xcresult /tmp/MyScheme.xcresult

  swift test --enable-code-coverage
  crap --lang swift Sources/ --llvm-cov-json "$(swift test --show-codecov-path)"

  vitest run --coverage --coverage.reporter=json
  crap --lang typescript src/ --istanbul-json coverage/coverage-final.json

  crap --lang python src/ --no-coverage    worst-case ranking, not a gate

Exit codes:
  0  no function scores above --threshold
  1  one or more functions score above --threshold, or have no coverage figure
  2  tool error: missing dependency, bad input, or no functions found

Dependencies: radon (Python CC), coverage (Python coverage), lizard (Swift and
TypeScript CC), xcrun xccov (Swift coverage from Xcode; not needed for
--llvm-cov-json).
"""


def crap_score(cc: float, coverage: float) -> float:
    coverage = min(1.0, max(0.0, coverage))
    return cc ** 2 * (1 - coverage) ** 3 + cc


def crap_grade(score: float, warn_threshold: float, fail_threshold: float) -> str:
    if score > fail_threshold:
        return "FAIL"
    if score > warn_threshold:
        return "WARN"
    return "ok"


@dataclass
class FunctionResult:
    file: str
    name: str
    line: int
    cc: int
    coverage: Optional[float]
    crap: Optional[float]
    grade: str


@dataclass(frozen=True)
class Limits:
    min_cc: int
    warn: float
    threshold: float


def _to_result(fn: complexity_scan.Function, coverage_of: CoverageOf, limits: Limits) -> Optional[FunctionResult]:
    if fn.cc < limits.min_cc:
        return None
    cov = coverage_of(fn)
    if cov is None:
        return FunctionResult(fn.file, fn.name, fn.start, fn.cc, None, None, UNMEASURED)
    score = crap_score(fn.cc, cov)
    grade = crap_grade(score, limits.warn, limits.threshold)
    return FunctionResult(fn.file, fn.name, fn.start, fn.cc, cov, score, grade)


def _measured(results: list) -> list:
    return [r for r in results if r.crap is not None]


def _unmeasured(results: list) -> list:
    return [r for r in results if r.crap is None]


def unmeasured_files(results: list) -> list:
    return sorted({r.file for r in _unmeasured(results)})


def score(functions: list, coverage_of: CoverageOf, limits: Limits) -> list:
    results = [r for r in (_to_result(fn, coverage_of, limits) for fn in functions) if r is not None]
    return sorted(_measured(results), key=lambda r: r.crap, reverse=True) + _unmeasured(results)


def _assume_zero(fn: complexity_scan.Function) -> float:
    return 0.0


@dataclass(frozen=True)
class CoverageReport:
    format: CoverageFormat
    path: str


def _given_report(args) -> Optional[CoverageReport]:
    for coverage in COVERAGE_FORMATS:
        path = getattr(args, coverage.dest)
        if path is None:
            continue
        return CoverageReport(coverage, given_path(coverage.flag, path))
    return None


def _coverage_of(report: Optional[CoverageReport]) -> CoverageOf:
    if report is None:
        return _assume_zero
    return report.format.read(report.path)


def _coverage_source(report: Optional[CoverageReport]) -> str:
    return report.format.source if report else ASSUMED_ZERO


_GRADE_EMOJI  = {"ok": "✅", "WARN": "⚠️ ", "FAIL": "❌", UNMEASURED: "❔"}
_GRADE_COLOR  = {"ok": "\033[32m", "WARN": "\033[33m", "FAIL": "\033[31m", UNMEASURED: "\033[31m"}
_RESET        = "\033[0m"
GRADE_WIDTH   = len(UNMEASURED)
RULE_WIDTH    = 71 + GRADE_WIDTH


def _fmt_cov(cov: Optional[float]) -> str:
    return f"{cov * 100:5.1f}%" if cov is not None else "    ?"


def _fmt_crap(crap: Optional[float]) -> str:
    return f"{crap:6.1f}" if crap is not None else f"{NO_SCORE:>6}"


def _print_row(r: FunctionResult, no_color: bool) -> None:
    color = "" if no_color else _GRADE_COLOR.get(r.grade, "")
    reset = "" if no_color else _RESET
    emoji = _GRADE_EMOJI.get(r.grade, "  ")
    label = f"{Path(r.file).name}:{r.line}  {r.name}"
    if len(label) > LABEL_WIDTH:
        label = label[:LABEL_WIDTH - 1] + "…"
    print(f"{color}{emoji} {r.grade:{GRADE_WIDTH}}{reset}  {_fmt_crap(r.crap)}  {r.cc:3}  {_fmt_cov(r.coverage)}  {label}")


def print_table(results: list, no_color: bool, top: int) -> None:
    fails     = [r for r in results if r.grade == "FAIL"]
    non_fails = [r for r in _measured(results) if r.grade != "FAIL"]
    capped    = non_fails[:top] if top else non_fails
    shown     = fails + _unmeasured(results) + capped
    print(f"{'GRADE':{GRADE_WIDTH + 3}}  {'CRAP':6}  {'CC':3}  {'COV':6}  FUNCTION")
    print("─" * RULE_WIDTH)
    for r in shown:
        _print_row(r, no_color)
    hidden = len(non_fails) - len(capped)
    if hidden > 0:
        print(f"\n  … {hidden} more ok/WARN (pass --top 0 to show all)")


def _print_unmeasured(results: list) -> None:
    files = unmeasured_files(results)
    if files:
        print(f"  {len(_unmeasured(results))} unmeasured in {len(files)} file(s): {', '.join(files)}")


def _print_unread(unread: list, reasons: Optional[dict]) -> None:
    reasons = reasons or {}
    unreadable = [file for file in unread if file not in reasons]
    if unreadable:
        print(f"  {len(unreadable)} file(s) could not be read: {', '.join(unreadable)}")
    for file in unread:
        if file in reasons:
            print(f"  {file} unmeasured: {reasons[file]}")


def print_summary(results: list, warn_threshold: float, fail_threshold: float, unread: list = (),
                  reasons: Optional[dict] = None) -> None:
    measured = _measured(results)
    n_fail = sum(1 for r in measured if r.grade == "FAIL")
    n_warn = sum(1 for r in measured if r.grade == "WARN")
    n_ok   = len(measured) - n_fail - n_warn
    print()
    print(f"  {len(results)} function(s) · {n_ok} ok · {n_warn} warn · {n_fail} fail")
    _print_unmeasured(results)
    _print_unread(unread, reasons)
    if measured:
        avg_crap = sum(r.crap for r in measured) / len(measured)
        print(f"  Max CRAP: {max(r.crap for r in measured):.1f}  ·  Mean CRAP: {avg_crap:.1f}")
    print(f"  Thresholds: warn > {warn_threshold}  fail > {fail_threshold}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="CRAP score checker — CRAP(f) = CC²(1−cov)³ + CC",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=USAGE,
    )
    p.add_argument("--lang", choices=list(LANGUAGES), required=True,
                   help="Language to analyse")
    p.add_argument("paths", nargs="*", default=["."],
                   help="Files or directories to scan (default: current dir)")

    cov = p.add_mutually_exclusive_group()
    for coverage in COVERAGE_FORMATS:
        cov.add_argument(coverage.flag, dest=coverage.dest, metavar="FILE", help=coverage.help)
    cov.add_argument("--no-coverage", action="store_true",
                     help="Assume 0%% coverage (worst-case scores)")

    p.add_argument("--threshold", type=float, default=FAIL_THRESHOLD,
                   help="CRAP score that fails the build (default: %(default)g, per ADR-001)")
    p.add_argument("--warn", type=float, default=WARN_THRESHOLD,
                   help="CRAP score that triggers a warning (default: %(default)g)")
    p.add_argument("--min-cc", type=int, default=2,
                   help="Skip functions with CC < N (default: 2; omits trivial 1-branch functions)")
    p.add_argument("--top", type=int, default=20,
                   help="Show only the N worst ok/WARN functions; FAIL rows always shown; "
                        "0 = show all (default: 20)")
    p.add_argument("--json", dest="json_output", action="store_true",
                   help="Emit JSON for CI/tooling consumers")
    p.add_argument("--no-color", action="store_true",
                   help="Disable ANSI colour in table output")
    p.add_argument("--allow-empty", action="store_true",
                   help="Exit 0 when no functions are found (suppresses the empty-scan error)")
    p.add_argument("--strict-freshness", action="store_true",
                   help="Exit 2 (tool error) when coverage file is older than the newest source file scanned")
    p.add_argument("--baseline", metavar="FILE",
                   help="Fail only on functions that are new or worse than this file; needs coverage")
    recording = p.add_mutually_exclusive_group()
    recording.add_argument("--update", action="store_true",
                           help="Lower the baseline to match the tree")
    ratchet.add_rerecord(recording)
    return p


def _check_coverage_flag(args) -> None:
    own = " or ".join(coverage.flag for coverage in LANGUAGES[args.lang].coverage)
    for lang, scored in LANGUAGES.items():
        for coverage in scored.coverage:
            if lang != args.lang and getattr(args, coverage.dest) is not None:
                raise ToolError(f"{coverage.flag} is {languages.LANGUAGES[lang].label}-only; use {own} for {args.lang}")


def _validate_args(args) -> None:
    if args.warn >= args.threshold:
        raise ToolError(f"--warn ({args.warn}) must be less than --threshold ({args.threshold})")
    _check_coverage_flag(args)


def _check_coverage_source(args, report: Optional[CoverageReport]) -> None:
    if report or args.no_coverage:
        return
    if not args.json_output:
        print(
            "[crap] No coverage source given — computing worst-case scores "
            "(0% coverage assumed).\n",
            file=sys.stderr,
        )


def _check_report_matched(report: Optional[CoverageReport], results: list) -> None:
    if report and results and all(r.coverage is None for r in results):
        print(f"{TAG}{UNMATCHED_REPORT}", file=sys.stderr)


def _mtime(file: Path) -> float:
    try:
        return file.stat().st_mtime
    except OSError:
        return 0.0


def _newest_source_mtime(sources: list) -> Optional[float]:
    newest = max(map(_mtime, sources), default=0.0)
    return newest if newest > 0 else None


def _fail_or_warn(message: str, strict: bool) -> None:
    if strict:
        raise ToolError(message)
    print(f"{TAG}{message}", file=sys.stderr)


def _check_staleness(coverage_path: str, sources: list, strict: bool) -> None:
    try:
        cov_mtime = Path(coverage_path).stat().st_mtime
    except OSError:
        return
    newest = _newest_source_mtime(sources)
    if newest is None or newest <= cov_mtime:
        return
    _fail_or_warn(
        f"⚠️  coverage file may be stale: {Path(coverage_path).name} is older than the newest source file",
        strict,
    )


def _maybe_check_staleness(args, report: Optional[CoverageReport], sources: list) -> None:
    if report:
        _check_staleness(report.path, sources, args.strict_freshness)


def _check_results_empty(results: list, args, found: complexity_scan.Scan) -> None:
    if results or found.unread:
        return
    complexity_scan.print_skipped(found.skipped, sys.stderr)
    message = (
        f"no functions analysed in: {', '.join(args.paths)}\n"
        "  Check that the paths contain source files for the chosen --lang.\n"
        "  Use --allow-empty to suppress this error."
    )
    _fail_or_warn(message, strict=not args.allow_empty)


def _fn_to_dict(r: FunctionResult, cov_source: str) -> dict:
    return {
        "file":            r.file,
        "name":            r.name,
        "line":            r.line,
        "cc":              r.cc,
        "coverage":        r.coverage,
        "crap":            round(r.crap, 2) if r.crap is not None else None,
        "grade":           r.grade,
        "coverage_source": cov_source if r.coverage is not None else None,
    }


def _print_json(results: list, args, n_fail: int, found: complexity_scan.Scan, cov_source: str) -> None:
    payload = {
        "threshold":       args.threshold,
        "warn":            args.warn,
        "pass":            n_fail == 0,
        "coverage_source": cov_source,
        "functions":       [_fn_to_dict(r, cov_source) for r in results],
        "unmeasured":      sorted({*unmeasured_files(results), *found.unread}),
        "skipped":         found.skipped,
    }
    print(json_report.dumped(payload))


def _emit_output(results: list, args, n_fail: int, found: complexity_scan.Scan, cov_source: str) -> None:
    if args.json_output:
        _print_json(results, args, n_fail, found, cov_source)
        return
    print_table(results, no_color=args.no_color, top=args.top)
    print_summary(results, warn_threshold=args.warn, fail_threshold=args.threshold, unread=found.unread,
                  reasons=found.reasons)
    complexity_scan.print_skipped(found.skipped, sys.stdout)


def _check_baseline_args(args, report: Optional[CoverageReport]) -> None:
    if args.baseline is not None:
        given_path("--baseline", args.baseline)
    if args.update and args.baseline is None:
        raise ToolError("--update needs --baseline")
    if args.rerecord and args.baseline is None:
        raise ToolError("--rerecord needs --baseline")
    if args.baseline and report is None:
        raise ToolError("--baseline needs coverage data. Worst-case scores are a ranking, not a gate (ADR-001).")


def _shown(r: FunctionResult) -> str:
    return f"{r.grade}  CRAP={_fmt_crap(r.crap).strip()}  {r.file}:{r.line}  {r.name}"


def findings(results: list) -> list:
    found = []
    for r in results:
        if r.grade == "FAIL" or r.grade == UNMEASURED:
            number = None if r.crap is None else round(r.crap, 2)
            found.append(ratchet.Finding(ratchet.Location(r.file, r.name), number, FINDING_KIND, _shown(r)))
    return found


def _asked(args, where) -> ratchet.Asked:
    return ratchet.Asked(Path(args.baseline) if args.baseline else None, args.update or args.rerecord,
                         covers=project_files.written_in_language(where, args.lang), rerecording=args.rerecord)


def gate(argv, root) -> ratchet.Result:
    args = build_parser().parse_args(argv)
    _validate_args(args)
    report = _given_report(args)
    _check_coverage_source(args, report)
    _check_baseline_args(args, report)
    coverage_of = _coverage_of(report)
    sources = complexity_scan.find_sources(args.paths, args.lang, root)
    _maybe_check_staleness(args, report, sources.files)
    found = complexity_scan.count_functions(sources, args.lang)
    results = score(found.functions, coverage_of, Limits(args.min_cc, args.warn, args.threshold))
    _check_results_empty(results, args, found)
    _check_report_matched(report, results)
    failing = findings(results) + complexity_scan.unread_findings(found, FINDING_KIND)
    _emit_output(results, args, len(failing), found, _coverage_source(report))
    out = sys.stderr if args.json_output else sys.stdout
    where = lambda: project_files.root_for(args.paths, root)
    return ratchet.enforce(lambda: failing, _asked(args, where), out, root=where)


def main(argv=None, root=None) -> None:
    sys.exit(ratchet.run_gate(gate, argv, root, TAG))


if __name__ == "__main__":
    main()
