"""The ``find`` view: the times of terms in the transcript and description.

Each list of hints prints as one inline TOON array.

A term without a match in automatic captions gets the hint to the caption
word with the nearest spelling. The first hit with a time, in the
transcript or in a chapter line of the description, gets the ``frames
--at`` hint, last. A caption track that is not available now gives its
state, and the search examines only the description; in the wait after a
refusal, the hints give the time of the next caption request and the
commands that operate. A wait before the caption request gives the ``wait``
field. In the wait and for a video without a caption track, the
``transcript --local`` hint with its cost shows when the host can make a
local transcript. A local transcript gets its own note and the nearest
spelling, as automatic captions do.
"""

import shlex

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.captions import CaptionGate
from youtube_axi.application.local import local_ready
from youtube_axi.application.transcript import load_transcript
from youtube_axi.application.video import Video
from youtube_axi.cli.arguments import Invocation
from youtube_axi.cli.common import cache_error, wait_field
from youtube_axi.domain.caption_record import after, continue_hint
from youtube_axi.domain.clock import clock
from youtube_axi.domain.find import (
    Hit,
    distinct_terms,
    find_hits,
    first_hits_range,
    nearest_spelling,
)
from youtube_axi.domain.frames import storyboard
from youtube_axi.domain.local import local_hint
from youtube_axi.domain.strip import strip_hint
from youtube_axi.domain.video import details, unavailable_state
from youtube_axi.ports import Cache, Downloader, Transcriber

FIND_LIMIT = 10
NO_TRACK = "0 caption tracks, description only"
NOTES = {
    "automatic": "the captions are automatic, and names can have an incorrect spelling",
    "local": (
        "the transcript is a local machine transcript, and names can have an "
        "incorrect spelling"
    ),
}


def _total(term: str, hits: list[Hit], limit: int, read: bool) -> str:
    """Give the counts of one term: rows of each source, occurrences, shown.

    Args:
        term: The term.
        hits: The hits of the term.
        limit: The number of hits that the tables show.
        read: Whether the search read a caption track; without one, the
            count is only the count of the description.

    Returns:
        For example ``6 in the transcript and 0 in the description for
        'pasito' (12 occurrences, 5 of 6 shown)``, or ``1 for 'relu'``.
    """
    occurrences = sum(hit.count for hit in hits)
    notes = [f"{occurrences} occurrences"] if occurrences > len(hits) else []
    if len(hits) > limit:
        notes.append(f"{limit} of {len(hits)} shown")
    total = f"{len(hits)} for '{term}'"
    if read:
        described = sum(hit.in_description for hit in hits)
        total = (
            f"{len(hits) - described} in the transcript and {described} in the "
            f"description for '{term}'"
        )
    return f"{total} ({', '.join(notes)})" if notes else total


def _matches(results: list[tuple[str, list[Hit]]], limit: int, found: Video) -> str:
    """Give the ``matches`` line: the counts of each term and where it looked.

    With a caption track that the search read, each term gives its count in
    the transcript and in the description, and ``;`` separates the terms.
    Without one, the line gives the counts in the description, and says
    why the search did not read the captions.

    Args:
        results: Each term with its hits.
        limit: The number of hits that the tables show.
        found: The caption track that the search read, and its state.

    Returns:
        The ``matches`` line.
    """
    if found.track and not found.unavailable:
        return "; ".join(_total(term, hits, limit, True) for term, hits in results)
    totals = " and ".join(_total(term, hits, limit, False) for term, hits in results)
    if found.unavailable:
        return f"{totals} in the description (the captions are not available now)"
    return f"{totals} in the description"


def _caption_state(
    video_id: str, results: list[tuple[str, list[Hit]]], found: Video, local: bool
) -> list[str]:
    """Write the state of the captions, and give the hint to search again.

    A track that the command cannot get now gives the ``captions`` field and
    the hint to search again later. In the wait after a refusal in the
    record of caption requests, the hint gives the time of the next caption
    request instead, then ``transcript --local`` when the host can make a
    local transcript, and the last hint names the commands that operate. A
    video without a caption track gives the ``note`` that the search read
    only the description, and the ``--local`` hint. A term without a match
    in a track that the search read gives the ``note`` about the kind of the
    captions.

    Args:
        video_id: The video ID.
        results: Each term with its hits, in the order of the command line.
        found: The caption track that the search read, and its state.
        local: Whether ``transcript --local`` can operate for the video.

    Returns:
        The hint to search again, with the hint to the commands that operate
        in the wait, or no hint.
    """
    made = [local_hint(video_id, found.info)] if local else []
    if found.track and found.unavailable:
        field("captions", unavailable_state(found.track, found.unavailable))
        quoted = " ".join(shlex.quote(term) for term, _ in results)
        command = f"Run `youtube-axi find {video_id} {quoted}`"
        if found.retry_at is None:
            return [f"{command} again later to also examine the transcript"]
        return [
            f"{command}{after(found.retry_at)} to also examine the transcript",
            *made,
            continue_hint(video_id),
        ]
    if not found.track:
        field("note", NO_TRACK)
        return made
    if any(not hits for _, hits in results):
        field("note", NOTES.get(found.track.kind, "the captions are manual"))
    return []


def _missed_hints(
    video_id: str, missed: list[str], spelled: bool, found: Video
) -> list[str]:
    """Give the nearest-spelling hints and the ``video --full`` hint.

    Args:
        video_id: The video ID.
        missed: The terms without a match.
        spelled: Whether the track is machine text: automatic captions or a
            local transcript.
        found: The caption track that the search read, and its state; a
            track that is not available now has no words to suggest.

    Returns:
        The hints; ``video --full`` only when ``video`` cuts the description.
    """
    hints = []
    for term in missed:
        word = nearest_spelling(found.captions, spelled, term)
        if word:
            hints.append(
                f"Run `youtube-axi find {video_id} {word}` to find '{word}', "
                f"the caption word with the nearest spelling to '{term}'"
            )
    if missed and details(found.info, full=False)[1]:
        hints.append(
            f"Run `youtube-axi video {video_id} --full` to read the complete "
            "description"
        )
    return hints


def _hints(
    video_id: str,
    results: list[tuple[str, list[Hit]]],
    limit: int,
    limit_max: int,
    found: Video,
) -> list[str]:
    """Give the hints to the first hits, more hits and the nearest spelling.

    The last hint is the ``frames --at`` hint for the first hit with a
    time, in the transcript or in a chapter line, for a storyboard that
    shows a layout. In the wait after a refusal, the ``transcript`` hint
    gives the time of the next caption request. The nearest spelling is
    for machine text: automatic captions and a local transcript.

    Args:
        video_id: The video ID.
        results: Each term with its hits, in the order of the command line.
        limit: The number of hits that the tables show.
        limit_max: The largest ``--limit``.
        found: The caption track that the search read, and its state.

    Returns:
        The hints.
    """
    spelled = bool(found.track) and found.track.kind != "manual"
    hints = []
    timed = [
        sorted(hit.start for hit in hits if hit.start is not None)
        for _, hits in results
    ]
    first = next((starts for starts in timed if starts), None)
    if first:
        flags = first_hits_range(first, found.info.get("duration"))
        hints.append(
            f"Run `youtube-axi transcript {video_id} {flags}`"
            f"{after(found.retry_at)} to read the part of the first hits"
        )
    cut = max((len(hits) for _, hits in results if len(hits) > limit), default=0)
    more = min(cut, limit_max)
    if more > limit:
        quoted = " ".join(shlex.quote(term) for term, _ in results)
        hints.append(
            f"Run `youtube-axi find {video_id} {quoted} --limit {more}` "
            f"to see up to {more} hits for each term"
        )
    missed = [term for term, hits in results if not hits]
    hints.extend(_missed_hints(video_id, missed, spelled, found))
    if first:
        frames = strip_hint(storyboard(found.info), video_id, first[0])
        hints.extend([frames] if frames else [])
    return hints


def _row(hit: Hit) -> tuple[str, int | str, str]:
    """Give the row of a hit with a time.

    Args:
        hit: A hit in the transcript or in a chapter line.

    Returns:
        (time, chapter, text).
    """
    return clock(hit.start), hit.chapter, hit.text


def _tables(results: list[tuple[str, list[Hit]]], limit: int) -> None:
    """Write the ``description_hits``, ``chapter_hits`` and ``hits`` tables.

    The rows of the description come first and count for the limit. A term
    without a row in the description has no ``description_hits`` table, and
    a term without a row in a chapter line has no ``chapter_hits`` table.

    Args:
        results: Each term with its hits.
        limit: The number of hits that the tables show for each term.
    """
    columns = ("time", "chapter", "text")
    for number, (_, hits) in enumerate(results, start=1):
        suffix = "" if len(results) == 1 else f"_{number}"
        shown = hits[:limit]
        described = [(hit.text,) for hit in shown if hit.start is None]
        chapters = [
            _row(hit) for hit in shown if hit.in_description and hit.start is not None
        ]
        if described:
            table(f"description_hits{suffix}", ("text",), described)
        if chapters:
            table(f"chapter_hits{suffix}", columns, chapters)
        spoken = [_row(hit) for hit in shown if not hit.in_description]
        table(f"hits{suffix}", columns, spoken)


def show(
    invocation: Invocation,
    ports: tuple[Downloader, Cache, CaptionGate],
    now: float,
    limit_max: int,
    local: Transcriber,
) -> int:
    """Find each term in the transcript and the description.

    Its hints print as one inline TOON array.

    A repeated term, without case, is searched one time. The ``matches``
    line gives the number of rows of each term in the transcript and in the
    description, and the occurrences when they are more. One term has the
    tables ``description_hits``, ``chapter_hits`` and ``hits``; several
    terms have ``hits_1``, ``hits_2`` and so on. Each term
    shows a maximum of ``--limit`` rows, the description first; a cut term
    says so and gives the ``--limit`` hint. A term without a match gives the
    places that the search examined, the kind of the captions, the nearest
    spelling for automatic captions and, for a cut description, the
    ``video --full`` hint. A video without a caption track says so. A track
    that the command cannot get now gives its state and the hint to search
    again later; the search then examines only the description, and the
    ``matches`` line says so. A local transcript in the cache is the track
    when no YouTube caption track is in the cache.

    Args:
        invocation: The validated command line; the arguments are a video ID
            and one or more terms.
        ports: The downloader, the cache and the caption gate.
        now: The current Unix time.
        limit_max: The largest ``--limit``.
        local: The transcriber, for the ``--local`` hint; no run occurs.

    Returns:
        0. An empty result is a success.

    Raises:
        Failure: The data cannot be got, or the cache cannot be written.
    """
    video_id = invocation.arguments[0]
    terms = distinct_terms(invocation.arguments[1:])
    limit = int(invocation.option("--limit") or FIND_LIMIT)
    try:
        found = load_transcript(video_id, None, ports, now)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    automatic = bool(found.track) and found.track.kind == "automatic"
    results = [
        (term, find_hits(found.info, found.captions, automatic, term)) for term in terms
    ]
    wait_field(found)
    field("matches", _matches(results, limit, found))
    _tables(results, limit)
    wanted = not found.track or found.retry_at is not None
    ready = wanted and local_ready(local, found.info)
    hints = _caption_state(video_id, results, found, ready)
    hints += _hints(video_id, results, limit, limit_max, found)
    if hints:
        values("help", hints)
    return 0
