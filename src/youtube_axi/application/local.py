"""The use case of ``transcript --local``: a transcript made on this host.

``make_local`` reads the local transcript from the cache, or makes it: it
examines the program and the model first, so that an absent part costs no
download; it selects the audio of the original speech (``audio_format``);
the downloader gets the audio into the temporary directory of the
transcriber, and the transcriber makes the segments there. The directory is
deleted at the end of the block, also after a failure. Only the segments go
into the cache, as ``LOCAL_FILE``. No caption request occurs, and the record
of caption requests is not read or written. ``local_hints`` gives the hint
to ``transcript --local`` when it can operate for a video, and the hint to
``doctor --offline`` when the program or the model is absent.
"""

import dataclasses
import json
from collections.abc import Callable

from youtube_axi.application.video import Video, cached_local, ended_video, local_video
from youtube_axi.domain.captions import LOCAL_FILE
from youtube_axi.domain.failures import Failure, downloader_failure
from youtube_axi.domain.local import (
    MODEL,
    MODEL_SIZE,
    AudioFormat,
    LocalRecord,
    audio_format,
    local_fields,
    local_hint,
    progress_line,
    segments_from,
    spoken_language,
    time_limit,
)
from youtube_axi.ports import (
    Cache,
    Clock,
    Downloader,
    DownloadError,
    TranscribeError,
    Transcriber,
)

EXAMINE_HINT = "Run `youtube-axi doctor --offline` to examine the local transcriber"
INSTALL_HINT = (
    "Run `youtube-axi doctor --offline` to see the command that installs the "
    "local transcriber"
)
MODEL_HINT = (
    "Run `youtube-axi doctor --offline` to see the command that gets the model "
    f"({MODEL_SIZE})"
)
ABSENT = {
    "program": Failure("the local transcriber is absent", (INSTALL_HINT,)),
    "model": Failure(
        f"the model {MODEL} of the local transcriber is not on this host, and "
        "the tool does not download it",
        (MODEL_HINT,),
    ),
}
THEN = (
    "; then `transcript --local` makes a transcript on this machine from the "
    "audio, with no caption request"
)
SETUP_HINTS = {"program": INSTALL_HINT + THEN, "model": MODEL_HINT + THEN}
UNREADABLE = "the local transcriber wrote no transcript that the tool can read"


@dataclasses.dataclass(frozen=True)
class LocalPorts:
    """The ports of ``transcript --local``.

    Attributes:
        downloader (Downloader): Gets the metadata and the audio.
        cache (Cache): Keeps the metadata and the segments.
        transcriber (Transcriber): Makes the segments from the audio.
        clock (Clock): Gives the times of the download and the run.
        progress (Callable[[str], None]): Writes a progress line on stderr.
    """

    downloader: Downloader
    cache: Cache
    transcriber: Transcriber
    clock: Clock
    progress: Callable[[str], None]


def local_hints(transcriber: Transcriber, video_id: str, info: dict) -> list[str]:
    """Give the hint to a local transcript of a video, or to its setup.

    Args:
        transcriber: The transcriber port; no run occurs.
        video_id: The video ID.
        info: The metadata of the video.

    Returns:
        The ``transcript --local`` hint with its cost when the program and
        the model are on the host. The ``doctor --offline`` hint when one of
        them is absent, because ``transcript --local`` does not operate
        then. No hint when the metadata has no audio format.
    """
    if audio_format(info) is None:
        return []
    absent = transcriber.absent()
    return [SETUP_HINTS[absent] if absent else local_hint(video_id, info)]


def _no_audio(video_id: str) -> Failure:
    return Failure(
        "this video has no audio format for a local transcript",
        (
            f"Run `youtube-axi video {video_id}` to see the description and the chapters",
        ),
    )


def _segments(raw: bytes, info: dict) -> tuple[str, tuple]:
    """Read the language and the segments of the program output.

    Args:
        raw: The JSON output of the program.
        info: The metadata, for the language when the output has none.

    Returns:
        The language and the segments.

    Raises:
        Failure: The output is not a JSON object with a ``segments`` list.
    """
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    segments = segments_from(data) if isinstance(data, dict) else None
    if not isinstance(data, dict) or segments is None:
        raise Failure(
            f"cannot make the local transcript: {UNREADABLE}", (EXAMINE_HINT,)
        )
    return spoken_language(data, info), segments


def _make(
    video_id: str, info: dict, chosen: AudioFormat, ports: LocalPorts
) -> LocalRecord:
    """Download the audio and make the segments in a temporary directory.

    Args:
        video_id: The video ID.
        info: The metadata.
        chosen: The audio format.
        ports: The ports.

    Returns:
        The local transcript, not yet in the cache.

    Raises:
        Failure: The download or the transcription failed.
    """
    clock = ports.clock
    with ports.transcriber.workspace() as folder:
        started = clock.now()
        try:
            audio, size = ports.downloader.audio(video_id, chosen.format_id, folder)
        except DownloadError as exc:
            raise downloader_failure(exc.text) from exc
        downloaded = clock.now()
        ports.progress(progress_line(info))
        try:
            raw = ports.transcriber.transcribe(
                audio, folder, time_limit(info.get("duration"))
            )
        except TranscribeError as exc:
            message = f"cannot make the local transcript: {exc.text}"
            raise Failure(message, (EXAMINE_HINT,)) from exc
    language, segments = _segments(raw, info)
    return LocalRecord(
        MODEL,
        language,
        started,
        chosen.format_id,
        size,
        downloaded - started,
        clock.now() - downloaded,
        segments,
    )


def make_local(video_id: str, ports: LocalPorts) -> Video:
    """Read the local transcript from the cache, or make it on this host.

    No caption request occurs, and the record of caption requests is not
    read or written. The metadata comes from the cache, or from one
    metadata request.

    Args:
        video_id: The video ID.
        ports: The ports.

    Returns:
        The video, whose track is the local transcript.

    Raises:
        Failure: The video is live, the program or the model is absent, the
            video has no audio format, or the download or the transcription
            failed.
    """
    info = ended_video(video_id, ports.downloader, ports.cache).info
    cached = cached_local(video_id, ports.cache)
    if cached is not None:
        return local_video(info, cached)
    absent = ports.transcriber.absent()
    if absent is not None:
        raise ABSENT[absent]
    chosen = audio_format(info)
    if chosen is None:
        raise _no_audio(video_id)
    ports.progress(
        f"downloading the audio format {chosen.format_id} for a local transcript"
    )
    record = _make(video_id, info, chosen, ports)
    ports.cache.write(video_id, LOCAL_FILE, json.dumps(local_fields(record)).encode())
    return local_video(info, record)
