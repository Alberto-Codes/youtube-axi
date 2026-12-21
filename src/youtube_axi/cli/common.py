"""Helpers that several command views share: paths, cache errors, the wait.

A cache write error names the directory and gives the ``XDG_CACHE_HOME`` hint.
Each cache error also gets the offline ``doctor`` hint, which makes no request.
``wait_field`` names the wait before a caption request.
"""

from pathlib import Path

from youtube_axi.adapters.toon import field
from youtube_axi.application.video import Video
from youtube_axi.domain.caption_record import spacing_note
from youtube_axi.domain.failures import OFFLINE_DOCTOR_HINT, Failure

WRITE_HINT = (
    "Run the command again with `XDG_CACHE_HOME=<writable directory>`, or "
    "permit writes to the cache directory"
)


def display(path: Path) -> str:
    """Write a path with the home directory as ``~``.

    The home directory is also found through a symlinked home.

    Args:
        path: The path to show.

    Returns:
        ``~/<rest>`` below the home directory, or else the path.
    """
    for home, candidate in (
        (Path.home(), path),
        (Path.home().resolve(), path.resolve()),
    ):
        if candidate.is_relative_to(home):
            return "~/" + str(candidate.relative_to(home))
    return str(path)


def cache_error(action: str, exc: OSError) -> Failure:
    """Translate an error of the file system into an error about the cache.

    A write error names the cache directory when the cache adapter gives it,
    and its first hint tells how to use a different directory. The cache is
    not moved without a request from the user.

    Args:
        action: ``read``, ``write`` or ``remove``.
        exc: The error of the file system.

    Returns:
        The failure, with the offline ``doctor`` hint, because the cause is on
        this host.
    """
    cause = (exc.strerror or "unknown error").lower()
    if action != "write":
        return Failure(f"cannot {action} the cache: {cause}", (OFFLINE_DOCTOR_HINT,))
    where = f" directory {display(Path(exc.filename))}" if exc.filename else ""
    return Failure(
        f"cannot write the cache{where}: {cause}", (WRITE_HINT, OFFLINE_DOCTOR_HINT)
    )


def wait_field(found: Video) -> None:
    """Write the ``wait`` field when the command waited before the caption request.

    Args:
        found: The video, with the seconds of the wait.
    """
    note = spacing_note(found.waited)
    if note:
        field("wait", note)
