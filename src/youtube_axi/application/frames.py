"""The use case of ``frames``: storyboard fragments into contact sheets.

The moments get their text from the cached caption track, through
``Video``; in a local transcript, from the segment that contains the
moment. ``frames`` sends no caption request: without the track in the
cache, the text is ``-`` and ``unread`` is true, so that the hints give
``transcript``, which requests the track. In the wait after a refusal in the
record of caption requests (``frames_video``), the track has the cause of
the record and no ``transcript`` hint, because no caption request goes out.

``write_images`` is the sheet builder. It takes any list of moments, so that
each method of ``frames`` uses it, and ``--at`` too. ``select`` gives the
moments of each method and of ``auto``, with the order of ``domain/auto.py``:
``scenes`` compares the grey copies of all storyboard fragments, and
``comments`` gets the top comments when the cache has none; ``auto`` reads
the comments only from the cache. ``load_frames`` selects the moments of
``--by`` and gives them to the sheet builder. ``moment_rows`` gives the
time, the chapter and the text of each moment. ``Frames`` also carries the
stream format, for the full-size hint, the ``--full-size`` hint of
``auto`` without a usable storyboard, and the state of captions that the
command did not read, from ``unread_state``. A failure of the frame cutter gets
``CUTTER_HINT``, which names ``doctor --offline``: the cause is on this host.

``fragment`` keeps only a complete fragment image (``valid_fragment``): a
cached fragment that is not complete is absent and is got again one time,
and a response that is not complete is not kept. A cached image file of 0
bytes is absent too, and the sheet builder makes it again. The stem of a
contact sheet of a method contains the digest of the selected moments.
"""

import dataclasses

from youtube_axi.application.captions import caption_record, limited_video
from youtube_axi.application.comments import (
    COMMENT_REQUEST,
    cached_comments,
    load_comments,
)
from youtube_axi.application.video import INVALID_DATA, Video, ended_video
from youtube_axi.domain.auto import AUTO, choose, full_image_hint
from youtube_axi.domain.captions import paragraphs, snap
from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import Failure, downloader_failure
from youtube_axi.domain.frames import (
    Selection,
    Storyboard,
    Tile,
    chapter_at,
    covers,
    file_name,
    groups,
    locate,
    moments_digest,
    sheet_columns,
    storyboard,
    text_at,
)
from youtube_axi.domain.images import valid_fragment
from youtube_axi.domain.scenes import grid_sizes, select_scenes, thumbnails
from youtube_axi.domain.stream import StreamFormat, stream_format
from youtube_axi.domain.video import unread_state
from youtube_axi.ports import (
    Cache,
    Clock,
    CutError,
    Downloader,
    DownloadError,
    FrameCutter,
    RequestRecord,
)

CUTTER_HINT = "Run `youtube-axi doctor --offline` to examine the frame cutter"


@dataclasses.dataclass(frozen=True)
class FramePorts:
    """The ports of ``frames``.

    Attributes:
        downloader (Downloader): Gets the storyboard fragments.
        cache (Cache): Keeps the fragments and the image files.
        cutter (FrameCutter): Makes the image files.
        clock (Clock): Gives the time and waits for a stream URL.
        record (RequestRecord): The record of caption requests, only read.
    """

    downloader: Downloader
    cache: Cache
    cutter: FrameCutter
    clock: Clock
    record: RequestRecord


def frames_video(video_id: str, ports: FramePorts) -> Video:
    """Get the video of a ``frames`` view, with the state of the record.

    No caption request occurs. A track that is not in the cache gets the
    cause of a new refusal in the record of caption requests.

    Args:
        video_id: The video ID.
        ports: The ports.

    Returns:
        The video of ``ended_video``, with ``limited_video`` applied.

    Raises:
        Failure: The data cannot be got, or the video is live.
    """
    found = ended_video(video_id, ports.downloader, ports.cache)
    return limited_video(found, caption_record(ports.record), ports.clock.now())


@dataclasses.dataclass(frozen=True)
class ImageFile:
    """One image file in the cache.

    Attributes:
        path (str): The absolute path.
        covers (str): The time range of its frames.
        bytes (int): The file size.
    """

    path: str
    covers: str
    bytes: int


@dataclasses.dataclass(frozen=True)
class Images:
    """The image files of a list of moments.

    Attributes:
        files (tuple[ImageFile, ...]): The files in time order.
        labelled (bool): Whether every frame has its time label.
    """

    files: tuple[ImageFile, ...]
    labelled: bool


def fragment(video_id: str, board: Storyboard, number: int, ports: FramePorts) -> bytes:
    """Get one fragment image, from the cache when it is there and valid.

    The sheet builder and the comparison of ``--by scenes`` use it. A cached
    fragment that is not valid (``valid_fragment``), for example an empty
    or a cut file, is absent: one new request gets it. A response that is not
    valid is not kept.

    Args:
        video_id: The video ID.
        board: The storyboard format.
        number: The fragment number, from 0.
        ports: The ports.

    Returns:
        The image.

    Raises:
        Failure: The request failed, or the response is not valid.
    """
    name = f"storyboard.{board.format_id}.{number}.webp"
    cached = ports.cache.read(video_id, name)
    if cached is not None and valid_fragment(cached):
        return cached
    try:
        data = ports.downloader.fetch(board.fragments[number][0])
    except DownloadError as exc:
        raise downloader_failure(exc.text) from exc
    if not valid_fragment(data):
        raise INVALID_DATA
    ports.cache.write(video_id, name, data)
    return data


def _cut(
    video_id: str, board: Storyboard, group: tuple[int, ...], ports: FramePorts
) -> tuple[bytes, bool]:
    """Make one image file from the fragments that its moments need.

    ``fragment`` gets each fragment, from the cache when it is there.

    Args:
        video_id: The video ID.
        board: The storyboard format.
        group: The moments of the file.
        ports: The ports.

    Returns:
        The JPEG image and whether its frames have labels.

    Raises:
        Failure: A request failed, or the frame cutter failed.
    """
    places = [locate(board, moment) for moment in group]
    numbers = sorted({fragment for fragment, _, _ in places})
    images = [fragment(video_id, board, number, ports) for number in numbers]
    tiles = [
        Tile(numbers.index(fragment), x, y, board.width, board.height, clock(moment))
        for (fragment, x, y), moment in zip(places, group, strict=True)
    ]
    try:
        cut = ports.cutter.sheet(images, tiles, sheet_columns(len(group)))
    except CutError as exc:
        raise Failure("cannot make the image files", (CUTTER_HINT,)) from exc
    return cut.data, cut.labelled


def write_images(
    video_id: str,
    board: Storyboard,
    moments: tuple[int, ...],
    stem: str,
    ports: FramePorts,
) -> Images:
    """Write the image files of a list of moments, or use them again.

    A ``stem`` that starts with ``sheet-`` gives contact sheets of a maximum
    of ``SHEET_LIMIT`` frames; another stem gives one file for each frame.
    A file with the same name is used again and never written again; a
    cached file of 0 bytes is absent and is made again.

    Args:
        video_id: The video ID.
        board: The storyboard format.
        moments: The times in seconds, in time order.
        stem: The kind, the method, the parameters and the format, for
            example ``sheet-chapters-max12-sb0``.
        ports: The ports.

    Returns:
        The files and whether every frame has a label.

    Raises:
        Failure: A request failed, or the frame cutter failed.
    """
    files, labelled = [], True
    for number, group in enumerate(groups(moments, stem.startswith("sheet-")), 1):
        names = [file_name(stem, group, number, flag) for flag in (True, False)]
        found = [(n, ports.cache.read(video_id, n)) for n in names]
        # An empty cached file is absent: the command makes it again.
        name, data = next(((n, d) for n, d in found if d), (None, None))
        if name is None or data is None:
            data, flag = _cut(video_id, board, group, ports)
            name = file_name(stem, group, number, flag)
            ports.cache.write(video_id, name, data)
        labelled = labelled and name == names[0]
        path = f"{ports.cache.root}/{video_id}/{name}"
        files.append(ImageFile(path, covers(group), len(data)))
    return Images(tuple(files), labelled)


def _scenes(
    video_id: str, board: Storyboard, limit: int, ports: FramePorts
) -> Selection:
    """Compare the grey copies of all fragments and select the changes.

    Args:
        video_id: The video ID.
        board: A storyboard with frames of ``MIN_PIXELS`` pixels or more.
        limit: The maximum number of moments.
        ports: The ports.

    Returns:
        The ``scenes`` selection.

    Raises:
        Failure: A request failed, or the frame cutter failed.
    """
    numbers = range(len(board.fragments))
    images = [fragment(video_id, board, number, ports) for number in numbers]
    try:
        thumbs = thumbnails(board, ports.cutter.grey(images, grid_sizes(board)))
    except (CutError, ValueError) as exc:
        raise Failure("cannot compare the storyboard frames", (CUTTER_HINT,)) from exc
    return select_scenes(board, thumbs, limit)


def select(
    video_id: str,
    info: dict,
    board: Storyboard | None,
    request: tuple[str | None, int],
    ports: FramePorts,
) -> Selection:
    """Select the moments of a method, or of ``auto``.

    ``scenes`` gets all storyboard fragments, from the cache when they are
    there, and compares the grey copies that the frame cutter makes.
    ``--by comments`` gets the top 100 comments one time when the cache has
    none. ``auto`` reads the comments only from the cache. The other methods
    use only the metadata.

    Args:
        video_id: The video ID.
        info: The metadata of the video.
        board: The storyboard format, or None.
        request: (``--by`` or None for ``auto``, ``--max``).
        ports: The ports.

    Returns:
        The method, the reason and the moments. A method without data has
        no moment.

    Raises:
        Failure: A request failed, the cached comments are not valid, or the
            frame cutter failed.
    """
    method, limit = request
    top = None
    if method == "comments":
        top = load_comments(
            video_id, info, COMMENT_REQUEST, ports.downloader, ports.cache
        )
    elif method is None or method == AUTO:
        top = cached_comments(video_id, ports.cache)

    def scenes(usable: Storyboard) -> Selection:
        return _scenes(video_id, usable, limit, ports)

    return choose(info, board, (top, scenes), request)


Row = tuple[str, int | str, str]


def moment_rows(found: Video, moments: tuple[int, ...]) -> tuple[Row, ...]:
    """Give the time, the chapter and the transcript text of each moment.

    The paragraphs break at each moment, so that the text starts there. In a
    local transcript, a moment gives the text from the start of the segment
    that contains it (``snap``).

    Args:
        found: The video with its caption track. A track that is not
            available now gives no text.
        moments: The times in seconds.

    Returns:
        One row for each moment, in the order of the moments.
    """
    automatic = bool(found.track) and found.track.kind == "automatic"
    cuts = tuple(snap(found.captions, moment) for moment in moments)
    items = paragraphs(found.captions, automatic, cuts) if found.track else []
    return tuple(
        (clock(moment), chapter_at(found.info, moment), text_at(items, cut))
        for moment, cut in zip(moments, cuts, strict=True)
    )


@dataclasses.dataclass(frozen=True)
class Frames:
    """The result of ``frames``.

    Attributes:
        board (Storyboard | None): The storyboard format, or None.
        selection (Selection | None): The method and the moments, or None
            without a usable storyboard.
        rows (tuple[Row, ...]): (time, chapter, text) of each moment.
        images (Images | None): The files, or None without a moment.
        stream (StreamFormat | None): The format for ``--full-size``, or
            None.
        full (str | None): Without a usable storyboard, the ``--full-size``
            hint of ``full_image_hint``, or None.
        captions (str | None): The state of the captions when the command
            did not read a track, from ``unread_state``; then the rows have
            no text. None when the command read a track.
        unread (bool): Whether the video has a caption track that no
            command read yet; the ``transcript`` hints then stay.
    """

    board: Storyboard | None
    selection: Selection | None
    rows: tuple[Row, ...]
    images: Images | None
    stream: StreamFormat | None = None
    full: str | None = None
    captions: str | None = None
    unread: bool = False


def load_frames(
    video_id: str,
    request: tuple[str | None, int, bool],
    ports: FramePorts,
) -> Frames:
    """Select the moments of a method and write their image files.

    The moments come from ``select``, so ``scenes`` gets all fragments.
    The name of a contact sheet contains ``moments_digest`` of the moments,
    so that a sheet of another selection is never used again. A file of
    one frame already names its time.
    The video comes from ``frames_video``, so that in the wait after a
    refusal the caption state is the state of the record.

    Args:
        video_id: The video ID.
        request: (``--by`` or None, ``--max``, whether to make sheets).
        ports: The ports.

    Returns:
        The storyboard, the selection, the moment rows of ``moment_rows``,
        the files, the stream format and the state of captions that the
        command did not read. Without a usable storyboard, the
        result has the stream format and the full-size hint of ``auto``.

    Raises:
        Failure: The data cannot be got, or the frame cutter failed.
    """
    method, limit, sheet = request
    found = frames_video(video_id, ports)
    info = found.info
    board = storyboard(info)
    if board is None or board.too_small:
        top = cached_comments(video_id, ports.cache)
        hint = full_image_hint(info, video_id, top)
        return Frames(board, None, (), None, stream_format(info), hint)
    selection = select(video_id, info, board, (method, limit), ports)
    if not selection.moments:
        return Frames(board, selection, (), None)
    rows = moment_rows(found, selection.moments)
    stem = f"frame-{selection.method}-max{limit}-{board.format_id}"
    if sheet:
        # A sheet name fixes its frames: the digest of the selected moments.
        digest = moments_digest(selection.moments)
        stem = f"sheet-{selection.method}-max{limit}-{board.format_id}-{digest}"
    images = write_images(video_id, board, selection.moments, stem, ports)
    state = unread_state(found.track, found.unavailable, found.unread)
    stream = stream_format(info)
    return Frames(board, selection, rows, images, stream, None, state, found.unread)
