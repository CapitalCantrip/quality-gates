import errno
import filecmp
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
from collections import namedtuple
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache, partial
from itertools import combinations, dropwhile, takewhile
from pathlib import Path, PurePosixPath
from typing import Optional

from quality_gates import languages
from quality_gates.errors import CANNOT_BE_READ, ToolError
from quality_gates.manifest import (BrokenFileError, fail_unless, json_from, known, known_languages, read_json, require,
                                   unique)

HOOKS_SOURCE = Path(__file__).parent / "hooks"
AGENTS_SOURCE = Path(__file__).parent / "agents"
AGENT_SUFFIX = ".md"
SHIPPED_AGENTS_LIST = ".shipped-by-quality-gates"
OWN_AGENT = "the project's own agent has a name quality-gates ships"
NO_LONGER_SHIPPED = "not shipped"
AGENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
FRONTMATTER_FENCE = "---"
FRONTMATTER_NAME = re.compile(r"(?P<quote>[\"']?)name(?P=quote)\s*:\s*(?P<value>.*?)\s*(?:\s#.*)?$")
TEXT_WITH_BOM = "utf-8-sig"
STAGE_GUARD = "stage_guard.py"
LABEL_GUARD = "label_guard.py"
GUARDS = {STAGE_GUARD: "the stage guard", LABEL_GUARD: "the label guard"}
LAUNCHER = re.compile(r"python[\d.]*|pypy[\d.]*|py|env|exec|uv|poetry|pdm|pipenv|sh|bash|zsh")
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
GUARD_COMMAND = 'python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/{}"'
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")
ASKING_PREFIX = "**Asking the builder:**"
ASKING_LINE = (
    ASKING_PREFIX + " ask when uncertain about anything irreversible, outward-facing or large "
    "in scope, and proceed on reversible work with a stated default. Every question gives what "
    "is at stake in plain words, two or three options with only the pros and cons the builder "
    "would notice, and a recommendation with its reason (`standards` skill, *ask the builder*)."
)
GIT_ROOT = ("git", "rev-parse", "--show-toplevel")
GIT_DIR_OF = ("git", "rev-parse", "--absolute-git-dir")
GIT_DIR_VARIABLE = "GIT_DIR"
DOT_GIT = ".git"
GIT_WORK_TREE_VARIABLE = "GIT_WORK_TREE"
FILES_GIT_WOULD_COMMIT = ("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard")
COMMIT_OF = ("git", "rev-parse", "--verify", "--quiet")
OPTION_START = "-"
NEWER_CHOICE = "{}: format_version {!r} is newer than this quality-gates reads: bump the pin"
UNREADABLE_VERSION = "{}: cannot read format_version {!r}: it must be a whole number from 1 to {}"
NO_GIT = "git is not on the PATH: install git, or add it to the PATH, and run again"
NOT_A_COMMIT = "{} names no commit in this repository: fetch it first, for example `git fetch origin main`"
OUTSIDE_THE_REPO = "{} is outside the repository at {}: name a file inside it"
AS_A_COMMIT = "^{commit}"
BLOB_AT = ("git", "cat-file", "blob")
DEFAULT_BRANCHES = (
    "refs/remotes/origin/HEAD", "refs/heads/main", "refs/heads/master", "refs/remotes/origin/main",
    "refs/remotes/origin/master",
)
BRANCH_PREFIXES = ("refs/heads/", "refs/remotes/")
ORIGIN_HEAD = DEFAULT_BRANCHES[0]
SYMBOLIC_REF = ("git", "symbolic-ref", "--quiet")
IGNORES_CASE = ("git", "config", "--bool", "core.ignorecase")
GIT_TRUE = "true"
LIST_TREE = ("git", "ls-tree", "-r", "-z", "--name-only")
MainCopy = namedtuple("MainCopy", "branch data path")
Holder = namedtuple("Holder", "branch restore")
NOT_A_GIT_REPO = (
    "not inside a git repository: quality-gates looks at the files git would commit, so run it inside the "
    "project's repository, or run `git init` there first"
)
ALREADY_SCANNED = " (already scanned)"
A_SUBMODULE = " (a submodule: scan it from inside)"
FOLDERS_SKIPPED_OUTSIDE_THE_REPO = frozenset({
    ".git", ".venv", "venv", ".direnv", "node_modules", "__pycache__", "backups", "build", ".build", "dist",
    ".tox", ".mypy_cache", ".pytest_cache", ".worktrees",
})
IGNORED_NOTE = "Skipped {}: git ignores it, and quality-gates scores only the files git would commit"
WORKFLOW_SUFFIXES = (".yml", ".yaml")
WORKFLOWS = Path(".github") / "workflows"
CLAUDE_DIR = ".claude"
SKILLS_DEST = Path(CLAUDE_DIR) / "skills"
COPIED_HOOKS = "hooks"
COPIED_AGENTS = "agents"
SETTINGS = "settings.json"
PRE_COMMIT_HOOK = ".githooks/pre-commit"
PIN_FILE = "pyproject.toml"
AGENT_DOCS = Path("docs") / "agents"
TEMPLATE_BASES = AGENT_DOCS / ".base"
ISSUE_TRACKER_DOC = AGENT_DOCS / "issue-tracker.md"
TRIAGE_LABELS_DOC = AGENT_DOCS / "triage-labels.md"
DOMAIN_DOC = AGENT_DOCS / "domain.md"
GITHUB_FOLDER = Path(".github")
PR_TEMPLATE = GITHUB_FOLDER / "pull_request_template.md"
ISSUE_TEMPLATES = GITHUB_FOLDER / "ISSUE_TEMPLATE"
ESCAPED_TEMPLATE = ISSUE_TEMPLATES / "escaped.md"
CODING_STANDARDS = Path("CODING_STANDARDS.md")
ESCAPED_NAME = "escaped"
FORM_SUFFIXES = (".yml", ".yaml")
COMMENT_DEBT_BASELINE = "comment-debt.json"
CC_BASELINE = "cc-baseline.json"
CRAP_BASELINE = "crap-baseline.json"
SILENCER_BASELINE = "silencer-baseline.json"
BASELINES = (CC_BASELINE, CRAP_BASELINE, COMMENT_DEBT_BASELINE, SILENCER_BASELINE)
BASELINES_NAMED_FIRST_TO_LAST = (COMMENT_DEBT_BASELINE, CC_BASELINE, CRAP_BASELINE, SILENCER_BASELINE)
CHOICE_FILE = "quality-gates.json"
CHOICE_FORMAT_VERSION = 1
CHOICE_REQUIRED = ("format_version", "languages", "exclude", "components", "commit_time_limit_seconds", "settings")
COMPONENTS_REQUIRED = ("chosen", "declined")
COMMENT_GATE = "no-comments"
COMMENT_GATE_REQUIRED = ("exclude", "conventions")
ON_WITHOUT_A_CHOICE_FILE = frozenset({COMMENT_GATE})
RECOGNISED_CONVENTIONS = frozenset({"rust-safety"})
DEFAULT_COMMIT_TIME_LIMIT_SECONDS = 2
CHOICE_DEFAULTS = {"languages": [], "exclude": [], "components": {"chosen": [], "declined": []},
                   "commit_time_limit_seconds": DEFAULT_COMMIT_TIME_LIMIT_SECONDS, "settings": {}}
KEPT_BY_QUALITY_GATES = (".claude/skills/", ".claude/hooks/", PRE_COMMIT_HOOK)
FIXTURE_FOLDERS = ("fixtures", "fixture", "__fixtures__", "testdata")
FIRST_LINE_BYTES = 256
WILL_CREATE = "will be created"
WILL_CHANGE = "will change"
UNCHANGED = "unchanged"
CHOSEN, DECLINED, UNLISTED = "chosen", "declined", "unlisted"
FILES_SHOWN = 3
COMMENT_GATE_COMMAND = "comment-debt"
EXCLUDE_FLAG = "--exclude"
COMMAND_SEPARATORS = frozenset({"&&", "||", "|", ";"})
TOP_KEY = re.compile(r"""(["']?)([\w-]+)\1[ \t]*:(.*)""")
STEPS_KEY = re.compile(r"[ \t]+steps[ \t]*:[ \t]*(?:#.*)?")
RUN_KEY = re.compile(r"run[ \t]*:(.*)", re.DOTALL)
NAME_AT_START = re.compile(r"""(?:-[ \t]+)?(["']?)([\w-]+)\1""")
FLOW_WORD = re.compile(r"[\w-]+")
TRAILING_COMMENT = re.compile(r"(?:^|\s)#")
TRIGGERS_KEY, JOBS_KEY, PULL_REQUEST = "on", "jobs", "pull_request"
COMMENT_START, ITEM_START = "#", "- "
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
FLOW_OPEN, FLOW_CLOSE = ("[", "{"), ("]", "}")
NOT_PLAIN = ("|", ">", '"', "'")
TOLERATED_COMMAND = ("qg", "tolerated")
STEP_INDENT = "      "
RERUN_TYPES = "types: [opened, synchronize, reopened, labeled, unlabeled]"
PASTE_THE_STEP = ("No workflow that runs on pull requests runs `qg tolerated` yet; paste it at the end of the steps "
                  "of the job that runs the gates, indented like the other steps of that job, and give the workflow's "
                  "pull_request trigger `" + RERUN_TYPES + "` so that adding or removing a label runs it again:")
LABELS_VARIABLE = "QG_PR_LABELS"
RUN_IT_IN_YOUR_CI = ("No workflow that runs on pull requests runs `qg tolerated` yet, and this project has no GitHub "
                     "workflows folder: run `qg tolerated --against <base branch>` in your CI on each pull or merge "
                     "request, with the request's labels, comma-separated, in `" + LABELS_VARIABLE + "`.")
LABELS_ENV_LINE = LABELS_VARIABLE + ": ${{ join(github.event.pull_request.labels.*.name, ',') }}"
RERUN_ON = frozenset({"labeled", "unlabeled"})
TYPES_KEY = "types"
ENV_KEY = re.compile(r"env[ \t]*:(.*)", re.DOTALL)
KEY_LINE = re.compile(r"""[ \t]*(["']?)([\w-]+)\1[ \t]*:(.*)""")
FLOW_KEY = re.compile(r"([\w-]+)[ \t]*:")
PASS_THE_LABELS = ("The `qg tolerated` step in {} does not pass the pull request's labels; add this line under the "
                   "step's `env:`, indented like its other variables: "
                   + LABELS_ENV_LINE.replace("{", "{{").replace("}", "}}"))
RERUN_ON_LABELS = ("The pull_request trigger of {} does not run the workflow again when a label is added or removed; "
                   "give it `" + RERUN_TYPES + "`.")
TOLERATED_STEP = (
    "- name: qg tolerated",
    "  if: github.event_name == 'pull_request'",
    "  shell: bash",
    "  env:",
    "    BASE: ${{ github.base_ref }}",
    "    " + LABELS_ENV_LINE,
    "  run: |",
    '    git fetch --no-tags --depth=1 origin "+refs/heads/${BASE}:refs/remotes/origin/${BASE}"',
    '    qg tolerated --against "origin/${BASE}"',
)
CRLF, LF = "\r\n", "\n"
CONTINUATION = "\\"
UNSHIPPED, MISSING, DIFFERS, SAME = "unshipped", "missing", "differs", "same"
READABLE, UNREADABLE = "readable", "unreadable"
ABSENT = (errno.ENOENT, errno.ENOTDIR, errno.EBADF)
REGULAR_FILE, FOLDER, SPECIAL_FILE = "a regular file", "a folder", "a special file"
LEADS_INSIDE, LEADS_OUTSIDE, LEADS_NOWHERE, LOOPS = "inside", "outside", "nowhere", "loops"
LINK_THAT_LOOPS = "{} is a link that loops"
NOT_THAT_KIND = "{} is {}, not {}"
IS_A_LINK = "{} is a link, not {}"
SAME_FILE = "{} and {} are the same file"
RESTORE_BOTH = "; delete both and restore both from the last commit where they were separate files"
CANNOT_BE_READ_AS_TEXT = "{} cannot be read as text"
PROJECT_FOLDER = PurePosixPath()
PROJECT_FOLDER_SHOWN = "the project folder"
CANNOT_BE_WRITTEN = "{}: cannot be written: {}"
NEEDS_ASKING_LINE = "it needs the asking-rule line"
PERMISSIONS_OR_ENCODING, JSON_CONTENT = "permissions or encoding", "JSON"
FIX_SETTINGS = "; fix it, then run qg-skills again"
NOT_IN_CLAUDE_FOLDER = ("{} is in the folder {}, not in a " + CLAUDE_DIR + " folder. Nothing was changed. Give --dest a path "
                        "ending " + SKILLS_DEST.as_posix() + ", then rerun qg-skills.")


class SettingsError(Exception):
    pass


class UnreadableAgentList(Exception):
    pass


class Unreadable(ToolError):
    pass


def reason_of(error):
    return getattr(error, "strerror", None) or str(error)


def problem_reading(shown, error):
    if getattr(error, "errno", None) == errno.ELOOP:
        return LINK_THAT_LOOPS.format(shown)
    return CANNOT_BE_READ.format(shown, reason_of(error))


@contextmanager
def unreadable_as(raises, shown):
    try:
        yield
    except OSError as error:
        raise raises(problem_reading(shown, error)) from error


@contextmanager
def named_when_a_write_fails(path):
    try:
        yield
    except OSError as error:
        raise OSError(error.errno, reason_of(error), str(error.filename2 or error.filename or path)) from error


def stat_or_none(path, follow=True):
    path = Path(path)
    try:
        return path.stat() if follow else path.lstat()
    except OSError as error:
        if error.errno in ABSENT:
            return None
        raise


def stat_of(path, follow=True):
    with unreadable_as(Unreadable, path):
        return stat_or_none(path, follow)


def is_there(file) -> bool:
    return stat_of(file) is not None


def kind_is(found, test):
    return found is not None and test(found.st_mode)


def loops(path):
    try:
        os.stat(path)
    except OSError as error:
        return error.errno == errno.ELOOP
    return False


def is_a_file(path):
    return not loops(path) and kind_is(stat_of(path), stat.S_ISREG)


def is_a_folder(path):
    return not loops(path) and kind_is(stat_of(path), stat.S_ISDIR)


def regular_files_in(folder):
    return sorted(p for p in folder.iterdir() if is_a_file(p))


def identity_of(path):
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_dev, found.st_ino


def one_file(a, b):
    found = identity_of(a)
    return found is not None and found == identity_of(b)


def is_within(root, path):
    top, real = identity_of(root), path.resolve()
    return top is not None and any(identity_of(folder) == top for folder in (real, *real.parents))


def where_a_link_leads(root, path):
    if loops(path):
        return LOOPS
    if not is_within(root, path):
        return LEADS_OUTSIDE
    return LEADS_NOWHERE if stat_or_none(path) is None else LEADS_INSIDE


def kind_of(found):
    if stat.S_ISREG(found.st_mode):
        return REGULAR_FILE
    return FOLDER if stat.S_ISDIR(found.st_mode) else SPECIAL_FILE


@dataclass(frozen=True)
class AtPath:
    kind: Optional[str] = None
    link: Optional[str] = None
    unreadable: Optional[OSError] = None
    unwritable: bool = False


def check_it_opens(path, kind):
    if kind == REGULAR_FILE:
        with open(path, "rb"):
            return
    if kind == FOLDER and not os.access(path, os.R_OK | os.X_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(path))


def behind(path, link):
    if link in (LOOPS, LEADS_OUTSIDE, LEADS_NOWHERE):
        return AtPath(link=link)
    kind = kind_of(path.stat())
    found = AtPath(kind, link, unwritable=not os.access(path, os.W_OK | (os.X_OK if kind == FOLDER else 0)))
    try:
        check_it_opens(path, kind)
    except OSError as error:
        return replace(found, unreadable=error)
    return found


def what_is_at(root, path):
    try:
        found = stat_or_none(path, follow=False)
        if found is None:
            return AtPath()
        return behind(path, where_a_link_leads(root, path) if stat.S_ISLNK(found.st_mode) else None)
    except OSError as error:
        return AtPath(unreadable=error)


def raise_unreadable(error):
    raise Unreadable(problem_reading(error.filename, error)) from error


def text_or_problem(path, shown=None):
    shown = shown or path
    try:
        return path.read_text(encoding="utf-8"), None
    except UnicodeDecodeError:
        return None, CANNOT_BE_READ_AS_TEXT.format(shown)
    except OSError as error:
        return None, problem_reading(shown, error)


def files_under(root):
    if not is_a_folder(root):
        return set()
    return {Path(folder, name).relative_to(root) for folder, _, names in os.walk(root, onerror=raise_unreadable)
            for name in names if is_a_file(Path(folder, name))}


def hook_names(source=HOOKS_SOURCE):
    return sorted(p.name for p in source.glob("*.py"))


def copied_file(shipped, copy):
    if not is_a_file(shipped):
        return UNSHIPPED
    if not is_a_file(copy):
        return MISSING
    return SAME if filecmp.cmp(shipped, copy, shallow=False) else DIFFERS


def copied_hook(dest, name, source=HOOKS_SOURCE):
    return copied_file(source / name, dest / name)


def hook_differences(dest, source=HOOKS_SOURCE):
    found = []
    for name in hook_names(source):
        state = copied_hook(dest, name, source)
        if state != SAME:
            found.append(f"hooks/{name}: {state}")
    return found


def copy_shipped(shipped, copy):
    with named_when_a_write_fails(copy):
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(shipped, copy)


def copy_skill(shipped, copy):
    copy.mkdir()
    for file in sorted(files_under(shipped)):
        copy_shipped(shipped / file, copy / file)
        shutil.copymode(shipped / file, copy / file)


def sync_hooks(dest, source=HOOKS_SOURCE):
    for name in hook_names(source):
        copy_shipped(source / name, dest / name)
        (dest / name).chmod(0o755)


def agent_names(source=AGENTS_SOURCE):
    return sorted(p.stem for p in source.glob(f"*{AGENT_SUFFIX}") if is_a_file(p))


def agent_file(folder, name):
    return folder / f"{name}{AGENT_SUFFIX}"


def shipped_agents(dest):
    path = dest / SHIPPED_AGENTS_LIST
    if not is_a_file(path):
        return set()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise UnreadableAgentList(f"{problem_reading(path, error)}; delete it, then rerun qg-skills") from error
    return {name for name in text.split() if AGENT_NAME.fullmatch(name)}


def frontmatter_lines(path):
    try:
        lines = path.read_text(encoding=TEXT_WITH_BOM).splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    if path.suffix.lower() in FORM_SUFFIXES:
        return lines
    if not lines or lines[0].strip() != FRONTMATTER_FENCE:
        return []
    for end, line in enumerate(lines[1:], 1):
        if line.strip() == FRONTMATTER_FENCE:
            return lines[1:end]
    return []


def declared_name(path):
    for line in frontmatter_lines(path):
        found = FRONTMATTER_NAME.match(line)
        if found:
            return found.group("value").strip("\"'").lower()
    return None


def agent_files_in(dest, besides):
    if not is_a_folder(dest):
        return []
    return [path for path in sorted(dest.iterdir())
            if path.suffix.lower() == AGENT_SUFFIX and path.name not in besides and is_a_file(path)]


def same_bytes(a, b):
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def claims_shipped_name(path, name, source):
    return path.name != agent_file(Path(), name).name or not same_bytes(path, agent_file(source, name))


def clashes_in(dest, source, passed_over, names):
    found = []
    for path in agent_files_in(dest, besides={agent_file(Path(), name).name for name in passed_over}):
        claimed = sorted({path.stem.lower(), declared_name(path)} & names)
        found += [(path, name) for name in claimed if claims_shipped_name(path, name, source)]
    return found


def clashing_files(dest, source, already_named=frozenset()):
    passed_over = shipped_agents(dest) | already_named
    return sorted({path for path, _ in clashes_in(dest, source, passed_over, set(agent_names(source)))})


@dataclass(frozen=True)
class AgentSurvey:
    states: dict
    clashes: tuple
    stale: tuple

    @property
    def clashing_files(self):
        return sorted({path for path, _ in self.clashes})


def agents_no_longer_shipped(dest, source=AGENTS_SOURCE):
    return tuple(name for name in sorted(shipped_agents(dest) - set(agent_names(source)))
                 if stat_of(agent_file(dest, name), follow=False))


def survey_agents(dest, source=AGENTS_SOURCE):
    listed, names = shipped_agents(dest), agent_names(source)
    clashes = tuple(clashes_in(dest, source, listed, set(names)))
    claimed = {name for _, name in clashes}
    states = {name: OWN_AGENT if name in claimed else copied_agent(dest, name, source) for name in names}
    return AgentSurvey(states, clashes, agents_no_longer_shipped(dest, source))


def copied_agent(dest, name, source=AGENTS_SOURCE):
    return copied_file(agent_file(source, name), agent_file(dest, name))


def agent_differences(dest, source=AGENTS_SOURCE):
    survey = survey_agents(dest, source)
    found = [(agent_file(Path(), name).name, state) for name, state in survey.states.items()
             if state not in (SAME, OWN_AGENT)]
    found += [(path.name, OWN_AGENT) for path in survey.clashing_files]
    found += [(agent_file(Path(), name).name, NO_LONGER_SHIPPED) for name in survey.stale]
    return [f"{COPIED_AGENTS}/{name}: {state}" for name, state in found]


@dataclass(frozen=True)
class Problem:
    text: str
    fix: Optional[str] = None


@dataclass(frozen=True)
class Preflight:
    root: Path
    shown_from: Path = Path()
    own_spelling: frozenset = frozenset()
    checks_spelling: bool = True

    def shown(self, name):
        return PROJECT_FOLDER_SHOWN if name == PROJECT_FOLDER else (self.shown_from / name).as_posix()

    def at(self, name):
        return what_is_at(self.root, self.root / name)

    def cannot_read(self, name, error):
        return Problem(problem_reading(self.shown(name), error), PERMISSIONS_OR_ENCODING)

    def cannot_write(self, name, because=""):
        return Problem(CANNOT_BE_WRITTEN.format(self.shown(name), os.strerror(errno.EACCES)) + because,
                       PERMISSIONS_OR_ENCODING)


def link_problem(preflight, name, found, wanted, target):
    shown = preflight.shown(name)
    if found.link == LOOPS:
        return Problem(LINK_THAT_LOOPS.format(shown))
    if found.link and not wanted.links:
        return Problem(IS_A_LINK.format(shown, wanted.kind))
    if found.link == LEADS_OUTSIDE:
        return Problem(f"{preflight.shown(target)} leads outside the project")
    return Problem(f"{shown} is a link that leads nowhere") if found.link == LEADS_NOWHERE else None


def kind_problem(preflight, name, found, wanted):
    if found.kind and found.kind != wanted.kind:
        return Problem(NOT_THAT_KIND.format(preflight.shown(name), found.kind, wanted.kind))
    return preflight.cannot_read(name, found.unreadable) if found.unreadable else None


def spelling_problem(preflight, name):
    if name == PROJECT_FOLDER or name in preflight.own_spelling or not preflight.checks_spelling:
        return None
    spelled = spelled_on_disk(str(preflight.root / name.parent), name.name)
    if spelled == name.name:
        return None
    return Problem(f"{preflight.shown(name)} is spelled {spelled} on disk, not {name.name}")


@dataclass(frozen=True)
class Wanted:
    kind: str
    links: bool


def step_problem(preflight, name, found, wanted, target):
    if found == AtPath():
        return None
    return (link_problem(preflight, name, found, wanted, target) or kind_problem(preflight, name, found, wanted)
            or spelling_problem(preflight, name))


def text_problem(preflight, name):
    problem = text_or_problem(preflight.root / name, preflight.shown(name))[1]
    return Problem(problem, PERMISSIONS_OR_ENCODING) if problem else None


def path_problem(preflight, name, links=False, as_text=False, kind=REGULAR_FILE):
    for step in (*reversed(name.parents), name):
        found = preflight.at(step)
        wanted = Wanted(kind if step == name else FOLDER, links or step == PROJECT_FOLDER)
        problem = step_problem(preflight, step, found, wanted, name)
        if problem or found.kind is None:
            return problem
    return text_problem(preflight, name) if as_text else None


def folder_to_create_in(preflight, name):
    return next((folder for folder in name.parents if preflight.at(folder).kind == FOLDER), None)


def write_problem(preflight, name, because=""):
    found = preflight.at(name)
    if found.kind:
        return preflight.cannot_write(name, because) if found.unwritable else None
    folder = folder_to_create_in(preflight, name)
    return folder_write_problem(preflight, folder) if folder is not None else None


def folder_write_problem(preflight, folder):
    return preflight.cannot_write(folder) if preflight.at(folder).unwritable else None


def project_folder_problem(preflight, names):
    creates = any(folder_to_create_in(preflight, name) == PROJECT_FOLDER for name in names
                  if preflight.at(name).kind is None)
    return folder_write_problem(preflight, PROJECT_FOLDER) if creates else None


def refuse_any(problems, command):
    found = list(dict.fromkeys(problem for problem in problems if problem))
    if not found:
        return
    fixes = " or ".join(dict.fromkeys(problem.fix for problem in found if problem.fix))
    raise ToolError(f"{'; '.join(problem.text for problem in found)}. Nothing was changed. Remove or rename each one"
                    f"{', or fix its ' + fixes if fixes else ''}, then rerun {command}.")


def read_or_problem(reads, *args):
    try:
        return reads(*args), None
    except Unreadable as error:
        return (), Problem(str(error), PERMISSIONS_OR_ENCODING)


def clashing_agents(preflight, installed, blocked):
    already_named = {name for name in agent_names(installed.agents_source)
                     if blocked[agent_file(installed.agents, name)]}
    return read_or_problem(clashing_files, preflight.root / installed.agents, installed.agents_source, already_named)


def agent_clash_problems(preflight, installed, blocked):
    clashing, problem = clashing_agents(preflight, installed, blocked)
    return [problem, *(Problem(f"{preflight.shown(installed.agents / path.name)} is the project's own agent, with the name of an agent "
                    "quality-gates ships") for path in clashing)]


def instruction_file_name(root):
    return next((PurePosixPath(name) for name in INSTRUCTION_FILES if stat_of(root / name, follow=False)),
                PurePosixPath(INSTRUCTION_FILES[0]))


def instruction_file_problem(preflight, needs_write=None, because=""):
    problem = path_problem(preflight, PROJECT_FOLDER, kind=FOLDER)
    if problem:
        return problem
    name = instruction_file_name(preflight.root)
    problem = path_problem(preflight, name, links=True, as_text=True)
    if problem or needs_write is None or not needs_write(read_kept(preflight.root, name) or ""):
        return problem
    return write_problem(preflight, name, f", and {because}")


def docs_preflight(root):
    return Preflight(Path(root), own_spelling=frozenset({ESCAPED_TEMPLATE, CODING_STANDARDS}))


def lacks_asking_line(text):
    return not holds_asking_line(text)


@dataclass(frozen=True)
class Installed:
    claude: PurePosixPath
    skills: PurePosixPath
    agents_source: Path
    hooks_source: Path
    skill_files: tuple

    @property
    def settings(self):
        return self.claude / SETTINGS

    @property
    def agents(self):
        return self.claude / COPIED_AGENTS

    @property
    def shipped_list(self):
        return self.agents / SHIPPED_AGENTS_LIST

    @property
    def rewritten(self):
        return (*(self.claude / COPIED_HOOKS / name for name in hook_names(self.hooks_source)),
                *(agent_file(self.agents, name) for name in agent_names(self.agents_source)), self.shipped_list,
                *(self.skills / name for name in self.skill_files))


def installed_at(dest, agents_source, hooks_source, skill_files):
    given = PurePosixPath(os.path.normpath(dest.absolute()))
    claude = PurePosixPath(given.parent.name)
    return Installed(claude, claude / given.name, agents_source, hooks_source, tuple(skill_files))


def is_mounted_here(path):
    return os.path.ismount(path)


def treats_cases_as_one(folder):
    for path in (folder, *folder.parents):
        if is_mounted_here(path):
            return False
        if path.name.swapcase() != path.name:
            return one_file(path, path.with_name(path.name.swapcase()))
    return False


def is_claude_folder(folder):
    if folder.name == CLAUDE_DIR or one_file(folder, folder.parent / CLAUDE_DIR):
        return True
    return folder.name.lower() == CLAUDE_DIR and treats_cases_as_one(folder.parent)


def in_claude_folder(dest):
    folder = Path(os.path.normpath(dest.absolute())).parent
    if not is_claude_folder(folder):
        raise ToolError(NOT_IN_CLAUDE_FOLDER.format(dest, folder))
    return dest


def install_preflight(dest, installed, checks_spelling=True):
    root = Path(os.path.normpath(dest / os.pardir / os.pardir))
    ours = {PurePosixPath(CLAUDE_DIR), PurePosixPath(SKILLS_DEST)}
    return Preflight(root, root, frozenset({installed.claude, installed.skills} - ours), checks_spelling)


def installed_path_problems(preflight, installed):
    text = {installed.settings, installed.shipped_list}
    return {name: path_problem(preflight, name, as_text=name in text)
            for name in (*installed.rewritten, installed.settings)}


def settings_content_problem(preflight, name):
    fault = settings_fault(preflight.root / name)
    return Problem(f"{preflight.shown(name)}{fault}", JSON_CONTENT) if fault else None


def settings_problem(preflight, name):
    problem = settings_content_problem(preflight, name)
    if problem or not unregistered_guards(read_settings(preflight.root / name)):
        return problem
    return write_problem(preflight, name)


def folders_emptied(root, skills, skill_files):
    for skill in sorted({name.parts[0] for name in skill_files}):
        yield skills / skill
        for folder, folders, _ in os.walk(root / skills / skill):
            yield from (PurePosixPath(Path(folder, name).relative_to(root).as_posix()) for name in folders
                        if not os.path.islink(os.path.join(folder, name)))


def skill_folder_problems(preflight, installed, writes=True):
    emptied = [installed.skills, *folders_emptied(preflight.root, installed.skills, installed.skill_files)]
    return [path_problem(preflight, folder, kind=FOLDER)
            or (folder_write_problem(preflight, folder) if writes else None) for folder in emptied]


def removal_problem(preflight, name):
    found = preflight.at(name)
    return None if found.link else kind_problem(preflight, name, replace(found, unreadable=None),
                                                Wanted(REGULAR_FILE, links=True))


def agents_to_remove(preflight, installed):
    return [agent_file(installed.agents, name)
            for name in agents_no_longer_shipped(preflight.root / installed.agents, installed.agents_source)]


def agent_problems(preflight, installed, blocked):
    leaving = agents_to_remove(preflight, installed)
    return [*agent_clash_problems(preflight, installed, blocked),
            *(removal_problem(preflight, name) for name in leaving),
            folder_write_problem(preflight, installed.agents) if leaving else None]


def skill_read_problems(preflight, installed, blocked):
    already_named = {name.parts[0] for name in installed.skill_files if blocked[installed.skills / name]}
    return [read_or_problem(files_under, preflight.root / installed.skills / skill)[1]
            for skill in sorted({name.parts[0] for name in installed.skill_files} - already_named)]


def content_problems(preflight, installed, blocked):
    found = [] if blocked[installed.settings] else [settings_content_problem(preflight, installed.settings)]
    if not blocked[installed.shipped_list]:
        found += [removal_problem(preflight, name) for name in agents_to_remove(preflight, installed)]
        found.append(clashing_agents(preflight, installed, blocked)[1])
    return found + skill_read_problems(preflight, installed, blocked) + skill_folder_problems(preflight, installed, writes=False)


def write_problems(preflight, installed, blocked):
    found = [write_problem(preflight, name) for name in installed.rewritten if not blocked[name]]
    found += [] if blocked[installed.settings] else [settings_problem(preflight, installed.settings)]
    found += [] if blocked[installed.shipped_list] else agent_problems(preflight, installed, blocked)
    return found + skill_folder_problems(preflight, installed)


def check_before_install(dest, skill_files, agents_source=AGENTS_SOURCE, hooks_source=HOOKS_SOURCE):
    installed = installed_at(dest, agents_source, hooks_source, skill_files)
    preflight = install_preflight(dest, installed)
    blocked = installed_path_problems(preflight, installed)
    refuse_any([*blocked.values(), *write_problems(preflight, installed, blocked),
                instruction_file_problem(preflight, lacks_asking_line, NEEDS_ASKING_LINE)], "qg-skills")


def check_before_compare(dest, skill_files, agents_source=AGENTS_SOURCE, hooks_source=HOOKS_SOURCE):
    installed = installed_at(dest, agents_source, hooks_source, skill_files)
    preflight = install_preflight(dest, installed, checks_spelling=False)
    blocked = installed_path_problems(preflight, installed)
    refuse_any([*blocked.values(), *content_problems(preflight, installed, blocked),
                instruction_file_problem(preflight)], "qg-skills")


def sync_agents(dest, source=AGENTS_SOURCE):
    names = agent_names(source)
    for name in sorted(shipped_agents(dest) - set(names)):
        agent_file(dest, name).unlink(missing_ok=True)
    for name in names:
        copy_shipped(agent_file(source, name), agent_file(dest, name))
    write_kept(dest, SHIPPED_AGENTS_LIST, "".join(f"{name}\n" for name in names))
    return names


def settings_from(path):
    return json.loads(path.read_text(encoding="utf-8")) if is_a_file(path) else {}


def settings_text(settings):
    return json.dumps(settings, indent=2) + "\n"


def settings_fault(path):
    try:
        settings = settings_from(path)
        settings_text(settings)
    except (ValueError, RecursionError) as error:
        return f" is not valid JSON ({error})"
    if not isinstance(settings, dict):
        return " must hold a JSON object"
    problem = hook_shape_problem(settings)
    return f": {problem}" if problem else None


def read_settings(path):
    fault = settings_fault(path)
    if fault:
        raise SettingsError(f"{path}{fault}{FIX_SETTINGS}")
    return settings_from(path)


def objects_list(value):
    return isinstance(value, list) and all(isinstance(item, dict) for item in value)


def hook_shape_problem(settings):
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict):
        return "`hooks` must be a JSON object"
    entries = hooks.get("PreToolUse", [])
    if not objects_list(entries):
        return "`hooks.PreToolUse` must be a list of objects"
    if not all(objects_list(entry.get("hooks", [])) for entry in entries):
        return "each `hooks.PreToolUse` entry's `hooks` must be a list of objects"
    return None


def registered_commands(settings):
    for entry in settings.get("hooks", {}).get("PreToolUse", []):
        for hook in entry.get("hooks", []):
            command = hook.get("command", "")
            if isinstance(command, str):
                yield command


def unregistered_guards(settings):
    commands = list(registered_commands(settings))
    return [guard for guard in GUARDS if not any(runs_hook(command, guard) for command in commands)]


def guard_entry(guard):
    return {"matcher": "Bash", "hooks": [{"type": "command", "command": GUARD_COMMAND.format(guard)}]}


def register_guards(path):
    settings = read_settings(path)
    missing = unregistered_guards(settings)
    if not missing:
        return
    settings.setdefault("hooks", {}).setdefault("PreToolUse", []).extend(map(guard_entry, missing))
    write_kept(path.parent, path.name, settings_text(settings))


def instruction_file(root):
    for name in INSTRUCTION_FILES:
        if is_a_file(root / name):
            return root / name
    return root / INSTRUCTION_FILES[0]


def holds_asking_line(text):
    return ASKING_LINE in text.splitlines()


def has_asking_line(root):
    path = instruction_file(root)
    return is_a_file(path) and holds_asking_line(path.read_text(encoding="utf-8"))


def with_asking_line(text):
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith(ASKING_PREFIX):
            lines[index] = ASKING_LINE
            return "\n".join(lines) + "\n"
    body = text.rstrip("\n")
    return (body + "\n\n" if body else "") + ASKING_LINE + "\n"


def add_asking_line(root):
    path = instruction_file(root)
    if has_asking_line(root):
        return None
    text = path.read_text(encoding="utf-8") if is_a_file(path) else ""
    write_kept(path.parent, path.name, with_asking_line(text))
    return path


def claude_dir(root):
    return root / CLAUDE_DIR


def skills_dir(root):
    return claude_dir(root) / SKILLS_DEST.name


def hooks_dir(claude_folder):
    return claude_folder / COPIED_HOOKS


def agents_dir(claude_folder):
    return claude_folder / COPIED_AGENTS


def silencer_baseline_change(text):
    return PlannedChange(SILENCER_BASELINE, text)


def settings_file(claude_folder):
    return claude_folder / SETTINGS


def comment_debt_baseline(root):
    return root / COMMENT_DEBT_BASELINE


def silencer_baseline(root):
    return root / SILENCER_BASELINE


def baseline_files(root):
    return [root / name for name in BASELINES]


def template_base(name):
    return TEMPLATE_BASES / name.name


def read_kept(root, name):
    path = root / name
    return path.read_text(encoding="utf-8") if is_a_file(path) else None


def write_kept(root, name, text):
    path = root / name
    with named_when_a_write_fails(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def claims_the_escaped_name(path):
    return path.stem.lower() == ESCAPED_NAME or declared_name(path) == ESCAPED_NAME


def other_escaped_template(root):
    folder = root / ISSUE_TEMPLATES
    if not is_a_folder(folder):
        return None
    for path in (p for p in regular_files_in(folder) if p.name != ESCAPED_TEMPLATE.name):
        shown = (ISSUE_TEMPLATES / path.name).as_posix()
        try:
            path.read_bytes()
        except OSError as error:
            return problem_reading(shown, error)
        if claims_the_escaped_name(path):
            return f"{shown} is already an escaped template"
    return None


def other_coding_standards(root):
    for path in (p for p in regular_files_in(root) if p.name != CODING_STANDARDS.name):
        if path.name.lower() == CODING_STANDARDS.name.lower():
            return f"{path.name} is already a coding standards file"
    return None


def another_file_like(root, name, blocked):
    if name == CODING_STANDARDS:
        return other_coding_standards(root)
    return other_escaped_template(root) if name == ESCAPED_TEMPLATE and not blocked else None


def same_file_as(preflight, name, others):
    return next((other for other in others if one_file(preflight.root / name, preflight.root / other)), None)


def shared_record_problem(preflight, name, docs):
    record = template_base(name)
    its_record = f"its record {preflight.shown(record)}"
    if same_file_as(preflight, record, [name]):
        return Problem(SAME_FILE.format(preflight.shown(name), its_record))
    others = [doc for doc in docs if doc != name]
    shared = same_file_as(preflight, record, [*others, *map(template_base, others), instruction_file_name(preflight.root)])
    return Problem(SAME_FILE.format(its_record, preflight.shown(shared))) if shared else None


def record_path_problem(preflight, record):
    if preflight.at(record).link != LEADS_INSIDE:
        return path_problem(preflight, record, links=True, as_text=True)
    return (path_problem(preflight, record.parent, links=True, kind=FOLDER)
            or Problem(IS_A_LINK.format(preflight.shown(record), REGULAR_FILE)))


def record_problems(preflight, name, docs):
    record = template_base(name)
    shared = shared_record_problem(preflight, name, docs)
    if shared and preflight.at(record).link == LEADS_INSIDE:
        return [shared]
    return [record_path_problem(preflight, record), shared]


def held_as_a_record(preflight, name, docs):
    record = same_file_as(preflight, name, [template_base(doc) for doc in docs if template_base(doc) != name])
    return Problem(SAME_FILE.format(preflight.shown(name), preflight.shown(record))) if record else None


def doc_problem(preflight, name, docs):
    found = [path_problem(preflight, name, links=True, as_text=True), *record_problems(preflight, name, docs)]
    texts = [problem.text for problem in found if problem]
    texts.append(another_file_like(preflight.root, name, blocked=bool(texts)))
    return "; ".join(dict.fromkeys(filter(None, texts))) or None


def holds_exactly(root, name, text):
    path = root / name
    return is_a_file(path) and path.read_bytes() == text.encode("utf-8")


def write_instruction_file(root, text):
    write_kept(root, instruction_file(root).name, text)


def file_state(root, name):
    path = root / name
    try:
        found = stat_or_none(path)
    except OSError:
        return UNREADABLE
    if found is None:
        return MISSING
    return READABLE if kind_is(found, stat.S_ISREG) and os.access(path, os.R_OK) else UNREADABLE


def each_text(paths):
    for path in paths:
        try:
            yield path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            yield None


def readable_texts(paths):
    return list(each_text(paths))


def ci_texts(root, found_in=None):
    if found_in is None:
        return readable_texts(workflow_files(root))
    path = root / found_in
    return readable_texts([path] if is_a_file(path) else [])


def pre_commit_texts(root):
    return ci_texts(root, PRE_COMMIT_HOOK)


def pin_paths(root):
    yield root / PIN_FILE
    yield from workflow_files(root)


def pin_texts(root):
    return (text for text in each_text(pin_paths(root)) if text is not None)


def differences(claude_dir, root, source=HOOKS_SOURCE):
    found = hook_differences(hooks_dir(claude_dir), source)
    found += [f"settings.json: {GUARDS[guard]} is not registered as a PreToolUse hook"
              for guard in unregistered_guards(read_settings(settings_file(claude_dir)))]
    if not has_asking_line(root):
        found.append(f"{instruction_file(root).name}: the asking-rule line is missing or out of date")
    return found


def sync(claude_dir, root, source=HOOKS_SOURCE):
    sync_hooks(hooks_dir(claude_dir), source)
    register_guards(settings_file(claude_dir))
    add_asking_line(root)


def run_git(command, cwd, text=False, env=None):
    try:
        return subprocess.run(list(command), cwd=cwd, capture_output=True, text=text, env=env)
    except FileNotFoundError:
        raise ToolError(NO_GIT) from None


def shown_top(start, env=None):
    found = run_git(GIT_ROOT, start, text=True, env=env)
    return Path(found.stdout.strip()) if found.returncode == 0 and found.stdout.strip() else None


def git_dir_without_a_fixed_work_tree():
    return GIT_DIR_VARIABLE in os.environ and not os.path.isabs(os.environ.get(GIT_WORK_TREE_VARIABLE, ""))


def without_git_dir_and_work_tree():
    return {name: value for name, value in os.environ.items() if name not in (GIT_DIR_VARIABLE, GIT_WORK_TREE_VARIABLE)}


def is_the_exported_repository(top):
    found = run_git(GIT_DIR_OF, top, text=True, env=without_git_dir_and_work_tree())
    return one_file(found.stdout.strip(), os.environ[GIT_DIR_VARIABLE])


def git_dir_belongs_to_a_checkout_around(start):
    parts = Path(os.path.abspath(os.environ[GIT_DIR_VARIABLE])).parts
    return DOT_GIT in parts and is_within(Path(*parts[:parts.index(DOT_GIT)]), Path(start or os.curdir))


def holds_both(tree, start, discovered):
    return is_within(tree, Path(start)) and (discovered is None or is_within(discovered, tree))


def top_of_the_working_folder_holding(start, discovered):
    if discovered is not None and git_dir_belongs_to_a_checkout_around(start):
        return None
    inherited = shown_top(None)
    if inherited is None or start is None:
        return inherited
    return inherited if holds_both(inherited, start, discovered) else None


def top_of(start):
    if not git_dir_without_a_fixed_work_tree():
        return shown_top(start)
    discovered = shown_top(start, env=without_git_dir_and_work_tree())
    if discovered is not None and is_the_exported_repository(discovered):
        return discovered
    return top_of_the_working_folder_holding(start, discovered) or discovered


def git_root(start=None):
    found = top_of(start)
    if found is None:
        raise ToolError(NOT_A_GIT_REPO)
    return found


def default_skills_folder():
    here = os.getcwd()
    return os.path.relpath(git_root() / SKILLS_DEST, here)


def commit_of(root, ref):
    if ref.startswith(OPTION_START):
        return None
    found = run_git([*COMMIT_OF, ref + AS_A_COMMIT], root, text=True)
    return found.stdout.strip() if found.returncode == 0 and found.stdout.strip() else None


def default_branch(root):
    return next((ref for ref in DEFAULT_BRANCHES if commit_of(root, ref) is not None), None)


def copy_at(root, ref, name):
    commit = commit_of(root, ref)
    if commit is None:
        return None
    found = run_git([*BLOB_AT, f"{commit}:{path_in_repo(root, name)}"], root)
    return found.stdout if found.returncode == 0 else None


def steps_out(relative):
    return relative.split(os.sep)[0] == os.pardir


def path_in_repo(root, name):
    full = os.path.normpath(os.path.join(root, name))
    relative = os.path.relpath(full, os.path.normpath(root))
    if steps_out(relative):
        relative = os.path.relpath(os.path.realpath(full), os.path.realpath(root))
    if steps_out(relative):
        raise ToolError(OUTSIDE_THE_REPO.format(name, root))
    return Path(relative).as_posix()


def checked_commit(root, ref):
    commit = commit_of(root, ref)
    if commit is None:
        raise ToolError(NOT_A_COMMIT.format(ref))
    return commit


def choice_at(root, ref):
    checked_commit(root, ref)
    data = copy_at(root, ref, CHOICE_FILE)
    where = f"{ref}:{CHOICE_FILE}"
    try:
        return None if data is None else any_format_choice(json_from(data, where), where)
    except BrokenFileError as error:
        raise ToolError(str(error)) from None


def checked_version(version, where):
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ToolError(UNREADABLE_VERSION.format(where, version, CHOICE_FORMAT_VERSION))
    if version > CHOICE_FORMAT_VERSION:
        raise ToolError(NEWER_CHOICE.format(where, version))


def any_format_choice(data, where):
    require(data, (), where)
    checked_version(data.get("format_version", CHOICE_FORMAT_VERSION), where)
    return choice_from({**CHOICE_DEFAULTS, **data, "format_version": CHOICE_FORMAT_VERSION}, where)


def branch_name(root, ref):
    if ref == ORIGIN_HEAD:
        found = run_git([*SYMBOLIC_REF, ref], root, text=True)
        ref = found.stdout.strip() if found.returncode == 0 and found.stdout.strip() else ref
    return next((ref[len(prefix):] for prefix in BRANCH_PREFIXES if ref.startswith(prefix)), ref)


def ignores_case(root):
    return run_git(IGNORES_CASE, root, text=True).stdout.strip() == GIT_TRUE


def spelled_at(root, ref, relative):
    listing = run_git([*LIST_TREE, ref], root)
    names = os.fsdecode(listing.stdout).split("\0") if listing.returncode == 0 else []
    return next((name for name in names if name.casefold() == relative.casefold()), None)


def spelling_at(root, ref, name):
    relative = path_in_repo(root, name)
    if copy_at(root, ref, relative) is not None or not ignores_case(root):
        return relative
    return spelled_at(root, ref, relative)


def main_copy(root, name):
    branch = default_branch(root)
    path = None if branch is None else spelling_at(root, branch, name)
    data = None if path is None else copy_at(root, branch, path)
    return None if data is None else MainCopy(branch_name(root, branch), data, path)


def main_holding(path):
    file = Path(path).absolute()
    repo = top_of(file.parent) if is_a_folder(file.parent) else None
    found = None if repo is None else main_copy(repo, file)
    if found is None:
        return None
    return Holder(found.branch, path if found.path == path_in_repo(repo, file) else repo / found.path)


def root_of_skills_folder(dest):
    return Path(os.path.normpath(dest.absolute())).parent.parent


def workflow_files(root):
    folder = root / WORKFLOWS
    if not is_a_folder(folder):
        return []
    return sorted(p for p in folder.iterdir() if p.suffix in WORKFLOW_SUFFIXES)


def _identity(folder: Path) -> tuple:
    info = os.lstat(folder)
    is_link = stat.S_ISLNK(info.st_mode)
    if is_link:
        info = os.stat(folder)
    return is_link, (info.st_dev, info.st_ino)


def _entry(here: Path, name: str) -> tuple:
    is_link, identity = _identity(here / name)
    return is_link, name, identity


def _first_visit(identity: tuple, seen: set) -> bool:
    if identity in seen:
        return False
    seen.add(identity)
    return True


@dataclass(frozen=True)
class Scope:
    root: str
    listed: frozenset
    walkable: frozenset
    excluded: tuple = ()

    def location(self, real_here, name):
        return os.path.relpath(os.path.join(real_here, name), self.root)

    def keeps(self, location, names):
        if is_outside(location):
            return True
        return location in names and not excluded_by(location, self.excluded)

    def keeps_folder(self, real_here, name):
        location = self.location(real_here, name)
        if is_outside(location):
            return name not in FOLDERS_SKIPPED_OUTSIDE_THE_REPO
        return self.keeps(location, self.walkable)

    def is_submodule(self, real_here, name):
        return self.location(real_here, name) in self.listed

    def keeps_file(self, real_here, name):
        return self.keeps(self.location(real_here, name), self.listed)

    def given(self, path):
        location = os.path.relpath(os.path.realpath(path), self.root)
        kept = tuple(entry for entry in self.excluded if not covers(entry, location))
        return replace(self, excluded=kept)

    def ignores(self, path):
        location = os.path.relpath(os.path.realpath(path), self.root)
        if is_outside(location) or location == os.curdir:
            return False
        if is_a_folder(path):
            return location not in self.walkable and not is_empty(path)
        return location not in self.listed


def is_empty(folder):
    with os.scandir(folder) as entries:
        return next(entries, None) is None


def is_outside(location):
    return location == os.pardir or location.startswith(os.pardir + os.sep)


def covers(entry, location):
    named = entry.rstrip("/")
    return location == named or location.startswith(named + "/")


def excluded_by(location, entries):
    return any(covers(entry, location) for entry in entries)


def parent_folders(names):
    return frozenset(str(parent) for name in names for parent in PurePosixPath(name).parents if str(parent) != ".")


def committable_files(root):
    listing = run_git(FILES_GIT_WOULD_COMMIT, root)
    if listing.returncode != 0:
        raise ToolError(NOT_A_GIT_REPO)
    return frozenset(name for name in os.fsdecode(listing.stdout).split("\0") if name)


def default_exclusions(listed):
    found = sorted(f"{folder}/" for folder in parent_folders(listed) if PurePosixPath(folder).name.lower() in FIXTURE_FOLDERS)
    return tuple(prefix for prefix in found if not excluded_by(prefix, tuple(other for other in found if other != prefix)))


def checked_choice(root):
    try:
        return read_choice(root)
    except BrokenFileError as error:
        raise ToolError(str(error)) from error


def exclusions(root):
    choice = checked_choice(root)
    if choice is None:
        return default_exclusions(committable_files(root)), ()
    return choice.exclude, choice.comment_gate_exclude


def scope_exclusions(root, listed):
    choice = checked_choice(root)
    return default_exclusions(listed) if choice is None else choice.exclude


def scope_of(root, excluded=None):
    listed = committable_files(root)
    excluded = scope_exclusions(root, listed) if excluded is None else tuple(excluded)
    return Scope(os.path.realpath(root), listed, listed | parent_folders(listed), excluded)


def is_chosen(choice, component):
    if choice is None:
        return component in ON_WITHOUT_A_CHOICE_FILE
    return choice.recorded(component) == CHOSEN


def comment_gate_skips(choice, scope):
    return scope.excluded if choice is None else scope.excluded + choice.comment_gate_exclude


def comment_gate_files_under(root, choice, names):
    scope = scope_of(root, choice.exclude if choice else None)
    skipped = comment_gate_skips(choice, scope)
    kept = (name for name in sorted(scope.listed) if not excluded_by(name, skipped))
    return {name: language for name in kept for language in [language_among(root, name, names)] if language}


def comment_gate_exclude_after_setup(root, choice):
    return tuple(sorted(set(choice.comment_gate_exclude if choice else ()) | comment_gate_exclusions(root)))


def comment_gate_files_after_setup(root, choice, names):
    moved = comment_gate_exclude_after_setup(root, choice)
    return {name: language for name, language in comment_gate_files_under(root, choice, names).items()
            if not excluded_by(name, moved)}


def language_among(root, name, names):
    by_first_line = any(languages.LANGUAGES[language].interpreters for language in names)
    found = language_of_code_file(root, name, by_first_line)
    return found if found in names else None


def written_in_language(where, name):
    root = lru_cache(maxsize=None)(where)
    return lambda path: language_among(root(), path, (name,)) is not None


def first_line(path):
    try:
        with open(path, "rb") as handle:
            return handle.readline(FIRST_LINE_BYTES).decode("utf-8", "replace").strip()
    except OSError:
        return ""


def language_of_code_file(root, name, by_first_line=True):
    found = languages.language_of_file(name)
    if found or not by_first_line or PurePosixPath(name).suffix:
        return found
    return languages.language_of_first_line(first_line(Path(root) / name))


def language_of_listed(root, name):
    folder = next((language for language in map(languages.language_of_folder, PurePosixPath(name).parent.parts)
                   if language), None)
    return languages.language_of_file(name) or folder or language_of_code_file(root, name)


def marker_is_there(root, marker):
    path = Path(root) / marker
    with unreadable_as(Unreadable, marker):
        return not loops(path) and stat_or_none(path) is not None


def marker_files(root, scope):
    return [(language.name, marker) for language in languages.REGISTERED for marker in language.markers
            if marker in scope.listed and not excluded_by(marker, scope.excluded) and marker_is_there(root, marker)]


def detected_languages(root, scope=None):
    scope = scope_of(root) if scope is None else scope
    found = {}
    for name in sorted(scope.listed):
        language = None if excluded_by(name, scope.excluded + KEPT_BY_QUALITY_GATES) else language_of_listed(root, name)
        if language and os.path.lexists(Path(root) / name):
            found.setdefault(language, set()).add(name)
    for language, marker in marker_files(root, scope):
        found.setdefault(language, set()).add(marker)
    return {language: sorted(names) for language, names in found.items()}


def _subfolders(here: Path, real_here: str, dirnames: list, seen: set, scope: Scope) -> tuple:
    kept, skipped = [], []
    for is_link, name, identity in sorted(_entry(here, name) for name in dirnames):
        if not scope.keeps_folder(real_here, name):
            continue
        if not is_link and scope.is_submodule(real_here, name):
            skipped.append(os.path.relpath(here / name) + A_SUBMODULE)
        elif _first_visit(identity, seen):
            kept.append(name)
        else:
            skipped.append(os.path.relpath(here / name) + ALREADY_SCANNED)
    return kept, skipped


def _walk(root: Path, seen: set, scope: Scope) -> tuple:
    if not is_a_folder(root):
        return ([root] if scope.keeps_file(os.path.realpath(root.parent), root.name) else []), []
    if not _first_visit(_identity(root)[1], seen):
        return [], [os.path.relpath(root) + ALREADY_SCANNED]
    files, skipped = [], []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        here, real_here = Path(dirpath), os.path.realpath(dirpath)
        dirnames[:], skipped_here = _subfolders(here, real_here, dirnames, seen, scope)
        skipped.extend(skipped_here)
        files.extend(here / name for name in sorted(filenames) if scope.keeps_file(real_here, name))
    return files, skipped


def once_each(files):
    seen, kept = set(), []
    for file in files:
        real = os.path.realpath(file)
        if real not in seen:
            seen.add(real)
            kept.append(file)
    return kept


def root_of_scanned(path):
    start = path if is_a_folder(path) else path.parent
    try:
        return git_root(start=start)
    except ToolError:
        return git_root()


def root_for(paths, root=None):
    return root_of_scanned(Path(paths[0])) if root is None else root


ScanScope = namedtuple("ScanScope", "root covers")


def scan_scope(paths, name, root=None):
    where = partial(root_for, paths, root)
    return ScanScope(where, written_in_language(where, name))


def spelled_on_disk(folder, name):
    if name in (os.curdir, os.pardir):
        return name
    entries = os.listdir(folder)
    if name in entries:
        return name
    return next((entry for entry in entries if entry.lower() == name.lower()
                 and os.path.samefile(os.path.join(folder, entry), os.path.join(folder, name))), name)


def on_disk_case(path):
    fixed = Path(path.anchor) if path.is_absolute() else Path()
    for name in path.parts[1 if path.is_absolute() else 0:]:
        fixed = fixed / spelled_on_disk(str(fixed), name)
    return fixed


def files_in_scope(paths: list, root=None) -> tuple:
    for path in paths:
        if not is_there(path):
            raise ToolError(f"path not found: {path}")
    paths = [on_disk_case(Path(path)) for path in paths]
    scope = scope_of(root_for(paths, root))
    files, skipped, seen = [], set(), set()
    for path in paths:
        if scope.ignores(path):
            print(IGNORED_NOTE.format(path), file=sys.stderr)
        found, folders = _walk(Path(path), seen, scope.given(path))
        files.extend(found)
        skipped.update(folders)
    return sorted(once_each(files)), sorted(skipped)


def files_named(files):
    shown = ", ".join(files[:FILES_SHOWN])
    more = len(files) - FILES_SHOWN
    return f"{shown} and {more} more" if more > 0 else shown


def runs_command(text, command):
    return re.search(rf"(?<![\w-]){re.escape(command)}(?![\w-])", text) is not None


def logical_lines(text):
    pending = ""
    for line in text.splitlines():
        if line.rstrip().endswith(CONTINUATION):
            pending += line.rstrip()[:-len(CONTINUATION)] + " "
            continue
        yield pending + line
        pending = ""
    if pending:
        yield pending


def words_of(line):
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return line.split()


def command_segments(words):
    segment = []
    for word in words:
        if word in COMMAND_SEPARATORS:
            yield segment
            segment = []
        else:
            segment.append(word)
    yield segment


def script_run_by(segment, suffix):
    words = [word for word in segment if not ASSIGNMENT.match(word)]
    if words and LAUNCHER.fullmatch(PurePosixPath(words[0]).name):
        return next((word for word in words if word.endswith(suffix)), "")
    return next(iter(words), "")


def runs_hook(command, name):
    suffix = PurePosixPath(name).suffix
    return any(PurePosixPath(script_run_by(segment, suffix)).parts[-3:] == (".claude", "hooks", name)
               for segment in command_segments(words_of(command)))


def exclude_flags(words):
    for at, word in enumerate(words):
        if word == EXCLUDE_FLAG and at + 1 < len(words):
            yield words[at + 1]
        elif word.startswith(EXCLUDE_FLAG + "="):
            yield word[len(EXCLUDE_FLAG) + 1:]


def indent_of(line):
    return line[:len(line) - len(line.lstrip(" \t"))]


def is_content(line):
    text = line.strip()
    return bool(text) and not text.startswith(COMMENT_START)


def is_top_level(line):
    return is_content(line) and not line[0].isspace()


def ends_block(line):
    return is_top_level(line) and not line.startswith(ITEM_START)


def top_block(lines, key):
    for at, line in enumerate(lines):
        found = TOP_KEY.fullmatch(line.rstrip(CRLF)) if is_top_level(line) else None
        if found and found.group(2) == key:
            end = next((after for after in range(at + 1, len(lines)) if ends_block(lines[after])), len(lines))
            return found.group(3), at + 1, end
    return None


def without_comment(text):
    return TRAILING_COMMENT.split(text, 1)[0].strip()


def child_names(lines):
    children = [line for line in lines if is_content(line)]
    depth = min((len(indent_of(line)) for line in children), default=0)
    named = (NAME_AT_START.match(line.strip()) for line in children if len(indent_of(line)) == depth)
    return {found.group(2) for found in named if found}


def outer_flow_text(text):
    depth, kept = 0, []
    for char in text:
        depth += (char in FLOW_OPEN) - (char in FLOW_CLOSE)
        kept.append(char if depth == 1 and char not in FLOW_OPEN else " ")
    return "".join(kept)


def flow_words(text):
    return set(FLOW_WORD.findall(outer_flow_text(text) if text.startswith(FLOW_OPEN) else text))


def triggers(lines):
    found = top_block(lines, TRIGGERS_KEY)
    if found is None:
        return set()
    inline, start, end = found
    if not without_comment(inline):
        return child_names(lines[start:end])
    return flow_words(" ".join(without_comment(line) for line in [inline, *lines[start:end]]))


def runs_on_pull_requests(lines):
    return PULL_REQUEST in triggers(lines)


def is_item(line, indent):
    return len(indent_of(line)) == len(indent) and line.lstrip().startswith(ITEM_START)


def in_steps(line, indent):
    if not is_content(line):
        return True
    return len(indent_of(line)) > len(indent) or is_item(line, indent)


@dataclass(frozen=True)
class StepsList:
    indent: str
    items: tuple
    end: int

    def item_lines(self, lines):
        return [lines[start:stop] for start, stop in zip(self.items, self.items[1:] + (self.end,))]


def first_item(lines, at, end):
    first = next((after for after in range(at + 1, end) if is_content(lines[after])), None)
    if first is None or not lines[first].lstrip().startswith(ITEM_START):
        return None
    return first if len(indent_of(lines[first])) >= len(indent_of(lines[at])) else None


def steps_list(lines, at, end):
    first = first_item(lines, at, end)
    if first is None:
        return None
    indent, stop = indent_of(lines[first]), first
    while stop < end and in_steps(lines[stop], indent):
        stop += 1
    return StepsList(indent, tuple(row for row in range(first, stop) if is_item(lines[row], indent)), stop)


def steps_lists(lines):
    found = top_block(lines, JOBS_KEY)
    if found is None:
        return []
    _, start, end = found
    keys = (at for at in range(start, end) if STEPS_KEY.fullmatch(lines[at].rstrip(CRLF)))
    return [listed for listed in (steps_list(lines, at, end) for at in keys) if listed is not None]


def continuation(lines, column):
    for line in lines:
        if is_content(line) and len(indent_of(line)) <= column:
            return
        yield line


def item_column(item):
    return len(item[0]) - len(item[0].lstrip()[len(ITEM_START.rstrip()):].lstrip())


def item_key(item, pattern):
    column = item_column(item)
    for at, line in enumerate(item):
        found = pattern.match(line[column:]) if at == 0 or len(indent_of(line)) == column else None
        if found:
            return found.group(1), list(continuation(item[at + 1:], column))
    return None


def run_text(item):
    found = item_key(item, RUN_KEY)
    return "" if found is None else plain_value(found[0]) + "".join(found[1])


def plain_value(value):
    return value if value.strip().startswith(NOT_PLAIN) else without_comment(value) + LF


def command_of(segment):
    words = list(dropwhile(ASSIGNMENT.match, segment))
    return (PurePosixPath(words[0]).name, *words[1:len(TOLERATED_COMMAND)]) if words else ()


def runs_qg_tolerated(text):
    return any(command_of(segment) == TOLERATED_COMMAND
               for line in logical_lines(text) for segment in command_segments(words_of(line)))


def runs_tolerated_on_pull_requests(text):
    lines = text.splitlines(keepends=True)
    return runs_on_pull_requests(lines) and any(runs_qg_tolerated(run_text(item))
                                                for listed in steps_lists(lines) for item in listed.item_lines(lines))


def env_names(item):
    found = item_key(item, ENV_KEY)
    if found is None:
        return set()
    inline = without_comment(found[0])
    return set(FLOW_KEY.findall(outer_flow_text(inline))) if inline else child_names(found[1])


def assigned_names(text):
    return {word.split("=", 1)[0] for line in logical_lines(text) for segment in command_segments(words_of(line))
            if command_of(segment) == TOLERATED_COMMAND for word in takewhile(ASSIGNMENT.match, segment)}


def passes_labels(item):
    return LABELS_VARIABLE in env_names(item) | assigned_names(run_text(item))


def tolerated_items(lines):
    return [item for listed in steps_lists(lines) for item in listed.item_lines(lines) if runs_qg_tolerated(run_text(item))]


def child_block(lines, name):
    content = [at for at, line in enumerate(lines) if is_content(line)]
    depth = min((len(indent_of(lines[at])) for at in content), default=0)
    for at in content:
        found = KEY_LINE.fullmatch(lines[at].rstrip(CRLF)) if len(indent_of(lines[at])) == depth else None
        if found and found.group(2) == name:
            return found.group(3), list(continuation(lines[at + 1:], depth))
    return None


def listed_values(found):
    inline = without_comment(found[0])
    return flow_words(inline) if inline else child_names(found[1])


def pull_request_types(lines):
    found = top_block(lines, TRIGGERS_KEY)
    if found is None or without_comment(found[0]):
        return set()
    request = child_block(lines[found[1]:found[2]], PULL_REQUEST)
    types = None if request is None else child_block(request[1], TYPES_KEY)
    return set() if types is None else listed_values(types)


def step_notes(name, lines):
    notes = [] if any(passes_labels(item) for item in tolerated_items(lines)) else [PASS_THE_LABELS.format(name)]
    return notes + ([] if RERUN_ON <= pull_request_types(lines) else [RERUN_ON_LABELS.format(name)])


def workflows_running_tolerated(root):
    paths = workflow_files(root)
    return [(path.relative_to(root).as_posix(), text.splitlines(keepends=True))
            for path, text in zip(paths, each_text(paths)) if text is not None and runs_tolerated_on_pull_requests(text)]


def tolerated_step_notes(root):
    if not is_a_folder(root / WORKFLOWS):
        return [RUN_IT_IN_YOUR_CI]
    running = workflows_running_tolerated(root)
    if not running:
        return ["\n".join([PASTE_THE_STEP, *(STEP_INDENT + line for line in TOLERATED_STEP)])]
    return [note for name, lines in running for note in step_notes(name, lines)]


def comment_gate_exclusions(root):
    found = set()
    for text in pre_commit_texts(root) + ci_texts(root):
        for line in logical_lines(text or ""):
            found.update(flag for segment in command_segments(words_of(line))
                         if runs_command(" ".join(segment), COMMENT_GATE_COMMAND) for flag in exclude_flags(segment))
    return found


@dataclass(frozen=True)
class Choice:
    languages: tuple
    chosen: tuple = ()
    declined: tuple = ()
    exclude: tuple = ()
    commit_time_limit_seconds: float = DEFAULT_COMMIT_TIME_LIMIT_SECONDS
    comment_gate_exclude: tuple = ()
    conventions: tuple = ()

    def recorded(self, component_id):
        if component_id in self.declined:
            return DECLINED
        return CHOSEN if component_id in self.chosen else UNLISTED


def text_list(data, field, where):
    values = data[field]
    fail_unless(isinstance(values, list) and all(isinstance(v, str) for v in values),
                f"{where}: field '{field}' must be a list of text")
    unique(values, where, lambda value: f"'{value}' in '{field}'")
    return tuple(values)


def check_version(data, where):
    version = data["format_version"]
    fail_unless(version == CHOICE_FORMAT_VERSION and not isinstance(version, bool),
                f"{where}: field 'format_version' must be {CHOICE_FORMAT_VERSION}; this quality-gates cannot read {version!r}")


def check_limit(value, where):
    fail_unless(isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0,
                f"{where}: field 'commit_time_limit_seconds' must be a number of seconds above 0")
    return value


def check_not_both(chosen, declined, where):
    for both in sorted(set(chosen) & set(declined)):
        raise BrokenFileError(f"{where}: component '{both}' is both chosen and declined")


def components_of(data, where):
    require(data, COMPONENTS_REQUIRED, f"{where}: components")
    chosen, declined = text_list(data, "chosen", where), text_list(data, "declined", where)
    check_not_both(chosen, declined, where)
    return chosen, declined


def comment_gate_settings(settings, where):
    fail_unless(isinstance(settings, dict), f"{where}: field 'settings' must be an object")
    for name in settings:
        known(name, {COMMENT_GATE}, "settings", where)
    gate = require(settings.get(COMMENT_GATE, {"exclude": [], "conventions": []}), COMMENT_GATE_REQUIRED,
                   f"{where}: settings '{COMMENT_GATE}'")
    conventions = text_list(gate, "conventions", where)
    for convention in conventions:
        known(convention, RECOGNISED_CONVENTIONS, "convention", where)
    return text_list(gate, "exclude", where), conventions


def is_from_root(entry):
    segments = entry.rstrip("/").split("/")
    return not entry.startswith("/") and not any(segment in ("", os.curdir, os.pardir) for segment in segments)


def exclude_entries(data, where):
    entries = text_list(data, "exclude", where)
    for entry in entries:
        fail_unless(is_from_root(entry), f"{where}: exclude entry '{entry}' must be a path from the repo root, "
                                         f"such as 'tests/fixtures/', with no '/', './' or '../' in front")
    return entries


def choice_from(data, where=CHOICE_FILE):
    require(data, CHOICE_REQUIRED, where)
    check_version(data, where)
    chosen, declined = components_of(data["components"], where)
    comment_gate_exclude, conventions = comment_gate_settings(data["settings"], where)
    return Choice(known_languages(text_list(data, "languages", where), where), chosen, declined,
                  exclude_entries(data, where), check_limit(data["commit_time_limit_seconds"], where),
                  comment_gate_exclude, conventions)


def shared_with_a_baseline(root):
    shared = next((name for name in BASELINES_NAMED_FIRST_TO_LAST if one_file(root / CHOICE_FILE, root / name)), None)
    return f"; {SAME_FILE.format(CHOICE_FILE, shared)}{RESTORE_BOTH}" if shared else ""


def read_choice(root):
    path = Path(root) / CHOICE_FILE
    with unreadable_as(BrokenFileError, path):
        found = stat_or_none(path)
    if found is None:
        return None
    if kind_of(found) == SPECIAL_FILE:
        raise BrokenFileError(NOT_THAT_KIND.format(path, SPECIAL_FILE, REGULAR_FILE))
    try:
        return choice_from(read_json(path))
    except BrokenFileError as error:
        if isinstance(error.__cause__, OSError):
            raise
        raise BrokenFileError(f"{error}{shared_with_a_baseline(Path(root))}") from error


def choice_text(choice):
    data = {
        "format_version": CHOICE_FORMAT_VERSION,
        "languages": list(choice.languages),
        "exclude": list(choice.exclude),
        "components": {"chosen": list(choice.chosen), "declined": list(choice.declined)},
        "commit_time_limit_seconds": choice.commit_time_limit_seconds,
        "settings": {COMMENT_GATE: {"exclude": list(choice.comment_gate_exclude),"conventions": list(choice.conventions)}},
    }
    return json.dumps(data, indent=2) + "\n"


@dataclass(frozen=True)
class PlannedChange:
    name: str
    text: str


def planned_state(root, change):
    found = read_kept(Path(root), change.name)
    if found is None:
        return WILL_CREATE
    return UNCHANGED if found == change.text else WILL_CHANGE


def read_problem(preflight, name):
    state = file_state(preflight.root, name)
    if state == MISSING:
        return None
    if state == READABLE:
        return text_problem(preflight, name)
    return path_problem(preflight, PurePosixPath(name), links=True)


def change_problem(preflight, change):
    if planned_state(preflight.root, change) == UNCHANGED:
        return None
    name = PurePosixPath(change.name)
    return path_problem(preflight, name, links=True) or write_problem(preflight, name)


def shared_file_problems(preflight, names, changing):
    return [Problem(SAME_FILE.format(preflight.shown(one), preflight.shown(other)) + RESTORE_BOTH)
            for one, other in combinations(names, 2)
            if not changing.isdisjoint((one, other)) and one_file(preflight.root / one, preflight.root / other)]


def names_to_write(root, changes):
    return [change.name for change in changes if planned_state(root, change) != UNCHANGED]


def apply_planned(root, changes):
    names = names_to_write(root, changes)
    for change in changes:
        if change.name in names:
            write_kept(Path(root), change.name, change.text)
    return names


def choice_change(choice):
    return PlannedChange(CHOICE_FILE, choice_text(choice))


def comment_debt_change(text):
    return PlannedChange(COMMENT_DEBT_BASELINE, text)
