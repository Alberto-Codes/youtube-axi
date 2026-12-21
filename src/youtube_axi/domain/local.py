"""The rules of ``transcript --local``: the audio, the cost and the cached record.

A local transcript is text that this host makes from the audio of a video,
with no caption request. ``audio_format`` selects the smallest audio format
of the original speech, so that a dub never replaces it. ``approximately``,
``time_limit`` and ``local_hint`` give the cost from the duration, as a
range of an idle host and of the same host under load, measured on a
desktop with an 8-core CPU.
``LocalRecord`` is the cache file ``LOCAL_FILE``: the segments of
the program, the model, the language and how the transcript was made. Its
``track`` and ``captions`` give a caption track of the kind ``LOCAL``, so
that ``transcript``, ``find`` and ``frames`` read it; the captions are
``SEGMENTED``, so that a part starts at a segment.
"""

import dataclasses
import math

from youtube_axi.domain.caption_record import utc
from youtube_axi.domain.captions import LOCAL, SEGMENTED, CaptionTrack
from youtube_axi.domain.clock import clock

# The model of the local transcriber; one constant, not a flag.
MODEL = "large-v3-turbo"
# The Hugging Face repository that the program uses for MODEL.
MODEL_REPOSITORY = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
MODEL_SIZE = "approximately 1.6 GB"
# Measured for 935 s of audio on the CPU of a desktop with an 8-core CPU,
# int8: 172.6 s on an idle host and 338.5 s with a load average of
# approximately 6: 11 to 22 s for each minute of audio.
FAST_PER_MINUTE = 11
SLOW_PER_MINUTE = 22
# The time limit is LIMIT_BASE plus LIMIT_FACTOR times the slow estimate: for
# 15:35 of audio 978 s, 2.9 times the 338.5 s under load.
LIMIT_BASE = 120
LIMIT_FACTOR = 2.5
# The expected time of a video without a duration in the metadata.
UNKNOWN_DURATION = 3600
SHORT = 90
UNDETERMINED = "und"
NO_SPEECH = "0 chars of speech (the local transcript has no speech)"


@dataclasses.dataclass(frozen=True)
class AudioFormat:
    """The audio format that a local transcript downloads.

    Attributes:
        format_id (str): The format name, for example ``251-4``.
        original (bool): Whether the format note marks the original speech.
    """

    format_id: str
    original: bool


def _size(item: dict, duration: float) -> float:
    # filesize, else filesize_approx, else the bitrate (kbit/s) by the duration.
    for key in ("filesize", "filesize_approx"):
        value = item.get(key)
        if isinstance(value, int | float) and value > 0:
            return float(value)
    rate = item.get("abr") or item.get("tbr")
    if isinstance(rate, int | float) and rate > 0 and duration:
        return rate * duration * 125
    return math.inf


def audio_format(info: dict) -> AudioFormat | None:
    """Select the smallest audio format of the original speech.

    An audio format has no video codec and has an audio codec. A format
    whose ``format_note`` contains ``original`` comes first, so that a
    smaller dub never replaces the speech of the video. Without such a
    format, the smallest audio format is selected.

    Args:
        info: The metadata of the video.

    Returns:
        The format, or None when the metadata has no audio format.
    """
    duration = float(info.get("duration") or 0)
    audio = [
        item
        for item in info.get("formats") or []
        if isinstance(item, dict)
        and item.get("format_id")
        and item.get("vcodec") == "none"
        and item.get("acodec") not in (None, "none")
    ]
    originals = [i for i in audio if "original" in str(i.get("format_note") or "")]
    choices = originals or audio
    if not choices:
        return None
    chosen = min(choices, key=lambda item: _size(item, duration))
    return AudioFormat(str(chosen["format_id"]), bool(originals))


def expected_seconds(duration: object, per_minute: float = SLOW_PER_MINUTE) -> float:
    """Give the expected time of the local transcriber on the measured host.

    Args:
        duration: The duration of the video in seconds, or None.
        per_minute: The seconds on the CPU for each minute of audio:
            ``FAST_PER_MINUTE`` on an idle host, ``SLOW_PER_MINUTE`` under load.

    Returns:
        The seconds on the CPU.
    """
    seconds = duration if isinstance(duration, int | float) and duration > 0 else 0
    return (seconds or UNKNOWN_DURATION) * per_minute / 60


def time_limit(duration: object) -> int:
    """Give the time limit of the local transcriber.

    Args:
        duration: The duration of the video in seconds, or None.

    Returns:
        ``LIMIT_BASE`` plus ``LIMIT_FACTOR`` times the slow estimate, in
        whole seconds.
    """
    return LIMIT_BASE + math.ceil(LIMIT_FACTOR * expected_seconds(duration))


def span(seconds: float) -> str:
    """Write a time for a cost or a limit.

    Args:
        seconds: The time.

    Returns:
        Below ``SHORT`` seconds, for example ``40 s`` (10 s steps, minimum
        10 s); else for example ``3 min``.
    """
    if seconds < SHORT:
        return f"{max(round(seconds / 10) * 10, 10)} s"
    return f"{round(seconds / 60)} min"


def approximately(duration: object) -> str:
    """Give the expected cost of a local transcript for an output.

    The cost is a range: the idle host and the host under load.

    Args:
        duration: The duration of the video in seconds, or None.

    Returns:
        For example ``approximately 3 to 6 min on the CPU``, ``approximately
        40 s to 2 min on the CPU`` or ``approximately 10 s on the CPU``.
    """
    fast = span(expected_seconds(duration, FAST_PER_MINUTE))
    slow = span(expected_seconds(duration, SLOW_PER_MINUTE))
    if fast == slow:
        cost = fast
    elif fast.split()[1] == slow.split()[1]:
        cost = f"{fast.split()[0]} to {slow}"
    else:
        cost = f"{fast} to {slow}"
    return f"approximately {cost} on the CPU"


def local_hint(video_id: str, info: dict) -> str:
    """Give the hint to make a local transcript, with its cost.

    Args:
        video_id: The video ID.
        info: The metadata of the video, for the duration.

    Returns:
        The hint.
    """
    return (
        f"Run `youtube-axi transcript {video_id} --local` to make a transcript "
        "on this machine from the audio, with no caption request; it takes "
        f"{approximately(info.get('duration'))}"
    )


def progress_line(info: dict) -> str:
    """Give the progress line before the local transcriber runs.

    Args:
        info: The metadata of the video, for the duration.

    Returns:
        The line with the expected time and the time limit.
    """
    duration = info.get("duration")
    length = clock(duration) if isinstance(duration, int | float) else "unknown"
    limit = span(time_limit(duration))
    return (
        f"making a local transcript of {length} of audio with the model {MODEL};"
        f" this takes {approximately(duration)} (time limit {limit})"
    )


@dataclasses.dataclass(frozen=True)
class Segment:
    """One segment of a local transcript.

    Attributes:
        start (float): The start time in seconds.
        end (float): The end time in seconds.
        text (str): The text, without spaces at the ends.
    """

    start: float
    end: float
    text: str


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def segments_from(data: dict) -> tuple[Segment, ...] | None:
    """Read the segments of the program output or of the cache file.

    A segment without a number ``start`` and ``end``, or without text, is
    left out.

    Args:
        data: The JSON object, with a ``segments`` list.

    Returns:
        The segments in time order, or None when ``segments`` is not a list.
    """
    raw = data.get("segments")
    if not isinstance(raw, list):
        return None
    found = [
        Segment(float(item["start"]), float(item["end"]), str(item["text"]).strip())
        for item in raw
        if isinstance(item, dict)
        and _number(item.get("start"))
        and _number(item.get("end"))
        and isinstance(item.get("text"), str)
        and item["text"].strip()
    ]
    return tuple(sorted(found, key=lambda segment: segment.start))


def spoken_language(data: dict, info: dict) -> str:
    """Give the language of a local transcript.

    Args:
        data: The program output; ``language`` is the detected language.
        info: The metadata of the video.

    Returns:
        The detected language, else the primary subtag of the video
        language, else ``und``.
    """
    found = data.get("language")
    if isinstance(found, str) and found.strip():
        return found.strip()
    language = str(info.get("language") or "").split("-", 1)[0]
    return language or UNDETERMINED


@dataclasses.dataclass(frozen=True)
class LocalRecord:
    """The cache file of a local transcript: the segments and how they were made.

    Attributes:
        model (str): The model of the local transcriber.
        language (str): The language of the speech.
        made_at (float): The Unix time when the transcript was made.
        audio_format (str): The audio format that was downloaded.
        audio_bytes (int): The size of the downloaded audio.
        download_seconds (float): The time of the download.
        transcribe_seconds (float): The time of the transcription.
        segments (tuple[Segment, ...]): The segments in time order.
    """

    model: str
    language: str
    made_at: float
    audio_format: str
    audio_bytes: int
    download_seconds: float
    transcribe_seconds: float
    segments: tuple[Segment, ...]

    @property
    def track(self) -> CaptionTrack:
        """The caption track of the kind ``LOCAL``.

        Returns:
            A track without URL, with the language as its key.
        """
        return CaptionTrack(self.language, LOCAL, "", model=self.model)

    @property
    def captions(self) -> dict:
        """The segments as the events of a ``json3`` document.

        Returns:
            One event for each segment: its start, its duration and its
            text; ``SEGMENTED`` marks the events as segments.
        """
        return {
            SEGMENTED: True,
            "events": [
                {
                    "tStartMs": round(segment.start * 1000),
                    "dDurationMs": round((segment.end - segment.start) * 1000),
                    "segs": [{"utf8": segment.text}],
                }
                for segment in self.segments
            ],
        }

    @property
    def made(self) -> str:
        """The ``made`` line of ``transcript``.

        Returns:
            For example ``2026-11-13 08:00 UTC on this machine from the audio
            format 251-4 (8575890 bytes, downloaded in 6.7 s), transcribed in
            125.0 s``.
        """
        return (
            f"{utc(self.made_at)} on this machine from the audio format "
            f"{self.audio_format} ({self.audio_bytes} bytes, downloaded in "
            f"{self.download_seconds:.1f} s), transcribed in "
            f"{self.transcribe_seconds:.1f} s"
        )


def local_fields(record: LocalRecord) -> dict:
    """Give the fields of the cache file.

    Args:
        record: The local transcript.

    Returns:
        The JSON object of ``LOCAL_FILE``.
    """
    fields = dataclasses.asdict(record)
    fields["segments"] = [dataclasses.asdict(item) for item in record.segments]
    return fields


def local_from(data: dict) -> LocalRecord | None:
    """Read the cache file of a local transcript.

    Args:
        data: The JSON object of ``LOCAL_FILE``.

    Returns:
        The local transcript, or None when a field is absent or not valid.
    """
    segments = segments_from(data)
    texts = [data.get(key) for key in ("model", "language", "audio_format")]
    numbers = [
        data.get(key)
        for key in ("made_at", "audio_bytes", "download_seconds", "transcribe_seconds")
    ]
    if segments is None or not all(isinstance(text, str) and text for text in texts):
        return None
    if not all(_number(value) for value in numbers):
        return None
    model, language, audio = (str(text) for text in texts)
    made_at, size, download, transcribe = (float(value or 0) for value in numbers)
    return LocalRecord(
        model, language, made_at, audio, int(size), download, transcribe, segments
    )
