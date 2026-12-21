"""The channel forms, the links and the recent videos of ``channel``.

``recent_videos`` gives each valid entry; the view cuts the list at
``--limit``, and ``recent_cut`` tells whether the list is cut.
``channel_failure`` gives a channel that does not exist the hint to give a
video of the channel.
"""

import re

from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import DOCTOR_HINT, Failure, downloader_failure
from youtube_axi.domain.video import DESCRIPTION_LIMIT, video_id

CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
HANDLE = re.compile(r"@[\w.-]{3,30}")
CHANNEL_URL = re.compile(
    r"(?:https?://)?(?:(?:www|m)\.)?youtube\.com/"
    r"(?:(@[\w.-]{3,30})|channel/(UC[A-Za-z0-9_-]{22}))"
    r"(?:/[^?#]*)?(?:[?#].*)?",
    re.IGNORECASE,
)
LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
LINK_END = ".,;:!?)]}'\""
RECENT_VIDEOS = 10
NO_LINKS = "none (the description has no URLs and YouTube gives no link list)"
UNKNOWN_CHANNEL = "this channel does not exist"
CHANNEL_DATA = "cannot get the data of this channel"
UNKNOWN_CHANNEL_HINT = (
    "Correct the handle or the channel ID, or run `youtube-axi channel <video>` "
    "with a video of the channel"
)


def channel_target(text: str) -> str:
    """Get the channel ID, the handle or the video ID that names a channel.

    Args:
        text: A ``<video>``, a handle that starts with ``@``, a channel URL
            or a channel ID.

    Returns:
        A channel ID (``UC`` and 22 characters), a handle that starts with
        ``@``, or an 11-character video ID.

    Raises:
        ValueError: The text names no channel and no video.
    """
    if HANDLE.fullmatch(text) or CHANNEL_ID.fullmatch(text):
        return text
    match = CHANNEL_URL.fullmatch(text)
    if match:
        return match.group(1) or match.group(2)
    try:
        return video_id(text)
    except ValueError:
        raise ValueError(
            "not a video, a handle that starts with @, a channel URL or a channel ID"
        ) from None


def channel_failure(text: str) -> Failure:
    """Translate a downloader message about a channel into an error.

    The table of ``downloader_failure`` applies, except that HTTP 404 and
    400 mean that the channel does not exist, and a message about a video
    becomes a message about the channel. The hints of a video row are about
    the video, so the channel message gets the ``doctor`` hint. A channel
    that does not exist gets the hint to give a video of the channel.

    Args:
        text: The error message of the downloader.

    Returns:
        The failure, with the hints of its row or of the channel.
    """
    lowered = text.lower()
    if "http error 404" in lowered or "http error 400" in lowered:
        return Failure(UNKNOWN_CHANNEL, (UNKNOWN_CHANNEL_HINT,))
    failure = downloader_failure(text)
    if "this video" in str(failure):
        return Failure(CHANNEL_DATA, (DOCTOR_HINT,))
    return failure


def description_links(description: str) -> list[str]:
    """Find the URLs in a channel description.

    Args:
        description: The description text.

    Returns:
        The URLs in their order, without duplicates and without the
        punctuation that ends a sentence.
    """
    found: list[str] = []
    for match in LINK.finditer(description):
        url = match.group().rstrip(LINK_END)
        if url not in found:
            found.append(url)
    return found


def channel_details(data: dict, full: bool) -> tuple[list[tuple[str, str | int]], bool]:
    """Give the fields of the ``channel`` view.

    With the ``/videos`` URL the title is ``<name> - Videos``, so the name
    comes from ``channel``.

    Args:
        data: The channel data of the downloader.
        full: Whether to show the complete description.

    Returns:
        The (field, value) pairs, and whether the description is cut.
    """
    description = data.get("description") or ""
    cut = not full and len(description) > DESCRIPTION_LIMIT
    size = f"{len(description)} chars"
    if cut:
        size += f" and {DESCRIPTION_LIMIT} shown"
    handle = str(data.get("uploader_id") or "")
    followers = data.get("channel_follower_count")
    pairs = [
        ("id", data.get("channel_id") or data.get("id") or ""),
        ("name", data.get("channel") or data.get("uploader") or "unknown"),
        (
            "handle",
            handle if handle.startswith("@") else "none (the channel has no handle)",
        ),
        (
            "subscribers",
            f"about {followers} (YouTube can round it)"
            if isinstance(followers, int)
            else "unknown (YouTube hides the count for this channel)",
        ),
        ("description", description[:DESCRIPTION_LIMIT] if cut else description),
        ("description_size", size),
    ]
    return pairs, cut


def recent_videos(data: dict) -> list[tuple[str, str, str, str | int]]:
    """List the recent videos of a channel in the data, newest first.

    The flat list gives no upload date. An entry without an ID is not shown.

    Args:
        data: The channel data of the downloader.

    Returns:
        (id, title, duration, views) rows, one for each valid entry.
    """
    rows = []
    for entry in data.get("entries") or []:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        views = entry.get("view_count")
        rows.append(
            (
                str(entry["id"]),
                str(entry.get("title") or ""),
                clock(entry.get("duration")),
                views if isinstance(views, int) else "unknown",
            )
        )
    return rows


def recent_cut(shown: int, got: int, requested: int, total: object) -> str:
    """Tell whether the list of recent videos is cut.

    The total is known when the data gives it, or when the request got fewer
    videos than it asked for: then the data has all videos of the channel.

    Args:
        shown: The number of videos in the list.
        got: The number of entries in the data.
        requested: The number of videos that the request asked for.
        total: ``playlist_count`` of the data.

    Returns:
        ``<shown> of <total>``, ``the first <shown>, YouTube gives no
        total``, or "" when the list shows all videos.
    """
    if not isinstance(total, int) or isinstance(total, bool):
        total = got if got < requested else None
    if total is None:
        return f"the first {shown}, YouTube gives no total"
    return f"{shown} of {total}" if shown < total else ""
