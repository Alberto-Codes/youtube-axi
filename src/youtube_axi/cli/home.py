"""The home view: the tool path, the description and the newest videos.

Each list of hints prints as one inline TOON array.

``--compact`` is the output of the session hook: the path, the description,
the number of cached videos and one hint, without the metadata of a video.
"""

import sys
from pathlib import Path

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.video import cached_videos, video_entries
from youtube_axi.cli.commands import DESCRIPTION, HOME_HELP, VIDEO_HINT
from youtube_axi.cli.common import display
from youtube_axi.ports import Cache

HOME_VIDEOS = 10


def show(cache: Cache, compact: bool) -> int:
    """Show the tool path, the description and the newest cached videos.

    Its hints print as one inline TOON array.

    A cache that cannot be read shows no video. ``cached`` counts each video
    directory, as ``cache`` does; the table shows only the videos with valid
    metadata. A table with fewer rows than ``cached`` adds ``shown`` and the
    ``cache --list`` hint. ``compact`` shows only ``cached`` and the video
    hint, and reads no metadata. The exit code is always 0.

    Args:
        cache: The cache port.
        compact: Whether to show the output of the session hook.

    Returns:
        0.
    """
    field("bin", display(Path(sys.argv[0]).absolute()))
    field("description", DESCRIPTION)
    try:
        entries = video_entries(cache.entries())
        videos = None if compact else cached_videos(entries, cache)
    except OSError:
        entries, videos = None, None
    if entries is not None:
        field("cached", len(entries))
    if compact:
        values("help", [VIDEO_HINT])
        return 0
    hints = list(HOME_HELP)
    if videos is not None:
        readable = [(entry, title) for entry, title in videos if title is not None]
        rows = [(entry.video_id, title) for entry, title in readable[:HOME_VIDEOS]]
        if len(rows) < len(videos):
            field("shown", f"{len(rows)} of {len(videos)}")
            hints.insert(
                0,
                f"Run `youtube-axi cache --list` to see all {len(videos)} cached videos",
            )
        table("videos", ("id", "title"), rows)
    values("help", hints)
    return 0
