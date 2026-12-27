#!/usr/bin/env python3
import re
import sys

sys.dont_write_bytecode = True

from stage_guard import (BLOCK_EXIT, UnreadableInput, command_from, payload_from, refused_unread,  # noqa: E402
                         segments, split_at, tokens, whole_then_parts)

GUARD = "the label guard"
BUILDERS_LABELS = ("tolerated-growth", "loosening")
CONTINUED_LINE = "\\\n"
SEPARATORS_AND_BRACKETS = re.compile(r"[;&|()]+")
SEPARATOR = ";"
WORDS_BEFORE_THE_SUBCOMMAND_ENDS = 4
REPO_OPTIONS = {"-R", "--repo"}
CREATED_LABEL = re.compile(r"--label(?:=(?P<long>.*))?|-[defw]*l(?:=?(?P<short>.+))?", re.DOTALL)
ADDED_LABEL = re.compile(r"--add-label(?:=(?P<long>.*))?", re.DOTALL)
API_METHOD = re.compile(r"--method(?:=(?P<long>.*))?|-i?X(?:=?(?P<short>.+))?", re.DOTALL)
API_FIELD = re.compile(r"--(?:raw-)?field(?:=(?P<long>.*))?|-i?[fF](?:=?(?P<short>.+))?", re.DOTALL)
API_LABELS_ENDPOINT = re.compile(r"[^\s=]*\bissues/[^/\s]+(?:/labels)?/?(?:\?.*)?")
SUBSTITUTION = re.compile(r"\$\([^()]*\)|`[^`]*`")
ANY_NUMBER = "N"
API_WRITES = {"POST", "PUT", "PATCH"}
METHOD_WHEN_A_FIELD_IS_GIVEN = "POST"
REDIRECTION = re.compile(r"[<>]")
SHOWN_WORD = 60

ASK = "Ask the builder; when they agree, they add it on the pull request's GitHub page."
CREATE_THEN_ASK = (
    "Create the pull request without the label, then ask the builder, who adds it on its GitHub page."
)
MESSAGE = (
    "Blocked by the label guard: `{command}` adds the builder's `{label}` label. {instead} "
    "If this is text inside a script, write it to a file with the Write tool."
)


def option_values(option, args):
    for index, arg in enumerate(args):
        match = option.fullmatch(arg)
        if match:
            attached = next((value for value in match.groupdict().values() if value is not None), None)
            yield from args[index + 1:index + 2] if attached is None else [attached]


def created_labels(args):
    return option_values(CREATED_LABEL, args)


def added_labels(args):
    return option_values(ADDED_LABEL, args)


def is_labels_endpoint(arg):
    return API_LABELS_ENDPOINT.fullmatch(SUBSTITUTION.sub(ANY_NUMBER, arg)) is not None


def api_labels(args):
    method = [METHOD_WHEN_A_FIELD_IS_GIVEN, *option_values(API_METHOD, args)][-1]
    if method.upper() not in API_WRITES or not any(map(is_labels_endpoint, args)):
        return
    for field in option_values(API_FIELD, args):
        name, _, value = field.partition("=")
        if name.split("[")[0] == "labels":
            yield value


LABELS_OF = {
    ("pr", "create"): created_labels,
    ("pr", "new"): created_labels,
    ("pr", "edit"): added_labels,
    ("issue", "edit"): added_labels,
    ("api",): api_labels,
}


def is_gh(token):
    return token == "gh" or token.endswith("/gh")


def without_options(following):
    skip = False
    for word in following:
        if skip:
            skip = False
        elif word in REPO_OPTIONS:
            skip = True
        elif not word.startswith("-"):
            yield word


def form_of(following):
    named = tuple(without_options(following))
    return next((form for form in LABELS_OF if named[:len(form)] == form), None)


def first_call_of_each_form(segment):
    calls = {}
    for index, token in enumerate(segment):
        if is_gh(token):
            form = form_of(segment[index + 1:index + 1 + WORDS_BEFORE_THE_SUBCOMMAND_ENDS])
            if form is not None and form not in calls:
                calls[form] = segment[index:]
    return calls.items()


def builders_label(values):
    names = (name.strip(' "').lower() for value in values for name in REDIRECTION.split(value)[0].split(","))
    return next((name for name in names if name in BUILDERS_LABELS), None)


def outside_brackets(words_and_separators):
    depth = 0
    for token in words_and_separators:
        if not SEPARATORS_AND_BRACKETS.fullmatch(token):
            if depth == 0:
                yield token
            continue
        depth = max(0, depth + token.count("(") - token.count(")"))
        if depth == 0 and token.strip("()"):
            yield SEPARATOR


def readings(command):
    for segment in segments(command):
        yield from whole_then_parts(segment)
    yield from split_at(SEPARATOR.__eq__, outside_brackets(tokens(command)))


def refused_call(command):
    for segment in readings(command.replace(CONTINUED_LINE, " ")):
        for form, call in first_call_of_each_form(segment):
            label = builders_label(LABELS_OF[form](call))
            if label:
                return form, call, label
    return None


def shown(word):
    return word if len(word) <= SHOWN_WORD else word[:SHOWN_WORD] + "…"


def main(stdin=None, stderr=None):
    stdin = stdin or sys.stdin
    stderr = stderr or sys.stderr
    try:
        data = payload_from(stdin)
    except UnreadableInput as error:
        return refused_unread(GUARD, error, stderr)
    refused = refused_call(command_from(data))
    if refused is None:
        return 0
    form, call, label = refused
    instead = CREATE_THEN_ASK if LABELS_OF[form] is created_labels else ASK
    print(MESSAGE.format(command=" ".join(map(shown, call)), label=label, instead=instead), file=stderr)
    return BLOCK_EXIT


if __name__ == "__main__":
    sys.exit(main())
