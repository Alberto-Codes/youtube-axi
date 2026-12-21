"""The ``Downloader`` port on the external downloader and direct requests.

The downloader runs through the ``Programs`` port, the same port as ``doctor``.

The invocations, for a video, a channel and a search, use the downloader
flags of this adapter. The channel request asks for the
number of videos that the application gives, 10 by default.
A failure raises ``DownloadError`` with the last error line of the
downloader; the application translates it. The text never reaches the output.
The HTTP status of a rate limit is a named constant. A direct request
accepts only an ``https`` or ``http`` URL. ``audio`` downloads one audio
format into a directory that the caller gives and deletes; the downloader
prints the path of the file.
"""

import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from youtube_axi.ports import DownloadError, Programs

PROGRAM = "yt-dlp"
METADATA = ("--ignore-config", "--no-progress", "-J", "--skip-download", "--")
CHANNEL = ("--ignore-config", "--no-progress", "-J", "--flat-playlist")
SEARCH = (*CHANNEL, "--")
TIMEOUT = 120
# The audio download: no .part file, the path of the file on stdout.
AUDIO = (
    "--ignore-config",
    "--no-progress",
    "--no-playlist",
    "--no-part",
    "--no-simulate",
    "--print",
    "after_move:filepath",
)
# Measured: 6.7 s for 935 s of audio.
AUDIO_TIMEOUT = 600
NO_AUDIO_FILE = "the downloader wrote no audio file"
FETCH_TIMEOUT = 30
TOO_MANY_REQUESTS = 429
SCHEMES = ("https", "http")


def last_error(stderr: str) -> str:
    """Select the message of a failed downloader run.

    Args:
        stderr: The standard error of the downloader.

    Returns:
        The last ``ERROR:`` line, or else the last line that is not empty.
    """
    lines = [line for line in stderr.splitlines() if line.strip()]
    errors = [line for line in lines if line.startswith("ERROR:")]
    return (errors or lines or ["the downloader failed without a message"])[-1]


class YtDlp:
    """The ``Downloader`` port on the downloader program.

    ``metadata``, ``channel``, ``comments``, ``search`` and ``audio`` run
    the program; ``fetch`` is a direct request.

    Attributes:
        programs (Programs): The port that runs the program.
        program (str): The program name or path.
    """

    def __init__(self, programs: Programs, program: str = PROGRAM) -> None:
        """Keep the program runner and the program name.

        Args:
            programs: The port that runs the program.
            program: The program name or path.
        """
        self.programs = programs
        self.program = program

    def metadata(self, video_id: str) -> bytes:
        """Get the metadata of one video, in one request.

        Args:
            video_id: The 11-character video ID.

        Returns:
            The metadata as JSON text.

        Raises:
            DownloadError: The program is absent, timed out or failed.
        """
        done = self.programs.run((self.program, *METADATA, video_id), TIMEOUT)
        if done is None:
            raise DownloadError("downloader not found")
        if done.timed_out:
            raise DownloadError("network failure: the downloader timed out")
        if done.code != 0:
            raise DownloadError(last_error(done.stderr))
        return done.stdout.encode()

    def fetch(self, url: str) -> bytes:
        """Get one URL from the metadata with a direct request.

        HTTP 429 (``TOO_MANY_REQUESTS``) becomes ``rate-limited``. Only a
        URL in ``SCHEMES`` is requested.

        Args:
            url: A URL from the metadata, for example a caption track.

        Returns:
            The response body.

        Raises:
            DownloadError: The URL is not an ``https`` or ``http`` URL, or the
                request failed.
        """
        if urllib.parse.urlsplit(url).scheme.lower() not in SCHEMES:
            raise DownloadError("unavailable: the URL is not an https or http URL")
        try:
            with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == TOO_MANY_REQUESTS:
                raise DownloadError("rate-limited") from exc
            raise DownloadError(f"unavailable: HTTP {exc.code}") from exc
        except OSError as exc:
            raise DownloadError(f"network failure: {exc}") from exc

    def channel(self, url: str, count: int) -> bytes:
        """Get the data and the most recent videos of one channel.

        ``--playlist-items 1:<count>`` limits the request to the newest
        videos.

        Args:
            url: The ``/videos`` URL of the channel.
            count: The number of recent videos to get.

        Returns:
            The channel data as JSON text.

        Raises:
            DownloadError: The program is absent, timed out or failed.
        """
        items = ("--playlist-items", f"1:{count}", "--")
        done = self.programs.run((self.program, *CHANNEL, *items, url), TIMEOUT)
        if done is None:
            raise DownloadError("downloader not found")
        if done.timed_out:
            raise DownloadError("network failure: the downloader timed out")
        if done.code != 0:
            raise DownloadError(last_error(done.stderr))
        return done.stdout.encode()

    def comments(self, video_id: str, limit: int) -> bytes:
        """Get the top comments of one video, without replies.

        The sort is ``top``, because the default sort gives the newest
        comments first. ``max_comments=<limit>,all,0`` caps the comments and
        gets no reply.

        Args:
            video_id: The 11-character video ID.
            limit: The maximum number of comments.

        Returns:
            The response as JSON text, with a ``comments`` list.

        Raises:
            DownloadError: The program is absent, timed out or failed.
        """
        args = f"youtube:comment_sort=top;max_comments={limit},all,0"
        argv = (
            self.program,
            *METADATA[:-1],
            "--write-comments",
            "--extractor-args",
            args,
            "--",
            video_id,
        )
        done = self.programs.run(argv, TIMEOUT)
        if done is None:
            raise DownloadError("downloader not found")
        if done.timed_out:
            raise DownloadError("network failure: the downloader timed out")
        if done.code != 0:
            raise DownloadError(last_error(done.stderr))
        return done.stdout.encode()

    def audio(self, video_id: str, format_id: str, folder: str) -> tuple[str, int]:
        """Download one audio format of one video into a directory.

        The program gets new metadata in the same run, so the stream URL is
        new. It writes ``audio.<ext>`` and prints its path.

        Args:
            video_id: The 11-character video ID.
            format_id: The audio format, for example ``251-4``.
            folder: The temporary directory for the file.

        Returns:
            The path of the audio file and its size in bytes.

        Raises:
            DownloadError: The program is absent, timed out or failed, or it
                wrote no file.
        """
        template = str(Path(folder) / "audio.%(ext)s")
        argv = (self.program, *AUDIO, "-f", format_id, "-o", template, "--", video_id)
        done = self.programs.run(argv, AUDIO_TIMEOUT)
        if done is None:
            raise DownloadError("downloader not found")
        if done.timed_out:
            raise DownloadError("network failure: the downloader timed out")
        if done.code != 0:
            raise DownloadError(last_error(done.stderr))
        printed = [line.strip() for line in done.stdout.splitlines() if line.strip()]
        path = Path(printed[-1]) if printed else None
        if path is None or not path.is_file():
            raise DownloadError(NO_AUDIO_FILE)
        return str(path), path.stat().st_size

    def search(self, query: str, limit: int) -> bytes:
        """Get the results of one video search, in one flat request.

        The URL is ``ytsearch<limit>:<query>``, after ``--``, so that a query
        that starts with ``-`` is not a flag.

        Args:
            query: The query words.
            limit: The maximum number of results.

        Returns:
            The response as JSON text, with an ``entries`` list.

        Raises:
            DownloadError: The program is absent, timed out or failed.
        """
        argv = (self.program, *SEARCH, f"ytsearch{limit}:{query}")
        done = self.programs.run(argv, TIMEOUT)
        if done is None:
            raise DownloadError("downloader not found")
        if done.timed_out:
            raise DownloadError("network failure: the downloader timed out")
        if done.code != 0:
            raise DownloadError(last_error(done.stderr))
        return done.stdout.encode()
