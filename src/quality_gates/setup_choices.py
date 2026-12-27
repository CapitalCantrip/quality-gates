import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import PurePosixPath

from quality_gates import comment_debt, project_files, ratchet, skills_sync, status
from quality_gates.errors import TOOL_ERROR_EXIT, ToolError
from quality_gates.manifest import BROKEN_EXIT, COMPONENTS_PATH, BrokenFileError, known_languages, load_components

SUMMARY = "propose the languages and components, and record them in quality-gates.json with --go"
REFUSED_EXIT = 1
CORE = "core"
CHOSEN = "chosen"
OFFERED = "offered"
DECLINED = status.DECLINED
NOT_APPLICABLE = status.NOT_APPLICABLE
TICKED = (CORE, CHOSEN, OFFERED)
STEP_COSTS = (("precommit_step", "commit delay"), ("ci_step", "CI time"))
OUTSIDE_TOOLS = "outside tools: "
NO_COST = "none"
LOOSENING_ISSUE = "#115"
BOTH_FLAGS = "--choose and --decline"
UP_TO_DATE = f"{project_files.CHOICE_FILE} is up to date."
PLAN_COMMAND, WRITE_COMMAND = "qg setup", "qg setup --go"
RUN_GO = "Run `qg setup --go` to record these choices."
OFFER_CHOICES = ("To accept {0}: record its comments as debt with `qg setup --go --choose {0}`, "
                 "or clean first: pay down a scope you pick (the no-comments skill's Clean first), "
                 "then choose it to record the rest.")
ANSWER_OFFERS = "Not yet answered: {}. Answer each with `qg setup --go --choose <id>` or `--decline <id>`."
WRITE_FAILED = ("{0}: {1}. Some files may already be written; restore {0} from git, or delete it if it is new, "
                "then rerun the same command.")


class Refused(Exception):
    pass


@dataclass(frozen=True)
class Proposal:
    languages: tuple
    added_by_hand: tuple
    components: tuple
    choice: object
    switched_on: tuple = ()
    debt_reports: tuple = ()


def proposed_languages(choice, detected, add, remove):
    known_languages(add, "--add-language")
    known_languages(remove, "--remove-language")
    for name in remove:
        if name in detected:
            raise Refused(f"removing {name} is refused while it still has code ({project_files.files_named(detected[name])}); "
                          f"removing a language with code is loosening, which waits on {LOOSENING_ISSUE}")
    wanted = set(choice.languages if choice else ()) | set(detected) | set(add)
    return tuple(sorted(wanted - set(remove)))


def cost_of(component):
    kinds = {part.kind for part in component.parts}
    costs = [cost for kind, cost in STEP_COSTS if kind in kinds]
    tools = [part.id for part in component.parts if part.kind == "dependency"]
    return costs + ([OUTSIDE_TOOLS + ", ".join(tools)] if tools else [])


def is_gate(component):
    return bool(component.gates())


def check_component_names(manifest, names):
    for name in names:
        if manifest.component(name) is None:
            raise Refused(f"'{name}' is not a component in this release's components.json")


def check_declines(manifest, declines, has):
    for component in manifest.components:
        if component.id not in declines:
            continue
        if component.core:
            raise Refused(f"'{component.id}' is the core, and the core never switches off")
        if is_gate(component) and component.id in has:
            raise Refused(f"switching off '{component.id}', a gate this project has, is loosening; "
                          f"it is refused until recorded loosening ({LOOSENING_ISSUE}) ships")


RECORDED_CHOICES = {project_files.DECLINED: DECLINED, project_files.CHOSEN: CHOSEN, project_files.UNLISTED: OFFERED}


def previous_choice(component, choice, installed):
    if choice is None:
        return CHOSEN if component.id in installed else OFFERED
    return RECORDED_CHOICES[choice.recorded(component.id)]


def made_choice(component, choice, installed, flags):
    if component.id in flags.decline:
        return DECLINED
    if component.id in flags.choose:
        return CHOSEN
    return previous_choice(component, choice, installed)


def switched_on(manifest, choice, installed, made):
    return tuple(sorted(c.id for c in manifest.components
                        if made.get(c.id) == CHOSEN and previous_choice(c, choice, installed) != CHOSEN))


def shown_choice(component, used, made):
    if component.core:
        return CORE
    return made if component.applies_to(used) else NOT_APPLICABLE


def recorded_choice(root, choice, used, made, scope):
    return project_files.Choice(
        languages=used,
        chosen=tuple(sorted(name for name, kind in made.items() if kind == CHOSEN)),
        declined=tuple(sorted(name for name, kind in made.items() if kind == DECLINED)),
        exclude=scope.excluded,
        commit_time_limit_seconds=choice.commit_time_limit_seconds if choice else project_files.DEFAULT_COMMIT_TIME_LIMIT_SECONDS,
        comment_gate_exclude=project_files.comment_gate_exclude_after_setup(root, choice),
        conventions=choice.conventions if choice else (),
    )


def component_row(component, made):
    return {"id": component.id, "name": component.name, "description": component.description,
            "core": component.core, "cost": cost_of(component), "choice": made, "recommended": made in TICKED}


def propose(project, manifest, flags):
    root = project.root
    choice = project_files.read_choice(root)
    scope = project_files.scope_of(root, choice.exclude if choice else None)
    detected = project_files.detected_languages(root, scope)
    used = proposed_languages(choice, detected, flags.add_language, flags.remove_language)
    check_component_names(manifest, flags.choose + flags.decline)
    project_files.check_not_both(flags.choose, flags.decline, BOTH_FLAGS)
    installed = status.components_present(project, manifest, set(used))
    check_declines(manifest, flags.decline, installed | set(choice.chosen if choice else ()))
    made = {c.id: made_choice(c, choice, installed, flags) for c in manifest.components if not c.core}
    rows = tuple(component_row(c, shown_choice(c, set(used), made.get(c.id))) for c in manifest.components)
    by_hand = tuple(name for name in used if name not in detected)
    recorded = recorded_choice(root, choice, used, made, scope)
    return Proposal(used, by_hand, rows, recorded, switched_on(manifest, choice, installed, made),
                    offered_reports(root, rows, recorded))


def offered_reports(root, rows, choice):
    offered = comment_debt.languages_of({row["id"] for row in rows if row["choice"] == OFFERED})
    return tuple((name, comment_debt.debt_report_text(root, name, choice)) for name in sorted(offered))


def names_with(proposal, *made):
    return [row["id"] for row in proposal.components if row["choice"] in made]


def report_of(proposal, planned):
    return {
        "languages": list(proposal.languages),
        "languages_added_by_hand": list(proposal.added_by_hand),
        "exclude": list(proposal.choice.exclude),
        "comment_gate_exclude": list(proposal.choice.comment_gate_exclude),
        "components": list(proposal.components),
        "planned_changes": [{"file": change.name, "state": state} for change, state in planned],
        "debt_reports": dict(proposal.debt_reports),
    }


def row_lines(row):
    tick = "[x]" if row["recommended"] else "[ ]"
    return [f"  {tick} {row['id']:<24} {row['choice']:<18} {row['description']}",
            "        cost: " + ("; ".join(row["cost"]) or NO_COST)]


def listed(label, names):
    return [f"  {label}: " + ", ".join(names)] if names else []


def your_components(proposal):
    return (["", "Your components"]
            + listed("On", names_with(proposal, CORE, CHOSEN))
            + listed("Offered, recommended yes", names_with(proposal, OFFERED))
            + listed("Offered and declined", names_with(proposal, DECLINED))
            + listed("Not applicable", names_with(proposal, NOT_APPLICABLE))
            + listed("Languages added by hand", list(proposal.added_by_hand)))


def file_line(written, planned):
    if written:
        return ["Recorded: " + ", ".join(written)]
    return [] if all(state == project_files.UNCHANGED for _, state in planned) else [RUN_GO]


def closing_lines(proposal, written, planned):
    offers = names_with(proposal, OFFERED)
    lines = file_line(written, planned) + ([ANSWER_OFFERS.format(", ".join(offers))] if offers else [])
    return lines or [UP_TO_DATE]


def offer_lines(proposal):
    lines = []
    for name, text in proposal.debt_reports:
        lines += ["", *text.rstrip("\n").split("\n"), "", OFFER_CHOICES.format(comment_debt.LANGUAGES[name].component)]
    return lines


def note_lines(notes):
    return [line for note in notes for line in ("", note)]


def render(proposal, planned, written, notes):
    lines = ["Languages: " + (", ".join(proposal.languages) or "none"), "", "Components"]
    lines += [line for row in proposal.components for line in row_lines(row)]
    lines += ["", "Excluded from detection and the gates: " + (", ".join(proposal.choice.exclude) or "nothing")]
    lines += ["Comment gate exclusions: " + (", ".join(proposal.choice.comment_gate_exclude) or "none")]
    lines += your_components(proposal)
    lines += offer_lines(proposal)
    lines += ["", "Planned changes"] + [f"  {change.name}: {state}" for change, state in planned]
    lines += note_lines(notes)
    lines += [""] + closing_lines(proposal, written, planned)
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(prog="qg setup")
    parser.add_argument("--go", action="store_true", help="write the planned changes")
    parser.add_argument("--json", action="store_true", help="print the proposal as JSON")
    parser.add_argument("--add-language", action="append", default=[], metavar="NAME", help="record a language")
    parser.add_argument("--remove-language", action="append", default=[], metavar="NAME",
                        help="stop recording a language that has no code")
    parser.add_argument("--choose", action="append", default=[], metavar="ID", help="switch a component on")
    parser.add_argument("--decline", action="append", default=[], metavar="ID", help="decline a component")
    return parser


def failed(error, code):
    print(f"qg setup: {error}", file=sys.stderr)
    return code


def silencer_names(root, proposal, names):
    if project_files.is_there(project_files.silencer_baseline(root)):
        return names
    return names | comment_debt.chosen_in(proposal.choice)


def comments_recorded(root, proposal, names):
    comments = ratchet.recorded(
        comment_debt.comment_findings(comment_debt.measured_on_choosing(root, names, proposal.choice)),
        project_files.comment_debt_baseline(root), comment_debt.written_in(root, names))
    return project_files.comment_debt_change(ratchet.baseline_text(comments))


def silencers_recorded(root, proposal, names):
    covered = silencer_names(root, proposal, names)
    silencers = ratchet.recorded(
        comment_debt.silencer_findings(comment_debt.measured_on_choosing(root, covered, proposal.choice)),
        project_files.silencer_baseline(root), comment_debt.written_in(root, covered))
    return project_files.silencer_baseline_change(ratchet.baseline_text(silencers))


RECORDINGS = {project_files.COMMENT_DEBT_BASELINE: comments_recorded, project_files.SILENCER_BASELINE: silencers_recorded}


def baseline_problem(preflight, name):
    return project_files.read_problem(preflight, name) or ratchet.content_problem(preflight.root / name)


def write_problems(preflight, changes, unusable):
    changing = {*unusable, *project_files.names_to_write(preflight.root, changes)}
    return [*(project_files.path_problem(preflight, PurePosixPath(name), links=True) for name in unusable),
            *(project_files.change_problem(preflight, change) for change in changes),
            *project_files.shared_file_problems(preflight, (*RECORDINGS, project_files.CHOICE_FILE), changing)]


def unusable_baselines(preflight):
    found = {name: baseline_problem(preflight, name) for name in RECORDINGS}
    return {name: problem for name, problem in found.items() if problem}


def safe_changes(root, proposal, writes):
    preflight = project_files.Preflight(root)
    names = comment_debt.languages_of(proposal.switched_on)
    unusable = unusable_baselines(preflight) if names else {}
    changes = [record(root, proposal, names) for name, record in RECORDINGS.items() if names and name not in unusable]
    changes.append(project_files.choice_change(proposal.choice))
    unsafe = write_problems(preflight, changes, unusable) if writes else []
    project_files.refuse_any([*unusable.values(), *unsafe], WRITE_COMMAND if writes else PLAN_COMMAND)
    return changes


def written_changes(root, changes):
    try:
        return project_files.apply_planned(root, changes)
    except OSError as error:
        raise ToolError(WRITE_FAILED.format(os.path.realpath(error.filename), project_files.reason_of(error))) from error


def run(args, project, manifest):
    proposal = propose(project, manifest, args)
    notes = project_files.tolerated_step_notes(project.root)
    changes = safe_changes(project.root, proposal, writes=args.go)
    planned = [(change, project_files.planned_state(project.root, change)) for change in changes]
    written = written_changes(project.root, changes) if args.go else []
    if args.json:
        print(json.dumps({**report_of(proposal, planned), "notes": notes}, indent=2))
    else:
        print(render(proposal, planned, written, notes))
    return 0


def main(argv=None, root=None, source=skills_sync.SHIPPED, hooks=project_files.HOOKS_SOURCE, manifest=None,
         components_path=COMPONENTS_PATH):
    args = build_parser().parse_args(argv)
    try:
        manifest = manifest or load_components(components_path)
        root = project_files.git_root() if root is None else root
        return run(args, status.project_at(root, source, hooks), manifest)
    except BrokenFileError as error:
        return failed(error, BROKEN_EXIT)
    except ToolError as error:
        return failed(error, TOOL_ERROR_EXIT)
    except Refused as error:
        return failed(error, REFUSED_EXIT)
