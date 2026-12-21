"""The validation of a command line into an ``Invocation``, before any work.

A command name can have two words, for example ``setup hooks``. An unknown
flag is rejected by name. A ``<video>`` argument is validated into a video ID;
an ID can start with ``-``. A ``<channel>`` argument becomes a channel ID, a
handle or a video ID the same way. A flag with a placeholder takes a value as
the next argument or after ``=``. ``--`` ends the flags: each argument
after it is positional, also when it starts with ``-``. A ``<term>...``
placeholder, and the ``<query>...`` placeholder of ``search``, take each
remaining positional argument; an empty term or query word is incorrect
usage. A flag can occur only once, except a flag that the command
declares as repeating: ``Invocation.values`` gives each value of such a flag,
and ``Invocation.option`` gives the value of another flag. ``--limit`` has
the same range for ``comments`` and ``find``; ``LIMIT_MAXIMA`` gives the
smaller range of ``search``. A usage error can carry specific hints: the
``setup hooks`` hint for ``setup``, the ``channel`` hint for a channel that
is given as a ``<video>``, and the hint of a ``Hinted`` value. The time of a
``<video>`` URL, for example ``&t=90s``, is kept in ``Invocation.moment``.
"""

import dataclasses

from youtube_axi._version import FLAGS as VERSION_FLAGS
from youtube_axi.cli.commands import CHANNEL, COMMANDS, QUERY, TERMS, VIDEO, Command
from youtube_axi.domain.channel import channel_target
from youtube_axi.domain.failures import Hinted
from youtube_axi.domain.search import SEARCH_LIMIT_MAX
from youtube_axi.domain.video import VIDEO_ID, url_time, video_id

HELP_FLAGS = ("--help", "-h")
END_OF_FLAGS = "--"
LIMIT_MAX = 1000
TARGETS = {VIDEO: video_id, CHANNEL: channel_target}
REST = (TERMS, QUERY)
LIMIT_MAXIMA = {"search": SEARCH_LIMIT_MAX}
# The first word of a two-word command, and the hint for it.
FIRST_WORDS = {
    "setup": (
        "Run `youtube-axi setup hooks` to install the session hook, or "
        "`youtube-axi setup hooks --uninstall` to remove it"
    ),
}


class Usage(ValueError):
    """Incorrect usage, reported with exit code 2.

    Attributes:
        command (str | None): The command that the error belongs to, or None
            for an unknown command.
        help (tuple[str, ...]): Hints that correct the problem; empty when
            the ``--help`` hint is the best hint.
    """

    def __init__(
        self, message: str, command: str | None, help: tuple[str, ...] = ()
    ) -> None:
        """Record the problem, the command it belongs to and the hints.

        Args:
            message: What is incorrect.
            command: Name of the command, or None for an unknown command.
            help: Hints that correct the problem.
        """
        super().__init__(message)
        self.command = command
        self.help = help


def value_usage(exc: ValueError, command: str) -> Usage:
    """Change a value that is not valid into a usage error.

    Args:
        exc: The error; a ``Hinted`` error gives its hints.
        command: The name of the command.

    Returns:
        The usage error, with the hints of a ``Hinted`` error.
    """
    return Usage(str(exc), command, exc.help if isinstance(exc, Hinted) else ())


@dataclasses.dataclass(frozen=True)
class Invocation:
    """One validated command line.

    Attributes:
        name (str): A key of ``COMMANDS``.
        arguments (tuple[str, ...]): The positional arguments, in order.
        flags (frozenset[str]): The switches that were given.
        wants_help (bool): Whether ``--help`` was given.
        options (tuple[tuple[str, str], ...]): (flag, value) pairs of the
            flags that take a value, for example ``("--limit", "40")``, in
            the order of the command line.
        moment (int | None): The time of a ``<video>`` URL in seconds, for
            example 90 for ``&t=90s``, or None.
    """

    name: str
    arguments: tuple[str, ...] = ()
    flags: frozenset[str] = frozenset()
    wants_help: bool = False
    options: tuple[tuple[str, str], ...] = ()
    moment: int | None = None

    def option(self, flag: str) -> str | None:
        """Give the value of one flag that takes a value.

        Args:
            flag: The flag, for example ``--limit``; it occurs only once.

        Returns:
            The value, or None when the flag was not given.
        """
        return dict(self.options).get(flag)

    def values(self, flag: str) -> tuple[str, ...]:
        """Give each value of a flag that can occur more than once.

        Args:
            flag: The flag, for example ``--at``.

        Returns:
            The values in the order of the command line; empty when the flag
            was not given.
        """
        return tuple(value for key, value in self.options if key == flag)


@dataclasses.dataclass
class _Scan:
    """The arguments of one command line, sorted before the checks.

    Attributes:
        name (str): The command name.
        command (Command): The declared interface of the command.
        positionals (list[str]): The positional arguments, in order.
        flags (set[str]): The switches that were given.
        options (list[tuple[str, str]]): (flag, value) pairs of the flags
            that take a value, in order.
        pending (str | None): A flag that waits for its value.
        wants_help (bool): Whether ``--help`` was given.
        ended (bool): Whether ``--`` ended the flags.
    """

    name: str
    command: Command
    positionals: list[str] = dataclasses.field(default_factory=list)
    flags: set[str] = dataclasses.field(default_factory=set)
    options: list[tuple[str, str]] = dataclasses.field(default_factory=list)
    pending: str | None = None
    wants_help: bool = False
    ended: bool = False


def _name(rest: list[str]) -> str:
    """Remove the command name, of one or two words, from the arguments.

    Args:
        rest: CLI arguments; the name words are removed in place.

    Returns:
        The command name, or "" for the home view.

    Raises:
        Usage: An unknown command. The first word of a two-word command,
            for example ``setup``, gets the hint for the whole command.
    """
    if not rest or rest[0].startswith("-"):
        return ""
    name = rest.pop(0)
    if rest and f"{name} {rest[0]}" in COMMANDS:
        name = f"{name} {rest.pop(0)}"
    if name not in COMMANDS:
        hint = FIRST_WORDS.get(name)
        raise Usage(f"unknown command {name[:40]!r}", None, (hint,) if hint else ())
    return name


def _limit(text: str, maximum: int) -> bool:
    return text.isdigit() and 1 <= int(text) <= maximum


def _rest(command: Command) -> str | None:
    return next((item for item in command.arguments if item in REST), None)


def _value_flags(command: Command) -> list[str]:
    return [row[0].split(" ")[0] for row in command.flags if " " in row[0]]


def _take_value(scan: _Scan, item: str) -> bool:
    """Take a flag value, a flag that takes a value, an ID or ``--help``.

    Each value is kept, also the values of a flag that occurs more than once.

    Args:
        scan: The arguments so far; changed in place.
        item: The next argument.

    Returns:
        Whether the argument was taken.
    """
    key = item.partition("=")[0]
    expected = scan.command.arguments[len(scan.positionals) :]
    if scan.pending:
        scan.options.append((scan.pending, item))
        scan.pending = None
    elif key in _value_flags(scan.command):
        if "=" in item:
            scan.options.append((key, item.partition("=")[2]))
        else:
            scan.pending = key
    elif expected[:1] in ((VIDEO,), (CHANNEL,)) and VIDEO_ID.fullmatch(item):
        scan.positionals.append(item)  # an ID can start with "-"
    elif item in HELP_FLAGS:
        scan.wants_help = True
    else:
        return False
    return True


def _take_positional(scan: _Scan, item: str) -> None:
    """Take a positional argument.

    A ``<term>...`` or ``<query>...`` placeholder takes each extra argument.

    Args:
        scan: The arguments so far; changed in place.
        item: The next argument.

    Raises:
        Usage: The command takes no more positional arguments.
    """
    command = scan.command
    if len(scan.positionals) < len(command.arguments) or _rest(command):
        scan.positionals.append(item)
    else:
        raise Usage(f"unexpected argument {item[:40]!r}", scan.name)


def _take_switch(scan: _Scan, item: str) -> None:
    """Take a switch or a positional argument.

    Args:
        scan: The arguments so far; changed in place.
        item: The next argument, which ``_take_value`` did not take.

    Raises:
        Usage: A version flag with other arguments, a value for a switch, a
            switch that occurs two times, an unknown flag, or an unexpected
            argument.
    """
    key, name, command = item.partition("=")[0], scan.name, scan.command
    takes_value = _value_flags(command)
    switches = [flag for flag in command.flag_names[:-1] if flag not in takes_value]
    if key in VERSION_FLAGS:
        raise Usage(f"{key} must be used alone", name)
    if key in HELP_FLAGS or (key in switches and item not in switches):
        raise Usage(f"{key} takes no value", name)
    if item in scan.flags:
        raise Usage(f"{item} can occur only once", name)
    if item in switches:
        scan.flags.add(item)
    elif item.startswith("-"):
        label = f"youtube-axi {name}".strip()
        raise Usage(f"unknown flag {key[:40]} for `{label}`", name)
    else:
        _take_positional(scan, item)


def _check(scan: _Scan) -> None:
    """Check the values and the number of the arguments.

    Each value of ``--limit`` is checked against the range of the command.
    Each word of a ``<term>...`` or ``<query>...`` placeholder is checked.

    Args:
        scan: The arguments of the command line.

    Raises:
        Usage: A flag without its value, a flag that occurs two times and is
            not repeating, an invalid ``--limit``, an absent argument, or an
            empty ``<term>`` or ``<query>`` word.
    """
    name, command, positionals = scan.name, scan.command, scan.positionals
    if scan.pending:
        raise Usage(f"{scan.pending} needs a value", name)
    keys = [key for key, _ in scan.options if key not in command.repeating]
    repeated = next((key for key in keys if keys.count(key) > 1), None)
    if repeated:
        raise Usage(f"{repeated} can occur only once", name)
    maximum = LIMIT_MAXIMA.get(name, LIMIT_MAX)
    limits = [value for key, value in scan.options if key == "--limit"]
    if not all(_limit(value, maximum) for value in limits):
        raise Usage(f"--limit needs a whole number from 1 to {maximum}", name)
    if len(positionals) < len(command.arguments):
        raise Usage(f"{command.arguments[len(positionals)]} is required", name)
    rest = _rest(command)
    words = positionals[command.arguments.index(rest) :] if rest else []
    if rest and not all(item.strip() for item in words):
        raise Usage(f"a {rest.removesuffix('...')} cannot be empty", name)


def _channel_usage(text: str, name: str) -> Usage | None:
    """Give the usage error for a channel that is given as a ``<video>``.

    Args:
        text: The ``<video>`` argument, which names no video.
        name: The name of the command.

    Returns:
        The error with the ``channel`` hint, or None when the text names no
        channel.
    """
    try:
        channel = channel_target(text)
    except ValueError:
        return None
    hint = f"Run `youtube-axi channel {channel}` to see the channel"
    message = f"invalid <video> {text[:60]!r}: it names a channel, not a video"
    return Usage(message, name, (hint,))


def _targets(scan: _Scan) -> int | None:
    """Replace each ``<video>`` and ``<channel>`` argument with its target.

    Args:
        scan: The arguments of the command line; changed in place.

    Returns:
        The time of the ``<video>`` URL in seconds, or None.

    Raises:
        Usage: An invalid ``<video>`` or ``<channel>``. A channel that is
            given as a ``<video>`` gets the ``channel`` hint, and a
            ``Hinted`` value gets its hints.
    """
    positionals, moment = scan.positionals, None
    for index, placeholder in enumerate(scan.command.arguments):
        target = TARGETS.get(placeholder)
        if target is None:
            continue
        text = positionals[index]
        try:
            positionals[index] = target(text)
        except ValueError as exc:
            channel = _channel_usage(text, scan.name) if placeholder == VIDEO else None
            hints = exc.help if isinstance(exc, Hinted) else ()
            message = f"invalid {placeholder} {text[:60]!r}: {exc}"
            raise channel or Usage(message, scan.name, hints) from None
        if placeholder == VIDEO:
            moment = url_time(text)
    return moment


def _parse(args: list[str]) -> Invocation:
    """Find the command and validate every argument before any work.

    A ``<term>...`` placeholder takes each remaining positional argument.
    ``--`` ends the flags, unless a flag waits for its value. The arguments
    are sorted first, then checked. The options keep each value, in the
    order of the command line, and the time of a ``<video>`` URL is kept.

    Args:
        args: CLI arguments without the executable name.

    Returns:
        The validated invocation.

    Raises:
        Usage: An unknown command, an unknown flag, a flag that occurs two
            times, an unexpected or absent argument, an invalid ``<video>``
            or ``<channel>``, an empty ``<term>``, a flag without its value,
            an invalid ``--limit``, or a version flag with other arguments.
    """
    rest = list(args)
    name = _name(rest)
    scan = _Scan(name, COMMANDS[name])
    for item in rest:
        if scan.ended:
            _take_positional(scan, item)
        elif item == END_OF_FLAGS and not scan.pending:
            scan.ended = True
        elif not _take_value(scan, item):
            _take_switch(scan, item)
    if scan.wants_help:
        return Invocation(name, tuple(scan.positionals), frozenset(scan.flags), True)
    _check(scan)
    moment = _targets(scan)
    return Invocation(
        name,
        tuple(scan.positionals),
        frozenset(scan.flags),
        False,
        tuple(scan.options),
        moment,
    )
