"""The ``Cache`` port on the file system, below the XDG cache directory.

``FileRecord`` is the ``RequestRecord`` port: the record of caption
requests, one file in the cache directory, and ``LOCK_FILE`` beside it for
an exclusive lock while one command reads and writes the record. The lock is
``fcntl.flock``, or ``msvcrt.locking`` on Windows, which has no ``fcntl``.
``FileCache.clear`` keeps both, because they describe the limit of the
host, not the data of a video.
Only lock contention causes a wait on Windows. Other errors propagate.
"""

import contextlib
import errno
import os
import shutil
import sys
import time
import uuid
from collections.abc import Callable, Generator
from pathlib import Path
from typing import IO

from youtube_axi.domain.caption_record import RECORD_FILE
from youtube_axi.ports import CacheEntry

NAME = "youtube-axi"
LOCK_FILE = "caption-requests.lock"
LOCK_POLL_SECONDS = 0.1

if sys.platform == "win32":
    import msvcrt

    def acquire(handle: IO[str], block: bool) -> None:
        """Take an exclusive lock on the first byte of the lock file.

        ``msvcrt.locking`` gives up after ten seconds in its waiting mode,
        so the wait is a poll of the mode that does not wait.

        Args:
            handle: The open lock file.
            block: Wait for the lock when another command holds it.

        Raises:
            BlockingIOError: Another command holds the lock, and ``block``
                is False.
        """
        while True:
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                if exc.errno != errno.EACCES:
                    raise
                if not block:
                    raise BlockingIOError(exc.errno, exc.strerror) from exc
                time.sleep(LOCK_POLL_SECONDS)
            else:
                return

    def release(handle: IO[str]) -> None:
        """Free the lock that ``acquire`` took.

        Args:
            handle: The open lock file.
        """
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def acquire(handle: IO[str], block: bool) -> None:
        """Take an exclusive ``fcntl.flock`` on the lock file.

        Args:
            handle: The open lock file.
            block: Wait for the lock when another command holds it.

        Raises:
            BlockingIOError: Another command holds the lock, and ``block``
                is False.
        """
        fcntl.flock(handle, fcntl.LOCK_EX if block else fcntl.LOCK_EX | fcntl.LOCK_NB)

    def release(handle: IO[str]) -> None:
        """Free the lock that ``acquire`` took.

        Args:
            handle: The open lock file.
        """
        fcntl.flock(handle, fcntl.LOCK_UN)


def cache_root(environ: dict[str, str], home: Path) -> Path:
    """Find the cache directory of the tool.

    Args:
        environ: The environment variables.
        home: The home directory.

    Returns:
        ``$XDG_CACHE_HOME/youtube-axi`` when the variable is an absolute
        path, or else ``~/.cache/youtube-axi``.
    """
    base = environ.get("XDG_CACHE_HOME", "")
    if base and Path(base).is_absolute():
        return Path(base) / NAME
    return home / ".cache" / NAME


def replace(target: Path, data: bytes, root: Path) -> None:
    """Replace one file atomically, and make its directory.

    Args:
        target: The file.
        data: The new content.
        root: The cache directory, for the error.

    Raises:
        OSError: The file cannot be written. Its ``filename`` is the cache
            directory, so that the error can name the directory.
    """
    partial = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        partial.write_bytes(data)
        os.replace(partial, target)
    except OSError as exc:
        raise OSError(exc.errno, exc.strerror, str(root)) from exc
    finally:
        partial.unlink(missing_ok=True)


class FileRecord:
    """The ``RequestRecord`` port: ``RECORD_FILE`` in the cache directory.

    Attributes:
        path (Path): The cache directory.
    """

    def __init__(self, path: Path) -> None:
        """Keep the cache directory. The file is made on the first write.

        Args:
            path: The cache directory.
        """
        self.path = path

    def read(self) -> bytes | None:
        """Read the record.

        Returns:
            The content, or None when the file does not exist.
        """
        try:
            return (self.path / RECORD_FILE).read_bytes()
        except FileNotFoundError:
            return None

    def write(self, data: bytes) -> None:
        """Replace the record atomically.

        Args:
            data: The new content.
        """
        replace(self.path / RECORD_FILE, data, self.path)

    @contextlib.contextmanager
    def hold(self, waiting: Callable[[], None]) -> Generator[None]:
        """Hold an exclusive lock on ``LOCK_FILE`` until the end of the block.

        The lock is ``fcntl.flock``, or ``msvcrt.locking`` on Windows: other
        processes and other threads with their own open file wait for it.
        The kernel frees it when the process ends, also after a crash.

        Args:
            waiting: Called one time before the wait, when another command
                holds the lock.

        Yields:
            Nothing; the command holds the record in the block.

        Raises:
            OSError: The lock file cannot be made. Its ``filename`` is the
                cache directory.
        """
        try:
            self.path.mkdir(parents=True, exist_ok=True)
            handle = (self.path / LOCK_FILE).open("a")
        except OSError as exc:
            raise OSError(exc.errno, exc.strerror, str(self.path)) from exc
        with handle:
            try:
                acquire(handle, block=False)
            except BlockingIOError:
                waiting()
                acquire(handle, block=True)
            try:
                yield
            finally:
                release(handle)


class FileCache:
    """The ``Cache`` port: one directory for each video.

    A write error carries the cache directory, and ``writable`` tests the
    directory for ``doctor``.

    Attributes:
        path (Path): The cache directory.
    """

    def __init__(self, path: Path) -> None:
        """Keep the cache directory. The directory is made on the first write.

        Args:
            path: The cache directory.
        """
        self.path = path

    @property
    def root(self) -> str:
        """The cache directory, for display.

        Returns:
            The absolute path of the cache directory.
        """
        return str(self.path)

    def read(self, video_id: str, name: str) -> bytes | None:
        """Read one file of a video.

        Args:
            video_id: The video ID.
            name: The file name, for example ``info.json``.

        Returns:
            The content, or None when the file does not exist.
        """
        try:
            return (self.path / video_id / name).read_bytes()
        except FileNotFoundError:
            return None

    def write(self, video_id: str, name: str, data: bytes) -> None:
        """Replace one file of a video atomically, through ``replace``.

        Args:
            video_id: The video ID.
            name: The file name, for example ``info.json``.
            data: The new content.

        Raises:
            OSError: The file cannot be written. Its ``filename`` is the cache
                directory, so that the error can name the directory.
        """
        replace(self.path / video_id / name, data, self.path)

    def entries(self) -> list[CacheEntry]:
        """List the video directories in the cache.

        Returns:
            One entry for each video directory, newest first.
        """
        if not self.path.is_dir():
            return []
        found = []
        for directory in self.path.iterdir():
            if not directory.is_dir() or directory.is_symlink():
                continue
            stats = [item.stat() for item in directory.rglob("*") if item.is_file()]
            found.append(
                CacheEntry(
                    directory.name,
                    sum(s.st_size for s in stats),
                    max((s.st_mtime for s in stats), default=0.0),
                )
            )
        return sorted(found, key=lambda e: e.modified, reverse=True)

    def clear(self) -> None:
        """Remove the data in the cache directory, but keep the request record.

        The record and its lock file stay. Without a record, the directory
        goes too. An absent cache is not an
        error.
        """
        if not self.path.exists():
            return
        if not (self.path / RECORD_FILE).is_file():
            shutil.rmtree(self.path)
            return
        for item in self.path.iterdir():
            if item.name in (RECORD_FILE, LOCK_FILE):
                continue
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item)
            else:
                item.unlink()

    def writable(self) -> bool:
        """Make the directory, and write and remove one test file in it.

        A real write is the test, because a sandbox can refuse a write that
        the permission bits allow.

        Returns:
            True when the test file was written and removed.
        """
        probe = self.path / f".writable.{uuid.uuid4().hex}.tmp"
        try:
            self.path.mkdir(parents=True, exist_ok=True)
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            return False
        return True
