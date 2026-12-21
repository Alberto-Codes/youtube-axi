"""Whole sentences at the edges of a chapter or a time range of ``transcript``.

A part that starts or ends in the middle of a sentence gets the caption text
to the edge of that sentence, from the punctuation of the captions, within
``SENTENCE_REACH`` seconds. Captions without punctuation are not changed.
"""

import re

from youtube_axi.domain.captions import Paragraph

SENTENCE_REACH = 30.0
# The end of a sentence: . ! ? or … (U+2026), with closing quotation marks
# (also U+201D and U+2019) or brackets, before a space or at the end of the
# caption text.
SENTENCE_END = re.compile("[.!?\\u2026][\"'\\u201d\\u2019)\\]]*(?=\\s|$)")

Event = tuple[float, float, str]


def _lead(events: list[Event], low: float) -> tuple[float, str] | None:
    """Give the start of the sentence that continues at the range start.

    Args:
        events: The caption events of the track.
        low: The start of the range, in seconds.

    Returns:
        (start time, text) of the caption text before ``low`` from the start
        of the sentence, or None when the range starts a sentence or when no
        sentence start is in ``SENTENCE_REACH`` seconds.
    """
    texts: list[str] = []
    time = low
    for start, _, text in reversed([event for event in events if event[0] < low]):
        if start < low - SENTENCE_REACH:
            return None
        ends = list(SENTENCE_END.finditer(text))
        if ends:
            rest = text[ends[-1].end() :].strip()
            if rest:
                texts.insert(0, rest)
                time = start
            return (time, " ".join(texts)) if texts else None
        texts.insert(0, text)
        time = start
    return (time, " ".join(texts)) if texts else None


def _tail(events: list[Event], high: float) -> str | None:
    """Give the end of the sentence that continues after the range end.

    Args:
        events: The caption events of the track.
        high: The end of the range, in seconds; it is not part of the range.

    Returns:
        The caption text from ``high`` to the end of the sentence, or None
        when the range ends a sentence or when no sentence end is in
        ``SENTENCE_REACH`` seconds.
    """
    before = [text for start, _, text in events if start < high]
    if before and any(
        m.end() == len(before[-1]) for m in SENTENCE_END.finditer(before[-1])
    ):
        return None
    texts: list[str] = []
    for start, _, text in (event for event in events if event[0] >= high):
        if start >= high + SENTENCE_REACH:
            return None
        found = SENTENCE_END.search(text)
        if found:
            texts.append(text[: found.end()])
            return " ".join(texts)
        texts.append(text)
    return " ".join(texts) if texts else None


def whole_sentences(
    items: list[Paragraph], events: list[Event], low: float, high: float
) -> list[Paragraph]:
    """Extend the first and the last paragraph to whole sentences.

    Args:
        items: The paragraphs of the range, in time order.
        events: The caption events of the track.
        low: The start of the range, in seconds.
        high: The end of the range, in seconds; it is not part of the range.

    Returns:
        The paragraphs. The first starts at the start of its sentence and the
        last ends at the end of its sentence, when the captions have
        punctuation and the edge is in ``SENTENCE_REACH`` seconds.
    """
    if not items or not any(SENTENCE_END.search(text) for _, _, text in events):
        return items
    result = list(items)
    lead = _lead(events, low)
    if lead:
        result[0] = Paragraph(lead[0], f"{lead[1]} {result[0].text}")
    tail = _tail(events, high)
    if tail:
        result[-1] = Paragraph(result[-1].start, f"{result[-1].text} {tail}")
    return result
