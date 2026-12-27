#!/usr/bin/env python3
import json
import sys

BLOCK_EXIT = 2
TRUE_TEXT = "true"
MESSAGE = "run it in the foreground with a longer timeout; a subagent that ends its turn does not wake for it"
UNREADABLE = ("Blocked by the no-background hook: it cannot read its input ({}). "
              "Run the same command again; if it is blocked again, tell the builder.")


class UnreadableInput(Exception):
    pass


def payload_from(stdin):
    try:
        data = json.loads(stdin.read())
    except (ValueError, RecursionError) as error:
        raise UnreadableInput(str(error)) from error
    return data if isinstance(data, dict) else {}


def is_true(value):
    return value is True or (isinstance(value, str) and value.lower() == TRUE_TEXT)


def asks_for_background(data):
    tool_input = data.get("tool_input")
    return isinstance(tool_input, dict) and is_true(tool_input.get("run_in_background"))


def main(stdin=None, stderr=None):
    stdin = stdin or sys.stdin
    stderr = stderr or sys.stderr
    try:
        data = payload_from(stdin)
    except UnreadableInput as error:
        print(UNREADABLE.format(error), file=stderr)
        return BLOCK_EXIT
    if not asks_for_background(data):
        return 0
    print(MESSAGE, file=stderr)
    return BLOCK_EXIT


if __name__ == "__main__":
    sys.exit(main())
