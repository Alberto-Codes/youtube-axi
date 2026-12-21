"""The ``doctor`` view: the one view whose output names external programs.

Each list of actions or hints prints as one inline TOON array.

It also shows the caption state from the record of caption requests, the
model of the optional local transcriber, the
cache directory and whether the directory is writable. ``doctor`` sends no
caption request. ``--offline`` makes no request to YouTube.
"""

import sys
from pathlib import Path

from youtube_axi.adapters.toon import field, section, table, values
from youtube_axi.application.doctor import diagnose
from youtube_axi.cli.commands import VIDEO_HINT
from youtube_axi.cli.common import display
from youtube_axi.ports import Cache, Programs, RequestRecord, Transcriber

NETWORK_HINT = "Run `youtube-axi doctor` to also examine the network"


def show(
    programs: Programs,
    cache: Cache,
    record: tuple[RequestRecord, float],
    transcriber: Transcriber,
    offline: bool = False,
) -> int:
    """Report the external programs, the reachability, the cache and the problems.

    Its actions and hints print as inline TOON arrays.

    ``captions`` gives the state of the record of caption requests, apart
    from the reachability; ``doctor`` sends no caption request.

    ``frame_labels`` tells whether the frame cutter can write a time label.
    ``stream_frames`` tells whether it can cut a frame from the video stream.
    ``local_model`` tells whether the model of the optional local transcriber
    is on the host; the ``optional`` list gives the commands that install
    its absent parts, and they are not problems.
    The table omits the minimum version; each program action gives it.

    Without a problem, the hints name ``video`` and ``--help``, or with
    ``offline`` the network check. After an action, the hint names the same
    form of ``doctor``. The progress line goes to stderr.

    Args:
        programs: The external programs.
        cache: The cache port.
        record: The file of the record of caption requests, and the current
            Unix time.
        transcriber: The transcriber port, for the model files.
        offline: Make no request to YouTube.

    Returns:
        0, because each result is a completed examination.
    """
    checked = (
        "the programs and the cache"
        if offline
        else ("the programs, the network and the cache")
    )
    print(f"doctor: examining {checked}", file=sys.stderr)
    diagnosis = diagnose(programs, cache, record, transcriber, offline)
    table(
        "programs",
        ("program", "purpose", "version", "state"),
        [(c.program, c.purpose, c.version, c.state) for c in diagnosis.programs],
    )
    field("reachability", diagnosis.reachability)
    field("captions", diagnosis.captions)
    field("frame_labels", diagnosis.labels)
    field("stream_frames", diagnosis.stream)
    field("local_model", diagnosis.model)
    state = "writable" if diagnosis.cache_writable else "not writable"
    section("cache", (("directory", display(Path(diagnosis.cache))), ("state", state)))
    if diagnosis.actions:
        values("actions", list(diagnosis.actions))
    if diagnosis.optional:
        values("optional", list(diagnosis.optional))
    if diagnosis.actions:
        command = "youtube-axi doctor --offline" if offline else "youtube-axi doctor"
        values("help", [f"Run `{command}` again after each action"])
    elif offline:
        values("help", [VIDEO_HINT, NETWORK_HINT])
    else:
        values("help", [VIDEO_HINT, "Run `youtube-axi --help` to see the commands"])
    field("problems", diagnosis.problems)
    return 0
