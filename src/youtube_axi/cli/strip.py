"""The ``frames --at`` view: a strip of frames near each time, with its paths.

Each list of hints prints as one inline TOON array.

The ``frames`` line gives the window, and the real range of each strip
that the start or the end of the video cuts. The flags are validated before
any work. A time at or after the end of the video is incorrect usage that
the view finds after it gets the metadata; its hint gives the end of the
video and the last valid second. The empty states are the empty states of
``frames``. ``cli/full.py`` uses the same flag check for ``--at`` with
``--full-size``. The moments show as in ``frames``, also without captions.
"""

import math
from collections.abc import Sequence

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.frames import CUTTER_HINT, FramePorts, Frames, Row
from youtube_axi.application.strip import StripRequest, load_strips
from youtube_axi.cli.arguments import Invocation, Usage, value_usage
from youtube_axi.cli.common import cache_error
from youtube_axi.cli.frames import (
    NO_LABELS,
    empty_state,
    frames_request,
    show_moments,
)
from youtube_axi.domain.clock import clock, parse_time
from youtube_axi.domain.frames import Storyboard
from youtube_axi.domain.stream import full_hint
from youtube_axi.domain.strip import DEFAULT_WINDOW, MAX_WINDOW, Strip, strips_line


def strip_request(invocation: Invocation) -> StripRequest:
    """Validate the flags of ``frames --at`` before any work.

    ``cli/full.py`` uses this check for ``--at`` with ``--full-size``.

    Args:
        invocation: The validated command line, with one or more ``--at``.

    Returns:
        The times without duplicates, the window, ``--max`` and the sheet
        flag.

    Raises:
        Usage: An invalid ``--at`` or ``--window``, or an invalid flag of
            ``frames``.
    """
    name = invocation.name
    _, limit, sheet = frames_request(invocation)
    times = []
    for text in invocation.values("--at"):
        try:
            times.append(parse_time(text))
        except ValueError as exc:
            raise Usage(f"invalid --at {text[:20]!r}: {exc}", name) from None
    window = invocation.option("--window")
    if window is not None and not (window.isdigit() and 1 <= int(window) <= MAX_WINDOW):
        raise Usage(f"--window needs a whole number from 1 to {MAX_WINDOW}", name)
    return StripRequest(
        tuple(dict.fromkeys(times)),
        int(window) if window else DEFAULT_WINDOW,
        limit,
        sheet,
    )


def strip_hints(
    video_id: str,
    board: Storyboard,
    first: Strip,
    rows: Sequence[Row],
    duration: float | None,
    unread: bool = False,
) -> list[str]:
    """Give the hint to the text of the first strip.

    ``cli/full.py`` gives this hint too.

    Args:
        video_id: The video ID.
        board: The storyboard format.
        first: The strip of the first ``--at`` time.
        rows: The moment rows of all strips.
        duration: The duration of the video.
        unread: Whether the caption track is not read yet; the hint then
            reads it.

    Returns:
        The ``transcript`` hint from the first frame to the end of the last
        frame of the first strip; none without captions.
    """
    if not unread and all(text == "-" for _, _, text in rows):
        return []
    moments = first.moments
    end = math.ceil(moments[-1] + 1 / board.fps)
    flags = f"--from {clock(moments[0])}"
    if not duration or end < duration:
        flags += f" --to {clock(end)}"
    return [
        f"Run `youtube-axi transcript {video_id} {flags}` to read the text of the strip"
    ]


def show(invocation: Invocation, ports: FramePorts) -> int:
    """Write the strip of each ``--at`` time and print the paths.

    Its hints print as one inline TOON array. No caption request occurs:
    the text of the frames comes from a cached caption track.

    The ``frames`` line gives the real range of a strip that the start or
    the end of the video cuts, and ``source`` says that a frame shows a
    moment in its interval. Captions that the command did not read give
    the ``captions`` line and moments without text. The hints are the ``transcript`` hint and the
    full-size hint of the first strip, and the ``doctor`` hint when the
    frames have no labels. An empty state gives the full-size hint for the
    first time.

    Args:
        invocation: The validated command line; the argument is a video ID.
        ports: The downloader, the cache and the frame cutter.

    Returns:
        0. An empty state is a success.

    Raises:
        Usage: An invalid flag value, or a time at or after the end, with
            the hint that gives the end.
        Failure: The data cannot be got, the cache cannot be written, or the
            frame cutter failed.
    """
    request = strip_request(invocation)
    video_id = invocation.arguments[0]
    try:
        strips = load_strips(video_id, request, ports)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    except ValueError as exc:
        raise value_usage(exc, invocation.name) from None
    if strips.board is None or not strips.strips:
        empty = Frames(strips.board, None, (), None, strips.stream)
        return empty_state(video_id, empty, request.times[0])
    field("frames", strips_line([s for s, _ in strips.strips], request.window))
    field("source", strips.board.describe_frames())
    files = [f for _, images in strips.strips for f in images.files]
    table(
        "files",
        ("path", "covers", "bytes"),
        [(f.path, f.covers, f.bytes) for f in files],
    )
    show_moments(strips.rows, strips.captions)
    first = strips.strips[0][0]
    hints = strip_hints(
        video_id, strips.board, first, strips.rows, strips.duration, strips.unread
    )
    full = full_hint(strips.stream, video_id, request.times[0])
    hints.extend([full] if full else [])
    if not all(images.labelled for _, images in strips.strips):
        field("note", NO_LABELS)
        hints.append(CUTTER_HINT)
    if hints:
        values("help", hints)
    return 0
