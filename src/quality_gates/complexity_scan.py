import ast
import csv
import importlib.util
import io
import os
import sys
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from subprocess import PIPE, run
from typing import Optional

from quality_gates import code_reader, languages, project_files, ratchet
from quality_gates.errors import ToolError

LIZARD_CCN = 1
LIZARD_FILE = 6
LIZARD_NAME = 7
LIZARD_START = 9
LIZARD_END = 10
EXIT_0_ON_WARNINGS = ("-i", "-1")

UNREADABLE = (OSError, ValueError, SyntaxError, RecursionError, MemoryError)
UNREAD = f"{ratchet.UNREAD_FILE}, so its functions were not counted"
LIZARD_STOPPED = "{cause}, so its functions from there on were not counted"
STOPPED_FILE_BLOCKS_UPDATE = (
    "In a file lizard stopped reading, a listed function over the threshold also blocks --update "
    "until the file is taken out of the scan or the comment that stops lizard is deleted."
)
RULE_COULD_NOT_READ = "the stop rule could not read it, so its functions may not all have been counted"
UNREAD_RULE_FILE_BLOCKS_UPDATE = (
    "In a file the stop rule could not read, a listed function over the threshold also blocks --update "
    "until the file is taken out of the scan."
)
GENERATED_CODE = "GENERATED CODE"
GENERATED_CODE_STOPS_LIZARD = "lizard stops reading at the {words} comment on line {line}"

ORDINAL_MARK = "#"
NAME_SEPARATOR = "."
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
LIZARD_MISSING = "lizard is missing, though quality-gates depends on it.\n  Reinstall quality-gates in this environment."
RADON_MISSING = "radon is not installed.\n  Install with: pip3 install radon"
RADON = "radon"
LIZARD = "lizard"


@dataclass(frozen=True)
class Function:
    file: str
    name: str
    cc: int
    start: int
    end: int
    unlabelled_name: str


@dataclass(frozen=True)
class Counter:
    tool: str
    lizard_languages: tuple = ()


COUNTERS = {
    "python": Counter(RADON),
    "swift": Counter(LIZARD, ("swift",)),
    "typescript": Counter(LIZARD, ("typescript", "tsx", "javascript", "jsx")),
}


def stops_at_generated_code(syntax: code_reader.Syntax):
    def rule(source: str) -> Optional[str]:
        for comment in code_reader.read(source, syntax).comments:
            if GENERATED_CODE in comment.text:
                return GENERATED_CODE_STOPS_LIZARD.format(words=GENERATED_CODE, line=comment.start)
        return None
    return rule


WHERE_LIZARD_STOPS: dict = {
    "typescript": stops_at_generated_code(code_reader.TYPESCRIPT),
    "swift": stops_at_generated_code(code_reader.SWIFT),
}


@dataclass(frozen=True)
class Sources:
    files: list
    skipped: list


@dataclass(frozen=True)
class Scan:
    functions: list
    files: list
    skipped: list
    unread: list = field(default_factory=list)
    reasons: dict = field(default_factory=dict)


def unread_finding(file: str, kind: str, reason: str = UNREAD, advice: str = "") -> ratchet.Finding:
    return ratchet.Finding(ratchet.Location(file), None, kind, reason, reason, advice)


def stopped_finding(file: str, kind: str, reason: str) -> ratchet.Finding:
    advice = UNREAD_RULE_FILE_BLOCKS_UPDATE if reason == RULE_COULD_NOT_READ else STOPPED_FILE_BLOCKS_UPDATE
    return unread_finding(file, kind, reason, advice)


def unread_findings(found: Scan, kind: str) -> list:
    return [stopped_finding(file, kind, found.reasons[file]) if file in found.reasons else unread_finding(file, kind)
            for file in found.unread]


def print_skipped(skipped: list, out) -> None:
    if skipped:
        print(f"Skipped {len(skipped)} folder(s): {', '.join(skipped)}", file=out)


def parse_row(row: list) -> Optional[Function]:
    if len(row) <= LIZARD_END:
        return None
    try:
        name = row[LIZARD_NAME].strip()
        return Function(row[LIZARD_FILE].strip(), name, int(row[LIZARD_CCN]),
                        int(row[LIZARD_START]), int(row[LIZARD_END]), name)
    except ValueError:
        return None


def command(file_list: str, lizard_languages: tuple) -> list:
    flags = [arg for language in lizard_languages for arg in ("-l", language)]
    return [sys.executable, "-m", "lizard", *flags, *EXIT_0_ON_WARNINGS, "--csv", "-f", file_list]


def _run_lizard(files: list, lizard_languages: tuple, runner):
    with tempfile.TemporaryDirectory() as folder:
        file_list = os.path.join(folder, "files.txt")
        Path(file_list).write_text("".join(f"{file}\n" for file in files), encoding="utf-8")
        return (runner or run)(command(file_list, lizard_languages), stdout=PIPE, stderr=PIPE, text=True)


def _lizard_functions(files: list, lizard_languages: tuple, runner) -> list:
    if importlib.util.find_spec("lizard") is None:
        raise ToolError(LIZARD_MISSING)
    if not files:
        return []
    result = _run_lizard(files, lizard_languages, runner)
    if result.returncode != 0:
        raise ToolError(f"lizard failed:\n{result.stderr.strip()}")
    rows = csv.reader(io.StringIO(result.stdout.strip()))
    return [fn for fn in map(parse_row, rows) if fn is not None]


def _radon_visitors():
    try:
        from radon import visitors
    except ImportError:
        raise ToolError(RADON_MISSING) from None
    return visitors


def _read_source(file: Path, visitors) -> Optional[tuple]:
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
        found = visitors.ComplexityVisitor.from_ast(tree)
    except UNREADABLE:
        return None
    nodes = {(n.name, n.lineno, n.col_offset): n for n in ast.walk(tree) if isinstance(n, FUNCTION_NODES)}
    return found.functions + found.classes, nodes


def _classes_in(node) -> list:
    found = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            found.append(child)
        elif not isinstance(child, FUNCTION_NODES):
            found.extend(_classes_in(child))
    return found


def _classes_defined_in(block, nodes: dict, visitors) -> list:
    node = nodes.get((block.name, block.lineno, block.col_offset))
    classes = []
    for class_node in _classes_in(node):
        classes.extend(visitors.ComplexityVisitor.from_ast(class_node).classes)
    return classes


def _end_line(block, nodes: dict) -> int:
    return nodes[(block.name, block.lineno, block.col_offset)].end_lineno


def _flatten(block, file: str, outer: tuple, visitors, nodes: dict) -> list:
    path = (*outer, block.name)
    if isinstance(block, visitors.Class):
        inner = block.methods + block.inner_classes
        own = []
    else:
        inner = block.closures + _classes_defined_in(block, nodes, visitors)
        name = NAME_SEPARATOR.join(path)
        own = [Function(file, name, block.complexity, block.lineno, _end_line(block, nodes), name)]
    return own + [fn for child in inner for fn in _flatten(child, file, path, visitors, nodes)]


def _python_functions(files: list) -> tuple:
    visitors = _radon_visitors()
    functions, unread = [], []
    for file in files:
        source = _read_source(file, visitors)
        if source is None:
            unread.append(str(file))
            continue
        blocks, nodes = source
        functions.extend(fn for block in blocks for fn in _flatten(block, str(file), (), visitors, nodes))
    return functions, unread


def with_labels(functions: list) -> list:
    seen: dict = {}
    labelled = []
    for fn in sorted(functions, key=lambda f: (f.file, f.start)):
        count = seen[(fn.file, fn.name)] = seen.get((fn.file, fn.name), 0) + 1
        labelled.append(fn if count == 1 else replace(fn, name=f"{fn.name}{ORDINAL_MARK}{count}"))
    return labelled


def _count_with_radon(sources: list, lang: str, runner) -> Scan:
    functions, unread = _python_functions(sources)
    return Scan(with_labels(functions), [str(f) for f in sources], [], unread)


def _source_lizard_reads(file: Path) -> Optional[str]:
    from lizard_ext.auto_open import auto_read
    try:
        return auto_read(str(file))
    except OSError:
        return None


def _cause_in(source: str, rule) -> Optional[str]:
    try:
        cause = rule(source)
    except UNREADABLE:
        return RULE_COULD_NOT_READ
    return None if cause is None else LIZARD_STOPPED.format(cause=cause)


def _where_lizard_stopped(file: Path, rule) -> Optional[str]:
    source = _source_lizard_reads(file)
    return None if source is None else _cause_in(source, rule)


def _lizard_stops(sources: list, lang: str) -> dict:
    rule = WHERE_LIZARD_STOPS.get(lang)
    if rule is None:
        return {}
    reasons = {str(file): _where_lizard_stopped(file, rule) for file in sources}
    return {file: reason for file, reason in reasons.items() if reason is not None}


def _count_with_lizard(sources: list, lang: str, runner) -> Scan:
    functions = with_labels(_lizard_functions(sources, COUNTERS[lang].lizard_languages, runner))
    stopped = _lizard_stops(sources, lang)
    return Scan(functions, sorted({fn.file for fn in functions} | set(stopped)), [], list(stopped), stopped)


COUNTING_TOOLS = {
    RADON: _count_with_radon,
    LIZARD: _count_with_lizard,
}


def find_sources(paths: list, lang: str, root=None) -> Sources:
    files, skipped = project_files.files_in_scope(paths, root)
    suffixes = languages.suffixes_of([lang])
    return Sources([f for f in files if f.suffix in suffixes], skipped)


def count_functions(sources: Sources, lang: str, runner=None) -> Scan:
    return replace(COUNTING_TOOLS[COUNTERS[lang].tool](sources.files, lang, runner), skipped=sources.skipped)


def scan(paths: list, lang: str, runner=None, root=None) -> Scan:
    return count_functions(find_sources(paths, lang, root), lang, runner)
