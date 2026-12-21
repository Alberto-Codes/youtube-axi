"""The ``frames --full-size`` view: full-size frames of the stream, with paths.

Each list of hints prints as one inline TOON array.

The flags are the flags of ``frames`` and ``frames --at``, validated before
any work; ``--window`` does not apply. Each ``--at`` gives one frame at that
exact time. The method is ``auto`` without ``--by``, as for ``frames``. A
video without a usable stream format is an empty state, and a
stream that refuses the cuts two times is an error. Their hints go to the
storyboard frames of the same moments. An ``--at`` time at or after the
end is incorrect usage with the hint of the last valid second. No line
of this view contains a stream URL. The moments show as in ``frames``,
also without captions.
"""

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.frames import FramePorts, Frames
from youtube_axi.application.full import Full, FullRequest, load_full
from youtube_axi.cli.arguments import Invocation, Usage, value_usage
from youtube_axi.cli.common import cache_error
from youtube_axi.cli.frames import (
    empty_state,
    frames_request,
    method_hints,
    show_moments,
    show_selection,
)
from youtube_axi.cli.strip import strip_request
from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import Failure

TEXT_WINDOW = 10
REFUSED = (
    "cannot cut a frame from the video stream: the stream refused the request "
    "two times; try again later"
)


def _request(invocation: Invocation) -> FullRequest:
    """Validate the flags before any work.

    Args:
        invocation: The validated command line, with ``--full-size``.

    Returns:
        The method or the ``--at`` times, and ``--max``.

    Raises:
        Usage: ``--window``, or an invalid flag of ``frames`` or of
            ``frames --at``.
    """
    if invocation.option("--window") is not None:
        raise Usage(
            "--full-size cuts one frame at each --at time; to see more, give "
            "more --at times",
            invocation.name,
        )
    method, limit, _ = frames_request(invocation)
    if not invocation.values("--at"):
        return FullRequest(method, (), limit)
    return FullRequest(None, strip_request(invocation).times, limit)


def _storyboard_hint(video_id: str, request: FullRequest, result: Full) -> str:
    """Give the hint to the storyboard frames of the same moments.

    Args:
        video_id: The video ID.
        request: The validated flags.
        result: The result without frames.

    Returns:
        The same command without ``--full-size``, or the ``video`` hint
        without a usable storyboard.
    """
    if result.usable_board is None:
        return (
            f"Run `youtube-axi video {video_id}` to see the metadata and the "
            "signals of the video"
        )
    if request.times:
        time = clock(request.times[0])
        return (
            f"Run `youtube-axi frames {video_id} --at {time}` to see the "
            f"storyboard frames near {time}"
        )
    method = result.selection.method if result.selection else "interval"
    return (
        f"Run `youtube-axi frames {video_id} --by {method} --max {request.limit}` "
        "to see the storyboard frames of the same moments"
    )


def _summary(request: FullRequest) -> str:
    # The frames line of --at: each time.
    times = " and ".join(clock(at) for at in request.times)
    return f"{len(request.times)} at {times} (one frame at each time)"


def _hints(video_id: str, request: FullRequest, result: Full) -> list[str]:
    """Give the hints of the full-size output.

    Args:
        video_id: The video ID.
        request: The validated flags.
        result: The result with frames.

    Returns:
        With ``--at``, the ``transcript`` range of 10 seconds from the first
        time, for a video with captions, also when no command read them.
        With ``--by``, the hints of the method for a video with a usable
        storyboard.
    """
    if not request.times:
        board = result.usable_board
        if board is None:
            return []
        return method_hints(
            video_id,
            Frames(board, result.selection, result.rows, None, unread=result.unread),
        )
    if not result.unread and all(text == "-" for _, _, text in result.rows):
        return []
    first = request.times[0]
    flags = f"--from {clock(first)}"
    end = first + TEXT_WINDOW
    if not result.duration or end < result.duration:
        flags += f" --to {clock(end)}"
    hint = (
        f"Run `youtube-axi transcript {video_id} {flags}` to read the text after "
        "the first time"
    )
    return [hint]


def show(invocation: Invocation, ports: FramePorts) -> int:
    """Cut the full-size frames of the selected moments and print their paths.

    Its hints print as one inline TOON array.

    With a method, the ``frames`` line and the ``skipped`` table of ``auto``
    are the lines of ``frames``. An empty method gives the hint of a method
    with data, with ``--full-size``. Captions that the command did not read
    give the ``captions`` line and moments without text.

    Args:
        invocation: The validated command line; the argument is a video ID.
        ports: The downloader, the cache, the frame cutter and the clock.

    Returns:
        0. An empty state is a success.

    Raises:
        Usage: An invalid flag value, or an ``--at`` time at or after the
            end of the video, with the hint that gives the end.
        Failure: The data cannot be got, the cache cannot be written, the
            frame cutter failed, or the stream refused the cuts two times.
    """
    request = _request(invocation)
    video_id = invocation.arguments[0]
    try:
        result = load_full(video_id, request, ports)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    except ValueError as exc:
        raise value_usage(exc, invocation.name) from None
    if result.refused:
        raise Failure(REFUSED, (_storyboard_hint(video_id, request, result),))
    if result.absence is not None:
        field("frames", f"0 full-size ({result.absence})")
        values("help", [_storyboard_hint(video_id, request, result)])
        return 0
    if result.images is None:
        empty = Frames(result.board, result.selection, (), None)
        return empty_state(video_id, empty, full=True)
    if result.selection is not None:
        show_selection(result.selection)
    else:
        field("frames", _summary(request))
    field("source", result.images.stream.describe())
    table(
        "files",
        ("path", "covers", "bytes"),
        [(f.path, f.covers, f.bytes) for f in result.images.files],
    )
    field("downloaded", result.images.downloaded)
    show_moments(result.rows, result.captions)
    hints = _hints(video_id, request, result)
    if hints:
        values("help", hints)
    return 0
