import argparse
import filecmp
import os
import shutil
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from quality_gates import project_files
from quality_gates.errors import TOOL_ERROR_EXIT, ToolError

SHIPPED = Path(__file__).parent / "skills"
SKILL_FILE = "SKILL.md"
UNKNOWN_VERSION = "unknown"


def installed_version():
    try:
        return version("quality-gates")
    except PackageNotFoundError:
        return UNKNOWN_VERSION


def skill_names(source):
    return sorted(p.name for p in source.iterdir() if project_files.is_a_file(p / SKILL_FILE))


def files_under(root):
    if not project_files.is_a_folder(root):
        return set()
    return {p.relative_to(root) for p in root.rglob("*") if project_files.is_a_file(p)}


def skill_differences(name, source, dest):
    want, have = source / name, dest / name
    wanted, present = files_under(want), files_under(have)
    found = [f"{name}/{f.as_posix()}: missing" for f in sorted(wanted - present)]
    found += [f"{name}/{f.as_posix()}: not shipped" for f in sorted(present - wanted)]
    found += [
        f"{name}/{f.as_posix()}: differs"
        for f in sorted(wanted & present)
        if not filecmp.cmp(want / f, have / f, shallow=False)
    ]
    return found


def differences(dest, source=SHIPPED):
    found = []
    for name in skill_names(source):
        found += skill_differences(name, source, dest)
    return found


def sync(dest, source=SHIPPED):
    dest.mkdir(parents=True, exist_ok=True)
    names = skill_names(source)
    for name in names:
        shutil.rmtree(dest / name, ignore_errors=True)
        shutil.copytree(source / name, dest / name)
    return names


def agents_dest(dest):
    return project_files.agents_dir(dest.parent)


def check(dest, source=SHIPPED, hooks=project_files.HOOKS_SOURCE, agents=project_files.AGENTS_SOURCE):
    found = differences(dest, source) + project_files.agent_differences(agents_dest(dest), agents)
    found += project_files.differences(dest.parent, project_files.root_of_skills_folder(dest), hooks)
    for line in found:
        print(line)
    if found:
        print(f"\n{dest} does not match quality-gates {installed_version()}. Run qg-skills and commit the result.")
        return 1
    print(f"{dest} matches quality-gates {installed_version()}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="qg-skills",
        description="Copy the quality-gates skills, agents, stage guard and no-background hook into a repo, register the guard, and add the asking-rule line to CLAUDE.md, so local and cloud sessions both get them.",
    )
    parser.add_argument("--dest", type=Path, help="default: .claude/skills at the top of the git repository")
    parser.add_argument("--check", action="store_true", help="exit 1 if the copies differ from this version's")
    return parser


def install(dest, source, hooks, agents):
    project_files.check_before_install(dest.parent, agents, hooks)
    project_files.sync(dest.parent, project_files.root_of_skills_folder(dest), hooks)
    names = sync(dest, source)
    agent_files = project_files.sync_agents(agents_dest(dest), agents)
    print(f"Copied {', '.join(names)} from quality-gates {installed_version()} to {dest}")
    print(f"Copied the agents {', '.join(agent_files)} to {agents_dest(dest)}")
    print(f"Installed the stage guard and the no-background hook in {dest.parent} and the asking-rule line in "
          f"{project_files.instruction_file(project_files.root_of_skills_folder(dest)).name}")
    return 0


def main(argv=None, source=SHIPPED, hooks=project_files.HOOKS_SOURCE, agents=project_files.AGENTS_SOURCE):
    args = build_parser().parse_args(argv)
    try:
        dest = args.dest or Path(os.path.relpath(project_files.git_root() / project_files.SKILLS_DEST))
        sys.exit(check(dest, source, hooks, agents) if args.check else install(dest, source, hooks, agents))
    except ToolError as error:
        print(f"qg-skills: {error}", file=sys.stderr)
        sys.exit(TOOL_ERROR_EXIT)
    except (project_files.SettingsError, project_files.UnreadableAgentList) as error:
        print(error, file=sys.stderr)
        sys.exit(TOOL_ERROR_EXIT)
