import argparse
import difflib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from quality_gates import project_files, skills_sync
from quality_gates.errors import TOOL_ERROR_EXIT, ToolError
from quality_gates.manifest import BROKEN_EXIT, BrokenFileError, load_components

TEMPLATES = Path(__file__).parent / "agent_doc_templates"
AGENT_SKILLS_HEADING = "## Agent skills"
GATES_PLACEHOLDER = "{gates}"
FORMAT_PLACEHOLDER = "{format}"
REVIEW_CHECKS_PAGE = skills_sync.SHIPPED / "standards" / "review-checks.md"
PROJECT_RULES_HEADING = "## The project's rules\n\n"
MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
NO_GATE_COULD = "none could"
GITHUB = "github"
COMMAND = "qg-agent-docs"

TRACKER_SUMMARIES = {
    "github": "GitHub Issues on this repo, through the `gh` CLI",
    "gitlab": "GitLab Issues on this repo, through the `glab` CLI",
    "local": "Markdown files under `.scratch/` in this repo",
}

AGENT_SKILLS_BLOCK = """## Agent skills

### Issue tracker

{tracker}. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

{pull_requests}"""

PULL_REQUESTS_HEADING = "### Pull requests"
WRITE_FAILED = "{}: {}. Some files may already be written; fix this, then rerun qg-agent-docs."
NEEDS_BLOCK = "it needs the Agent skills block or its pull requests section"

PULL_REQUESTS_SECTION = """### Pull requests

Write every PR body with the `pr` skill: Summary, Evidence, Merge Danger. `.github/pull_request_template.md` holds the same headings.
"""


def plan(tracker):
    files = {
        project_files.ISSUE_TRACKER_DOC: f"issue-tracker-{tracker}.md",
        project_files.TRIAGE_LABELS_DOC: "triage-labels.md",
        project_files.DOMAIN_DOC: "domain.md",
        project_files.PR_TEMPLATE: "pull-request.md",
        project_files.CODING_STANDARDS: "coding-standards.md",
    }
    if tracker == GITHUB:
        files[project_files.ESCAPED_TEMPLATE] = "escaped.md"
    return files


def gate_options(gates):
    if not gates:
        return NO_GATE_COULD
    return ", ".join(gates) + f", or {NO_GATE_COULD}"


def gates_of(root, manifest):
    choice = project_files.read_choice(root)
    return () if choice is None else manifest.gates_among(choice.chosen)


def diff(old, new, name):
    lines = difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=f"{name} (before)", tofile=f"{name} (now)",
    )
    return "".join(lines)


def customised(have, base, template, name):
    if name == project_files.CODING_STANDARDS:
        return "customised by you; kept as it is", ""
    if base == template:
        return "customised by you; the template has not changed", ""
    if base is None:
        return "customised, with no record of the template it started from; your file against the current template:", diff(have, template, name.name)
    return "customised by you, and the template has changed since; the template's change, for you to adopt or not:", diff(base, template, name.name)


@dataclass(frozen=True)
class Decision:
    status: str
    detail: str = ""
    writes: tuple = ()
    text: str = ""


def decided(root, name, template):
    base_name = project_files.template_base(name)
    have, base = project_files.read_kept(root, name), project_files.read_kept(root, base_name)
    if have is None or have == template or have == base:
        status = "created" if have is None else "already in place" if have == template else "updated to the new template; you had not edited it"
        writes = tuple(path for path in (name, base_name) if not project_files.holds_exactly(root, path, template))
        return Decision(status, writes=writes, text=template)
    return Decision(*customised(have, base, template, name))


def lines_of(text):
    return (text.rstrip("\n") + "\n").splitlines(keepends=True) if text else []


def lacks_block_or_pull_requests_section(text):
    lines = lines_of(text)
    return AGENT_SKILLS_HEADING + "\n" not in lines or PULL_REQUESTS_HEADING + "\n" not in lines


def add_agent_skills_block(root, tracker, text):
    lines = lines_of(text)
    if AGENT_SKILLS_HEADING + "\n" in lines:
        return add_pull_requests_section(root, lines)
    block = AGENT_SKILLS_BLOCK.format(tracker=TRACKER_SUMMARIES[tracker], pull_requests=PULL_REQUESTS_SECTION)
    project_files.write_instruction_file(root, (text.rstrip("\n") + "\n\n" if text.strip() else "") + block)
    return "added"


def block_end(lines, start):
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("## "):
            return index
    return len(lines)


def add_pull_requests_section(root, lines):
    if PULL_REQUESTS_HEADING + "\n" in lines:
        return "already in place"
    end = block_end(lines, lines.index(AGENT_SKILLS_HEADING + "\n"))
    before = "".join(lines[:end]).rstrip("\n") + "\n\n"
    after = "".join(lines[end:])
    project_files.write_instruction_file(root, before + PULL_REQUESTS_SECTION + ("\n" + after if after else ""))
    return "pull requests section added"


def project_rules_format():
    page = REVIEW_CHECKS_PAGE.read_text(encoding="utf-8")
    paragraph = page.split(PROJECT_RULES_HEADING, 1)[1].split("\n\n", 1)[0]
    return MARKDOWN_LINK.sub(r"\1", paragraph)


def filled(name, template, gates):
    if name == project_files.ESCAPED_TEMPLATE:
        return template.replace(GATES_PLACEHOLDER, gate_options(gates))
    if name == project_files.CODING_STANDARDS:
        return template.replace(FORMAT_PLACEHOLDER, project_rules_format())
    return template


def not_written(problem):
    return Decision(f"not written; {problem}")


def decide(preflight, name, template, docs):
    problem = project_files.doc_problem(preflight, name, docs)
    return not_written(problem) if problem else decided(preflight.root, name, template)


def held_back(preflight, decision, docs):
    problems = [check for name in decision.writes for check in (project_files.write_problem(preflight, name),
                                                                project_files.held_as_a_record(preflight, name, docs))]
    problem = next((problem for problem in problems if problem), None)
    return not_written(problem.text) if problem else decision


def write(root, decision):
    for name in decision.writes:
        project_files.write_kept(root, name, decision.text)


def decisions_for(preflight, tracker, templates, gates):
    files = plan(tracker)
    found = {name: decide(preflight, name, filled(name, (templates / file).read_text(encoding="utf-8"), gates), files)
             for name, file in files.items()}
    writes = [name for decision in found.values() for name in decision.writes]
    project_files.refuse_any([project_files.project_folder_problem(preflight, writes)], COMMAND)
    return {name: held_back(preflight, decision, files) for name, decision in found.items()}


def skills_block_status(preflight, tracker, name, text):
    if lacks_block_or_pull_requests_section(text):
        problem = project_files.held_as_a_record(preflight, name, plan(tracker))
        if problem:
            return not_written(problem.text).status
    return add_agent_skills_block(preflight.root, tracker, text)


def run(root, tracker, templates=TEMPLATES, gates=()):
    preflight = project_files.docs_preflight(root)
    project_files.refuse_any([project_files.instruction_file_problem(preflight, lacks_block_or_pull_requests_section,
                                                                     NEEDS_BLOCK)], COMMAND)
    instructions = project_files.instruction_file(root)
    text = project_files.read_kept(root, instructions.name) or ""
    decisions = decisions_for(preflight, tracker, templates, gates)
    for decision in decisions.values():
        write(root, decision)
    report = [(name.as_posix(), decision.status, decision.detail) for name, decision in decisions.items()]
    return report + [(f"{instructions.name} Agent skills block", skills_block_status(preflight, tracker, instructions.name, text), "")]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="qg-agent-docs",
        description="Write docs/agents/ from Matt Pocock's setup templates, write the PR template, and add the Agent skills "
                    "block to CLAUDE.md. Never overwrites a file you edited; shows the template's "
                    "changes instead, except for CODING_STANDARDS.md, which is kept and reported in one line.",
    )
    parser.add_argument("--tracker", choices=sorted(TRACKER_SUMMARIES), required=True)
    parser.add_argument("--root", type=Path, help="default: the top of the git repository")
    return parser


def root_of(given):
    if given is None:
        return project_files.git_root()
    with project_files.unreadable_as(ToolError, given):
        os.stat(os.path.join(given, os.curdir))
    return given


def main(argv=None, templates=TEMPLATES, manifest=None):
    args = build_parser().parse_args(argv)
    try:
        root = root_of(args.root)
        gates = gates_of(root, manifest or load_components())
        report = run(root, args.tracker, templates, gates)
    except ToolError as error:
        print(f"qg-agent-docs: {error}", file=sys.stderr)
        sys.exit(TOOL_ERROR_EXIT)
    except OSError as error:
        print(f"{COMMAND}: {WRITE_FAILED.format(error.filename, project_files.reason_of(error))}", file=sys.stderr)
        sys.exit(TOOL_ERROR_EXIT)
    except BrokenFileError as error:
        print(f"qg-agent-docs: {error}", file=sys.stderr)
        sys.exit(BROKEN_EXIT)
    for name, status, detail in report:
        print(f"{name}: {status}")
        if detail:
            print(detail)
    sys.exit(0)
