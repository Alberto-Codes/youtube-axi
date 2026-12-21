"""The use case of ``transcript``: get each caption language one time.

``find`` reads the caption track of the video language through it, and
each stops for a live video with the error that names its state. A track
that is not in the cache is requested through ``application/captions.py``:
the record of caption requests can stop the request or delay it. The result
is a ``Video``: the metadata, the track and its state. A machine translation
that YouTube refuses has the cause ``TRANSLATION_REFUSED``. A local
transcript in the cache is the track without a language when no YouTube
track is in the cache; ``--retry`` requests the YouTube track instead.
"""

import dataclasses

from youtube_axi.application.captions import CaptionGate, held, request_track
from youtube_axi.application.video import (
    INFO,
    INVALID_CAPTIONS,
    NO_DATA,
    Video,
    cached_captions,
    cached_info,
    ended_video,
    request_info,
    require_ended,
)
from youtube_axi.domain.captions import (
    LOCAL,
    CaptionTrack,
    caption_track,
    expired,
    language_track,
)
from youtube_axi.domain.failures import NETWORK_MESSAGE as NETWORK
from youtube_axi.ports import Cache, Downloader

TRANSLATION_REFUSED = "YouTube refused the machine translation"


def _new_metadata(
    video_id: str,
    language: str,
    downloader: Downloader,
    cache: Cache,
    gate: CaptionGate,
) -> Video:
    """Get new metadata and the track of one language, and keep them.

    ``info.json`` is written after the track.

    Args:
        video_id: The video ID.
        language: The requested language.
        downloader: The downloader port.
        cache: The cache port.
        gate: The record of caption requests, the clock and the choices.

    Returns:
        The new metadata with the track, or without a track.

    Raises:
        Failure: The downloader failed, the data is not valid, or the video
            is live now, has not started, or is not processed.
    """
    raw, info = request_info(video_id, downloader)
    require_ended(video_id, info)
    track = language_track(info, language)
    found = (
        request_track(video_id, info, track, downloader, cache, gate)
        if track
        else Video(info, None, {})
    )
    cache.write(video_id, INFO, raw)
    return found


def _track(
    video_id: str,
    video: Video,
    track: CaptionTrack,
    ports: tuple[Downloader, Cache, CaptionGate],
    stale: bool,
) -> Video:
    """Get one track, from the cache when it is there.

    When its URL in the cached metadata is past its ``expire`` time, new
    metadata comes first, but not while a refusal stops each caption
    request. YouTube can refuse a machine translation while it
    gives the original tracks. Thus a refused translation is
    ``TRANSLATION_REFUSED``, not a limit of the host. A network failure and
    a refusal in the record keep their cause.

    Args:
        video_id: The video ID.
        video: The video with its metadata.
        track: The requested track.
        ports: The downloader, the cache and the caption gate.
        stale: Whether the track URL in the cached metadata is expired.

    Returns:
        The video with the requested track and its state.

    Raises:
        Failure: New metadata is necessary and cannot be got.
    """
    downloader, cache, gate = ports
    captions = cached_captions(video_id, track, cache)
    if captions is not None:
        return Video(video.info, track, captions)
    stopped = held(Video(video.info, track, {}), gate)
    if stopped is not None:
        return stopped
    if stale:
        found = _new_metadata(video_id, track.key, downloader, cache, gate)
    else:
        found = request_track(video_id, video.info, track, downloader, cache, gate)
    quiet = (None, NO_DATA, INVALID_CAPTIONS, NETWORK)
    refused = found.unavailable not in quiet and found.retry_at is None
    if found.track and found.track.translated and refused:
        return dataclasses.replace(found, unavailable=TRANSLATION_REFUSED)
    return found


def load_transcript(
    video_id: str,
    language: str | None,
    ports: tuple[Downloader, Cache, CaptionGate],
    now: float,
) -> Video:
    """Get the caption track of one video, from the cache when it is there.

    Without a language, the track is the track of ``load_video``, also a
    local transcript; with ``--retry`` (``gate.retry``), the YouTube track
    of the video language replaces a local transcript. A live
    video stops with the error that names its state. A track that is not in
    the cache is requested one time and kept, through the record of caption
    requests. Metadata that this call requested is new, so its track URL is
    not examined for expiry. A track that is not available now is not
    requested again in this call.

    Args:
        video_id: The video ID.
        language: The requested language, or None for the video language.
        ports: The downloader, the cache and the caption gate.
        now: The current Unix time.

    Returns:
        The metadata, the track, the decoded track and its state.

    Raises:
        Failure: The data cannot be got, it is not valid, or the video is
            live now, has not started, or is not processed.
    """
    downloader, cache, gate = ports
    fresh = cached_info(video_id, cache) is None
    video = ended_video(video_id, downloader, cache)
    if gate.retry and video.track and video.track.kind == LOCAL:
        video = Video(video.info, caption_track(video.info), {})
    track = video.track if language is None else language_track(video.info, language)
    if track is None:
        return Video(video.info, None, {})
    if track == video.track and not video.unread:
        return video
    stale = not fresh and expired(track.url, now)
    return _track(video_id, video, track, ports, stale)
