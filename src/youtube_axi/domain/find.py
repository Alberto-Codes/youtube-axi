"""The search of ``find``, its context text and the nearest spelling.

The nearest spelling uses the ratio of ``difflib.SequenceMatcher``, with a
higher minimum for a short term. The American Soundex key and the frequency
only break ties. A hit in a chapter line of the description, a line that
starts with the start time of a chapter, gets that time (``chapter_line``).
"""

import dataclasses
import difflib
import re

from youtube_axi.domain.captions import Paragraph, _events, paragraphs
from youtube_axi.domain.clock import clock, parse_time

CONTEXT_LIMIT = 60
# A dot, "!" or "?" ends a sentence only before a space or the end of the
# text, so that the dot in a URL or a number does not.
SENTENCE_END = re.compile(r"[.!?](?=\s|$)|[♪\n]")
# The time at the start of a line, as a chapter line of a description has it:
# "17:03 - ReLU vs Sigmoid", "(1:02:03) Title".
LINE_TIME = re.compile(r"\W*(\d+(?::[0-5]\d){1,2})(?!\d)")
FIRST_HITS = 120
RANGE_BEFORE = 10
RANGE_AFTER = 20
RANGE_STEP = 10
NEAR_RATIO = 0.65
SHORT_TERM = 5
SHORT_NEAR_RATIO = 0.8
WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")
SOUNDEX_CODES = {
    **dict.fromkeys("bfpv", "1"),
    **dict.fromkeys("cgjkqsxz", "2"),
    **dict.fromkeys("dt", "3"),
    "l": "4",
    **dict.fromkeys("mn", "5"),
    "r": "6",
}


@dataclasses.dataclass(frozen=True)
class Hit:
    """One row of ``find``: a line with one or more matches of a term.

    Attributes:
        start (float | None): The start of the caption event that contains
            the line, or of the chapter of a chapter line, in seconds; None
            for another line of the description.
        chapter (int | str): The chapter number, or ``-`` without chapters
            and for a line of the description that is not a chapter line.
        text (str): The context text of the matches.
        count (int): The number of matches in the line.
        in_description (bool): Whether the line is in the description.
    """

    start: float | None
    chapter: int | str
    text: str
    count: int = 1
    in_description: bool = False


def distinct_terms(terms: tuple[str, ...]) -> tuple[str, ...]:
    """Remove each repeated term, without case.

    Args:
        terms: The terms, in the order of the command line.

    Returns:
        The terms without repeats; the first form of each term stays.
    """
    forms: dict[str, str] = {}
    for term in terms:
        forms.setdefault(term.casefold(), term)
    return tuple(forms.values())


def context(text: str, low: int, high: int) -> str:
    """Give the sentence of a match, cut to 60 characters on each side.

    A sentence ends at ``.``, ``!`` or ``?`` before a space or the end of
    the text, and at ``♪`` or a line break. A cut occurs between two words,
    and the text keeps the complete match.

    Args:
        text: The paragraph or the description.
        low: The index of the first character of the match.
        high: The index after the last character of the match.

    Returns:
        The context text, on one line.
    """
    ends = list(SENTENCE_END.finditer(text))
    first = max((end.end() for end in ends if end.start() < low), default=0)
    last = min((end.end() for end in ends if end.start() >= high), default=len(text))
    if low - first > CONTEXT_LIMIT:
        space = text.find(" ", low - CONTEXT_LIMIT, low)
        first = low if space < 0 else space + 1
    if last - high > CONTEXT_LIMIT:
        space = text.rfind(" ", high, high + CONTEXT_LIMIT + 1)
        last = high if space < 0 else space
    return " ".join(text[first:last].split())


def _event_paragraphs(
    track: dict, automatic: bool, breaks: tuple[float, ...]
) -> list[tuple[Paragraph, list[tuple[int, float]]]]:
    """Give each paragraph with the offset and the start of each event in it.

    A paragraph is the text of consecutive events, joined with one space.

    Args:
        track: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track.
        breaks: Times in seconds where a paragraph must start.

    Returns:
        (paragraph, [(offset in the text, event start)]) in time order.
    """
    events = _events(track, automatic)
    result = []
    index = 0
    for item in paragraphs(track, automatic, breaks):
        offsets: list[tuple[int, float]] = []
        offset = 0
        while offset < len(item.text) and index < len(events):
            offsets.append((offset, events[index][0]))
            offset += len(events[index][2]) + 1
            index += 1
        result.append((item, offsets))
    return result


def chapter_line(
    description: str, index: int, starts: tuple[float, ...]
) -> tuple[float | None, int | str]:
    """Give the chapter of a line of the description that is a chapter line.

    A chapter line starts with the start time of a chapter, in whole
    seconds, for example ``17:03 - ReLU vs Sigmoid``.

    Args:
        description: The description.
        index: The index of a character of the line.
        starts: The start of each chapter, in seconds, in order.

    Returns:
        (the start of the chapter, its number), or (None, ``-``) for a line
        that is not a chapter line.
    """
    line = description[description.rfind("\n", 0, index) + 1 :]
    match = LINE_TIME.match(line)
    numbers = {int(start): number for number, start in enumerate(starts, 1)}
    number = numbers.get(parse_time(match.group(1))) if match else None
    if number is None:
        return None, "-"
    return starts[number - 1], number


def _add(hits: list[Hit], hit: Hit) -> None:
    """Add a hit, or count it in the last hit when it is the same line.

    The same line has the same start, text and source.

    Args:
        hits: The hits so far, in order; changed in place.
        hit: The hit of one match.
    """
    last = hits[-1] if hits else None
    if last and (last.start, last.text, last.in_description) == (
        hit.start,
        hit.text,
        hit.in_description,
    ):
        hits[-1] = dataclasses.replace(last, count=last.count + 1)
    else:
        hits.append(hit)


def find_hits(info: dict, captions: dict, automatic: bool, term: str) -> list[Hit]:
    """Find a term, without case, in the transcript and the description.

    The term matches as a substring. The matches with the same context text
    in the same caption event, or in the description, are one hit with a
    count. A hit in a chapter line of the description has the start and
    the number of the chapter.

    Args:
        info: The metadata of the video.
        captions: The decoded ``json3`` document, empty without a track.
        automatic: Whether the track is an automatic track.
        term: The text to find.

    Returns:
        The hits of the description, then the hits of the transcript in time
        order. The description comes first, so a limit cannot push it out.
    """
    pattern = re.compile(re.escape(term), re.IGNORECASE)
    starts = tuple(float(c.get("start_time") or 0) for c in info.get("chapters") or [])
    description = str(info.get("description") or "")
    hits: list[Hit] = []
    for match in pattern.finditer(description):
        start, chapter = chapter_line(description, match.start(), starts)
        text = context(description, *match.span())
        _add(hits, Hit(start, chapter, text, in_description=True))
    for item, offsets in _event_paragraphs(captions, automatic, starts):
        for match in pattern.finditer(item.text):
            start = max(s for offset, s in offsets if offset <= match.start())
            number: int | str = "-"
            if starts:
                number = max(sum(1 for low in starts if low <= start), 1)
            _add(hits, Hit(start, number, context(item.text, *match.span())))
    return hits


def soundex(word: str) -> str:
    """Calculate the American Soundex key of a word.

    Args:
        word: A word of ASCII letters, with or without apostrophes.

    Returns:
        A letter and three digits, for example ``V624`` for ``Vercel``.
    """
    letters = [char for char in word.lower() if char.isalpha()]
    key = letters[0].upper()
    last = SOUNDEX_CODES.get(letters[0], "")
    for char in letters[1:]:
        if char in "hw":
            continue
        code = SOUNDEX_CODES.get(char, "")
        if code and code != last:
            key += code
        last = code
    return (key + "000")[:4]


def nearest_spelling(captions: dict, automatic: bool, term: str) -> str | None:
    """Suggest the automatic-caption word with the spelling nearest to a term.

    Automatic captions write a name by its sound; manual captions get no
    suggestion. A short term needs a higher ratio, because one common letter
    gives a short word a large ratio. The ratio of ``difflib.SequenceMatcher``
    on the lowercase words measures the nearness. Of two words with the
    same ratio, a word with the Soundex key of the term comes first, then
    the more frequent word, then the first word in the transcript.

    Args:
        captions: The decoded ``json3`` document, empty without a track.
        automatic: Whether the track is an automatic track.
        term: The term without a match.

    Returns:
        The word as it first shows in the transcript, or None for manual
        captions, for a term that is not one word of letters, and when no
        word has the minimum ratio: ``SHORT_NEAR_RATIO`` for a term of
        ``SHORT_TERM`` letters or fewer, else ``NEAR_RATIO``.
    """
    if not automatic or not WORD.fullmatch(term):
        return None
    lower_term = term.lower()
    key = soundex(term)
    counts: dict[str, int] = {}
    forms: dict[str, str] = {}
    for item in paragraphs(captions, automatic):
        for word in WORD.findall(item.text):
            lower = word.lower()
            counts[lower] = counts.get(lower, 0) + 1
            forms.setdefault(lower, word)
    ratios = {
        lower: difflib.SequenceMatcher(None, lower_term, lower).ratio()
        for lower in counts
    }
    minimum = SHORT_NEAR_RATIO if len(lower_term) <= SHORT_TERM else NEAR_RATIO
    near = [lower for lower in counts if ratios[lower] >= minimum]
    if not near:
        return None
    best = max(
        near,
        key=lambda lower: (ratios[lower], soundex(lower) == key, counts[lower]),
    )
    return forms[best]


def first_hits_range(starts: list[float], duration: float | None) -> str:
    """Give the ``transcript`` range flags around the first hits.

    The first hits start in 120 seconds after the first hit. The range
    starts 10 seconds before the first hit and ends 20 seconds after the
    last of the first hits, both rounded out to 10 seconds.

    Args:
        starts: The times of the hits in the transcript, in time order; at
            least one.
        duration: The duration of the video, or None.

    Returns:
        ``--from <time> --to <time>``, without ``--to`` when the range ends
        at or after the end of the video.
    """
    group = [start for start in starts if start - starts[0] <= FIRST_HITS]
    low = max(int(starts[0] - RANGE_BEFORE) // RANGE_STEP * RANGE_STEP, 0)
    high = int(-(-(group[-1] + RANGE_AFTER) // RANGE_STEP)) * RANGE_STEP
    flags = f"--from {clock(low)}"
    if duration is None or high < duration:
        flags += f" --to {clock(high)}"
    return flags
