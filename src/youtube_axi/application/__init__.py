"""Use cases over the ports, one module for each command.

A use case receives its ports as arguments and returns domain values. It does
not print, and it does not import an adapter. ``hooks.install_hooks`` is the
use case of ``setup hooks``; it merges the hook into the harness files.
``unhooks.remove_hooks`` is the use case of ``setup hooks --uninstall``.
``doctor.diagnose`` is the use case of ``doctor``.
``video.load_video`` is the use case of ``video``; it fills the cache once.
``video.video_entries`` selects the cached videos, and ``video.cached_videos``
gives their titles, for the home view and ``cache``.
``channel.load_channel`` is the use case of ``channel``; it keeps the channel
data under the channel ID.
``comments.load_comments`` is the use case of ``comments``;
``comments.cached_comments`` gives ``video`` the comment signal without a
request.
``transcript.load_transcript`` is the use case of ``transcript``; it gets
each language one time. ``local.make_local`` is the use case of
``transcript --local``; it makes a transcript on this host from the audio.
``frames.load_frames`` is the use case of ``frames``;
``frames.write_images`` builds the contact sheets of any list of moments.
This package gives the names that the CLI uses.

Attributes:
    __all__ (list[str]): The names that the CLI and the tests use.
"""

from youtube_axi.application.channel import load_channel
from youtube_axi.application.comments import cached_comments, load_comments
from youtube_axi.application.doctor import diagnose
from youtube_axi.application.frames import load_frames, write_images
from youtube_axi.application.hooks import (
    PLUGIN_MANAGED,
    install_hooks,
    session_start_update,
)
from youtube_axi.application.transcript import load_transcript
from youtube_axi.application.unhooks import remove_hooks, session_start_removal
from youtube_axi.application.video import cached_videos, load_video, video_entries

__all__ = [
    "PLUGIN_MANAGED",
    "cached_comments",
    "cached_videos",
    "diagnose",
    "install_hooks",
    "load_channel",
    "load_comments",
    "load_frames",
    "load_transcript",
    "load_video",
    "remove_hooks",
    "session_start_removal",
    "session_start_update",
    "video_entries",
    "write_images",
]
