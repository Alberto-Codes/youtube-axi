"""CLI composition root: argument validation, wiring and TOON rendering.

Each list of hints prints as one inline TOON array.

All command output, errors included, goes to stdout through ``adapters.toon``.
Progress and diagnostics go to stderr. Exit codes: 0 for success, 1 when a
command cannot complete (``domain.Failure``, or an unexpected error that
``run`` reports without a traceback), 2 for incorrect usage.
``commands`` declares the flags and the arguments of each command, and
``arguments`` validates a command line against it before any work. A hint
names only a command that operates. ``make_downloader`` and ``make_cache``
connect the adapters to the ports, ``make_record`` connects the record of
caption requests, ``make_gate`` gives it with the clock to the commands that
send a caption request, and ``_dispatch`` gives the ports to the
view of the command: one module for each command. ``make_cutter`` and
``make_clock`` connect the frame cutter and the clock for ``frames``;
``make_transcriber`` connects the local transcriber for ``transcript
--local``, its hints in ``transcript`` and ``find``, and ``doctor``;
``frames --at`` has the view ``strip``, and ``frames --full-size`` has the
view ``full``. ``search`` gets only the downloader, because it keeps no
result in the cache. ``setup hooks --uninstall`` has the view ``setup.uninstall``.
``doctor`` and ``frames`` read the record and send no caption request.
``doctor`` is the one command whose output names external programs. ``transcript`` can also find
incorrect usage after it gets the data, for example a chapter that the video
does not have.

Attributes:
    __all__ (list[str]): The names that ``entry``, ``skill`` and the tests
        use.
"""

import os
import sys
import time
from pathlib import Path

from youtube_axi._version import answer
from youtube_axi.adapters.cache import FileCache, FileRecord, cache_root
from youtube_axi.adapters.clock import SystemClock
from youtube_axi.adapters.downloader import YtDlp
from youtube_axi.adapters.frames import FfmpegCutter
from youtube_axi.adapters.programs import LocalPrograms
from youtube_axi.adapters.toon import field, values
from youtube_axi.adapters.transcriber import LocalTranscriber, model_cache
from youtube_axi.application.captions import CaptionGate
from youtube_axi.application.frames import FramePorts
from youtube_axi.cli import (
    cache,
    channel,
    comments,
    doctor,
    find,
    frames,
    full,
    home,
    search,
    setup,
    strip,
    transcript,
    video,
)
from youtube_axi.cli.arguments import LIMIT_MAX, Invocation, Usage, _parse
from youtube_axi.cli.commands import (
    COMMANDS,
    DESCRIPTION,
    HOME_HELP,
    NAMES,
    VIDEO_HINT,
    Command,
)
from youtube_axi.cli.reference import report_usage, show_help
from youtube_axi.cli.setup import SETUP_AGAIN, UNINSTALL_AGAIN
from youtube_axi.domain.failures import Failure, unexpected_failure
from youtube_axi.ports import (
    Cache,
    Clock,
    Downloader,
    FrameCutter,
    RequestRecord,
    Transcriber,
)

__all__ = [
    "COMMANDS",
    "DESCRIPTION",
    "HOME_HELP",
    "NAMES",
    "SETUP_AGAIN",
    "UNINSTALL_AGAIN",
    "VIDEO_HINT",
    "Command",
    "Invocation",
    "make_cache",
    "make_clock",
    "make_cutter",
    "make_downloader",
    "make_gate",
    "make_record",
    "make_transcriber",
    "run",
]


def make_downloader() -> Downloader:
    """Connect the downloader adapter to its port.

    Returns:
        The downloader on the external program.
    """
    return YtDlp(LocalPrograms())


def make_cache() -> Cache:
    """Connect the cache adapter to its port.

    Returns:
        The cache below ``$XDG_CACHE_HOME`` or ``~/.cache``.
    """
    return FileCache(cache_root(dict(os.environ), Path.home()))


def make_gate(retry: bool = False) -> CaptionGate:
    """Connect the record of caption requests, the clock and stderr.

    The record comes from ``make_record``, the same file that ``doctor``
    and ``frames`` read.

    Args:
        retry: Whether to send the caption request also in the wait after a
            refusal (``transcript --retry``).

    Returns:
        The caption gate. Its progress line goes to stderr.
    """
    return CaptionGate(make_record(), make_clock(), _progress, retry)


def make_record() -> RequestRecord:
    """Connect the record of caption requests to its port.

    Returns:
        The record file in the cache directory.
    """
    return FileRecord(cache_root(dict(os.environ), Path.home()))


def _progress(line: str) -> None:
    print(f"youtube-axi: {line}", file=sys.stderr)


def make_cutter() -> FrameCutter:
    """Connect the frame-cutter adapter to its port.

    Returns:
        The frame cutter on the external program.
    """
    return FfmpegCutter(LocalPrograms())


def make_transcriber() -> Transcriber:
    """Connect the local transcriber adapter to its port.

    Returns:
        The local transcriber on the external programs, with the Hugging
        Face cache of the environment.
    """
    return LocalTranscriber(LocalPrograms(), model_cache(dict(os.environ), Path.home()))


def make_clock() -> Clock:
    """Connect the clock adapter to its port.

    Returns:
        The time of the host.
    """
    return SystemClock()


def _frames_view(invocation: Invocation) -> int:
    """Run ``frames`` with the view of its flags.

    The clock waits for a stream URL, and gives the time to compare with
    the record of caption requests, which ``frames`` only reads.

    Args:
        invocation: The validated ``frames`` command line.

    Returns:
        The exit code.
    """
    ports = FramePorts(
        make_downloader(), make_cache(), make_cutter(), make_clock(), make_record()
    )
    if "--full-size" in invocation.flags:
        return full.show(invocation, ports)
    view = strip if invocation.values("--at") else frames
    return view.show(invocation, ports)


def _dispatch(invocation: Invocation) -> int:
    """Run one validated command with its ports.

    The commands are the home view, ``search``, ``video``, ``cache``,
    ``doctor``, ``setup hooks``, ``channel``, ``comments``, ``transcript``,
    ``find`` and ``frames``. The ports are made only for the command that
    runs; ``search`` gets only the downloader. ``video``, ``transcript``
    and ``find`` get the caption gate of ``make_gate``.
    ``setup hooks`` with ``--uninstall`` removes the hook. ``doctor``
    gets the programs, the cache, the record of caption requests with the
    time, the transcriber and ``--offline``; ``transcript`` and ``find``
    also get the transcriber; ``frames`` also gets the frame cutter, the
    clock and the record. ``frames`` with ``--at`` goes to the ``strip`` view, and
    with ``--full-size`` to the ``full`` view. The home view gets
    ``--compact``, and ``cache`` gets ``--list``.

    Args:
        invocation: The validated command line.

    Returns:
        The exit code.
    """
    views = {
        "setup hooks": lambda: setup.show(invocation),
        "doctor": lambda: doctor.show(
            LocalPrograms(),
            make_cache(),
            (make_record(), make_clock().now()),
            make_transcriber(),
            "--offline" in invocation.flags,
        ),
        "search": lambda: search.show(invocation, make_downloader()),
        "video": lambda: video.show(
            invocation, make_downloader(), make_cache(), make_gate()
        ),
        "comments": lambda: comments.show(
            invocation, make_downloader(), make_cache(), LIMIT_MAX
        ),
        "cache": lambda: cache.show(False, make_cache(), "--list" in invocation.flags),
        "cache clear": lambda: cache.show(True, make_cache()),
        "channel": lambda: channel.show(invocation, make_downloader(), make_cache()),
        "transcript": lambda: transcript.show(
            invocation,
            (make_downloader(), make_cache(), make_gate("--retry" in invocation.flags)),
            time.time(),
            make_transcriber(),
        ),
        "find": lambda: find.show(
            invocation,
            (make_downloader(), make_cache(), make_gate()),
            time.time(),
            LIMIT_MAX,
            make_transcriber(),
        ),
        "frames": lambda: _frames_view(invocation),
        "": lambda: home.show(make_cache(), "--compact" in invocation.flags),
    }
    return views.get(invocation.name, views[""])()


def _run(args: list[str]) -> int:
    """Validate the arguments into an invocation, then run one command.

    A command can also find incorrect usage after it gets the data, for
    example a chapter that the video does not have. ``run`` reports each
    error that this function does not expect.

    Args:
        args: CLI arguments without the executable name.

    Returns:
        0 for success, 1 when the command cannot complete, 2 for incorrect
        usage.
    """
    if answer(args):
        return 0
    try:
        invocation = _parse(args)
    except Usage as exc:
        return report_usage(exc)
    if invocation.wants_help:
        show_help(invocation.name)
        return 0
    try:
        return _dispatch(invocation)
    except Usage as exc:
        return report_usage(exc)
    except Failure as exc:
        return _report(exc)


def _report(exc: Failure) -> int:
    """Write a failure as a TOON error with its hints.

    Its hints print as one inline TOON array.

    Args:
        exc: The failure.

    Returns:
        1.
    """
    field("error", str(exc))
    if exc.help:
        values("help", list(exc.help))
    return 1


def run(args: list[str]) -> int:
    """Run one command, and change each unexpected error into a TOON error.

    This is the one handler of unexpected errors. It writes the error with
    its type on stdout and ends the process with exit code 1. No traceback
    goes to stdout or stderr, because ``SystemExit`` prints none.

    Args:
        args: CLI arguments without the executable name.

    Returns:
        0 for success, 1 when the command cannot complete, 2 for incorrect
        usage.

    Raises:
        SystemExit: With code 1, after the report of an unexpected error.
    """
    try:
        return _run(args)
    except Exception as exc:
        raise SystemExit(_report(unexpected_failure(exc))) from exc
