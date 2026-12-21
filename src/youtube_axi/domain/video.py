"""The video ID, the signals and the fields of the ``video`` view.

The signal list reports each signal of a video, with a zero and a cause when
the signal is absent. A caption track that is not available now has the
state of ``unavailable_state``. A track that no command read yet has
``NOT_READ`` in place of its size. ``unread_state`` gives the state of
captions that a command did not read, with ``NO_TRACKS`` for a video
without a track and ``NOT_READ_CAUSE`` for a track that is not in the
cache. The caption signal also gives the number of
other manual tracks, or their language codes when the video language is not
known, and the state of captions with only sound markers. ``url_time``
gives the time of a URL, for example ``&t=90s``, and a playlist URL
without a video gets the hint that the tool reads one video. A live video
has a ``live`` field, and ``unread_signals`` gives each signal its cause.
"""

import re

from youtube_axi.domain.captions import (
    MARKERS_ONLY,
    CaptionTrack,
    other_languages,
    other_manual_tracks,
    unknown_language,
)
from youtube_axi.domain.clock import clock
from youtube_axi.domain.comments import TopComments, comment_signal
from youtube_axi.domain.failures import Hinted

DESCRIPTION_LIMIT = 500
DATE_DIGITS = 8  # YYYYMMDD
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
URL = re.compile(
    r"(?:https?://)?(?:(?:www|m|music)\.)?"
    r"(youtube\.com|youtube-nocookie\.com|youtu\.be)"
    r"(/[^?#]*)?(?:\?([^#]*))?(?:#(.*))?",
    re.IGNORECASE,
)
PATH_PREFIXES = ("/shorts/", "/embed/", "/live/", "/v/")
URL_TIME = re.compile(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", re.IGNORECASE)
PLAYLIST_HINT = (
    "youtube-axi reads one video, not a playlist; give the URL or the "
    "11-character ID of one video of the playlist"
)
NOT_READ = "size not read"
NOT_READ_CAUSE = (
    "frames sends no caption request; run the `transcript` hint to read the track"
)
NO_TRACKS = "0 tracks (the video has no captions)"
SIGNALS = ("captions", "chapters", "heatmap", "comments", "storyboard", "stream")


def video_id(text: str) -> str:
    """Get the video ID from an ID or from a YouTube URL.

    Args:
        text: An 11-character ID, or a watch, ``youtu.be``, ``/shorts/``,
            ``/embed/`` or ``/live/`` URL.

    Returns:
        The 11-character video ID.

    Raises:
        ValueError: The text is not a valid ID, or the URL names no video.
            A playlist URL without a video is ``Hinted``: its hint says that
            the tool reads one video.
    """
    if VIDEO_ID.fullmatch(text):
        return text
    match = URL.fullmatch(text)
    if not match:
        raise ValueError("not a YouTube URL or an 11-character video ID")
    host, path, query = match.group(1).lower(), match.group(2) or "", match.group(3)
    params = dict(part.partition("=")[::2] for part in (query or "").split("&"))
    if host == "youtu.be":
        candidate = path.strip("/")
    elif path.rstrip("/") == "/watch":
        candidate = params.get("v", "")
    elif path.startswith(PATH_PREFIXES):
        candidate = path.split("/")[2]
    else:
        candidate = ""
    if VIDEO_ID.fullmatch(candidate):
        return candidate
    if not candidate and "list" in params:
        raise Hinted("the URL names a playlist and no video", (PLAYLIST_HINT,))
    raise ValueError("the URL names no valid video ID")


def url_time(text: str) -> int | None:
    """Get the time of a YouTube URL, for example ``&t=90s``.

    The time is the ``t`` or the ``start`` parameter of the query, or ``t``
    after ``#``. It is seconds, with or without ``s``, or ``1h2m3s``.

    Args:
        text: A ``<video>`` argument.

    Returns:
        The time in seconds, or None for an ID or a URL without a valid time.
    """
    match = URL.fullmatch(text)
    if not match:
        return None
    parts = "&".join(part for part in (match.group(3), match.group(4)) if part)
    params = dict(part.partition("=")[::2] for part in parts.split("&"))
    value = params.get("t") or params.get("start") or ""
    found = URL_TIME.fullmatch(value)
    if not value or not found:
        return None
    hours, minutes, seconds = (int(group or 0) for group in found.groups())
    return hours * 3600 + minutes * 60 + seconds


def _seconds(value: float) -> str:
    if value >= 1:
        return f"{round(value, 1):g}"
    return f"{value:.2g}"


def _storyboard(info: dict) -> str:
    boards = [
        f
        for f in info.get("formats") or []
        if f.get("ext") == "mhtml" and f.get("width") and f.get("height")
    ]
    if not boards:
        return "none (YouTube made no seek-bar images for this video)"
    best = max(boards, key=lambda f: f["width"] * f["height"])
    size = f"{best['width']}x{best['height']}"
    fps = best.get("fps")
    if not fps:
        return f"{size} and the interval is not given"
    return f"{size} and 1 frame per {_seconds(1 / fps)} s"


def _stream(info: dict) -> str:
    video = [
        f
        for f in info.get("formats") or []
        if f.get("ext") != "mhtml" and f.get("vcodec") not in (None, "none")
    ]
    if video:
        return "available"
    if info.get("_has_drm"):
        return "none (the video has DRM)"
    return "none (YouTube gave no video format)"


def unavailable_state(track: CaptionTrack, cause: str) -> str:
    """Give the state of a caption track that the command cannot get now.

    The kind is ``manual``, ``automatic`` or ``translation``.

    Args:
        track: The caption track.
        cause: Why the track is not available now.

    Returns:
        For example ``en (automatic), not available now (YouTube returned no
        data)``.
    """
    return f"{track.language} ({track.label}), not available now ({cause})"


def unread_state(
    track: CaptionTrack | None, unavailable: str | None, unread: bool = False
) -> str | None:
    """Give the state of the captions when a command did not read a track.

    The value is the value of the caption signal of ``video``, except for a
    track that is not in the cache: ``frames`` sends no caption request.

    Args:
        track: The selected caption track, or None.
        unavailable: The cause when the command cannot get the track now.
        unread: Whether the track is not in the cache and no request for it
            occurred.

    Returns:
        ``NO_TRACKS`` without a track, the ``unavailable_state`` of a track
        that is not available now, ``<language> (<kind>), not read
        (NOT_READ_CAUSE)`` for an unread track, or None for a track that the
        command read.
    """
    if track is None:
        return NO_TRACKS
    if unread:
        return f"{track.language} ({track.label}), not read ({NOT_READ_CAUSE})"
    return unavailable_state(track, unavailable) if unavailable else None


def _captions(
    info: dict,
    track: CaptionTrack | None,
    chars: int | None,
    unavailable: str | None,
    markers: bool,
) -> str:
    """Give the value of the caption signal.

    Args:
        info: The metadata of the video.
        track: The selected caption track, or None.
        chars: The size of the caption text, or None when no command read
            the track; the value then has ``NOT_READ``.
        unavailable: The cause when the command cannot get the track now.
        markers: Whether the automatic captions contain only sound markers.

    Returns:
        For example ``es (manual) 2990 chars and 5 other manual tracks``,
        or ``NO_TRACKS`` without a track. When the video language is not
        known, the clause of ``unknown_language`` replaces the count.
    """
    if track is None:
        return NO_TRACKS
    if unavailable:
        return unavailable_state(track, unavailable)
    size = MARKERS_ONLY if markers else f"{chars} chars"
    if chars is None:
        size = NOT_READ
    codes = other_languages(info, track)
    if codes:
        return f"{track.language} ({track.label}) {size}; {unknown_language(codes)}"
    others = other_manual_tracks(info, track)
    plural = "" if others == 1 else "s"
    more = f" and {others} other manual track{plural}" if others else ""
    return f"{track.language} ({track.label}) {size}{more}"


def signals(
    info: dict,
    track: CaptionTrack | None,
    caption_chars: int | None,
    top: TopComments | None = None,
    unavailable: str | None = None,
    markers: bool = False,
) -> list[tuple[str, str | int]]:
    """Report each signal of a video, with a zero and a cause when absent.

    Args:
        info: The metadata of the video.
        track: The selected caption track, or None.
        caption_chars: The size of the caption text, or None when no
            command read the track.
        top: The cached top comments, or None before ``comments`` runs.
        unavailable: The cause when the command cannot get the track now.
        markers: Whether the automatic captions contain only sound markers.

    Returns:
        (signal, value) pairs in a fixed order.
    """
    captions = _captions(info, track, caption_chars, unavailable, markers)
    chapters = len(info.get("chapters") or [])
    heatmap = len(info.get("heatmap") or [])
    total = info.get("comment_count")
    comments = (
        f"about {total} total (YouTube can round it) and timestamps not read"
        if isinstance(total, int)
        else "no total in the metadata and timestamps not read"
    )
    if top is not None:
        comments = comment_signal(total, top)
    return [
        ("captions", captions),
        ("chapters", chapters or "0 (the creator added no chapters)"),
        (
            "heatmap",
            f"{heatmap} points"
            if heatmap
            else "0 points (YouTube has no replay data for this video)",
        ),
        ("comments", comments),
        ("storyboard", _storyboard(info)),
        ("stream", _stream(info)),
    ]


def unread_signals(cause: str) -> list[tuple[str, str | int]]:
    """Report each signal of a live video as not read, with the cause.

    Args:
        cause: The live state, for example ``the video is live now``.

    Returns:
        (signal, value) pairs in the order of ``signals``.
    """
    return [(name, f"not read ({cause})") for name in SIGNALS]


def details(
    info: dict, full: bool, live: str | None = None
) -> tuple[list[tuple[str, str | int]], bool]:
    """Give the metadata fields of the ``video`` view.

    Args:
        info: The metadata of the video.
        full: Whether to show the complete description.
        live: The ``live`` field of a live video, after ``channel``; None for
            a video that is not live.

    Returns:
        The (field, value) pairs, and whether the description is cut.
    """
    description = info.get("description") or ""
    cut = not full and len(description) > DESCRIPTION_LIMIT
    size = f"{len(description)} chars"
    if cut:
        size += f" and {DESCRIPTION_LIMIT} shown"
    uploaded = str(info.get("upload_date") or "")
    views = info.get("view_count")
    pairs = [
        ("id", info.get("id") or ""),
        ("title", info.get("title") or ""),
        ("channel", info.get("channel") or info.get("uploader") or "unknown"),
        *([("live", live)] if live else []),
        ("duration", clock(info.get("duration"))),
        (
            "uploaded",
            f"{uploaded[:4]}-{uploaded[4:6]}-{uploaded[6:8]}"
            if len(uploaded) == DATE_DIGITS
            else "unknown",
        ),
        ("views", views if isinstance(views, int) else "unknown"),
        ("description", description[:DESCRIPTION_LIMIT] if cut else description),
        ("description_size", size),
    ]
    return pairs, cut


def chapters(info: dict) -> list[tuple[int, str, str]]:
    """List the chapters of a video.

    Args:
        info: The metadata of the video.

    Returns:
        (number, start, title) rows.
    """
    return [
        (n, clock(chapter.get("start_time") or 0), chapter.get("title") or "")
        for n, chapter in enumerate(info.get("chapters") or [], start=1)
    ]
