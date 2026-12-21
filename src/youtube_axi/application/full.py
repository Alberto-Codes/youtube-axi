"""The use case of ``frames --full-size``: frames of the stream at exact times.

The moments are the times of the selection: each ``--at`` time, or the
times of the method of ``--by``. They are not the start of a storyboard
frame, so the command needs no storyboard, except for ``--by scenes``. Each moment becomes one
full-size frame of the video stream, through ``write_full``. ``Full``
also carries the state of captions that the command did not read, from
``unread_state`` on the video of ``frames_video``, so that the wait after a
refusal gives the state of the record of caption requests.
"""

import dataclasses

from youtube_axi.application.frames import (
    FramePorts,
    Row,
    frames_video,
    moment_rows,
    select,
)
from youtube_axi.application.stream import FullImages, RefusedTwice, write_full
from youtube_axi.domain.frames import Selection, Storyboard, storyboard
from youtube_axi.domain.stream import stream_absence, stream_format
from youtube_axi.domain.strip import check_at
from youtube_axi.domain.video import unread_state


@dataclasses.dataclass(frozen=True)
class FullRequest:
    """The validated flags of ``frames --full-size``.

    Attributes:
        method (str | None): ``--by``, or None.
        times (tuple[int, ...]): The ``--at`` times in seconds, without
            duplicates; empty without ``--at``.
        limit (int): ``--max``, for the method.
    """

    method: str | None
    times: tuple[int, ...]
    limit: int


@dataclasses.dataclass(frozen=True)
class Full:
    """The result of ``frames --full-size``.

    Attributes:
        board (Storyboard | None): The storyboard format, or None. Only the
            hints use it.
        selection (Selection | None): The method and its moments, or None
            with ``--at``.
        rows (tuple[Row, ...]): (time, chapter, text) of each moment.
        images (FullImages | None): The frames, or None without a frame.
        absence (str | None): Why the video has no usable stream format.
        refused (bool): Whether the stream refused a cut two times.
        duration (float | None): The duration of the video.
        captions (str | None): The state of the captions when the command
            did not read a track, from ``unread_state``; None when it read
            a track.
        unread (bool): Whether the video has a caption track that no
            command read yet; the ``transcript`` hints then stay.
    """

    board: Storyboard | None
    selection: Selection | None
    rows: tuple[Row, ...]
    images: FullImages | None
    absence: str | None
    refused: bool
    duration: float | None
    captions: str | None = None
    unread: bool = False

    @property
    def usable_board(self) -> Storyboard | None:
        """The storyboard when it shows a layout, for the storyboard hints.

        Returns:
            The storyboard, or None when it is absent or too small.
        """
        board = self.board
        return board if board is not None and not board.too_small else None


def load_full(video_id: str, request: FullRequest, ports: FramePorts) -> Full:
    """Select the moments and cut a full-size frame for each moment.

    The moments of ``--by scenes`` come from the storyboard; the other
    methods need no storyboard.
    The video comes from ``frames_video``, so that in the wait after a
    refusal the caption state is the state of the record.

    Args:
        video_id: The video ID.
        request: The validated flags.
        ports: The ports.

    Returns:
        The storyboard, the selection, the moment rows, the frames, the
        state of captions that the command did not read, and the reason
        when the video has no usable stream format or the stream refused
        the cuts.

    Raises:
        ValueError: An ``--at`` time is at or after the end of the video;
            the error has the hint with the valid range and ``--full-size``.
        Failure: The data cannot be got, or the frame cutter failed.
    """
    found = frames_video(video_id, ports)
    info = found.info
    for at in request.times:
        check_at(info, at, video_id, " --full-size")
    board, duration = storyboard(info), info.get("duration")
    selection, moments, stem = None, request.times, "full-at"
    if not request.times:
        limits = (request.method, request.limit)
        selection = select(video_id, info, board, limits, ports)
        moments = selection.moments
        stem = f"full-{selection.method}-max{request.limit}"
    empty = Full(board, selection, (), None, None, False, duration)
    chosen = stream_format(info)
    # Without a usable storyboard and without a stream, no method has data.
    scenes = selection is not None and selection.method == "scenes"
    if not moments and (chosen is not None or not scenes):
        return empty
    if chosen is None:
        return dataclasses.replace(empty, absence=stream_absence(info))
    try:
        images = write_full(video_id, chosen, moments, stem, ports)
    except RefusedTwice:
        return dataclasses.replace(empty, refused=True)
    if images is None:
        return dataclasses.replace(empty, absence=stream_absence(info))
    rows = moment_rows(found, moments)
    state = unread_state(found.track, found.unavailable, found.unread)
    return Full(
        board, selection, rows, images, None, False, duration, state, found.unread
    )
