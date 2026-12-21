"""The rules of ``frames --full-size``: the stream format and its cost.

The format is the video-only format with a direct HTTPS URL, of 720 lines or
the nearest smaller number of lines. The lines are the shorter side of the
frame, so that a vertical video of 720x1280 has 720 lines. At the same
number of lines, the codec
order is VP9, AV1, H.264: each frame cutter build decodes VP9 without an
external library. The URL has an ``expire`` time, and the format has an
``available_at`` time before which YouTube refuses the URL. A stream URL
contains the IP address of the host, so no rule here puts it in a text.
"""

import dataclasses
import re

from youtube_axi.domain.clock import clock

MAX_LINES = 720
# The codec prefix of the metadata: (place in the order, name in the output).
CODECS = {
    "vp09": (0, "vp9"),
    "vp9": (0, "vp9"),
    "av01": (1, "av1"),
    "avc1": (2, "h264"),
}
FULL_MAX = 4
# Measured on 2026-11-12: 122003 to 513020 bytes for one 720-line VP9 frame,
# rounded to the upper value; docs/reference/commands.md has the table.
FRAME_COST = 500000
EXPIRE = re.compile(r"[?&]expire=(\d+)")


@dataclasses.dataclass(frozen=True)
class StreamFormat:
    """One video-only format of the video stream.

    Attributes:
        format_id (str): The format name, for example ``247``.
        codec (str): The codec name of the output, for example ``vp9``.
        width (int): The frame width in pixels.
        height (int): The frame height in pixels.
        url (str): The stream URL. Never put it in an output or an error.
        expire (int | None): The Unix time when the URL expires, or None.
        available_at (float | None): The Unix time before which YouTube
            refuses the URL, or None.
    """

    format_id: str
    codec: str
    width: int
    height: int
    url: str = dataclasses.field(repr=False)
    expire: int | None
    available_at: float | None

    @property
    def size(self) -> str:
        """The frame size, for example ``1280x720``.

        Returns:
            Width and height.
        """
        return f"{self.width}x{self.height}"

    def describe(self) -> str:
        """Give the ``source`` line of a full-size output.

        Returns:
            For example ``video stream 1280x720 (vp9)``.
        """
        return f"video stream {self.size} ({self.codec})"


def _lines(item: dict) -> int:
    # The shorter side of the frame: the lines of a wide or a vertical video.
    return min(int(item.get("width") or 0), int(item.get("height") or 0))


def _codec(item: dict) -> tuple[int, str] | None:
    # The CODECS entry of the format, or None for a format that is not usable.
    codec = str(item.get("vcodec") or "none")
    usable = (
        item.get("protocol") == "https"
        and str(item.get("acodec") or "none") == "none"
        and str(item.get("url") or "").startswith("https://")
        and 0 < _lines(item) <= MAX_LINES
    )
    return CODECS.get(codec.partition(".")[0]) if usable else None


def stream_format(info: dict) -> StreamFormat | None:
    """Select the format that ``--full-size`` cuts frames from.

    Args:
        info: The metadata of the video.

    Returns:
        The format of the most lines up to ``MAX_LINES``, with the first codec
        of ``CODECS`` at the same number of lines; None without such a format.
        The lines are the shorter side, so that a vertical video of 720x1280
        counts as 720 lines.
    """
    ranked = [
        (_lines(item), -codec[0], codec[1], item)
        for item in info.get("formats") or []
        if (codec := _codec(item)) is not None
    ]
    if not ranked:
        return None
    _, _, name, best = max(ranked, key=lambda entry: entry[:2])
    url = str(best["url"])
    expire = EXPIRE.search(url)
    available = best.get("available_at")
    return StreamFormat(
        str(best.get("format_id") or "stream"),
        name,
        int(best["width"]),
        int(best["height"]),
        url,
        int(expire.group(1)) if expire else None,
        float(available) if available else None,
    )


def stream_absence(info: dict) -> str:
    """Give the reason of the full-size empty state.

    Args:
        info: The metadata of a video without a usable stream format.

    Returns:
        For example ``the video has DRM``.
    """
    if info.get("_has_drm"):
        return "the video has DRM"
    return f"YouTube gave no video format of {MAX_LINES} lines or fewer"


def full_hint(chosen: StreamFormat | None, video_id: str, seconds: float) -> str | None:
    """Give the full-size hint of one frame at one time, without a download.

    Args:
        chosen: The stream format of the video, or None.
        video_id: The video ID.
        seconds: The time of the frame.

    Returns:
        The hint with the measured cost of one frame, or None without a
        usable stream format.
    """
    if chosen is None:
        return None
    time = clock(seconds)
    return (
        "If you must read text on the screen, run "
        f"`youtube-axi frames {video_id} --at {time} --full-size` to cut "
        f"1 frame of {chosen.size} at {time} from the video stream, "
        f"about {FRAME_COST} bytes"
    )
