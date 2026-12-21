"""The state of a live stream or a premiere, from ``live_status``.

``live_state`` names the state of a video that is live now, has not
started, or ended a short time ago and is not processed (``post_live``).
``video`` shows its ``live`` field and gives each signal the cause; the
other commands stop with ``live_failure``. A stream that has not started
gives its start time from ``release_timestamp`` in UTC, when the metadata
has it. No command reads the stream of a live video.
"""

import dataclasses
import datetime

from youtube_axi.domain.failures import AFTER_END_HINT, NOT_STARTED_MESSAGE, Failure

LIVE_NOW_HINT = (
    "No command of youtube-axi reads the captions, the frames or the comments "
    "of a video while it is live"
)
LATER_HINT = "Run the same command again later, after YouTube processes the stream"
NOT_STARTED = "the video has not started"
ENDED = "ended a short time ago"
UNPROCESSED = "has not processed it"


@dataclasses.dataclass(frozen=True)
class LiveState:
    """The state of a video that is live, not started, or not processed.

    Attributes:
        field (str): The value of the ``live`` field of ``video``.
        cause (str): The cause of each signal that the command does not read.
        message (str): The error of the commands that cannot read the video.
        hint (str): The plain statement or the action for the state.
    """

    field: str
    cause: str
    message: str
    hint: str


def start_time(info: dict) -> str | None:
    """Give the start time of a stream that has not started, in UTC.

    Args:
        info: The metadata of the video.

    Returns:
        For example ``2026-11-20 18:00 UTC``, or None when the metadata has
        no ``release_timestamp`` number.
    """
    value = info.get("release_timestamp")
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    start = datetime.datetime.fromtimestamp(value, datetime.UTC)
    return start.strftime("%Y-%m-%d %H:%M UTC")


def live_state(info: dict) -> LiveState | None:
    """Name the live state of a video.

    Args:
        info: The metadata of the video.

    Returns:
        The state for ``is_live``, ``is_upcoming`` and ``post_live``; None for
        each other ``live_status``.
    """
    status = info.get("live_status")
    if status == "is_live":
        return LiveState(
            "now", "the video is live now", "this video is live now", LIVE_NOW_HINT
        )
    if status == "is_upcoming":
        start = start_time(info)
        if start is None:
            field = "not started; the start time is not known"
            message = f"{NOT_STARTED_MESSAGE}, and the start time is not known"
        else:
            field = f"not started; it starts at {start}"
            message = f"{NOT_STARTED_MESSAGE}; it starts at {start}"
        return LiveState(field, NOT_STARTED, message, AFTER_END_HINT)
    if status == "post_live":
        return LiveState(
            "ended a short time ago; YouTube has not processed the stream",
            f"the live stream {ENDED} and YouTube {UNPROCESSED}",
            f"this live stream {ENDED}, and YouTube {UNPROCESSED}",
            LATER_HINT,
        )
    return None


def live_failure(video_id: str, state: LiveState) -> Failure:
    """Give the error of a command that cannot read a live video.

    Args:
        video_id: The video ID.
        state: The live state of the video.

    Returns:
        The failure that names the state, with the hint of the state and the
        ``video`` hint, which shows the metadata.
    """
    video = (
        f"Run `youtube-axi video {video_id}` to see the title, the channel and "
        "the description"
    )
    return Failure(state.message, (state.hint, video))
