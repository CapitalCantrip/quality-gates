import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from quality_gates import comment_debt, project_files, skills_sync
from quality_gates.errors import TOOL_ERROR_EXIT, ToolError
from quality_gates.manifest import BROKEN_EXIT, COMPONENTS_PATH, BrokenFileError, load_components

INSTALLED = "installed"
MISSING = "missing"
DIFFERENT = "different"
UNKNOWN = "unknown"
PARTLY = "partly installed"
A_LOOP = "a link that loops"
NOT_APPLICABLE = "not applicable"
PROVIDED = "provided by quality-gates"
DECLINED = "offered, declined"
NOT_OFFERED = "not yet offered"
FROM_CHOICE = "choice file"
FROM_DETECTION = "detection"
HAS_SOMETHING = (INSTALLED, PARTLY, DIFFERENT)

PIN_PATTERN = re.compile(r"quality-gates\s*@\s*git\+\S*?@(v[0-9][\w.\-]*)")
ASKING_RULE = "asking-rule"
PROVIDED_BY_PACKAGE = {"command", "dependency"}
COPIED_TO_EVERY_PROJECT = "skill"
AGENT_PART = "agent"
PIN_VERDICTS = {
    True: "matches",
    False: "differs from the installed version",
    None: "could not tell whether it matches",
}
COPY_STATES = {
    project_files.UNSHIPPED: UNKNOWN,
    project_files.MISSING: MISSING,
    project_files.DIFFERS: DIFFERENT,
    project_files.SAME: INSTALLED,
}
FILE_STATES = {
    project_files.MISSING: MISSING,
    project_files.READABLE: INSTALLED,
    project_files.UNREADABLE: UNKNOWN,
}
SUMMARY = "show each component, whether this project has it, and the pin"
NO_PARTS_NOTICE ="No quality-gates parts found in this folder. Run /setup-standards to add them."


@dataclass(frozen=True)
class Project:
    root: Path
    source: Path
    hooks: Path
    shipped_skills: frozenset
    agents: Path
    agent_survey: Optional[project_files.AgentSurvey] = None

    @property
    def claude_dir(self):
        return project_files.claude_dir(self.root)


def surveyed_agents(root, agents):
    try:
        return project_files.survey_agents(project_files.agents_dir(project_files.claude_dir(root)), agents)
    except project_files.UnreadableAgentList:
        return None


def project_at(root, source, hooks, agents=project_files.AGENTS_SOURCE):
    return Project(root, source, hooks, frozenset(skills_sync.skill_names(source)), agents, surveyed_agents(root, agents))


def skill_status(project, part):
    if part.id not in project.shipped_skills:
        return UNKNOWN
    dest = project_files.skills_dir(project.root)
    if not project_files.files_under(dest / part.id):
        return MISSING
    return DIFFERENT if skills_sync.skill_differences(part.id, project.source, dest) else INSTALLED


AGENT_STATES = {**COPY_STATES, project_files.OWN_AGENT: DIFFERENT}


def agent_status(project, part):
    survey = project.agent_survey
    if survey is None:
        return UNKNOWN
    return AGENT_STATES[survey.states.get(part.id, project_files.UNSHIPPED)]


def stale_agent_parts(project, component):
    if not component.core or project.agent_survey is None:
        return []
    return [{"kind": AGENT_PART, "id": name, "status": DIFFERENT} for name in project.agent_survey.stale]


def copied_hook_status(project, name):
    hooks = project_files.hooks_dir(project.claude_dir)
    if project_files.loops(hooks / name):
        return A_LOOP
    return COPY_STATES[project_files.copied_hook(hooks, name, project.hooks)]


def guard_status(project, guard):
    settings = project_files.read_settings(project_files.settings_file(project.claude_dir))
    return MISSING if guard in project_files.unregistered_guards(settings) else INSTALLED


def hook_status(project, part):
    try:
        found = copied_hook_status(project, part.id)
        if found != INSTALLED or part.id not in project_files.GUARDS:
            return found
        return guard_status(project, part.id)
    except (project_files.SettingsError, project_files.Unreadable, OSError, UnicodeDecodeError):
        return UNKNOWN


def claude_md_line_status(project, part):
    if part.id != ASKING_RULE:
        return UNKNOWN
    try:
        return INSTALLED if project_files.has_asking_line(project.root) else MISSING
    except (project_files.Unreadable, OSError, UnicodeDecodeError):
        return UNKNOWN


def file_status(project, part):
    return FILE_STATES[project_files.file_state(project.root, part.id)]


def step_status(texts, marker):
    if any(text is not None and project_files.runs_command(text, marker) for text in texts):
        return INSTALLED
    return UNKNOWN if None in texts else MISSING


def ci_step_status(project, part):
    return step_status(project_files.ci_texts(project.root, part.found_in), part.marker)


def precommit_step_status(project, part):
    return step_status(project_files.pre_commit_texts(project.root), part.marker)


PART_STATUS = {
    "skill": skill_status,
    AGENT_PART: agent_status,
    "hook": hook_status,
    "claude_md_line": claude_md_line_status,
    "baseline": file_status,
    "config": file_status,
    "ci_step": ci_step_status,
    "precommit_step": precommit_step_status,
}


def part_status(project, part):
    return PART_STATUS[part.kind](project, part)


def roll_up(statuses):
    found = set(statuses)
    if not found:
        return MISSING
    for outcome in (DIFFERENT, UNKNOWN):
        if outcome in found:
            return outcome
    if found == {INSTALLED}:
        return INSTALLED
    return MISSING if found == {MISSING} else PARTLY


def part_report(project, part, used):
    if part.kind in PROVIDED_BY_PACKAGE:
        found = PROVIDED
    elif part.applies_to(used):
        found = part_status(project, part)
    else:
        found = NOT_APPLICABLE
    return {"kind": part.kind, "id": part.id, "status": found}


def counts_toward_status(part):
    return part["status"] not in (PROVIDED, NOT_APPLICABLE)


CHOICE_STATUSES = {project_files.DECLINED: DECLINED, project_files.CHOSEN: None, project_files.UNLISTED: NOT_OFFERED}


def choice_status(component, choice):
    if choice is None or component.core:
        return None
    return CHOICE_STATUSES[choice.recorded(component.id)]


def component_status(component, rolled, choice):
    if rolled == NOT_APPLICABLE:
        return NOT_APPLICABLE
    return choice_status(component, choice) or rolled


def own_parts(parts):
    counted = [p for p in parts if counts_toward_status(p)]
    if all(p["kind"] == COPIED_TO_EVERY_PROJECT for p in parts):
        return counted
    return [p for p in counted if p["kind"] != COPIED_TO_EVERY_PROJECT]


def is_present(parts):
    return roll_up([p["status"] for p in own_parts(parts)]) in HAS_SOMETHING


def wants_attention(component, choice, parts):
    return component.core or project_files.is_chosen(choice, component.id) or is_present(parts)


def counted_parts(component, parts, choice):
    if component.id in comment_debt.chosen_only_on_asking() and not project_files.is_chosen(choice, component.id):
        return []
    return parts


def needs_attention(component, parts, choice, rolled):
    if rolled == NOT_APPLICABLE or not wants_attention(component, choice, parts):
        return []
    return [f"{p['kind']} {p['id']}: {p['status']}" for p in parts if counts_toward_status(p) and p["status"] != INSTALLED]


def installed_state(component, parts, used):
    if not component.applies_to(used):
        return NOT_APPLICABLE
    return roll_up([p["status"] for p in parts if counts_toward_status(p)])


def component_report(project, component, used, choice=None):
    wanted = list(component.languages)
    parts = [part_report(project, p, used) for p in component.parts] + stale_agent_parts(project, component)
    counted = counted_parts(component, parts, choice)
    rolled = installed_state(component, counted, used)
    return {
        "id": component.id,
        "name": component.name,
        "core": component.core,
        "status": component_status(component, rolled, choice),
        "install_status": rolled,
        "description": component.description,
        "origin": component.origin.as_dict(),
        "languages": wanted,
        "parts": parts,
        "needs_attention": needs_attention(component, counted, choice, rolled),
    }


def components_present(project, manifest, used):
    return {component.id for component in manifest.components
            if component.applies_to(used)
            and is_present(counted_parts(component, [part_report(project, p, used) for p in component.parts], None))}


def read_pin(project):
    for text in project_files.pin_texts(project.root):
        found = PIN_PATTERN.search(text)
        if found:
            return found.group(1)
    return None


def pin_matches(pin, installed):
    if pin is None or installed == skills_sync.UNKNOWN_VERSION:
        return None
    return pin.lstrip("v") == installed


def recorded_languages(detected, choice):
    if choice is None:
        return sorted(detected), FROM_DETECTION, {}
    unrecorded = {language: files for language, files in detected.items() if language not in choice.languages}
    return list(choice.languages), FROM_CHOICE, unrecorded


def build_report(project, manifest, choice=None):
    used, used_from, unrecorded = recorded_languages(project_files.detected_languages(project.root), choice)
    pin, installed = read_pin(project), skills_sync.installed_version()
    return {
        "format_version": manifest.format_version,
        "installed_version": installed,
        "pin": pin,
        "pin_matches": pin_matches(pin, installed),
        "languages": used,
        "languages_from": used_from,
        "unrecorded_languages": unrecorded,
        "components": [component_report(project, c, set(used), choice) for c in manifest.components],
    }


def origin_text(origin):
    return f"{origin['type']}: {origin['name']}" if "name" in origin else origin["type"]


def pin_line(report):
    installed = report["installed_version"]
    if report["pin"] is None:
        return f"Pin: pin not found. Installed quality-gates: {installed}."
    return f"Pin: {report['pin']}. Installed quality-gates: {installed} ({PIN_VERDICTS[report['pin_matches']]})."


def unrecorded_lines(report):
    found = report["unrecorded_languages"]
    if not found:
        return []
    named = "; ".join(f"{language} ({project_files.files_named(files)})" for language, files in sorted(found.items()))
    return ["", f"Code in a language {project_files.CHOICE_FILE} does not record: {named}.",
            "Run `qg setup` to record it, or exclude those files in the choice file."]


def status_text(item):
    if item["status"] in (DECLINED, NOT_OFFERED) and item["install_status"] != MISSING:
        return f"{item['status']} ({item['install_status']})"
    return item["status"]


def component_lines(item):
    lines = [f"  {item['id']:<24} {status_text(item):<18} {origin_text(item['origin'])}", f"    {item['description']}"]
    if item["needs_attention"]:
        lines.append("    Needs attention: " + "; ".join(item["needs_attention"]))
    return lines


def section(title, items):
    if not items:
        return []
    return ["", title] + [line for item in items for line in component_lines(item)]


def is_applicable(item):
    return item["status"] != NOT_APPLICABLE


def where(items, test):
    return [item for item in items if test(item)]


def grouped(items):
    applicable = where(items, is_applicable)
    core = where(applicable, lambda i: i["core"])
    return core, where(applicable, lambda i: not i["core"]), where(items, lambda i: not is_applicable(i))


def nothing_installed(items):
    applicable = where(items, lambda i: i["status"] not in (NOT_APPLICABLE, DECLINED, NOT_OFFERED))
    return bool(applicable) and all(i["status"] == MISSING for i in applicable)


def render_table(report):
    core, optional, inapplicable = grouped(report["components"])
    lines = [pin_line(report)] + unrecorded_lines(report)
    lines += section("Core components (every project has these)", core)
    lines += section("Optional components", optional)
    lines += section("Not applicable to this project", inapplicable)
    if nothing_installed(report["components"]):
        lines += ["", NO_PARTS_NOTICE]
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(prog="qg status")
    parser.add_argument("--json", action="store_true", help="print the same report as JSON")
    return parser


def main(argv=None, root=None, source=skills_sync.SHIPPED, hooks=project_files.HOOKS_SOURCE, manifest=None,
         components_path=COMPONENTS_PATH, agents=project_files.AGENTS_SOURCE):
    args = build_parser().parse_args(argv)
    try:
        manifest = manifest or load_components(components_path)
    except BrokenFileError as error:
        print(f"qg status: {error}", file=sys.stderr)
        return BROKEN_EXIT
    try:
        root = project_files.git_root() if root is None else root
    except ToolError as error:
        print(f"qg status: {error}", file=sys.stderr)
        return TOOL_ERROR_EXIT
    try:
        choice = project_files.read_choice(root)
    except BrokenFileError as error:
        print(f"qg status: {error}", file=sys.stderr)
        return BROKEN_EXIT
    try:
        project = project_at(root, source, hooks, agents)
        report = build_report(project, manifest, choice)
    except ToolError as error:
        print(f"qg status: {error}", file=sys.stderr)
        return TOOL_ERROR_EXIT
    print(json.dumps(report, indent=2) if args.json else render_table(report))
    return 0
