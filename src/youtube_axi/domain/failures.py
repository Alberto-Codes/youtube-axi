"""The error with exit code 1, and the translation of downloader messages.

All commands use the one table ``DOWNLOADER_FAILURES``. Each row has its own
hints: none that names a command for a video that no command can get
(``NO_FIX_HINT``), the same command later for a request limit that is not a
refused caption request (``WAIT_HINT``, without a time, because YouTube
gives none), the end
of a stream that has not started (``AFTER_END_HINT``, and the relative start
time of the YouTube message from ``not_started``), the
``doctor`` action when the network or the answer of YouTube is the question
(``DOCTOR_HINT``), and ``doctor --offline`` as the action when the downloader
cannot start (``START_HINT``). A network failure also gets ``SANDBOX_HINT``.
Data that is not valid gets ``INVALID_HINTS``, and an unexpected error gets
``unexpected_failure``. ``is_limit`` finds the request limit, for the
record of caption requests. ``Hinted`` is a value that is not valid, with the
hints that correct it; the CLI reports it as incorrect usage.
"""

import re

DOCTOR_HINT = (
    "Run `youtube-axi doctor` to examine the programs and the request to YouTube"
)
OFFLINE_DOCTOR_HINT = (
    "Run `youtube-axi doctor --offline` if you think that this result is incorrect"
)
START_HINT = (
    "Run `youtube-axi doctor --offline` to see which program to install or update"
)
NO_FIX_HINT = "No command of youtube-axi can get this video; use another video"
# YouTube gives no end time for a limit, so the hint gives none.
WAIT_HINT = "Run the same command again later; YouTube gives no end time for the limit"
AFTER_END_HINT = "Run the same command again after the stream ends"
NETWORK_MESSAGE = "cannot reach YouTube"
START_MESSAGE = "cannot start the video downloader"
LIMIT_MESSAGE = (
    "YouTube refused a request from this host because of too many requests, "
    "and gave no end time"
)
NOT_STARTED_MESSAGE = "this video has not started"
BOT_MESSAGE = "YouTube asks for a sign-in to confirm that this is not a bot"
# The relative start time in a YouTube message about a video that has not
# started, for example "This live event will begin in 3 hours." or
# "Premieres in 2 days". Only these words go to the output.
START_IN = re.compile(
    r"\bin (a few moments|an? (?:minute|hour|day|week)"
    r"|\d{1,4} (?:seconds?|minutes?|hours?|days?|weeks?))\b",
    re.IGNORECASE,
)
SANDBOX_HINT = (
    "If this session is in a sandbox, permit network access for `youtube-axi`; "
    "a sandbox without network access is a possible cause"
)

INVALID_HINTS = (
    "Run the same command again later; it requests the data again",
    OFFLINE_DOCTOR_HINT,
)
CLEAR_HINT = (
    "Run `youtube-axi cache clear` to remove the cached data, then run the "
    "same command again"
)
UNEXPECTED_HINTS = (CLEAR_HINT, OFFLINE_DOCTOR_HINT)


class Hinted(ValueError):
    """A value that is not valid, with the hints that correct it.

    Attributes:
        help (tuple[str, ...]): Hints that name commands that operate.
    """

    def __init__(self, message: str, help: tuple[str, ...]) -> None:
        """Record the problem and the hints.

        Args:
            message: What is incorrect.
            help: Hints that name commands that operate.
        """
        super().__init__(message)
        self.help = help


class Failure(Exception):
    """A command cannot complete; the CLI reports it with exit code 1.

    Attributes:
        help (tuple[str, ...]): Hints that name commands that can resolve the
            failure.
    """

    def __init__(self, message: str, help: tuple[str, ...] = ()) -> None:
        """Record the cause and the hints.

        Args:
            message: The cause, in terms of the video or the command.
            help: Hints that name commands that operate.
        """
        super().__init__(message)
        self.help = help


NO_FIX = (NO_FIX_HINT,)
DOCTOR = (DOCTOR_HINT,)
WAIT = (WAIT_HINT,)
NETWORK = (NETWORK_MESSAGE, (SANDBOX_HINT, DOCTOR_HINT))
LIMIT = (LIMIT_MESSAGE, WAIT)
# (substring of the downloader message, (message about the video, hints));
# the first match wins.
DOWNLOADER_FAILURES = (
    ("private video", ("this video is private", NO_FIX)),
    ("has been removed", ("this video was removed by YouTube", NO_FIX)),
    ("claimed content", ("this video is blocked by a copyright claim", NO_FIX)),
    ("copyright", ("this video is blocked by a copyright claim", NO_FIX)),
    (
        "confirm your age",
        ("this video is restricted by age and needs sign-in", NO_FIX),
    ),
    ("age-restricted", ("this video is restricted by age and needs sign-in", NO_FIX)),
    ("members-only", ("this video is only for channel members", NO_FIX)),
    ("join this channel", ("this video is only for channel members", NO_FIX)),
    ("in your country", ("this video is not available in this region", NO_FIX)),
    ("live event", (NOT_STARTED_MESSAGE, (AFTER_END_HINT,))),
    ("premiere", (NOT_STARTED_MESSAGE, (AFTER_END_HINT,))),
    ("not a bot", (BOT_MESSAGE, DOCTOR)),
    ("sign in", (BOT_MESSAGE, DOCTOR)),
    ("rate-limited", LIMIT),
    ("http error 429", LIMIT),
    ("too many requests", LIMIT),
    ("try again later", LIMIT),
    ("network failure", NETWORK),
    ("unable to download", NETWORK),
    ("transporterror", NETWORK),
    ("timed out", NETWORK),
    ("name resolution", NETWORK),
    ("connection", NETWORK),
    ("unavailable", ("this video is unavailable", NO_FIX)),
    ("downloader not found", (START_MESSAGE, (START_HINT,))),
)
OTHER = ("cannot get the data of this video", DOCTOR)


def not_started(text: str) -> str:
    """Give the error of a video that has not started, with its relative time.

    The time is true only when the command runs, so the message says when
    YouTube gave it. The command does not change it into a clock time,
    because YouTube rounds it, for example to whole hours or days.

    Args:
        text: The downloader message about the video.

    Returns:
        For example ``this video has not started; when the command ran,
        YouTube said that it starts in 3 hours``, or ``NOT_STARTED_MESSAGE``
        when the message has no relative time.
    """
    match = START_IN.search(text)
    if match is None:
        return NOT_STARTED_MESSAGE
    said = "when the command ran, YouTube said that it starts in"
    return f"{NOT_STARTED_MESSAGE}; {said} {match.group(1).lower()}"


def downloader_failure(text: str) -> Failure:
    """Translate a downloader message into an error about the video.

    All commands use this one table. The first marker in the message wins,
    and the row gives the hints: none that names a command for a video that
    no command can get, the wait for a request limit, the sandbox hint and
    the ``doctor`` hint for a network failure, and the offline ``doctor``
    hint for a downloader that cannot start. A video that has not started
    also gets the relative start time of the YouTube message.

    Args:
        text: The error message of the downloader or of the request.

    Returns:
        The failure, with the hints of its row.
    """
    lowered = text.lower()
    message, hints = next(
        (row for marker, row in DOWNLOADER_FAILURES if marker in lowered), OTHER
    )
    if message == NOT_STARTED_MESSAGE:
        message = not_started(text)
    return Failure(message, hints)


def is_limit(text: str) -> bool:
    """Tell whether a downloader message is a request limit (HTTP 429).

    Args:
        text: The error message of the downloader or of the request.

    Returns:
        True when the row of ``downloader_failure`` is the request limit.
    """
    return str(downloader_failure(text)) == LIMIT_MESSAGE


def unexpected_failure(exc: Exception) -> Failure:
    """Change an error that no command expects into a failure.

    The message gives only the type of the error. The text of the error can
    contain a path or a URL, so it does not show.

    Args:
        exc: The unexpected error.

    Returns:
        The failure, with the ``cache clear`` hint and the offline ``doctor``
        hint.
    """
    name = type(exc).__name__
    return Failure(
        f"an unexpected error stopped the command ({name})", UNEXPECTED_HINTS
    )
