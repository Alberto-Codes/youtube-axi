"""The rules of ``frames --by scenes``: the moments where the picture changes.

The source is the storyboard: no stream download. The frame cutter makes a
small grey copy of each fragment (``grid_sizes``), and ``thumbnails`` cuts
it into one thumbnail of ``THUMB_WIDTH`` pixels for each frame. The score of
two thumbnails is the mean absolute difference of their pixels divided by
``SCORE_SCALE``, the scale of the scene score of the frame cutter, without
its motion term. ``select_scenes`` applies four rules:

1. Changes: each frame with a score of ``SCENE_SCORE`` or more against the
   frame before it, the largest scores first.
2. Equality: a change with a score below ``EQUAL_SCORE`` against a change
   that is already kept is almost equal to it, and is removed.
3. Cover: the changes take a maximum of ``--max`` less ``--max`` //
   ``COVER_SHARE`` places. The other places are for the gaps, so that a long
   part of the video without a large change also gets frames.
4. Gaps: while there are fewer than ``--max`` moments, the gap with the most
   frames without a moment gets the frame at its middle.

When a part of the video longer than ``GAP_FACTOR`` x duration / ``--max``
still has no frame, the reason names the longest such part. The cover share
was measured on the constructed fixtures ``Chapters003`` and ``Chapters001``.
"""

import itertools
import math
from collections.abc import Sequence

from youtube_axi.domain.clock import clock
from youtube_axi.domain.frames import Selection, Storyboard

THUMB_WIDTH = 32
SCORE_SCALE = 100
SCENE_SCORE = 0.3
EQUAL_SCORE = 0.1
# A third of --max is for the gaps; measured on Chapters003 and Chapters001.
COVER_SHARE = 3
GAP_FACTOR = 2
# Rounds away the float error of ``index / fps`` before the ceiling.
DIGITS = 6
NO_STORYBOARD = "YouTube made no seek-bar images for this video"


def scene_absence(board: Storyboard | None) -> str:
    """Give why ``scenes`` has no moment for a storyboard that is not usable.

    Args:
        board: The storyboard format, absent or with frames of fewer than
            ``MIN_PIXELS`` pixels.

    Returns:
        The reason for the ``frames`` line.
    """
    if board is None:
        return NO_STORYBOARD
    return f"the storyboard frames are {board.size}, too small to compare"


def thumb_size(board: Storyboard) -> tuple[int, int]:
    """Give the size of one thumbnail, with the shape of a frame.

    Args:
        board: The storyboard format.

    Returns:
        (width, height) in pixels.
    """
    return THUMB_WIDTH, max(round(THUMB_WIDTH * board.height / board.width), 1)


def fragment_frames(board: Storyboard) -> list[int]:
    """Give the number of frames in each fragment.

    Args:
        board: The storyboard format.

    Returns:
        One count for each fragment; the last fragment can be partly full.
    """
    per = board.columns * board.rows
    return [min(per, max(1, round(d * board.fps))) for _, d in board.fragments]


def grid_sizes(board: Storyboard) -> list[tuple[int, int]]:
    """Give the size of the grey copy of each fragment.

    A fragment has only the rows that contain frames.

    Args:
        board: The storyboard format.

    Returns:
        (width, height) in pixels for each fragment: one thumbnail for each
        frame position.
    """
    width, height = thumb_size(board)
    return [
        (board.columns * width, math.ceil(count / board.columns) * height)
        for count in fragment_frames(board)
    ]


def thumbnails(board: Storyboard, greys: Sequence[bytes]) -> list[bytes]:
    """Cut the grey copies of the fragments into one thumbnail for each frame.

    Args:
        board: The storyboard format.
        greys: One grey copy for each fragment, with the size of
            ``grid_sizes``: one byte for each pixel, row after row.

    Returns:
        The thumbnails in time order, each one byte for each pixel.

    Raises:
        ValueError: A grey copy does not have the size of ``grid_sizes``.
    """
    width, height = thumb_size(board)
    sizes = grid_sizes(board)
    found = []
    for grey, count, (grid_width, grid_height) in zip(
        greys, fragment_frames(board), sizes, strict=True
    ):
        if len(grey) != grid_width * grid_height:
            raise ValueError("a grey copy does not have the size of its grid")
        for index in range(count):
            row, column = divmod(index, board.columns)
            left, top = column * width, row * height
            found.append(
                b"".join(
                    grey[
                        (top + y) * grid_width + left : (top + y) * grid_width
                        + left
                        + width
                    ]
                    for y in range(height)
                )
            )
    return found


def score(first: bytes, second: bytes) -> float:
    """Give the change between two thumbnails.

    Args:
        first: One thumbnail.
        second: A thumbnail of the same size.

    Returns:
        The mean absolute difference of the pixels divided by
        ``SCORE_SCALE``, a maximum of 1.
    """
    total = sum(abs(a - b) for a, b in zip(first, second, strict=True))
    return min(total / len(first) / SCORE_SCALE, 1.0)


def frame_start(board: Storyboard, index: int) -> int:
    """Give the first whole second that shows a frame.

    Args:
        board: The storyboard format.
        index: The frame number, from 0.

    Returns:
        The start of the frame, rounded up, so that ``locate`` maps it back
        to the same frame.
    """
    return math.ceil(round(index / board.fps, DIGITS))


def changes(thumbs: Sequence[bytes]) -> list[int]:
    """Find the frames that change from the frame before them.

    Args:
        thumbs: The thumbnails in time order.

    Returns:
        The frame numbers with a score of ``SCENE_SCORE`` or more, the
        largest score first; the earlier frame first at the same score.
    """
    scores = [(score(thumbs[i - 1], thumbs[i]), i) for i in range(1, len(thumbs))]
    found = [(value, i) for value, i in scores if value >= SCENE_SCORE]
    return [i for _, i in sorted(found, key=lambda item: (-item[0], item[1]))]


def distinct(thumbs: Sequence[bytes], found: Sequence[int], limit: int) -> list[int]:
    """Remove the changes that are almost equal to a change that is kept.

    Args:
        thumbs: The thumbnails in time order.
        found: The frame numbers of the changes, the largest first.
        limit: The maximum number of changes to keep.

    Returns:
        The kept frame numbers, the largest change first.
    """
    kept: list[int] = []
    for index in found:
        if len(kept) == limit:
            break
        if all(score(thumbs[index], thumbs[k]) >= EQUAL_SCORE for k in kept):
            kept.append(index)
    return kept


def fill_gaps(kept: Sequence[int], count: int, limit: int) -> list[int]:
    """Add the frame at the middle of the longest gap until ``limit`` frames.

    A gap is the frames between two moments, or between a moment and the
    start or the end of the video. At equal length, the earlier gap first.

    Args:
        kept: The frame numbers that are already selected.
        count: The number of frames of the storyboard.
        limit: The maximum number of frames.

    Returns:
        The frame numbers that fill the gaps, in the order of the fill.
    """
    chosen = set(kept)
    added: list[int] = []
    while len(chosen) < min(limit, count):
        edges = [-1, *sorted(chosen), count]
        gaps = [(edges[i + 1] - edges[i], edges[i]) for i in range(len(edges) - 1)]
        length, left = max(gaps, key=lambda gap: (gap[0], -gap[1]))
        middle = left + length // 2
        chosen.add(middle)
        added.append(middle)
    return added


def uncovered(moments: Sequence[int], duration: float, limit: int) -> str | None:
    """Name the longest part of the video without a frame, when it is long.

    A part is long when it is longer than ``GAP_FACTOR`` x the duration
    divided by ``--max``: two steps of ``interval``.

    Args:
        moments: The times in seconds, in time order.
        duration: The duration of the video in seconds.
        limit: The maximum number of moments, ``--max``.

    Returns:
        For example ``no frame from 16:59 to 23:14``, or None when no part
        is long.
    """
    edges = [0, *moments, int(duration)]
    start, end = max(itertools.pairwise(edges), key=lambda part: part[1] - part[0])
    if end - start <= GAP_FACTOR * duration / limit:
        return None
    return f"no frame from {clock(start)} to {clock(end)}"


def select_scenes(board: Storyboard, thumbs: Sequence[bytes], limit: int) -> Selection:
    """Select the moments where the picture changes, then fill the gaps.

    The changes take a maximum of ``limit`` less ``limit`` //
    ``COVER_SHARE`` places; the gaps get the other places.

    Args:
        board: The storyboard format.
        thumbs: One thumbnail for each frame, in time order.
        limit: The maximum number of moments.

    Returns:
        The ``scenes`` selection. Its reason gives the number of changes,
        the number of frames that fill gaps, and the longest part without a
        frame when ``uncovered`` names one.
    """
    found = changes(thumbs)
    places = limit - limit // COVER_SHARE
    kept = distinct(thumbs, found, places)
    added = fill_gaps(kept, len(thumbs), limit)
    moments = tuple(sorted({frame_start(board, i) for i in [*kept, *added]}))
    above = f"changes above {SCENE_SCORE:g}"
    if len(kept) == places and len(found) > places:
        reason = f"the {places} largest of {len(found)} {above}"
    else:
        reason = f"{len(kept)} {above}"
    if added:
        reason += f" and {len(added)} to fill gaps"
    gap = uncovered(moments, board.duration, limit)
    if gap:
        reason += f"; {gap}"
    return Selection("scenes", reason, moments)
