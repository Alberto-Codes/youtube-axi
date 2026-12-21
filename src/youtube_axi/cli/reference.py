"""The ``--help`` reference and the report of incorrect usage.

Each list of hints prints as one inline TOON array.
"""

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.cli.arguments import Usage
from youtube_axi.cli.commands import COMMANDS, NAMES

USAGE_EXIT = 2


def _help_line(name: str) -> str:
    return f"youtube-axi {name} --help".replace("  ", " ")


def report_usage(exc: Usage) -> int:
    """Report incorrect usage with the usage line and the valid flags.

    Its hints print as one inline TOON array.

    An unknown command lists the commands instead. The specific hints of
    the error replace the ``--help`` hint.

    Args:
        exc: The usage error.

    Returns:
        2.
    """
    field("error", str(exc))
    if exc.command is None:
        values("commands", list(NAMES))
        hint = f"Run `{_help_line('')}` to see the flags and the examples"
        values("help", list(exc.help) or [hint])
        return USAGE_EXIT
    command = COMMANDS[exc.command]
    field("usage", command.usage)
    values("flags", command.flag_names)
    hint = f"Run `{_help_line(exc.command)}` for the examples"
    values("help", list(exc.help) or [hint])
    return USAGE_EXIT


def show_help(name: str) -> None:
    """Show the description, the usage, the flags and the examples of a command.

    The examples print as one inline TOON array.

    The home view also lists the commands.

    Args:
        name: A key of ``COMMANDS``.
    """
    command = COMMANDS[name]
    field("description", command.description)
    field("usage", command.usage)
    table(
        "flags",
        ("flag", "detail"),
        [*command.flags, ("--help", "show this reference (also -h)")],
    )
    if not name:
        values("commands", list(NAMES))
    values("examples", command.examples)
