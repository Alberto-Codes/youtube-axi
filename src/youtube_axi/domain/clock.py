"""Time values: the ``m:ss`` clock of the output and the ``<time>`` parser."""

import re

TIME = re.compile(r"(\d+)|(\d+):([0-5]\d)|(\d+):([0-5]\d):([0-5]\d)")
SECONDS_PER_HOUR = 3600
SECONDS_PER_MINUTE = 60


def clock(seconds: float | None) -> str:
    """Write a time as ``m:ss`` or ``h:mm:ss``.

    Each command writes its times with this one rule.

    Args:
        seconds: The time, or None.

    Returns:
        The clock value, or ``unknown``.
    """
    if seconds is None:
        return "unknown"
    total = int(seconds)
    hours, rest = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def parse_time(text: str) -> int:
    """Read a ``<time>`` value of the ``transcript`` range flags.

    Args:
        text: Seconds (``272``), ``m:ss`` (``4:32``) or ``h:mm:ss``
            (``1:04:32``).

    Returns:
        The time in seconds.

    Raises:
        ValueError: The text is not one of the three forms.
    """
    match = TIME.fullmatch(text)
    if not match:
        raise ValueError("use seconds, m:ss or h:mm:ss")
    numbers = [int(part) for part in match.groups() if part is not None]
    seconds = 0
    for number in numbers:
        seconds = seconds * SECONDS_PER_MINUTE + number
    return seconds
