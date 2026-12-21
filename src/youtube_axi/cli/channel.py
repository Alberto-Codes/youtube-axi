"""The ``channel`` view: the creator description, the links and the videos.

Each list of hints prints as one inline TOON array.

``--limit`` sets the number of recent videos. A cut list gives ``recent``
and the ``--limit`` hint.
"""

from youtube_axi.adapters.toon import field, section, table, values
from youtube_axi.application.channel import (
    VIDEO_REQUEST,
    load_channel,
    requested_videos,
)
from youtube_axi.cli.arguments import LIMIT_MAX, Invocation
from youtube_axi.cli.common import cache_error
from youtube_axi.domain.channel import (
    NO_LINKS,
    channel_details,
    description_links,
    recent_cut,
    recent_videos,
)
from youtube_axi.ports import Cache, Downloader


def _hints(data: dict, rows: list, cut: bool, more: int) -> list[str]:
    """Give the hints of ``channel``.

    Args:
        data: The channel data.
        rows: The shown videos.
        cut: Whether the description is cut.
        more: The ``--limit`` of the hint for more videos, or 0 for none.

    Returns:
        The ``--full`` hint for a cut description, the ``video`` hint for the
        newest video, and the ``--limit`` hint for a cut list.
    """
    channel_id = data["channel_id"]
    hints = []
    if cut:
        hints.append(
            f"Run `youtube-axi channel {channel_id} --full` to see the "
            "complete description"
        )
    if rows:
        hints.append(
            f"Run `youtube-axi video {rows[0][0]}` to see the metadata and the "
            "signals of a recent video"
        )
    if more:
        hints.append(
            f"Run `youtube-axi channel {channel_id} --limit {more}` to see more "
            "recent videos"
        )
    return hints


def show(invocation: Invocation, downloader: Downloader, cache: Cache) -> int:
    """Show the creator description, the links and the recent videos.

    Its hints print as one inline TOON array.

    ``--limit`` sets the number of videos. A cut list gives ``recent`` and
    the ``--limit`` hint, with twice the limit to a maximum of
    ``LIMIT_MAX``.

    Args:
        invocation: The validated command line; the argument is a channel ID,
            a handle or a video ID.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        0.

    Raises:
        Failure: The data cannot be got, or the cache cannot be written.
    """
    limit = int(invocation.option("--limit") or VIDEO_REQUEST)
    try:
        data = load_channel(invocation.arguments[0], limit, downloader, cache)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    pairs, cut = channel_details(data, "--full" in invocation.flags)
    section("channel", pairs)
    links = description_links(str(data.get("description") or ""))
    if links:
        values("links", links)
    else:
        field("links", NO_LINKS)
    rows = recent_videos(data)[:limit]
    table("videos", ("id", "title", "duration", "views"), rows)
    got = len(data.get("entries") or [])
    recent = recent_cut(
        len(rows), got, requested_videos(data), data.get("playlist_count")
    )
    if not rows:
        field("recent", "0 (the channel has no public videos)")
    elif recent:
        field("recent", recent)
    more = min(limit * 2, LIMIT_MAX) if rows and recent and limit < LIMIT_MAX else 0
    hints = _hints(data, rows, cut, more)
    if hints:
        values("help", hints)
    return 0
