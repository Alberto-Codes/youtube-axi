"""Caption tracks and the paragraphs of a ``json3`` track.

The selection of the track of the video language and of a requested
language, the types of tracks (manual, the original automatic track and
translations), the language code of a key with an 11-character ID suffix
(for example a constructed related-video id), the expiry of a track URL,
the removal of rolling duplicates and of sound markers, and the paragraphs
that ``video``, ``transcript`` and ``find`` show are here, and the other
language codes when the video language is not known. A local transcript
(``domain/local.py``) is a track of the kind ``LOCAL`` in ``LOCAL_FILE``; it
has no URL, and its decoded track is ``SEGMENTED``.
"""

import dataclasses
import re

PARAGRAPH_LIMIT = 500
PARAGRAPH_PAUSE = 2.0
ORIGINAL = "-orig"
# A key such as en-RelVidEn001: a language code and an ID of 11 characters.
ID_SUFFIX = re.compile(r"([A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,4})?)-[A-Za-z0-9_-]{11}")
MARKERS_ONLY = "0 chars of speech (the captions contain only sound markers)"
LANGUAGES_SHOWN = 8
# The kind and the cache file of a transcript that this host made from the
# audio with ``transcript --local``.
LOCAL = "local"
LOCAL_FILE = "transcript.local.json"
# The key of a decoded track whose events are the segments of a local
# transcript. A time in a segment belongs to that segment (``snap``).
SEGMENTED = "segmented"
# A caption URL that asks YouTube to translate the track.
TRANSLATION = re.compile(r"[?&]tlang=")
# A sound marker of automatic captions: words of letters only in square
# brackets, for example [music] or [Applause], and the speaker change ">>".
# "[ __ ]", a removed word, has no letter and stays.
SOUND_MARKER = re.compile(r"\[\s*[^\W\d_]+(?:[\s'-]+[^\W\d_]+)*\s*\]|(?<!\S)>>(?!\S)")


@dataclasses.dataclass(frozen=True)
class CaptionTrack:
    """The ``json3`` caption track that a command reads.

    Attributes:
        key (str): The key of the track in the metadata, for example ``en``
            or ``en-RelVidEn001``; the language of a local transcript.
        kind (str): ``manual``, ``automatic`` or ``LOCAL``. A translation is
            automatic.
        url (str): The ``json3`` URL. It expires some hours after the
            metadata request. Empty for a local transcript.
        translated (bool): Whether YouTube makes the track as a machine
            translation of an automatic track.
        model (str): The model that made a local transcript; empty for a
            YouTube track.
    """

    key: str
    kind: str
    url: str
    translated: bool = False
    model: str = ""

    @property
    def language(self) -> str:
        """The language code of the track, without an ID suffix.

        Returns:
            For example ``en`` for the key ``en-RelVidEn001``.
        """
        return language_code(self.key)

    @property
    def label(self) -> str:
        """The kind that the output shows.

        Returns:
            ``manual``, ``automatic``, ``translation``, or for a local
            transcript ``local transcript, model <model>``.
        """
        if self.kind == LOCAL:
            return f"local transcript, model {self.model}"
        return "translation" if self.translated else self.kind

    @property
    def file(self) -> str:
        """The name of the track in the cache. It has the complete key.

        Returns:
            For example ``captions.en.json3`` or
            ``captions.en-RelVidEn001.json3``; ``LOCAL_FILE`` for a local
            transcript.
        """
        return LOCAL_FILE if self.kind == LOCAL else f"captions.{self.key}.json3"


def language_code(key: str) -> str:
    """Remove the ID suffix from the key of a caption track.

    Args:
        key: The key, for example ``en-US-RelVidUs001`` or ``es``.

    Returns:
        The language code, for example ``en-US`` or ``es``.
    """
    match = ID_SUFFIX.fullmatch(key)
    return match.group(1) if match else key


def _primary(code: object) -> str:
    return str(code or "").split("-", 1)[0].lower()


def _json3(entries: object) -> tuple[str, bool] | None:
    """Give the ``json3`` URL of one key, an original before a translation.

    Args:
        entries: The list of formats of one caption key.

    Returns:
        (URL, translated), or None when the key has no ``json3`` format.
    """
    if not isinstance(entries, list):
        return None
    urls = [
        entry.get("url")
        for entry in entries
        if isinstance(entry, dict) and entry.get("ext") == "json3" and entry.get("url")
    ]
    if not urls:
        return None
    original = [url for url in urls if not TRANSLATION.search(url)]
    return (original[0], False) if original else (urls[0], True)


def _tracks(info: dict) -> list[CaptionTrack]:
    """List each caption key that has a ``json3`` track, manual keys first.

    Args:
        info: The metadata of the video.

    Returns:
        The tracks in the order of the metadata.
    """
    found = []
    for kind, group in (("manual", "subtitles"), ("automatic", "automatic_captions")):
        for key, entries in (info.get(group) or {}).items():
            url = _json3(entries)
            if url:
                found.append(CaptionTrack(key, kind, *url))
    return found


def _plain_first(tracks: list[CaptionTrack]) -> list[CaptionTrack]:
    # Manual first; in each kind, a key without an ID suffix before a key with
    # one; else the order of the metadata.
    return sorted(tracks, key=lambda t: (t.kind != "manual", t.key != t.language))


def original_track(info: dict) -> CaptionTrack | None:
    """Select the original automatic track: the speech of the video.

    It is the ``-orig`` key in the video language. Without that key, it is
    the first ``-orig`` key, then the first automatic key that is not a
    translation.

    Args:
        info: The metadata of the video.

    Returns:
        The track, or None when the video has no original automatic track.
    """
    primary = _primary(info.get("language"))
    automatic = [t for t in _tracks(info) if t.kind == "automatic" and not t.translated]
    originals = [t for t in automatic if t.key.endswith(ORIGINAL)]
    in_language = [t for t in originals if _primary(t.key) == primary]
    choices = in_language or originals or automatic
    return choices[0] if choices else None


def caption_track(info: dict) -> CaptionTrack | None:
    """Select the caption track that is most likely in the video language.

    With the ``language`` field, a track in that language comes first, a
    manual track before an automatic track; the match uses the primary
    subtag, because ``language`` can be ``en-US`` while the keys are ``en``
    and ``en-orig``. Without the field, the language of the original
    automatic track applies, because YouTube makes it from the audio: a
    manual track in that language, else the original automatic track. Without
    both, the first manual track is used. In each step, a key without an ID
    suffix comes before a key with one.

    Args:
        info: The metadata of the video.

    Returns:
        The track, or None when the video has no ``json3`` track.
    """
    tracks = _plain_first([t for t in _tracks(info) if not t.translated])
    manual = [t for t in tracks if t.kind == "manual"]
    original = original_track(info)
    primary = _primary(info.get("language"))
    if not primary and original:
        spoken = _primary(original.key)
        return next((t for t in manual if _primary(t.key) == spoken), original)
    in_language = [t for t in tracks if primary and _primary(t.key) == primary]
    preferred = [t for t in in_language if not t.key.endswith(ORIGINAL)]
    for choices in (preferred, in_language, manual):
        if choices:
            return choices[0]
    return original


def caption_languages(info: dict) -> tuple[list[str], int]:
    """List the tracks that an agent can select, and count the translations.

    The list has the manual keys and the original automatic key. The other
    automatic keys in another language are translations: machine
    translations, and the automatic tracks of dubbed audio.

    Args:
        info: The metadata of the video.

    Returns:
        The keys, each key one time, and the number of translations.
    """
    tracks = _tracks(info)
    keys = [t.key for t in tracks if t.kind == "manual"]
    original = original_track(info)
    if original and original.key not in keys:
        keys.append(original.key)
    spoken = _primary(original.key) if original else ""
    others = {
        t.key for t in tracks if t.kind == "automatic" and _primary(t.key) != spoken
    }
    return keys, len(others)


def other_manual_tracks(info: dict, track: CaptionTrack) -> int:
    """Count the manual tracks other than the selected track.

    Args:
        info: The metadata of the video.
        track: The selected track.

    Returns:
        The number of manual keys with a ``json3`` track, without ``track``.
    """
    return sum(1 for t in _tracks(info) if t.kind == "manual" and t.key != track.key)


def other_languages(info: dict, track: CaptionTrack) -> list[str]:
    """List the language codes when the video language is not known.

    The language is not known when the metadata gives no ``language`` and
    the video has no original automatic track. Then the default track is
    only the first manual track, and its language can be wrong.

    Args:
        info: The metadata of the video.
        track: The selected track.

    Returns:
        The codes of the other manual tracks without ID suffixes, each code
        one time, in the order of the metadata; empty when the video
        language is known.
    """
    if _primary(info.get("language")) or original_track(info):
        return []
    codes: list[str] = []
    for other in _tracks(info):
        code = other.language
        if other.kind == "manual" and code not in (*codes, track.language):
            codes.append(code)
    return codes


def unknown_language(codes: list[str]) -> str:
    """Give the clause that tells that the video language is not known.

    Args:
        codes: The codes of ``other_languages``.

    Returns:
        For example ``the video language is not known, other manual tracks:
        en, en-US, es, es-ES``, with a maximum of 8 codes.
    """
    shown = ", ".join(codes[:LANGUAGES_SHOWN])
    more = len(codes) - LANGUAGES_SHOWN
    rest = f" and {more} more" if more > 0 else ""
    return f"the video language is not known, other manual tracks: {shown}{rest}"


def language_track(info: dict, code: str) -> CaptionTrack | None:
    """Select the caption track of a requested language.

    An exact key comes first, then a key whose code without the ID suffix is
    the code, for example ``es-ES-RelVidEs001`` for ``es-ES``. Then the
    primary subtag is compared: a track
    that is not a translation before a translation, an ``-orig`` key last,
    and else a manual track before an automatic track and a key without an
    ID suffix before a key with one.

    Args:
        info: The metadata of the video.
        code: The language, for example ``en`` or ``en-US``.

    Returns:
        The track, or None when the video has no track in the language.
    """
    primary = _primary(code)
    candidates = [
        (
            (
                t.key.lower() != code.lower(),
                t.language.lower() != code.lower(),
                t.translated,
                t.key.endswith(ORIGINAL),
            ),
            t,
        )
        for t in _plain_first(_tracks(info))
        if _primary(t.key) == primary
    ]
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def expired(url: str, now: float) -> bool:
    """Tell whether a URL from the metadata is past its ``expire`` time.

    Args:
        url: A caption or stream URL.
        now: The current Unix time.

    Returns:
        True when the URL has an ``expire`` parameter before ``now``.
    """
    query = url.partition("?")[2]
    params = dict(part.partition("=")[::2] for part in query.split("&"))
    value = params.get("expire", "")
    return value.isdigit() and int(value) <= now


@dataclasses.dataclass(frozen=True)
class Paragraph:
    """One paragraph of a transcript.

    Attributes:
        start (float): The start time of its first caption event, in seconds.
        text (str): The text, on one line.
    """

    start: float
    text: str


def _overlap(previous: list[str], current: list[str]) -> int:
    # The number of leading lines of current that end the previous event.
    for size in range(min(len(previous), len(current)), 0, -1):
        if previous[-size:] == current[:size]:
            return size
    return 0


def speech(text: str) -> str:
    """Remove the sound markers from the text of automatic captions.

    Args:
        text: The text of one caption event.

    Returns:
        The text without ``[music]``, ``[Applause]``, ``>>`` and the other
        markers of ``SOUND_MARKER``, on one line.
    """
    return " ".join(SOUND_MARKER.sub(" ", text).split())


def only_markers(track: dict, automatic: bool) -> bool:
    """Tell whether automatic captions have text, but no speech.

    Args:
        track: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track.

    Returns:
        True when the track has text and each text is a sound marker.
    """
    if not automatic or _events(track, automatic):
        return False
    return any(
        seg.get("utf8", "").strip()
        for event in track.get("events") or []
        for seg in event.get("segs") or []
    )


def _events(track: dict, automatic: bool) -> list[tuple[float, float, str]]:
    """Give the caption events, without the rolling duplicates.

    An automatic event can show the lines of the event before it again, or
    extend its last line. Only the new text of such an event is kept, without
    its sound markers. An event with only markers is not kept.

    Args:
        track: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track.

    Returns:
        (start, end of speech, text) for each event that has new text. The
        end of speech is the time of the last word, or the end of the event
        when the event gives no word times.
    """
    events = []
    previous: list[str] = []
    for event in track.get("events") or []:
        segs = event.get("segs") or []
        raw = "".join(seg.get("utf8", "") for seg in segs)
        current = [" ".join(line.split()) for line in raw.split("\n")]
        current = [line for line in current if line]
        if not current:
            continue
        text = " ".join(current)
        if automatic:
            new = current[_overlap(previous, current) :]
            if new and previous and new[0].startswith(previous[-1] + " "):
                new = [new[0][len(previous[-1]) + 1 :], *new[1:]]
            previous = current
            text = speech(" ".join(new))
            if not text:
                continue
        start = (event.get("tStartMs") or 0) / 1000
        offsets = [seg["tOffsetMs"] for seg in segs if "tOffsetMs" in seg]
        length = max(offsets) if offsets else event.get("dDurationMs") or 0
        events.append((start, start + length / 1000, text))
    return events


def paragraphs(
    track: dict, automatic: bool, breaks: tuple[float, ...] = ()
) -> list[Paragraph]:
    """Join the caption events into paragraphs.

    A new paragraph starts after a pause of 2 seconds, before a paragraph
    has more than 500 characters, and at each break time.

    Args:
        track: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track. Only automatic
            tracks have rolling duplicates.
        breaks: Times in seconds where a paragraph must start, for example
            the chapter starts.

    Returns:
        The paragraphs in time order.
    """
    pending = sorted(breaks)
    result: list[Paragraph] = []
    parts: list[str] = []
    start, end = 0.0, 0.0
    for event_start, event_end, text in _events(track, automatic):
        crossed = False
        while pending and pending[0] <= event_start:
            pending.pop(0)
            crossed = True
        size = sum(map(len, parts)) + len(parts) + len(text)
        if parts and (
            crossed or event_start - end >= PARAGRAPH_PAUSE or size > PARAGRAPH_LIMIT
        ):
            result.append(Paragraph(start, " ".join(parts)))
            parts = []
        if not parts:
            start = event_start
        parts.append(text)
        end = event_end
    if parts:
        result.append(Paragraph(start, " ".join(parts)))
    return result


def caption_text(track: dict, automatic: bool = False) -> str:
    """Join the text of a ``json3`` caption track, as ``transcript`` shows it.

    Args:
        track: The decoded ``json3`` document.
        automatic: Whether the track is an automatic track, whose rolling
            duplicates are removed.

    Returns:
        The text of each paragraph, separated by one space.
    """
    return " ".join(item.text for item in paragraphs(track, automatic))


def text_size(items: list[Paragraph]) -> int:
    """Measure paragraphs as the output shows them.

    Args:
        items: The paragraphs.

    Returns:
        The number of characters, with one space between two paragraphs.
    """
    return sum(len(item.text) for item in items) + max(len(items) - 1, 0)


def snap(track: dict, seconds: float) -> float:
    """Move a time to the start of the segment that contains it.

    Only a segmented track (a local transcript) changes the time. Its
    segments are long and can have no sentence punctuation, so a range, a
    chapter or a moment starts at the segment that contains its time.

    Args:
        track: The decoded track.
        seconds: A time in seconds.

    Returns:
        The start of the segment with ``start <= seconds < end``, or the
        same time for a track that is not segmented or a time in no segment.
    """
    if not track.get(SEGMENTED):
        return seconds
    for event in track.get("events") or []:
        start = (event.get("tStartMs") or 0) / 1000
        if start <= seconds < start + (event.get("dDurationMs") or 0) / 1000:
            return start
    return seconds


def select(items: list[Paragraph], start: float, end: float) -> list[Paragraph]:
    """Keep the paragraphs that start in a time range.

    Args:
        items: The paragraphs.
        start: The first second of the range.
        end: The end of the range; it is not part of the range.

    Returns:
        The paragraphs with ``start <= paragraph.start < end``.
    """
    return [item for item in items if start <= item.start < end]
