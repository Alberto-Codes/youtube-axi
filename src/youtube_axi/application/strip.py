"""The use case of ``frames --at``: one strip of frames for each time.

Each strip goes through the sheet builder of ``frames``, with a file name
that carries the time and the window. The name of a contact sheet also
carries ``moments_digest`` of the strip, so that a sheet of an earlier
selection rule is never used again. ``Strips`` also carries the stream
format, for the full-size hint, and the state of captions that the command
did not read, from ``unread_state`` on the video of ``frames_video``: in the
wait after a refusal, the state of the record of caption requests.
"""

import dataclasses

from youtube_axi.application.frames import (
    FramePorts,
    Images,
    Row,
    frames_video,
    moment_rows,
    write_images,
)
from youtube_axi.domain.frames import Storyboard, moments_digest, storyboard
from youtube_axi.domain.stream import StreamFormat, stream_format
from youtube_axi.domain.strip import Strip, check_at, strip_moments
from youtube_axi.domain.video import unread_state


@dataclasses.dataclass(frozen=True)
class StripRequest:
    """The validated flags of ``frames --at``.

    Attributes:
        times (tuple[int, ...]): The ``--at`` times in seconds, without
            duplicates, in the order of the flags.
        window (int): The seconds before and after each time.
        limit (int): The maximum number of frames in each strip.
        sheet (bool): Whether the frames go on contact sheets.
    """

    times: tuple[int, ...]
    window: int
    limit: int
    sheet: bool


@dataclasses.dataclass(frozen=True)
class Strips:
    """The result of ``frames --at``.

    Attributes:
        board (Storyboard | None): The storyboard format, or None.
        strips (tuple[tuple[Strip, Images], ...]): Each strip and its files,
            empty without a usable storyboard.
        rows (tuple[Row, ...]): (time, chapter, text) of each frame of each
            strip.
        duration (float | None): The duration of the video.
        stream (StreamFormat | None): The format for ``--full-size``, or
            None.
        captions (str | None): The state of the captions when the command
            did not read a track, from ``unread_state``; None when it read
            a track.
        unread (bool): Whether the video has a caption track that no
            command read yet; the ``transcript`` hints then stay.
    """

    board: Storyboard | None
    strips: tuple[tuple[Strip, Images], ...]
    rows: tuple[Row, ...]
    duration: float | None
    stream: StreamFormat | None = None
    captions: str | None = None
    unread: bool = False


def load_strips(video_id: str, request: StripRequest, ports: FramePorts) -> Strips:
    """Write the strip of each ``--at`` time.

    The name of a contact sheet carries the time, the window, ``--max``,
    the format and the digest of the moments of the strip.
    The video comes from ``frames_video``, so that in the wait after a
    refusal the caption state is the state of the record.

    Args:
        video_id: The video ID.
        request: The validated flags.
        ports: The ports.

    Returns:
        The storyboard, the strips with their files, the frame rows, the
        stream format, also without a usable storyboard, and the state of
        captions that the command did not read.

    Raises:
        ValueError: A time is at or after the end of the video; the error
            has the hint with the valid range.
        Failure: The data cannot be got, or the frame cutter failed.
    """
    found = frames_video(video_id, ports)
    info = found.info
    for at in request.times:
        check_at(info, at, video_id)
    board = storyboard(info)
    duration = info.get("duration")
    if board is None or board.too_small:
        return Strips(board, (), (), duration, stream_format(info))
    strips = []
    for at in request.times:
        strip = strip_moments(board, at, request.window, request.limit)
        stem = f"at{at}-window{request.window}-max{request.limit}-{board.format_id}"
        # A sheet name fixes its frames: the digest of the selected moments.
        digest = moments_digest(strip.moments)
        stem = f"sheet-{stem}-{digest}" if request.sheet else f"frame-{stem}"
        strips.append(
            (strip, write_images(video_id, board, strip.moments, stem, ports))
        )
    moments = tuple(m for strip, _ in strips for m in strip.moments)
    rows = moment_rows(found, moments)
    state = unread_state(found.track, found.unavailable, found.unread)
    stream = stream_format(info)
    return Strips(board, tuple(strips), rows, duration, stream, state, found.unread)
