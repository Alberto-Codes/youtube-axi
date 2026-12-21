"""The caption requests: one shared record, a wait after a refusal, a spacing.

Only ``transcript`` and ``find`` request a caption track, through
``request_track``. Each request goes through the record of caption requests
(``domain/caption_record.py``): while a refusal is new, no request goes out
and the track has the cause of ``limit_cause``; a request for a different
request waits for the spacing after the last request of the host, also for
the same video; one command at a time holds the record (a file lock in the
adapter) from its read to its write; a refusal (HTTP 429) of a track that is not a
translation goes into the record, and a request that operates removes the
refusals. ``--retry`` of ``transcript`` sends one request during the wait.
``caption_record`` is the one reader of the record, also for ``doctor``.
"""

import dataclasses
import json
from collections.abc import Callable

from youtube_axi.application.video import Video, keep_track
from youtube_axi.domain.caption_record import (
    NOTICE,
    CaptionRecord,
    limit_cause,
    record_fields,
    record_from,
)
from youtube_axi.domain.captions import CaptionTrack
from youtube_axi.domain.failures import downloader_failure, is_limit
from youtube_axi.ports import Cache, Clock, Downloader, DownloadError, RequestRecord

HOLD_PROGRESS = "waiting for another youtube-axi command that sends a caption request"


@dataclasses.dataclass(frozen=True)
class CaptionGate:
    """The record, the clock and the choices for the caption requests.

    Attributes:
        record (RequestRecord): The file of the record.
        clock (Clock): Gives the time and waits for the spacing.
        progress (Callable[[str], None]): Writes a progress line, before a
            wait that is longer than ``NOTICE``.
        retry (bool): Whether to send the request also while a refusal is
            new (``transcript --retry``).
    """

    record: RequestRecord
    clock: Clock
    progress: Callable[[str], None]
    retry: bool = False


def caption_record(record: RequestRecord) -> CaptionRecord:
    """Read the record of caption requests. No request occurs.

    A record that is absent or not valid is an empty record.

    Args:
        record: The file of the record.

    Returns:
        The record.
    """
    raw = record.read()
    try:
        data = json.loads(raw) if raw is not None else {}
    except ValueError:
        data = {}
    return record_from(data) if isinstance(data, dict) else CaptionRecord()


def _keep(gate: CaptionGate, record: CaptionRecord) -> None:
    gate.record.write(json.dumps(record_fields(record)).encode())


def limited_video(video: Video, record: CaptionRecord, now: float) -> Video:
    """Give an unread track the state of a new refusal in the record.

    Args:
        video: The video, with its track.
        record: The record of caption requests.
        now: The current Unix time.

    Returns:
        The video with the cause and the time of the next request when the
        track is unread and a refusal is new; else the same video.
    """
    if not video.unread or not record.limited(now):
        return video
    return dataclasses.replace(
        video, unavailable=limit_cause(record), retry_at=record.retry_at
    )


def held(video: Video, gate: CaptionGate) -> Video | None:
    """Give the state of a track that a new refusal stops, before any request.

    Args:
        video: The video with the unread track.
        gate: The record, the clock and the choices.

    Returns:
        The video with the cause and the time of the next request, or None
        when a request can go out (no new refusal, or ``gate.retry``).
    """
    if gate.retry:
        return None
    record = caption_record(gate.record)
    stopped = limited_video(video, record, gate.clock.now())
    return stopped if stopped is not video else None


def _space(gate: CaptionGate, record: CaptionRecord) -> float:
    """Wait until ``SPACING`` after the last caption request of the host.

    Args:
        gate: The record, the clock and the progress line.
        record: The record of caption requests.

    Returns:
        The seconds of the wait.
    """
    wait = record.spacing(gate.clock.now())
    if wait > NOTICE:
        gate.progress(f"waiting {round(wait)} s before the caption request")
    if wait > 0:
        gate.clock.sleep(wait)
    return wait


def _send(
    video_id: str,
    unread: Video,
    track: CaptionTrack,
    ports: tuple[Downloader, Cache, CaptionGate],
    started: float,
) -> Video:
    """Send one caption request while the command holds the record.

    Args:
        video_id: The video ID.
        unread: The video with the track to request.
        track: The track to request.
        ports: The downloader, the cache and the caption gate.
        started: The time when the command asked for the record, so that
            the wait for another command counts in ``Video.waited``.

    Returns:
        The video with the decoded track, or with the cause of its absence,
        and the wait before the request.
    """
    downloader, cache, gate = ports
    info = unread.info
    stopped = held(unread, gate)
    if stopped is not None:
        return stopped
    record = caption_record(gate.record)
    waited = gate.clock.now() - started + _space(gate, record)
    record = record.requested(video_id, gate.clock.now())
    _keep(gate, record)
    try:
        raw = downloader.fetch(track.url)
    except DownloadError as exc:
        if not is_limit(exc.text) or track.translated:
            cause = str(downloader_failure(exc.text))
            return Video(info, track, {}, cause, waited=waited)
        refused = record.refused(gate.clock.now())
        _keep(gate, refused)
        found = limited_video(unread, refused, gate.clock.now())
        return dataclasses.replace(found, waited=waited)
    if record.refusals:
        _keep(gate, record.answered())
    return dataclasses.replace(
        keep_track(video_id, info, track, raw, cache), waited=waited
    )


def request_track(
    video_id: str,
    info: dict,
    track: CaptionTrack,
    downloader: Downloader,
    cache: Cache,
    gate: CaptionGate,
) -> Video:
    """Request one caption track through the record of caption requests.

    The command holds the record (``RequestRecord.hold``) from the first
    read of the record, through the spacing and the request, to the last
    write. Thus commands that run at the same time send their requests one
    at a time, ``SPACING`` apart, and after a refusal the others send none.
    A command that waits for the record writes ``HOLD_PROGRESS`` first.
    While a refusal is new, no request occurs, unless ``gate.retry``.

    Args:
        video_id: The video ID.
        info: The metadata that gives the track URL.
        track: The caption track.
        downloader: The downloader port.
        cache: The cache port.
        gate: The record, the clock and the choices.

    Returns:
        The video with the decoded track, or with the cause of its absence,
        and the wait before the request: for the record and the spacing.
    """
    started = gate.clock.now()
    with gate.record.hold(lambda: gate.progress(HOLD_PROGRESS)):
        unread = Video(info, track, {})
        return _send(video_id, unread, track, (downloader, cache, gate), started)
