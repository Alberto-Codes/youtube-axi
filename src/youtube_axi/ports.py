"""Protocols for the external programs, the network, the cache and harness files.

The application layer calls only these protocols. Adapters implement them, and
the CLI wires an adapter to each protocol. ``Programs`` runs an external
program; ``doctor`` and the downloader adapter use it. ``Downloader`` gets the
data of a video or a channel, the top comments of a video, and the results
of a search. ``Cache``
keeps the data, and tells ``doctor`` whether its directory is writable.
``RequestRecord`` keeps the record of caption requests that all commands
share, and holds it for one command at a time.
``FrameCutter`` makes one image file from tiles of storyboard fragments,
makes grey copies of fragments for ``--by scenes``, or cuts one frame from
the video stream; ``StreamRefused`` is a refusal of the
stream. ``Clock`` gives the time and waits, so
that a test does not read the real time and does not sleep.
``Transcriber`` makes a local transcript from an audio file in a temporary
directory, and tells whether its program and its model are on the host;
``TranscribeError`` is a failure of the run.
"""

import dataclasses
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from youtube_axi.domain.frames import Tile


class DownloadError(Exception):
    """The downloader or a direct request did not give the data.

    ``domain.downloader_failure`` translates ``text`` into an error about the
    video.

    Attributes:
        text (str): The error message of the downloader or of the request.
    """

    def __init__(self, text: str) -> None:
        """Record the message.

        Args:
            text: The error message of the downloader or of the request.
        """
        super().__init__(text)
        self.text = text


class Downloader(Protocol):
    """Gets data about one video, one channel or one search from YouTube.

    It also downloads one audio format of a video for a local transcript.
    """

    def metadata(self, video_id: str) -> bytes:
        """Get the metadata of one video, in one request.

        Args:
            video_id: The 11-character video ID.

        Returns:
            The metadata as JSON text.

        Raises:
            DownloadError: The downloader did not give the metadata.
        """
        ...

    def fetch(self, url: str) -> bytes:
        """Get one URL from the metadata with a direct request.

        Args:
            url: A URL from the metadata, for example a caption track.

        Returns:
            The response body.

        Raises:
            DownloadError: The request failed.
        """
        ...

    def channel(self, url: str, count: int) -> bytes:
        """Get the data and the most recent videos of one channel.

        One flat, metadata-only request on the ``/videos`` URL of the channel.

        Args:
            url: The ``/videos`` URL of the channel.
            count: The number of recent videos to get.

        Returns:
            The channel data as JSON text.

        Raises:
            DownloadError: The downloader did not give the data.
        """
        ...

    def comments(self, video_id: str, limit: int) -> bytes:
        """Get the top comments of one video, without replies.

        The response gives the number of comments that it got, not the total.

        Args:
            video_id: The 11-character video ID.
            limit: The maximum number of comments.

        Returns:
            The response as JSON text, with a ``comments`` list.

        Raises:
            DownloadError: The downloader did not give the comments.
        """
        ...

    def audio(self, video_id: str, format_id: str, folder: str) -> tuple[str, int]:
        """Download one audio format of one video into a directory.

        The downloader gets new metadata in the same run, so the stream URL
        is new. No caption request occurs.

        Args:
            video_id: The 11-character video ID.
            format_id: The audio format, for example ``251-4``.
            folder: The temporary directory for the file.

        Returns:
            The path of the audio file and its size in bytes.

        Raises:
            DownloadError: The downloader did not give the audio.
        """
        ...

    def search(self, query: str, limit: int) -> bytes:
        """Get the results of one video search, in one flat request.

        The response has no metadata of each result, and no upload date.

        Args:
            query: The query words.
            limit: The maximum number of results.

        Returns:
            The response as JSON text, with an ``entries`` list.

        Raises:
            DownloadError: The downloader did not give the results.
        """
        ...


@dataclasses.dataclass(frozen=True)
class CacheEntry:
    """One video directory in the cache.

    Attributes:
        video_id (str): The video ID, which is the directory name.
        bytes (int): The size of all files of the video.
        modified (float): The newest modification time of a file, in seconds.
    """

    video_id: str
    bytes: int
    modified: float


class Cache(Protocol):
    """The files of each video in ``<cache root>/<video id>/``."""

    @property
    def root(self) -> str:
        """The cache directory, for display.

        Returns:
            The absolute path of the cache directory.
        """
        ...

    def read(self, video_id: str, name: str) -> bytes | None:
        """Read one file of a video.

        Args:
            video_id: The video ID.
            name: The file name, for example ``info.json``.

        Returns:
            The content, or None when the file does not exist.
        """
        ...

    def write(self, video_id: str, name: str, data: bytes) -> None:
        """Replace one file of a video atomically.

        Args:
            video_id: The video ID.
            name: The file name, for example ``info.json``.
            data: The new content.
        """
        ...

    def entries(self) -> list[CacheEntry]:
        """List the video directories in the cache.

        Returns:
            One entry for each video directory, newest first.
        """
        ...

    def clear(self) -> None:
        """Remove the cache directory. An absent cache is not an error."""
        ...

    def writable(self) -> bool:
        """Tell whether the cache directory accepts a new file.

        Returns:
            True when a test file can be written in the directory and removed.
        """
        ...


class RequestRecord(Protocol):
    """The one file of the caption request record, in the cache directory.

    All commands and sessions on the host share it. ``hold`` gives one
    command at a time the record, also across processes.
    """

    def hold(self, waiting: Callable[[], None]) -> AbstractContextManager[None]:
        """Hold the record for this command until the end of the block.

        Args:
            waiting: Called one time before the wait, when another command
                holds the record.

        Returns:
            A context manager; the record is free again at its end.
        """
        ...

    def read(self) -> bytes | None:
        """Read the record.

        Returns:
            The content, or None when the file does not exist.
        """
        ...

    def write(self, data: bytes) -> None:
        """Replace the record atomically.

        Args:
            data: The new content.
        """
        ...


class ConfigFiles(Protocol):
    """The configuration files of the harnesses, below the home directory.

    Each path is relative to the home directory, for example
    ``.claude/settings.json``. The setup writes the files, and the removal
    writes or deletes them.
    """

    def read(self, path: str) -> str | None:
        """Read one file.

        Args:
            path: File path relative to the home directory.

        Returns:
            The text, or None when the file does not exist.
        """
        ...

    def write(self, path: str, text: str) -> None:
        """Replace one file atomically, and make its directories.

        A file that exists keeps its mode. A new file gets mode 600.

        Args:
            path: File path relative to the home directory.
            text: The new content.
        """
        ...

    def remove(self, path: str) -> None:
        """Delete one file.

        Args:
            path: File path relative to the home directory.
        """
        ...

    def exists(self, path: str) -> bool:
        """Tell whether a file or a directory exists.

        Args:
            path: Path relative to the home directory.

        Returns:
            True when the path exists.
        """
        ...

    def linked(self, path: str) -> bool:
        """Tell whether a different tool manages the file through a link.

        Args:
            path: File path relative to the home directory.

        Returns:
            True when the file, or a directory between it and the home
            directory, is a symbolic link.
        """
        ...


@dataclasses.dataclass(frozen=True)
class ProgramRun:
    """The result of one run of an external program.

    Attributes:
        code (int): The exit code. It has no meaning when ``timed_out`` is true.
        stdout (str): The standard output.
        stderr (str): The standard error.
        timed_out (bool): Whether the program did not complete in time.
    """

    code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False


class Programs(Protocol):
    """The external programs on ``PATH``, for ``doctor`` and the downloader."""

    def run(self, argv: Sequence[str], timeout: float) -> ProgramRun | None:
        """Run one program without input and collect its output.

        The full-size cuts call it from more than one thread, so it must be
        safe to call from threads.

        Args:
            argv: The program name and its arguments.
            timeout: The maximum time in seconds.

        Returns:
            The result, or None when the program is absent or cannot start.
        """
        ...


class CutError(Exception):
    """The frame cutter did not make the image.

    Attributes:
        text (str): What failed, without the name of a program.
    """

    def __init__(self, text: str) -> None:
        """Record the cause.

        Args:
            text: What failed, without the name of a program.
        """
        super().__init__(text)
        self.text = text


class StreamRefused(CutError):
    """The video stream refused the request of the frame cutter.

    For example HTTP 403. A stream URL from a new metadata request can
    operate.
    """


@dataclasses.dataclass(frozen=True)
class CutImage:
    """One JPEG image from the frame cutter.

    Attributes:
        data (bytes): The JPEG file.
        labelled (bool): Whether each frame has its time label. False when
            the cutter cannot write text on this host.
    """

    data: bytes
    labelled: bool


@dataclasses.dataclass(frozen=True)
class CutFrame:
    """One full-size JPEG frame from the video stream.

    Attributes:
        data (bytes): The JPEG file.
        downloaded (int): The bytes that the cutter read from the stream.
    """

    data: bytes
    downloaded: int


class FrameCutter(Protocol):
    """Cuts frames from storyboard fragments or from the video stream."""

    def sheet(
        self, images: Sequence[bytes], tiles: Sequence[Tile], columns: int
    ) -> CutImage:
        """Cut each tile, write its label on it, and put the tiles in a grid.

        Args:
            images: The fragment images, for example WebP files.
            tiles: The frames in order; ``Tile.image`` is an index of
                ``images``.
            columns: The frames in one row of the grid.

        Returns:
            The JPEG image, with labels when the cutter can write text.

        Raises:
            CutError: The cutter is absent, or it did not make the image.
        """
        ...

    def frame(self, url: str, seconds: int) -> CutFrame:
        """Cut the frame at one exact time from the video stream.

        The cutter reads only the part of the stream that the frame needs. It
        keeps no stream data. ``write_full`` calls it from a maximum of
        ``WORKERS`` threads at the same time, so it must be safe to call from
        threads.

        Args:
            url: The stream URL. It never goes into an error or an output.
            seconds: The video time.

        Returns:
            The JPEG frame and the bytes read from the stream.

        Raises:
            StreamRefused: The stream refused the request.
            CutError: The cutter is absent, or it did not make the image.
        """
        ...

    def grey(
        self, images: Sequence[bytes], sizes: Sequence[tuple[int, int]]
    ) -> list[bytes]:
        """Make a small grey copy of each image, to compare the frames.

        Args:
            images: The fragment images, for example WebP files.
            sizes: (width, height) of the copy of each image.

        Returns:
            One copy for each image: one byte for each pixel, row after row.

        Raises:
            CutError: The cutter is absent, or it did not make a copy.
        """
        ...


class Clock(Protocol):
    """The time of the host, and a wait."""

    def now(self) -> float:
        """Give the current time.

        Returns:
            The Unix time in seconds.
        """
        ...

    def sleep(self, seconds: float) -> None:
        """Wait.

        Args:
            seconds: The time to wait.
        """
        ...


class TranscribeError(Exception):
    """The local transcriber did not make the transcript.

    Attributes:
        text (str): What failed, without the name of a program.
    """

    def __init__(self, text: str) -> None:
        """Record the cause.

        Args:
            text: What failed, without the name of a program.
        """
        super().__init__(text)
        self.text = text


class Transcriber(Protocol):
    """Makes a local transcript from the audio of a video, on this host."""

    def absent(self) -> str | None:
        """Tell which part of the local transcriber is absent. No run occurs.

        Returns:
            ``program`` when the program is not on ``PATH``, ``model`` when
            the model files are not in the model cache, or None when both
            are present.
        """
        ...

    def has_model(self) -> bool:
        """Tell whether the model files are in the model cache. No run occurs.

        Returns:
            True when the model is on the host; nothing is downloaded.
        """
        ...

    def workspace(self) -> AbstractContextManager[str]:
        """Make a temporary directory for the audio and the program output.

        Returns:
            A context manager that gives the directory path, and deletes the
            directory with all its files at its end, also after an error.
        """
        ...

    def transcribe(self, audio: str, folder: str, timeout: float) -> bytes:
        """Change the audio to a mono 16 kHz WAV file and transcribe it.

        Args:
            audio: The path of the audio file.
            folder: The temporary directory for the WAV file and the output.
            timeout: The time limit of the transcription, in seconds.

        Returns:
            The JSON output of the program, with ``segments`` and
            ``language``.

        Raises:
            TranscribeError: A program is absent, failed, or did not finish
                in the time limit, or it wrote no output.
        """
        ...
