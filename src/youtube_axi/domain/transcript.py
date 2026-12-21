"""The parts of ``transcript``: a chapter, a time range or the first part.

The first part of a long transcript with chapters is whole chapters from
the start, to 6000 characters and a minimum of one chapter. A chapter and a
time range show whole sentences at their edges; a time range shows a
maximum of 6000 characters, and an empty one gives the nearest caption.
A chapter or a time that the video does not have is ``Hinted``: its hint
gives the valid range and a command that operates. In a local transcript
(a ``SEGMENTED`` track), each chapter start and range edge moves to the
start of the segment that contains it (``snap``), and the segments are the
edges: the sentence extension does not apply.
"""

import dataclasses

from youtube_axi.domain.captions import (
    SEGMENTED,
    Paragraph,
    _events,
    paragraphs,
    select,
    snap,
    text_size,
)
from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import Hinted
from youtube_axi.domain.sentences import whole_sentences

TRANSCRIPT_LIMIT = 6000
END = float("inf")
# The rule of thumb for English text of the OpenAI article "What are tokens
# and how to count them".
CHARS_PER_TOKEN = 4
NEAREST_SPAN = 60


@dataclasses.dataclass(frozen=True)
class Part:
    """The part of a transcript that ``transcript`` shows.

    Attributes:
        paragraphs (list[Paragraph]): The paragraphs to show.
        total (int): The size of the complete transcript.
        shown (str): The name of the part, or "" for the complete transcript.
        others (list[tuple[int, str, str, int]]): (number, start, title, size)
            of each other chapter, when the default view cuts a long
            transcript with chapters.
        next (str): The range flags of the next part, or "" at the end.
        last (bool): Whether the part is the last chapter. Then the complete
            transcript is not a useful next step.
        nearest (float | None): The start of the caption nearest to an
            empty chapter or range, else None.
        near (str): The range flags that read from ``nearest``, else "".
    """

    paragraphs: list[Paragraph]
    total: int
    shown: str
    others: list[tuple[int, str, str, int]]
    next: str
    last: bool = False
    nearest: float | None = None
    near: str = ""


def tokens(chars: int) -> int:
    """Estimate the tokens of a text, with 4 characters for each token.

    Args:
        chars: The number of characters.

    Returns:
        The estimate, rounded to the nearest 100, with a minimum of 100.
    """
    return max(100, round(chars / CHARS_PER_TOKEN / 100) * 100)


def _take(items: list[Paragraph]) -> list[Paragraph]:
    # The first paragraphs, to a maximum of TRANSCRIPT_LIMIT characters.
    taken: list[Paragraph] = []
    for item in items:
        if taken and text_size([*taken, item]) > TRANSCRIPT_LIMIT:
            break
        taken.append(item)
    return taken


Starts = tuple[tuple[float, ...], tuple[float, ...]]


def _chapter(
    info: dict, bounds: Starts, items: list[Paragraph], number: int
) -> tuple[list[Paragraph], str]:
    # bounds: the chapter starts for the label, and the cuts for the text.
    starts, cuts = bounds
    chapter = info["chapters"][number - 1]
    high = cuts[number] if number < len(cuts) else END
    finish = clock(_finish(info, starts, number))
    begin = clock(starts[number - 1])
    label = f"chapter {number}, {begin}-{finish}, {chapter.get('title')}"
    return select(items, cuts[number - 1], high), label


def _finish(info: dict, starts: tuple[float, ...], number: int) -> float | None:
    # The end of a chapter: its end time, else the next start or the duration.
    finish = info["chapters"][number - 1].get("end_time")
    if finish is not None:
        return finish
    return starts[number] if number < len(starts) else info.get("duration")


def _first_chapters(
    info: dict, bounds: Starts, items: list[Paragraph], total: int
) -> Part:
    """Select whole chapters from the start, to a maximum of 6000 characters.

    The part has a minimum of one chapter. ``others`` gives the size of each
    chapter after the part.

    Args:
        info: The metadata of the video.
        bounds: The start of each chapter in seconds, for the labels, and
            the cuts of the text: the same times, or for a local transcript
            the starts of the segments that contain them.
        items: The paragraphs, with a break at each cut.
        total: The size of the complete transcript.

    Returns:
        The part, with the hint for the next chapter.
    """
    starts, cuts = bounds
    ends = (*cuts[1:], END)
    count = 1
    while (
        count < len(cuts)
        and text_size(select(items, cuts[0], ends[count])) <= TRANSCRIPT_LIMIT
    ):
        count += 1
    shown, label = _chapter(info, (starts, cuts), items, count)
    if count > 1:
        shown = select(items, cuts[0], ends[count - 1])
        finish = clock(_finish(info, starts, count))
        label = f"chapters 1-{count}, {clock(starts[0])}-{finish}"
    others = [
        (
            number,
            clock(starts[number - 1]),
            info["chapters"][number - 1].get("title") or "",
            text_size(select(items, cuts[number - 1], ends[number - 1])),
        )
        for number in range(count + 1, len(starts) + 1)
    ]
    return Part(shown, total, label, others, f"--chapter {count + 1}")


def _near(info: dict, events: list, low: float, high: float) -> tuple[float, str]:
    """Find the caption nearest to an empty range, and the flags to read it.

    Args:
        info: The metadata of the video.
        events: The caption events of the track; the list is not empty.
        low: The start of the range, in seconds.
        high: The end of the range, in seconds, or ``END``.

    Returns:
        The start of the nearest caption, and ``--from`` with ``--to`` for
        the duration of the range and a minimum of one minute; only
        ``--from`` when that passes the end of the video.
    """
    nearest = min(
        (start for start, _, _ in events),
        key=lambda start: low - start if start < low else start - high,
    )
    duration = info.get("duration")
    finish = duration if high == END else high
    span = max(NEAREST_SPAN, (finish or low) - low)
    begin = int(nearest)
    flags = f"--from {clock(begin)}"
    if duration is None or begin + span <= duration:
        flags += f" --to {clock(begin + span)}"
    return nearest, flags


def _edges(
    info: dict,
    captions: dict,
    automatic: bool,
    part: Part,
    bounds: tuple[float, float],
) -> Part:
    """Give a chapter or a range whole sentences, or its nearest caption.

    Args:
        info: The metadata of the video.
        captions: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track.
        part: The chapter or the range.
        bounds: The start and the end of the range, in seconds.

    Returns:
        The part with whole sentences at its edges (the segments of a local
        transcript are the edges), or, when it has no text, with the
        nearest caption.
    """
    events = _events(captions, automatic)
    if part.paragraphs or not events:
        shown = part.paragraphs
        if not captions.get(SEGMENTED):
            shown = whole_sentences(shown, events, *bounds)
        return dataclasses.replace(part, paragraphs=shown)
    nearest, flags = _near(info, events, *bounds)
    return dataclasses.replace(part, nearest=nearest, near=flags)


def _time_range(
    info: dict,
    captions: dict,
    automatic: bool,
    bounds: tuple[float, float | None],
    total: int,
) -> Part:
    """Select the paragraphs of a time range, to 6000 characters.

    Args:
        info: The metadata of the video.
        captions: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track.
        bounds: The start and the end of the range in seconds; the end can
            be None for the end of the video.
        total: The size of the complete transcript.

    Returns:
        The part with whole sentences at its edges; for a local transcript,
        from the segment that contains the start, and no sentence rule. The
        ``shown`` label keeps the times that were asked. Above 6000
        characters, whole paragraphs to the limit, and the hint for the rest
        of the range.
    """
    asked, end = bounds
    low = snap(captions, asked)
    high = END if end is None else end
    starts = tuple(
        snap(captions, float(c.get("start_time") or 0))
        for c in info.get("chapters") or []
    )
    cuts = (*starts, low) if end is None else (*starts, low, high)
    items = select(paragraphs(captions, automatic, cuts), low, high)
    duration = info.get("duration")
    label = f"{clock(asked)}-{clock(duration if end is None else end)}"
    following = ""
    if end is not None and (duration is None or end < duration):
        after = end + (end - asked)
        following = f"--from {clock(end)}"
        if duration is None or after < duration:
            following += f" --to {clock(after)}"
    part = _edges(
        info, captions, automatic, Part(items, total, label, [], ""), (low, high)
    )
    shown = _take(part.paragraphs)
    if len(shown) == len(part.paragraphs):
        return dataclasses.replace(part, next=following)
    rest = clock(part.paragraphs[len(shown)].start)
    label = f"{clock(asked)}-{rest} of {label} (the limit is {TRANSCRIPT_LIMIT} chars)"
    following = f"--from {rest}" + ("" if end is None else f" --to {clock(end)}")
    return dataclasses.replace(part, paragraphs=shown, shown=label, next=following)


def _chapter_hint(command: str, count: int) -> str:
    if count:
        return (
            f"This video has chapters 1 to {count}; run `{command} --chapter "
            f"{count}` to read the last chapter"
        )
    return f"This video has no chapters; run `{command}` to read it from the start"


def _check_range(
    info: dict, chapter: int | None, start: int | None, end: int | None
) -> None:
    """Check the chapter and the time range against the video.

    Each error has a hint with the valid range and a command that operates.

    Args:
        info: The metadata of the video.
        chapter: The chapter number, from 1.
        start: The start of the time range, in seconds.
        end: The end of the time range, in seconds.

    Raises:
        Hinted: The video has no such chapter, or the range is outside the
            duration.
    """
    count = len(info.get("chapters") or [])
    command = f"youtube-axi transcript {info.get('id') or '<video>'}"
    if chapter is not None and not 1 <= chapter <= count:
        have = f"{count} chapters" if count else "no chapters"
        raise Hinted(
            f"this video has no chapter {chapter}; it has {have}",
            (_chapter_hint(command, count),),
        )
    duration = info.get("duration")
    if duration is None:
        return
    ends = f"The video ends at {clock(duration)}"
    if start is not None and start >= duration:
        last = clock(max(int(duration) - 1, 0))
        hint = (
            f"{ends}; give --from a time before the end, for example "
            f"`{command} --from {last}`"
        )
        raise Hinted(
            f"--from {clock(start)} is at or after the end of the video "
            f"({clock(duration)})",
            (hint,),
        )
    if end is not None and end > duration:
        begin = "" if start is None else f" --from {clock(start)}"
        raise Hinted(
            f"--to {clock(end)} is after the end of the video ({clock(duration)})",
            (f"{ends}; run `{command}{begin} --to {clock(duration)}`",),
        )


def transcript_part(
    info: dict,
    captions: dict,
    automatic: bool,
    chapter: int | None = None,
    start: int | None = None,
    end: int | None = None,
    full: bool = False,
) -> Part:
    """Select the part of the transcript that ``transcript`` shows.

    Without a range, a transcript of 6000 characters or less shows
    completely. A longer transcript shows whole chapters from the start to
    6000 characters and a minimum of one chapter, or without chapters its
    first paragraphs to 6000 characters. A chapter and a time range get
    whole sentences at their edges, or the nearest caption when they have no
    text; a time range shows whole paragraphs to 6000 characters. In a local
    transcript, a chapter starts at the segment that contains its start.

    Args:
        info: The metadata of the video.
        captions: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track.
        chapter: The chapter number, from 1.
        start: The start of the time range, in seconds.
        end: The end of the time range, in seconds.
        full: Whether to show the complete transcript.

    Returns:
        The part, its name, the total size and the next part.

    Raises:
        ValueError: The video has no such chapter, or the range is outside
            the duration; the error has the hint with the valid range.
    """
    _check_range(info, chapter, start, end)
    starts = tuple(float(c.get("start_time") or 0) for c in info.get("chapters") or [])
    cuts = tuple(snap(captions, start) for start in starts)
    items = paragraphs(captions, automatic, cuts)
    total = text_size(items)
    if chapter is not None:
        shown, label = _chapter(info, (starts, cuts), items, chapter)
        low = cuts[chapter - 1]
        high = cuts[chapter] if chapter < len(cuts) else END
        following = f"--chapter {chapter + 1}" if chapter < len(starts) else ""
        part = Part(shown, total, label, [], following, last=not following)
        return _edges(info, captions, automatic, part, (low, high))
    if start is not None or end is not None:
        return _time_range(info, captions, automatic, (start or 0, end), total)
    if full or total <= TRANSCRIPT_LIMIT:
        return Part(items, total, "", [], "")
    if starts:
        return _first_chapters(info, (starts, cuts), items, total)
    shown = _take(items)
    rest = items[len(shown) :]
    if not rest:
        return Part(items, total, "", [], "")
    window = _take(rest)
    following = f"--from {clock(rest[0].start)}"
    if len(window) < len(rest):
        following += f" --to {clock(rest[len(window)].start)}"
    return Part(shown, total, f"0:00-{clock(rest[0].start)}", [], following)
