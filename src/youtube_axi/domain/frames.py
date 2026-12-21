"""The rules of ``frames``: the storyboard, the moments and the image files.

The storyboard geometry comes from the metadata of each video. The moments
come from a method: ``chapters`` and ``interval`` are here,
``domain/scenes.py`` has the rules of ``scenes``, ``domain/moments.py`` the
rules of ``heatmap`` and ``comments``, and ``domain/auto.py`` the order of
``auto`` and the image hint of ``video``. Each moment becomes one
``Tile`` of a storyboard fragment, and the tiles go on contact sheets of a
maximum of ``SHEET_LIMIT`` frames. The name of a sheet contains
``moments_digest`` of its moments, so that a sheet of other moments is never
used again. A storyboard shows a layout when a frame
has ``MIN_PIXELS`` pixels or more, so that 159x90 and a vertical 101x180
count, and 48x27 does not. The image cost is an estimate from the frame
count and the frame size, without a download: a fixed cost for each sheet,
plus a fixed cost and a cost for each pixel for each frame
(``sheet_bytes``). The label of a frame is the start of its interval, and
the picture is from a later moment in the interval, so the ``source`` line
of an output with frames says so (``Storyboard.describe_frames``).
``interval_text`` gives each length of time of the output.
"""

import dataclasses
import hashlib

from youtube_axi.domain.captions import Paragraph
from youtube_axi.domain.clock import clock

SHEET_LIMIT = 20
SHEET_COLUMNS = 4
# 80x45 (3600) and 50x90 (4500) are too small; 159x90 (14310) and
# 101x180 (18180) show a layout.
MIN_PIXELS = 10000
CHAPTER_OFFSET = 5
MIN_CHAPTERS = 2
DEFAULT_MAX = 12
MAX_FRAMES = 100
TEXT_LIMIT = 120
# Fitted to 260 real sheets of 1 to 20 frames of 2026-11-13;
# docs/reference/commands.md has the measurements and the tolerance.
BYTES_PER_SHEET = 2000
BYTES_PER_FRAME = 2600
BYTES_PER_PIXEL = 0.14
SIGNIFICANT_DIGITS = 2
DIGEST_HEX = 8
NO_CHAPTERS = "the creator added no chapters"


@dataclasses.dataclass(frozen=True)
class Storyboard:
    """One storyboard format: a grid of frames in each fragment image.

    ``too_small`` is the size rule on the frame area, and ``duration`` is
    the video time of the fragments, for the long parts of ``scenes``.
    ``describe_frames`` adds the interval that a frame shows to the
    ``source`` line of an output with frames.

    Attributes:
        format_id (str): The format name, for example ``sb0``.
        width (int): The width of one frame in pixels.
        height (int): The height of one frame in pixels.
        columns (int): The frames in one row of a fragment.
        rows (int): The rows of a fragment.
        fps (float): The frames per second of video time.
        fragments (tuple[tuple[str, float], ...]): (URL, duration in seconds)
            of each fragment image.
    """

    format_id: str
    width: int
    height: int
    columns: int
    rows: int
    fps: float
    fragments: tuple[tuple[str, float], ...]

    @property
    def size(self) -> str:
        """The frame size, for example ``160x90``.

        Returns:
            Width and height.
        """
        return f"{self.width}x{self.height}"

    @property
    def frames(self) -> int:
        """The number of frames in all fragments.

        Returns:
            The frame count; the last fragment can be partly full.
        """
        per = self.columns * self.rows
        return sum(min(per, max(1, round(d * self.fps))) for _, d in self.fragments)

    @property
    def too_small(self) -> bool:
        """Whether a frame is too small to show the layout of a screen.

        Returns:
            True below ``MIN_PIXELS`` pixels in one frame.
        """
        return self.width * self.height < MIN_PIXELS

    @property
    def duration(self) -> float:
        """The video time of all fragments.

        Returns:
            The sum of the fragment durations in seconds.
        """
        return sum(seconds for _, seconds in self.fragments)

    def describe(self) -> str:
        """Give the ``source`` line: the frame size and the interval.

        ``interval_text`` gives the precision of the interval.

        Returns:
            For example ``storyboard 160x90 and 1 frame per 4.9 s``.
        """
        return f"storyboard {self.size} and 1 frame per {interval_text(1 / self.fps)} s"

    def describe_frames(self) -> str:
        """Give the ``source`` line of an output with frames.

        A frame shows a moment in its interval, not the second of its
        label; docs/reference/signals.md has the measurement.

        Returns:
            For example ``storyboard 160x90 and 1 frame per 4.9 s; each frame
            shows a moment in the 4.9 s after its label``.
        """
        interval = interval_text(1 / self.fps)
        return (
            f"{self.describe()}; each frame shows a moment in the {interval} s "
            "after its label"
        )


def interval_text(interval: float) -> str:
    """Give a length of time in seconds with the precision of the output.

    Args:
        interval: The seconds.

    Returns:
        One decimal from 1 second, for example ``4.9`` or ``341``, and two
        significant digits below 1 second, for example ``0.05``.
    """
    return f"{round(interval, 1):g}" if interval >= 1 else f"{interval:.2g}"


def storyboard(info: dict) -> Storyboard | None:
    """Select the storyboard format of a video with the largest frames.

    The frame area decides, so that the format of a vertical video with the
    tallest frames wins over a wider format with smaller frames.

    Args:
        info: The metadata of the video.

    Returns:
        The format, or None when the video has no usable storyboard.
    """
    keys = ("width", "height", "columns", "rows", "fps", "fragments")
    boards = [
        f
        for f in info.get("formats") or []
        if f.get("ext") == "mhtml" and all(f.get(key) for key in keys)
    ]
    if not boards:
        return None
    best = max(boards, key=lambda f: (f["width"] * f["height"], f["width"]))
    return Storyboard(
        str(best.get("format_id") or "sb"),
        int(best["width"]),
        int(best["height"]),
        int(best["columns"]),
        int(best["rows"]),
        float(best["fps"]),
        tuple(
            (str(item.get("url") or ""), float(item.get("duration") or 0))
            for item in best["fragments"]
        ),
    )


@dataclasses.dataclass(frozen=True)
class Tile:
    """One frame in one fragment image, and the label to write on it.

    Attributes:
        image (int): The index of the fragment image in the list that the
            frame cutter gets.
        x (int): The left edge in pixels.
        y (int): The top edge in pixels.
        width (int): The width in pixels.
        height (int): The height in pixels.
        label (str): The time to write on the frame, for example ``4:32``.
    """

    image: int
    x: int
    y: int
    width: int
    height: int
    label: str


def locate(board: Storyboard, seconds: float) -> tuple[int, int, int]:
    """Find the frame that shows a time.

    Args:
        board: The storyboard format.
        seconds: The video time.

    Returns:
        (fragment number, left edge, top edge) of the last frame at or
        before the time.
    """
    index = min(max(int(seconds * board.fps), 0), board.frames - 1)
    fragment, cell = divmod(index, board.columns * board.rows)
    row, column = divmod(cell, board.columns)
    return fragment, column * board.width, row * board.height


@dataclasses.dataclass(frozen=True)
class Selection:
    """The moments of one method, and why the method was used.

    Attributes:
        method (str): ``heatmap``, ``comments``, ``chapters``, ``scenes`` or
            ``interval``.
        reason (str): What the method found, or why it has no moment.
        moments (tuple[int, ...]): The times in seconds, in time order.
        auto (bool): Whether ``auto`` selected the method.
        skipped (tuple[tuple[str, str], ...]): (method, reason) of each
            earlier method of the order that ``auto`` did not use.
        alternative (str | None): For a method without a moment, the first
            method of the order that has data.
    """

    method: str
    reason: str
    moments: tuple[int, ...]
    auto: bool = False
    skipped: tuple[tuple[str, str], ...] = ()
    alternative: str | None = None

    @property
    def summary(self) -> str:
        """The ``frames`` line.

        Returns:
            For example ``9 from chapters (auto: the video has 9 chapters)``.
        """
        prefix = "auto: " if self.auto else ""
        return f"{len(self.moments)} from {self.method} ({prefix}{self.reason})"


def _spread(count: int, limit: int) -> list[int]:
    # Indexes at equal steps, the first and the last included.
    if count <= limit:
        return list(range(count))
    if limit == 1:
        return [0]
    return sorted({round(i * (count - 1) / (limit - 1)) for i in range(limit)})


def _chapter_moments(info: dict, limit: int) -> list[int]:
    chapters = info.get("chapters") or []
    duration = float(info.get("duration") or 0)
    moments = []
    for index in _spread(len(chapters), limit):
        start = float(chapters[index].get("start_time") or 0)
        end = float(chapters[index].get("end_time") or duration or start)
        if end - start >= 2 * CHAPTER_OFFSET:
            moments.append(int(start + CHAPTER_OFFSET))
        else:
            moments.append(int((start + end) / 2))
    return moments


def _interval_moments(duration: float, frames: int, limit: int) -> list[int]:
    count = max(min(limit, frames), 1)
    return [int((i + 0.5) * duration / count) for i in range(count)]


def select_moments(
    info: dict, board: Storyboard | None, method: str, limit: int
) -> Selection:
    """Select the moments of ``chapters`` or ``interval``.

    Without a storyboard, for ``--full-size``, ``interval`` gives ``limit``
    moments.

    Args:
        info: The metadata of the video.
        board: The storyboard format, or None.
        method: ``chapters`` or ``interval``.
        limit: The maximum number of moments.

    Returns:
        The method, the reason and the moments; ``chapters`` has no moment
        for a video without chapters. The reason of ``chapters`` names the
        steps when it leaves out chapters, and the reason of ``interval``
        gives the length of one part, for example ``1 frame per 56.8 s``.
    """
    if method == "chapters":
        count = len(info.get("chapters") or [])
        if not count:
            return Selection(method, NO_CHAPTERS, ())
        moments = _chapter_moments(info, limit)
        reason = f"the video has {count} chapters"
        if len(moments) < count:
            reason += f", {len(moments)} at equal steps"
        return Selection(method, reason, tuple(moments))
    duration = float(info.get("duration") or 0)
    frames = board.frames if board else limit
    moments = _interval_moments(duration, frames, limit)
    step = interval_text(duration / len(moments))
    return Selection(method, f"1 frame per {step} s", tuple(moments))


def chapter_at(info: dict, seconds: float) -> int | str:
    """Give the chapter number at a time.

    Args:
        info: The metadata of the video.
        seconds: The video time.

    Returns:
        The number from 1, or ``-`` for a video without chapters.
    """
    starts = [float(c.get("start_time") or 0) for c in info.get("chapters") or []]
    if not starts:
        return "-"
    return max(sum(1 for start in starts if start <= seconds), 1)


def text_at(items: list[Paragraph], seconds: float) -> str:
    """Give the transcript text from a time, cut to ``TEXT_LIMIT``.

    The paragraphs must break at each moment, so that a paragraph starts at
    the first caption event of the moment.

    Args:
        items: The paragraphs of the transcript, with a break at each moment.
        seconds: The video time.

    Returns:
        The text of the first paragraph that starts at or after the time, or
        of the last paragraph; ``-`` without paragraphs.
    """
    if not items:
        return "-"
    after = [item for item in items if item.start >= seconds]
    text = (after[0] if after else items[-1]).text
    if len(text) <= TEXT_LIMIT:
        return text
    space = text.rfind(" ", 0, TEXT_LIMIT - 3)
    return text[: space if space > 0 else TEXT_LIMIT - 3] + " ..."


def groups(moments: tuple[int, ...], sheet: bool) -> list[tuple[int, ...]]:
    """Divide the moments into image files.

    Args:
        moments: The times in seconds, in time order.
        sheet: Whether the frames go on contact sheets.

    Returns:
        The moments of each file: a maximum of ``SHEET_LIMIT`` for a sheet,
        or one for each file.
    """
    size = SHEET_LIMIT if sheet else 1
    return [moments[i : i + size] for i in range(0, len(moments), size)]


def covers(group: tuple[int, ...]) -> str:
    """Give the time range of one file.

    Args:
        group: The moments of the file.

    Returns:
        ``<first>-<last>``, or one time for one moment.
    """
    first, last = clock(group[0]), clock(group[-1])
    return first if first == last else f"{first}-{last}"


def moments_digest(moments: tuple[int, ...]) -> str:
    """Give a short stable name part for an ordered list of moments.

    A contact sheet of a method is named by the method and ``--max``. The
    digest adds the selected moments, so that a new selection rule, a new
    heatmap or new comments give a new file, and an old sheet of other
    moments is not used again.

    Args:
        moments: The times in seconds, in time order.

    Returns:
        ``DIGEST_HEX`` hexadecimal characters of the SHA-256 digest of the
        times, for example ``3f9a0c12``.
    """
    text = ",".join(str(moment) for moment in moments)
    return hashlib.sha256(text.encode()).hexdigest()[:DIGEST_HEX]


def file_name(stem: str, group: tuple[int, ...], number: int, labelled: bool) -> str:
    """Give the name of one image file.

    Args:
        stem: The kind, the method, the parameters and the format, for example
            ``sheet-chapters-max12-sb0``.
        group: The moments of the file.
        number: The number of the file, from 1.
        labelled: Whether the frames have time labels.

    Returns:
        ``<stem>-<number>.jpg`` for a sheet, ``<stem>-<seconds>s.jpg`` for one
        frame, with ``-plain`` before ``.jpg`` without labels.
    """
    part = str(number) if stem.startswith("sheet-") else f"{group[0]}s"
    return f"{stem}-{part}{'' if labelled else '-plain'}.jpg"


def sheet_columns(count: int) -> int:
    """Give the number of frames in one row of a sheet.

    Args:
        count: The frames on the sheet.

    Returns:
        A maximum of ``SHEET_COLUMNS``.
    """
    return max(min(count, SHEET_COLUMNS), 1)


def sheet_bytes(count: int, width: int, height: int) -> int:
    """Estimate the bytes of the contact sheets of some frames.

    Each sheet of a maximum of ``SHEET_LIMIT`` frames costs
    ``BYTES_PER_SHEET``. Each frame costs ``BYTES_PER_FRAME`` plus
    ``BYTES_PER_PIXEL`` for each of its pixels. The result has two
    significant digits.

    Args:
        count: The number of frames.
        width: The width of one frame in pixels.
        height: The height of one frame in pixels.

    Returns:
        The estimate in bytes.
    """
    sheets = -(-count // SHEET_LIMIT)
    size = sheets * BYTES_PER_SHEET + count * (
        BYTES_PER_FRAME + BYTES_PER_PIXEL * width * height
    )
    digits = len(str(int(size)))
    return int(round(size, min(SIGNIFICANT_DIGITS - digits, 0)))
