"""The ``frames`` view: contact sheets of storyboard frames, with their paths.

Each list of hints prints as one inline TOON array.

The flags are validated before any work. An absent storyboard, a storyboard
that is too small and a method without moments are empty states; the hint of
a method without moments names the first method that has data. ``auto``
adds the ``skipped`` table after the ``frames`` line. ``--at``
has its own view in ``cli/strip.py``, with the same empty states, and
``--full-size`` has its view in ``cli/full.py``. The three views show the
moments with ``show_moments``: captions that the command did not read give
the ``captions`` line one time, and moments without a ``text`` column.
"""

from collections.abc import Sequence

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.frames import (
    CUTTER_HINT,
    FramePorts,
    Frames,
    Row,
    load_frames,
)
from youtube_axi.cli.arguments import Invocation, Usage
from youtube_axi.cli.common import cache_error
from youtube_axi.domain.auto import METHODS, NOT_CACHED, WHERE
from youtube_axi.domain.frames import DEFAULT_MAX, MAX_FRAMES, SHEET_LIMIT, Selection
from youtube_axi.domain.stream import FULL_MAX, full_hint
from youtube_axi.domain.strip import strip_hint

NO_STORYBOARD = "0 (YouTube made no seek-bar images for this video)"
NO_LABELS = (
    "the frames have no time labels; the moments table gives their times in order"
)


def frames_request(invocation: Invocation) -> tuple[str | None, int, bool]:
    """Validate the flags of ``frames`` before any work.

    ``--at`` uses the ``--max`` and the sheet flags of this check too. With
    ``--full-size``, the default ``--max`` is ``FULL_MAX``.

    Args:
        invocation: The validated command line.

    Returns:
        (``--by`` or None, ``--max``, whether to make sheets).

    Raises:
        Usage: An unknown method, ``--by`` with ``--at``, ``--window``
            without ``--at``, an invalid ``--max``, both sheet flags, or
            ``--sheet`` with ``--full-size``.
    """
    name = invocation.name
    method = invocation.option("--by")
    given = {key for key, _ in invocation.options}
    if method is not None and "--at" in given:
        raise Usage("use --at or --by, not both", name)
    if "--window" in given and "--at" not in given:
        raise Usage("--window needs --at", name)
    if method is not None and method not in METHODS:
        raise Usage(f"--by needs one of: {', '.join(METHODS)}", name)
    text = invocation.option("--max")
    if text is not None and not (text.isdigit() and 1 <= int(text) <= MAX_FRAMES):
        raise Usage(f"--max needs a whole number from 1 to {MAX_FRAMES}", name)
    if {"--sheet", "--no-sheet"} <= invocation.flags:
        raise Usage("use --sheet or --no-sheet, not both", name)
    full = "--full-size" in invocation.flags
    if full and "--sheet" in invocation.flags:
        raise Usage(
            "--full-size writes one file for each frame; do not use --sheet", name
        )
    default = FULL_MAX if full else DEFAULT_MAX
    limit = int(text) if text is not None else default
    return method, limit, "--no-sheet" not in invocation.flags


def show_selection(selection: Selection) -> None:
    """Show the ``frames`` line, and the ``skipped`` table of ``auto``.

    Args:
        selection: The selection with moments.
    """
    field("frames", selection.summary)
    if selection.skipped:
        table("skipped", ("method", "reason"), list(selection.skipped))


def show_moments(rows: Sequence[Row], captions: str | None) -> None:
    """Show the ``moments`` table, without ``text`` when no track was read.

    ``frames --at`` and ``--full-size`` show their moments with this view
    too. Captions that the command did not read give the ``captions`` line
    one time, so that ``-`` stays the text of a moment without speech.

    Args:
        rows: (time, chapter, text) of each moment.
        captions: The state of the captions that the command did not read,
            or None when it read a track.
    """
    if captions is None:
        table("moments", ("time", "chapter", "text"), list(rows))
        return
    field("captions", captions)
    table(
        "moments", ("time", "chapter"), [(time, chapter) for time, chapter, _ in rows]
    )


def _comment_hint(video_id: str, selection: Selection | None) -> list[str]:
    # auto makes no comment request; this hint makes it.
    if selection is None or ("comments", NOT_CACHED) not in selection.skipped:
        return []
    hint = (
        f"Run `youtube-axi frames {video_id} --by comments` to get the top 100 "
        "comments and see the moments that they cite"
    )
    return [hint]


def method_hints(video_id: str, frames: Frames) -> list[str]:
    """Give the hints to the other methods and to the text of the moments.

    The ``transcript`` hints occur when a moment has text, or when the caption
    track is unread: ``transcript`` then requests it.
    ``cli/full.py`` gives these hints too. When ``auto`` did not use the
    comments because the cache has none, the first hint is ``--by
    comments``. After ``interval``, the next hint is ``scenes``.

    Args:
        video_id: The video ID.
        frames: The result, with a selection that has moments.

    Returns:
        The hints.
    """
    selection, rows = frames.selection, frames.rows
    spoken = frames.unread or any(text != "-" for _, _, text in rows)
    hints = _comment_hint(video_id, selection)
    if selection and selection.method == "chapters":
        hints.append(
            f"Run `youtube-axi frames {video_id} --by interval --max {SHEET_LIMIT}` "
            f"to see {SHEET_LIMIT} frames at equal intervals"
        )
        if spoken:
            hints.append(
                f"Run `youtube-axi transcript {video_id} --chapter 1` to read the "
                "text of a chapter"
            )
        return hints
    if selection and selection.method == "interval":
        hints.append(
            f"Run `youtube-axi frames {video_id} --by scenes` to see the moments "
            "where the picture changes"
        )
    if any(chapter != "-" for _, chapter, _ in rows):
        hints.append(
            f"Run `youtube-axi frames {video_id} --by chapters` to see one frame "
            "for each chapter"
        )
    first, last = rows[0][0], rows[-1][0]
    if spoken and first != last:
        hints.append(
            f"Run `youtube-axi transcript {video_id} --from {first} --to {last}` "
            "to read the text between the first and the last frame"
        )
    return hints


def _alternative_hint(video_id: str, selection: Selection, full: bool) -> str:
    # The first method with data, after the method that has no moment.
    method = selection.alternative or "interval"
    if full:
        return (
            f"Run `youtube-axi frames {video_id} --by {method} --full-size` to cut "
            f"full-size frames {WHERE[method]}"
        )
    return f"Run `youtube-axi frames {video_id} --by {method}` to see frames {WHERE[method]}"


def empty_state(
    video_id: str, frames: Frames, at: int | None = None, full: bool = False
) -> int:
    """Show an empty state: no storyboard, a small one, or no moment.

    Its hints print as one inline TOON array.

    ``--at`` and ``--full-size`` show their empty states with this view too.
    The hint of a method without moments names the first method that has
    data, with ``--full-size`` for full-size frames. Without a usable
    storyboard, the full-size hint follows when the stream is usable: the
    frames of ``auto`` with the default ``--max`` of ``--full-size``, or one
    frame at the first ``--at`` time.

    Args:
        video_id: The video ID.
        frames: The result without files.
        at: The first ``--at`` time, or None without ``--at``.
        full: Whether the request is for full-size frames.

    Returns:
        0.
    """
    board, selection = frames.board, frames.selection
    if board is None:
        field("frames", NO_STORYBOARD)
    elif selection is None:
        field(
            "frames",
            f"0 (the storyboard frames are {board.size}, too small to show a layout)",
        )
    else:
        field("frames", selection.summary)
    if board is not None:
        field("source", board.describe())
    if selection is not None:
        hint = _alternative_hint(video_id, selection, full)
    else:
        hint = (
            f"Run `youtube-axi video {video_id}` to see the metadata and the "
            "signals of the video"
        )
    if selection is not None:
        stream = None
    elif at is None:
        stream = frames.full
    else:
        stream = full_hint(frames.stream, video_id, at)
    values("help", [hint, stream] if stream else [hint])
    return 0


def show(invocation: Invocation, ports: FramePorts) -> int:
    """Write the image files of the selected moments and print their paths.

    Its hints print as one inline TOON array. No caption request occurs:
    the text of the moments comes from a cached caption track.

    The ``frames`` line and the ``skipped`` table of ``auto`` come first.
    ``source`` says that a frame shows a moment in its interval. Captions
    that the command did not read give the ``captions`` line and moments
    without text. The hints
    are the hints of the method, the ``--at`` hint and the full-size hint
    for the first moment, and the ``doctor`` hint when the frames have no
    labels.

    Args:
        invocation: The validated command line; the argument is a video ID.
        ports: The downloader, the cache and the frame cutter.

    Returns:
        0. An empty state is a success.

    Raises:
        Usage: An invalid flag value.
        Failure: The data cannot be got, the cache cannot be written, or the
            frame cutter failed.
    """
    request = frames_request(invocation)
    video_id = invocation.arguments[0]
    try:
        frames = load_frames(video_id, request, ports)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    if frames.images is None or frames.selection is None or frames.board is None:
        return empty_state(video_id, frames)
    show_selection(frames.selection)
    field("source", frames.board.describe_frames())
    table(
        "files",
        ("path", "covers", "bytes"),
        [(f.path, f.covers, f.bytes) for f in frames.images.files],
    )
    show_moments(frames.rows, frames.captions)
    hints = method_hints(video_id, frames)
    first = frames.selection.moments[0]
    at = strip_hint(frames.board, video_id, first)
    full = full_hint(frames.stream, video_id, first)
    hints.extend(hint for hint in (at, full) if hint)
    if not frames.images.labelled:
        field("note", NO_LABELS)
        hints.append(CUTTER_HINT)
    values("help", hints)
    return 0
