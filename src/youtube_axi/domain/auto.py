"""The selection order of ``frames --by auto``, and the image hints.

``auto`` uses the first method of ``ORDER`` that has data, and keeps the
reason that it did not use each earlier method. A method asked for by name
without data has no moment, and its ``alternative`` is the first other
method that has data. ``docs/reference/signals.md`` gives the order. The
rules have no input or output: the use case gives the cached comments and a
function that compares the storyboard frames for ``scenes``.

The image hint of ``video`` names the storyboard frames of ``auto``. Without
a storyboard that shows a layout, ``full_image_hint`` names the full-size
frames of ``auto`` with the default ``--max`` of ``--full-size``; the empty
state of ``frames`` gives the same hint.
"""

import dataclasses
import math
from collections.abc import Callable

from youtube_axi.domain.comments import TopComments
from youtube_axi.domain.frames import (
    DEFAULT_MAX,
    MIN_CHAPTERS,
    NO_CHAPTERS,
    SHEET_LIMIT,
    Selection,
    Storyboard,
    select_moments,
    sheet_bytes,
    storyboard,
)
from youtube_axi.domain.moments import (
    NO_HEATMAP,
    comment_groups,
    comment_selection,
    heatmap_points,
    heatmap_selection,
)
from youtube_axi.domain.scenes import scene_absence
from youtube_axi.domain.stream import FRAME_COST, FULL_MAX, stream_format

AUTO = "auto"
ORDER = ("heatmap", "comments", "chapters", "scenes", "interval")
METHODS = (AUTO, *ORDER)
MIN_CITING = 3
# Viewers agree when 2 comments cite one moment; signals.md has the measurements.
MIN_AGREEING = 2
NOT_CACHED = "the cache has no comments"
# The words after "to see frames" or "to cut full-size frames" in a hint.
WHERE = {
    "heatmap": "at the moments that viewers watch again",
    "comments": "at the moments that the comments cite",
    "chapters": "at the start of each chapter",
    "scenes": "where the picture changes",
    "interval": "at equal intervals",
}
SOURCE = {
    "heatmap": "from the heatmap",
    "comments": "from the comments",
    "chapters": "from the chapters",
    "scenes": "where the picture changes",
    "interval": "at equal intervals",
}

Scenes = Callable[[Storyboard], Selection]


def usable(board: Storyboard | None) -> Storyboard | None:
    """Give the storyboard when it shows a layout.

    Args:
        board: The storyboard format, or None.

    Returns:
        The storyboard, or None when it is absent or too small.
    """
    return board if board is not None and not board.too_small else None


def _comment_absence(top: TopComments | None) -> str | None:
    """Give why ``auto`` does not use the comments.

    ``auto`` uses the comments only from the cache, only from
    ``MIN_CITING`` comments with a timestamp, and only when
    ``MIN_AGREEING`` comments cite the same moment (a group of
    ``comment_groups``).

    Args:
        top: The cached top comments, or None when the cache has none.

    Returns:
        The reason, or None when the comments have data for ``auto``.
    """
    if top is None:
        return NOT_CACHED
    count = len(top.cited)
    if count < MIN_CITING:
        noun = "comment cites" if count == 1 else "comments cite"
        return f"{count} {noun} a timestamp, fewer than {MIN_CITING}"
    groups = comment_groups([comment.times for comment in top.cited])
    if any(citing >= MIN_AGREEING for citing, _ in groups):
        return None
    return (
        f"{count} comments cite {len(groups)} moments, and no "
        f"{MIN_AGREEING} comments cite the same moment"
    )


def _chapter_absence(info: dict) -> str | None:
    count = len(info.get("chapters") or [])
    if count >= MIN_CHAPTERS:
        return None
    if not count:
        return NO_CHAPTERS
    return f"the video has 1 chapter, fewer than {MIN_CHAPTERS}"


def absence(
    method: str, info: dict, board: Storyboard | None, top: TopComments | None
) -> str | None:
    """Give why ``auto`` does not use one method.

    Args:
        method: A method of ``ORDER``.
        info: The metadata of the video.
        board: The storyboard format, or None.
        top: The cached top comments, or None when the cache has none.

    Returns:
        The reason, or None when the method has data.
    """
    if method == "heatmap":
        return None if heatmap_points(info) else NO_HEATMAP
    if method == "comments":
        return _comment_absence(top)
    if method == "chapters":
        return _chapter_absence(info)
    if method == "scenes" and usable(board) is None:
        return scene_absence(board)
    return None


def first_method(
    info: dict,
    board: Storyboard | None,
    top: TopComments | None,
    skip: str | None = None,
) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Find the first method of ``ORDER`` that has data.

    Args:
        info: The metadata of the video.
        board: The storyboard format, or None.
        top: The cached top comments, or None when the cache has none.
        skip: A method to leave out, or None.

    Returns:
        The method, and (method, reason) of each earlier method; ``interval``
        always has data.
    """
    skipped = []
    for method in ORDER[:-1]:
        if method == skip:
            continue
        reason = absence(method, info, board, top)
        if reason is None:
            return method, tuple(skipped)
        skipped.append((method, reason))
    return ORDER[-1], tuple(skipped)


def _moments(
    method: str,
    info: dict,
    board: Storyboard | None,
    found: tuple[TopComments | None, Scenes],
    limit: int,
) -> Selection:
    """Select the moments of one method.

    Args:
        method: A method of ``ORDER``.
        info: The metadata of the video.
        board: The storyboard format, or None.
        found: (the top comments or None, the comparison of ``scenes``).
        limit: The maximum number of moments.

    Returns:
        The selection; it has no moment when the method has no data.
    """
    top, scenes = found
    if method == "heatmap":
        return heatmap_selection(info, limit)
    if method == "comments":
        if top is None:
            return Selection(method, NOT_CACHED, ())
        return comment_selection(top, limit, info.get("duration"))
    if method == "scenes":
        shown = usable(board)
        if shown is None:
            return Selection(method, scene_absence(board), ())
        return scenes(shown)
    return select_moments(info, usable(board), method, limit)


def choose(
    info: dict,
    board: Storyboard | None,
    found: tuple[TopComments | None, Scenes],
    request: tuple[str | None, int],
) -> Selection:
    """Select the moments of a method, or of ``auto``.

    Args:
        info: The metadata of the video.
        board: The storyboard format, or None.
        found: (the top comments or None, the comparison of ``scenes``).
        request: (``--by`` or None for ``auto``, ``--max``).

    Returns:
        The selection. For ``auto``, it has the skipped methods. A method
        without a moment has the first other method with data.
    """
    method, limit = request
    top = found[0]
    if method is None or method == AUTO:
        name, skipped = first_method(info, board, top)
        selection = _moments(name, info, board, found, limit)
        return dataclasses.replace(selection, auto=True, skipped=skipped)
    selection = _moments(method, info, board, found, limit)
    if selection.moments:
        return selection
    other, _ = first_method(info, board, top, skip=method)
    return dataclasses.replace(selection, alternative=other)


def _count(info: dict, board: Storyboard | None, top: TopComments | None) -> int:
    """Count the moments of the method of ``auto`` without ``scenes`` data.

    Args:
        info: The metadata of the video.
        board: A storyboard that shows a layout, or None for full-size
            frames.
        top: The cached top comments, or None when the cache has none.

    Returns:
        The count with ``DEFAULT_MAX`` for storyboard frames, or with
        ``FULL_MAX`` without a storyboard.
    """
    limit = DEFAULT_MAX if board else FULL_MAX
    method, _ = first_method(info, board, top)
    if method in {"scenes", "interval"}:
        return min(limit, board.frames) if board else limit
    found = (top, lambda _: Selection(method, "", ()))
    return len(_moments(method, info, board, found, limit).moments)


def full_image_hint(info: dict, video_id: str, top: TopComments | None) -> str | None:
    """Give the ``--full-size`` hint for a video without a usable storyboard.

    The frames are the moments of ``auto`` with the default ``--max`` of
    ``--full-size``. Each frame costs ``FRAME_COST``.

    Args:
        info: The metadata of the video.
        video_id: The video ID.
        top: The cached top comments, or None when the cache has none.

    Returns:
        The hint, or None without a usable stream format.
    """
    chosen = stream_format(info)
    if chosen is None:
        return None
    method, _ = first_method(info, None, top)
    count = _count(info, None, top)
    frames = "full-size frame" if count == 1 else "full-size frames"
    return (
        f"If you can read images, run `youtube-axi frames {video_id} --full-size` "
        f"to see {count} {frames} of {chosen.size} {SOURCE[method]}, cut from "
        f"the video stream, about {count * FRAME_COST} bytes"
    )


def image_hint(info: dict, video_id: str, top: TopComments | None) -> str | None:
    """Give the image hint of ``video``, from the metadata and the cache only.

    The frame count is the count of the method of ``auto`` with
    ``DEFAULT_MAX``: ``scenes`` and ``interval`` fill ``DEFAULT_MAX`` frames,
    or all frames of a smaller storyboard. The cost is an estimate from
    ``sheet_bytes``. Without a storyboard that shows a layout, the hint is
    the ``--full-size`` hint of ``full_image_hint``.

    Args:
        info: The metadata of the video.
        video_id: The video ID.
        top: The cached top comments, or None when the cache has none.

    Returns:
        The hint, or None without a usable storyboard and without a usable
        stream format.
    """
    board = usable(storyboard(info))
    if board is None:
        return full_image_hint(info, video_id, top)
    method, _ = first_method(info, board, top)
    count = _count(info, board, top)
    files = math.ceil(count / SHEET_LIMIT)
    size = sheet_bytes(count, board.width, board.height)
    sheets = "contact sheet" if files == 1 else "contact sheets"
    return (
        f"If you can read images, run `youtube-axi frames {video_id} --by auto` to "
        f"see {count} frames of {board.size} {SOURCE[method]} on {files} {sheets}, "
        f"about {size} bytes"
    )
