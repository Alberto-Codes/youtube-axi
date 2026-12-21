"""The ``cache`` and ``cache clear`` views; ``cache --list`` lists the videos.

Each list of hints prints as one inline TOON array. ``cache clear`` of an
empty or absent cache adds a ``note`` that says it changed nothing.
"""

from pathlib import Path

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.video import cached_videos, video_entries
from youtube_axi.cli.common import cache_error, display
from youtube_axi.ports import Cache

NO_TITLE = "unknown (the cached metadata is not valid)"
NO_OP = "the cache was already empty (no-op)"
CLEAR_HINT = "Run `youtube-axi cache clear` to remove the cache"
LIST_HINT = (
    "Run `youtube-axi cache --list` to see the id and the title of each cached video"
)


def show(clear: bool, cache: Cache, listed: bool = False) -> int:
    """Show the cache size, or remove the cache and report what it removed.

    Its hints print as one inline TOON array. A clear of an empty or absent
    cache keeps the zero counts and adds the ``note`` line ``NO_OP``: the
    state already exists, and the clear changed nothing.

    A directory named with a channel ID counts as a channel, not a video.
    ``listed`` adds the ``list`` table: each video, newest first, not cut.

    Args:
        clear: Whether to remove the cache.
        cache: The cache port.
        listed: Whether to list each cached video.

    Returns:
        0. An empty or absent cache is a success.

    Raises:
        Failure: The cache cannot be read or removed.
    """
    try:
        entries = cache.entries()
        videos = video_entries(entries)
        titles = cached_videos(videos, cache) if listed else []
        if clear:
            cache.clear()
    except OSError as exc:
        raise cache_error("remove" if clear else "read", exc) from exc
    field("cleared" if clear else "cache", display(Path(cache.root)))
    field("videos", len(videos))
    field("channels", len(entries) - len(videos))
    field("bytes", sum(entry.bytes for entry in entries))
    if clear and not entries:
        field("note", NO_OP)
    if listed:
        rows = [(entry.video_id, NO_TITLE if t is None else t) for entry, t in titles]
        table("list", ("id", "title"), rows)
    if entries and not clear:
        values(
            "help", [CLEAR_HINT] if listed or not videos else [LIST_HINT, CLEAR_HINT]
        )
    return 0
