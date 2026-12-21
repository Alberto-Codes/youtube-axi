"""The rules of ``frames --at``: a strip of storyboard frames near one time.

A strip has the frame that shows the time and each frame that starts a
maximum of ``window`` seconds before or after the start of that frame. Thus
the number of frames follows the interval of the storyboard. ``--max`` keeps
the frame that shows the time and then the frames with the start nearest to
the time. When the start or the end of the video cuts the window, the
``frames`` line gives the real range. The moments are whole seconds that
``locate`` maps back to the same frames, so that the sheet builder of
``frames`` cuts them. ``check_at`` gives a time at or after the end the
hint with the last valid second.
"""

import dataclasses
import math

from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import Hinted
from youtube_axi.domain.frames import (
    DEFAULT_MAX,
    SHEET_LIMIT,
    Storyboard,
    covers,
    sheet_bytes,
)

DEFAULT_WINDOW = 10
MAX_WINDOW = 60
# Rounds away the float error of ``index / fps`` before the ceiling.
DIGITS = 6


@dataclasses.dataclass(frozen=True)
class Strip:
    """The frames near one time.

    Attributes:
        at (int): The requested time in seconds.
        moments (tuple[int, ...]): The start of each frame, rounded up to a
            whole second, in time order.
        total (int): The frames in the window before ``--max``.
        edges (tuple[str, ...]): ``start`` and ``end`` when the start or the
            end of the video cuts the window; empty for a full window.
    """

    at: int
    moments: tuple[int, ...]
    total: int
    edges: tuple[str, ...] = ()

    @property
    def summary(self) -> str:
        """The part of the ``frames`` line for this time.

        Returns:
            For example ``5 at 2:34``, or ``12 of 21 at 1:00`` when
            ``--max`` cut the strip.
        """
        count = len(self.moments)
        shown = f"{count} of {self.total}" if count < self.total else str(count)
        return f"{shown} at {clock(self.at)}"

    @property
    def cut(self) -> str | None:
        """The real range of a strip that the video cuts.

        Returns:
            For example ``the end of the video cuts 11:15 to 11:00-11:15``,
            or None for a full window.
        """
        if not self.edges:
            return None
        verb = "cut" if len(self.edges) > 1 else "cuts"
        return (
            f"the {' and the '.join(self.edges)} of the video {verb} "
            f"{clock(self.at)} to {covers(self.moments)}"
        )


def strips_line(strips: list[Strip], window: int) -> str:
    """Give the ``frames`` line of ``frames --at``.

    Args:
        strips: The strip of each time, in the order of the flags.
        window: The seconds before and after each time.

    Returns:
        For example ``5 at 2:34 (10 s before and after each time)``, with
        the real range of each strip that the video cuts after ``;``.
    """
    summary = " and ".join(strip.summary for strip in strips)
    notes = [f"{window} s before and after each time"]
    notes += [strip.cut for strip in strips if strip.cut]
    return f"{summary} ({'; '.join(notes)})"


def _start(board: Storyboard, index: int) -> int:
    # The first whole second that ``locate`` maps to this frame.
    return math.ceil(round(index / board.fps, DIGITS))


def strip_moments(board: Storyboard, at: int, window: int, limit: int) -> Strip:
    """Select the frames near one time.

    Args:
        board: The storyboard format.
        at: The time in seconds.
        window: The seconds before and after the frame at the time.
        limit: The maximum number of frames, ``--max``.

    Returns:
        The strip. The frame that shows the time comes first, then the
        frames with the start nearest to the time; at the same distance,
        the earlier frame comes first.
    """
    last = board.frames - 1
    center = min(max(int(at * board.fps), 0), last)
    side = int(round(window * board.fps, DIGITS))
    indexes = range(max(center - side, 0), min(center + side, last) + 1)
    nearest = sorted(
        indexes,
        key=lambda index: (index != center, abs(index / board.fps - at), index),
    )[:limit]
    moments = sorted({_start(board, index) for index in nearest})
    edges = []
    if center - side < 0:
        edges.append("start")
    if center + side > last:
        edges.append("end")
    return Strip(at, tuple(moments), len(indexes), tuple(edges))


def check_at(info: dict, at: int, video_id: str, suffix: str = "") -> None:
    """Check that an ``--at`` time is in the video.

    Args:
        info: The metadata of the video.
        at: The time in seconds.
        video_id: The video ID, for the hint.
        suffix: The flags that the hint command keeps, for example
            `` --full-size``.

    Raises:
        Hinted: The time is at or after the end of the video. The hint gives
            the end and a command with the last valid second.
    """
    duration = info.get("duration")
    if duration and at >= duration:
        last = clock(max(int(duration) - 1, 0))
        command = f"youtube-axi frames {video_id} --at {last}{suffix}"
        hint = (
            f"The video ends at {clock(duration)}; give --at a time before the "
            f"end, for example `{command}`"
        )
        raise Hinted(
            f"--at {clock(at)} is not before the end of the video ({clock(duration)})",
            (hint,),
        )


def strip_hint(board: Storyboard | None, video_id: str, seconds: float) -> str | None:
    """Give the ``frames --at`` hint for one time, without a download.

    The frame count is the count of the strip with the default window and
    ``--max``. The cost is the estimate of ``sheet_bytes``.

    Args:
        board: The storyboard format of the video, or None.
        video_id: The video ID.
        seconds: The time.

    Returns:
        The hint, or None without a storyboard that shows a layout.
    """
    if board is None or board.too_small:
        return None
    time = clock(seconds)
    count = len(strip_moments(board, int(seconds), DEFAULT_WINDOW, DEFAULT_MAX).moments)
    files = math.ceil(count / SHEET_LIMIT)
    size = sheet_bytes(count, board.width, board.height)
    sheets = "contact sheet" if files == 1 else "contact sheets"
    return (
        f"If you can read images, run `youtube-axi frames {video_id} --at {time}` "
        f"to see {count} frames of {board.size} near {time} on {files} {sheets}, "
        f"about {size} bytes"
    )
