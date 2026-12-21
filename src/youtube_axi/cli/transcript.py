"""The ``transcript`` view: one part of the transcript and the next part.

Each list of hints prints as one inline TOON array.

``transcript`` can also find incorrect usage after it gets the data, for
example a chapter that the video does not have; that error has the hint
with the valid range. With ``--timestamps``, the
last hint is the ``frames --at`` hint for the first paragraph. A caption
track that is not available now gives its state and a hint to try again;
a refused translation also gives the track of the video language. During
the wait after a refusal, the hints give the time of the next request,
``--retry`` and the commands that operate (``continue_hint``). A wait
before the caption request gives the ``wait`` field. An absent language
lists the tracks and counts the translations. Automatic captions with only
sound markers have a definite state, and so has a chapter or a range
without text. When the video language is not known, the
track line lists the other language codes. The ``--full`` hint gives the
approximate tokens, and the last chapter has no ``--full`` hint.
``--local`` reads or makes a local transcript (``application/local.py``),
and its ``made`` field tells how this host made it. In the wait after a
refusal and for a video without captions, the ``--local`` hint with its
cost shows when the host can make a local transcript (``local_ready``).
"""

import re

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.captions import CaptionGate
from youtube_axi.application.local import LocalPorts, local_ready, make_local
from youtube_axi.application.transcript import load_transcript
from youtube_axi.application.video import Video
from youtube_axi.cli.arguments import Invocation, Usage, value_usage
from youtube_axi.cli.common import cache_error, wait_field
from youtube_axi.domain.caption_record import continue_hint, utc
from youtube_axi.domain.captions import (
    LOCAL,
    MARKERS_ONLY,
    CaptionTrack,
    caption_languages,
    caption_track,
    other_languages,
    text_size,
    unknown_language,
)
from youtube_axi.domain.clock import clock, parse_time
from youtube_axi.domain.frames import storyboard
from youtube_axi.domain.local import NO_SPEECH, local_hint
from youtube_axi.domain.strip import strip_hint
from youtube_axi.domain.transcript import Part, tokens, transcript_part
from youtube_axi.domain.video import unavailable_state
from youtube_axi.ports import Cache, Downloader, Transcriber

Ports = tuple[Downloader, Cache, CaptionGate]

LANGUAGE = re.compile(r"[A-Za-z0-9-]{1,20}")
NUMBER = re.compile(r"[0-9]{1,6}")


def _transcript_range(
    invocation: Invocation,
) -> tuple[int | None, int | None, int | None]:
    """Validate the range flags of ``transcript`` before any work.

    ``--local`` together with ``--lang`` or ``--retry`` is incorrect,
    because a local transcript is not a YouTube caption track.

    Args:
        invocation: The validated command line.

    Returns:
        The chapter number, the start and the end in seconds; each can be
        None.

    Raises:
        Usage: An invalid combination or an invalid value.
    """
    options, name = dict(invocation.options), invocation.name
    given = set(options) | invocation.flags
    if "--local" in given and given & {"--lang", "--retry"}:
        raise Usage("--local cannot be used together with --lang or --retry", name)
    if "--chapter" in given and given & {"--from", "--to"}:
        raise Usage("--chapter cannot be used together with --from or --to", name)
    if "--full" in given and given & {"--chapter", "--from", "--to"}:
        raise Usage(
            "--full cannot be used together with --chapter, --from or --to", name
        )
    language = options.get("--lang")
    if language is not None and not LANGUAGE.fullmatch(language):
        raise Usage(f"invalid --lang {language[:20]!r}: use a code like en", name)
    chapter = options.get("--chapter")
    if chapter is not None and not (NUMBER.fullmatch(chapter) and int(chapter)):
        raise Usage(f"invalid --chapter {chapter[:20]!r}: use a number from 1", name)
    times: dict[str, int] = {}
    for flag in ("--from", "--to"):
        if flag in options:
            try:
                times[flag] = parse_time(options[flag])
            except ValueError as exc:
                text = options[flag][:20]
                raise Usage(f"invalid {flag} {text!r}: {exc}", name) from None
    start, end = times.get("--from"), times.get("--to")
    if start is not None and end is not None and start >= end:
        raise Usage("--from must be before --to", name)
    return (int(chapter) if chapter else None), start, end


def _no_track(video_id: str, info: dict, language: str | None, local: bool) -> int:
    """Report a video without captions, or without the requested language.

    Its hints print as one inline TOON array.

    For an absent language, ``languages`` lists the manual tracks and the
    original automatic track, and ``translations`` counts the others. A
    video without captions also gets the ``--local`` hint when the host can
    make a local transcript.

    Args:
        video_id: The video ID.
        info: The metadata of the video.
        language: The requested language, or None.
        local: Whether ``transcript --local`` can operate for the video.

    Returns:
        0, because the empty state is definite.
    """
    available, translations = caption_languages(info)
    if language is None or not available:
        field("transcript", "0 caption tracks for this video")
        hints = [_video_hint(video_id)]
        values("help", hints + ([local_hint(video_id, info)] if local else []))
        return 0
    field("transcript", f"0 caption tracks in {language} for this video")
    values("languages", available)
    if translations:
        field(
            "translations",
            f"{translations} (machine translations and dubbed audio by YouTube; "
            "--lang <code> selects one)",
        )
    first = available[0]
    hint = f"Run `youtube-axi transcript {video_id} --lang {first}`"
    values("help", [f"{hint} to read the captions in {first}"])
    return 0


def _video_hint(video_id: str) -> str:
    return f"Run `youtube-axi video {video_id}` to see the description and the chapters"


def _unavailable(
    video_id: str, found: Video, track: CaptionTrack, carried: str, local: bool
) -> int:
    """Report a caption track that the command cannot get now.

    Its hints print as one inline TOON array.

    For a refused translation, the first hint gives the track of the video
    language. During the wait after a refusal, the hints give the time of
    the next automatic request, ``--local`` with its cost when the host can
    make a local transcript, ``--retry`` for a changed network, and the
    commands that send no caption request and operate.

    Args:
        video_id: The video ID.
        found: The video, with the cause and the time of the next request.
        track: The caption track.
        carried: The ``--lang`` and ``--timestamps`` flags to keep.
        local: Whether ``transcript --local`` can operate for the video.

    Returns:
        0, because the state is definite.
    """
    field("transcript", unavailable_state(track, found.unavailable or ""))
    hints = []
    original = caption_track(found.info)
    if track.translated and original:
        hints.append(
            f"Run `youtube-axi transcript {video_id}` to read the captions in "
            f"{original.language} ({original.label})"
        )
    command = f"youtube-axi transcript {video_id}{carried}"
    if found.retry_at is None:
        hints.append(f"Run `{command}` again later to request the captions again")
    else:
        hints.append(
            f"Run `{command}` after {utc(found.retry_at)} to request the captions"
        )
        hints += [local_hint(video_id, found.info)] if local else []
        hints += [
            (
                f"Run `{command} --retry` only after a change of the network; "
                "it sends one caption request now"
            ),
            continue_hint(video_id),
        ]
    values("help", hints)
    return 0


def _no_speech(video_id: str, found: Video, track: CaptionTrack) -> int:
    """Report automatic captions or a local transcript without speech.

    Its hints print as one inline TOON array.

    Args:
        video_id: The video ID.
        found: The video; ``made`` tells how a local transcript was made.
        track: The caption track.

    Returns:
        0, because the state is definite.
    """
    field("transcript", f"{track.language} ({track.label})")
    if found.made:
        field("made", found.made)
    field("size", NO_SPEECH if track.kind == LOCAL else MARKERS_ONLY)
    values("help", [_video_hint(video_id)])
    return 0


def _hints(
    video_id: str, part: Part, carried: str, frames: str | None, other: list[str]
) -> None:
    """Give the hints to the next part, the complete transcript and frames.

    Its hints print as one inline TOON array.

    An empty part first gives the range of the nearest caption. The
    ``--full`` hint gives the size in characters and approximate tokens; the
    last chapter has no ``--full`` hint. When the video language is not
    known, a hint gives ``--lang`` with the first other language code.

    Args:
        video_id: The video ID.
        part: The part that the view shows.
        carried: The ``--lang`` and ``--timestamps`` flags to keep.
        frames: The ``frames --at`` hint, or None.
        other: The first other language code, or an empty list.
    """
    command = f"youtube-axi transcript {video_id}"
    hints = []
    if part.near:
        hints.append(
            f"Run `{command} {part.near}{carried}` to read the captions nearest"
            " to this range"
        )
    if part.next:
        target = "chapter" if part.next.startswith("--chapter") else "part"
        hints.append(f"Run `{command} {part.next}{carried}` to read the next {target}")
    if part.shown and not part.last:
        cost = f"{part.total} chars (about {tokens(part.total)} tokens)"
        hints.append(f"Run `{command} --full{carried}` to read all {cost}")
    hints.extend(
        f"Run `{command} --lang {code}` to read the captions in another language"
        for code in other
    )
    hints.extend([frames] if frames else [])
    if hints:
        values("help", hints)


def _text(part: Part, stamps: bool) -> None:
    """Print the paragraphs, or the nearest caption of an empty part.

    The paragraphs print as one inline TOON array.

    Args:
        part: The part that the view shows.
        stamps: Whether to put the start time before each paragraph.
    """
    if part.nearest is None:
        values(
            "text",
            [
                f"{clock(item.start)} {item.text}" if stamps else item.text
                for item in part.paragraphs
            ],
        )
    else:
        nearest = clock(part.nearest)
        field(
            "text",
            f"0 caption lines in this range; the nearest caption is at {nearest}",
        )


def _head(
    found: Video, track: CaptionTrack, language: str | None, part: Part
) -> list[str]:
    """Print the track, how a local transcript was made, the size and the part.

    Without ``--lang``, a video language that is not known adds the codes
    of the other manual tracks to the track line.

    Args:
        found: The video, with its metadata and ``made``.
        track: The caption track.
        language: The requested language, or None.
        part: The part that the view shows.

    Returns:
        The other language codes, empty when the video language is known.
    """
    codes = [] if language else other_languages(found.info, track)
    unknown = f"; {unknown_language(codes)}" if codes else ""
    field("transcript", f"{track.language} ({track.label}){unknown}")
    if found.made:
        field("made", found.made)
    shown = f" and {text_size(part.paragraphs)} shown" if part.shown else ""
    field("size", f"{part.total} chars{shown}")
    if part.shown:
        field("shown", part.shown)
    return codes


def _load(
    invocation: Invocation, ports: Ports, now: float, local: Transcriber
) -> Video:
    """Get the track: the local transcript with ``--local``, else a caption track.

    Args:
        invocation: The validated command line; the argument is a video ID.
        ports: The downloader, the cache and the caption gate.
        now: The current Unix time.
        local: The transcriber of ``--local``.

    Returns:
        The video with its track and its state.

    Raises:
        Failure: The data cannot be got, a local transcript cannot be made,
            or the cache cannot be written.
    """
    video_id = invocation.arguments[0]
    downloader, cache, gate = ports
    try:
        if "--local" in invocation.flags:
            local_ports = LocalPorts(
                downloader, cache, local, gate.clock, gate.progress
            )
            return make_local(video_id, local_ports)
        return load_transcript(video_id, invocation.option("--lang"), ports, now)
    except OSError as exc:
        raise cache_error("write", exc) from exc


def show(invocation: Invocation, ports: Ports, now: float, local: Transcriber) -> int:
    """Show one part of the transcript, its size and the next part.

    With ``--timestamps``, the last hint is the ``frames --at`` hint for the
    start of the first paragraph. When the video language is not known, a
    hint gives ``--lang`` with another language code. A chapter or a range
    without text gives ``0 caption lines`` and the nearest caption. With
    ``--local``, the track is a local transcript, and each hint keeps
    ``--local``.

    Args:
        invocation: The validated command line; the argument is a video ID.
        ports: The downloader, the cache and the caption gate.
        now: The current Unix time.
        local: The transcriber of ``--local`` and of its hints.

    Returns:
        0. A video without captions, a track that the command cannot get
        now, and automatic captions with only sound markers are definite
        states.

    Raises:
        Usage: An invalid range, also a range outside the video; that error
            has the hint with the valid range.
        Failure: The data cannot be got, or the cache cannot be written.
    """
    video_id, name = invocation.arguments[0], invocation.name
    chapter, start, end = _transcript_range(invocation)
    language = invocation.option("--lang")
    stamps = "--timestamps" in invocation.flags
    found = _load(invocation, ports, now, local)
    track = found.track
    try:
        part = transcript_part(
            found.info,
            found.captions,
            found.automatic,
            chapter,
            start,
            end,
            "--full" in invocation.flags,
        )
    except ValueError as exc:
        raise value_usage(exc, name) from None
    wait_field(found)
    if track is None:
        ready = language is None and local_ready(local, found.info)
        return _no_track(video_id, found.info, language, ready)
    carried = (
        (f" --lang {language}" if language else "")
        + (" --local" if "--local" in invocation.flags else "")
        + (" --timestamps" if stamps else "")
    )
    if found.unavailable:
        ready = found.retry_at is not None and local_ready(local, found.info)
        return _unavailable(video_id, found, track, carried, ready)
    if found.only_markers or (track.kind == LOCAL and not part.total):
        return _no_speech(video_id, found, track)
    codes = _head(found, track, language, part)
    _text(part, stamps)
    if part.others:
        table("chapters", ("n", "start", "title", "chars"), part.others)
    frames = None
    if stamps and part.paragraphs:
        start = part.paragraphs[0].start
        frames = strip_hint(storyboard(found.info), video_id, start)
    _hints(video_id, part, carried, frames, codes[:1])
    return 0
