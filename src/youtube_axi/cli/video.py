"""The ``video`` view: the metadata, the signal list and the chapters.

Each list of hints prints as one inline TOON array.

The last hint is the image hint of ``frames --by auto``, with the method that
``auto`` uses and an estimated cost. A URL with a time, for example
``&t=90s``, gives the ``transcript --from`` and the ``frames --at`` hints of
that time first. ``video`` sends no caption request: the caption size comes
from a cached track, and an unread track shows the state of a new refusal
in the record of caption requests; in that wait, the ``transcript`` and
``find`` hints give the time of the next caption request. A live video shows
its metadata with the ``live`` field,
each signal as not read with the cause, and only the hints that operate.
"""

from youtube_axi.adapters.toon import section, table, values
from youtube_axi.application.captions import (
    CaptionGate,
    caption_record,
    limited_video,
)
from youtube_axi.application.comments import cached_comments
from youtube_axi.application.video import Video, load_video
from youtube_axi.cli.arguments import Invocation
from youtube_axi.cli.common import cache_error
from youtube_axi.domain.auto import image_hint
from youtube_axi.domain.caption_record import after
from youtube_axi.domain.clock import clock
from youtube_axi.domain.comments import TopComments
from youtube_axi.domain.frames import storyboard
from youtube_axi.domain.live import LiveState, live_state
from youtube_axi.domain.strip import strip_hint
from youtube_axi.domain.video import chapters, details, signals, unread_signals
from youtube_axi.ports import Cache, Downloader


def _comment_hint(video_id: str, top: TopComments | None) -> list[str]:
    """Give the ``comments`` hint that the cached comments call for.

    Args:
        video_id: The video ID.
        top: The cached top comments, or None before ``comments`` runs.

    Returns:
        No hint, or one hint.
    """
    if top is None:
        hint = (
            f"Run `youtube-axi comments {video_id}` to see the top comments "
            "and the timestamps that they cite"
        )
        return [hint]
    if top.cited:
        hint = (
            f"Run `youtube-axi comments {video_id} --timestamps` to see the "
            f"{len(top.cited)} comments that cite a timestamp"
        )
        return [hint]
    if top.comments:
        return [f"Run `youtube-axi comments {video_id}` to see the top comments"]
    return []


def _moment_hints(video_id: str, video: Video, moment: int | None) -> list[str]:
    """Give the hints for the time of the URL.

    In the wait after a refusal, the ``transcript --from`` hint gives the
    time of the next caption request.

    Args:
        video_id: The video ID.
        video: The video, with its track and the state of the record.
        moment: The time of the URL in seconds, or None.

    Returns:
        The ``transcript --from`` hint for a video with captions, and the
        ``frames --at`` hint for a storyboard of 160 pixels or wider; none
        without a time, or for a time at or after the end of the video.
    """
    info = video.info
    duration = info.get("duration")
    if moment is None or (duration is not None and moment >= duration):
        return []
    time = clock(moment)
    hints = []
    if video.track:
        hints.append(
            f"Run `youtube-axi transcript {video_id} --from {time}`"
            f"{after(video.retry_at)} to read the transcript from {time}, the "
            "time of the URL"
        )
    image = strip_hint(storyboard(info), video_id, moment)
    return hints + ([image] if image else [])


def _text_hints(video_id: str, video: Video) -> list[str]:
    """Give the ``transcript`` hint and the ``find`` hint.

    In the wait after a refusal in the record of caption requests, the
    hints give the time of the next caption request, and ``find`` says that
    it examines only the description until then.

    Args:
        video_id: The video ID.
        video: The video, with its track and the state of the record.

    Returns:
        The ``transcript`` hint for a video with captions, and the ``find``
        hint.
    """
    later = after(video.retry_at)
    hints = []
    if video.track:
        hints.append(
            f"Run `youtube-axi transcript {video_id}`{later} to read the transcript"
        )
    find = f"Run `youtube-axi find {video_id} <term>` to find the times of a word"
    if later:
        return [*hints, f"{find} in the description, and{later} in the transcript"]
    return [*hints, f"{find} in the transcript and the description"]


def _full_hint(video_id: str) -> str:
    return f"Run `youtube-axi video {video_id} --full` to see the complete description"


def _channel_hint(video_id: str) -> str:
    return (
        f"Run `youtube-axi channel {video_id}` to see the creator description, "
        "links and recent videos"
    )


def _live(video_id: str, info: dict, state: LiveState, full: bool) -> int:
    """Show the metadata of a live video, without the signals that need reads.

    Its hints print as one inline TOON array.

    Args:
        video_id: The video ID.
        info: The metadata of the video.
        state: The live state.
        full: Whether to show the complete description.

    Returns:
        0.
    """
    pairs, cut = details(info, full, state.field)
    section("video", pairs)
    section("signals", unread_signals(state.cause))
    hints = [state.hint, *([_full_hint(video_id)] if cut else [])]
    values("help", [*hints, _channel_hint(video_id)])
    return 0


def show(
    invocation: Invocation, downloader: Downloader, cache: Cache, gate: CaptionGate
) -> int:
    """Show the metadata, the signal list and the chapters of one video.

    Its hints print as one inline TOON array.

    The hints give ``transcript`` for a video with captions, ``find``,
    ``--full`` when the description is cut, and ``channel``. The time of a
    URL gives the ``transcript --from`` and ``frames --at`` hints first.
    A caption track that the command cannot get now gives its cause in the
    caption signal, and automatic captions with only sound markers give
    their state there. The comment signal and the ``comments`` hint come from
    the cache. No caption request occurs: a track that is not in the cache
    gives ``size not read``, or the refusal of the record; then the
    ``transcript`` and ``find`` hints give the time of the next caption
    request. The
    image hint of ``frames --by auto`` is last; its method and its cost come
    from the metadata and the cached comments. A live video shows the
    ``live`` field, each signal as not read, the hint of its state, and the
    ``--full`` and ``channel`` hints.

    Args:
        invocation: The validated command line; the argument is a video ID.
        downloader: The downloader port.
        cache: The cache port.
        gate: The record of caption requests and the clock; only read.

    Returns:
        0.

    Raises:
        Failure: The data cannot be got, or the cache cannot be written.
    """
    video_id = invocation.arguments[0]
    try:
        video = load_video(video_id, downloader, cache)
        top = cached_comments(video_id, cache)
        record = caption_record(gate.record)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    state = live_state(video.info)
    if state is not None:
        return _live(video_id, video.info, state, "--full" in invocation.flags)
    video = limited_video(video, record, gate.clock.now())
    pairs, cut = details(video.info, "--full" in invocation.flags)
    section("video", pairs)
    section(
        "signals",
        signals(
            video.info,
            video.track,
            video.caption_chars,
            top,
            video.unavailable,
            video.only_markers,
        ),
    )
    rows = chapters(video.info)
    if rows:
        table("chapters", ("n", "start", "title"), rows)
    hints = _moment_hints(video_id, video, invocation.moment)
    hints += _text_hints(video_id, video)
    if cut:
        hints.append(_full_hint(video_id))
    hints.append(_channel_hint(video_id))
    hints.extend(_comment_hint(video_id, top))
    image = image_hint(video.info, video_id, top)
    if image:
        hints.append(image)
    values("help", hints)
    return 0
