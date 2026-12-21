"""The use case of ``channel``: keep the channel data under the channel ID.

Cached channel data that is not valid is absent, so it is got again. The
cached data records in ``requested_videos`` the number of videos that its
request asked for.
"""

import json

from youtube_axi.application.video import load_video
from youtube_axi.domain.channel import CHANNEL_ID, channel_failure
from youtube_axi.domain.failures import DOCTOR_HINT, INVALID_HINTS, Failure
from youtube_axi.ports import Cache, Downloader, DownloadError

CHANNEL = "channel.json"
CHANNEL_URL = "https://www.youtube.com/{}/videos"
VIDEO_REQUEST = 10
REQUESTED = "requested_videos"
INVALID_CHANNEL = Failure("the data of this channel is not valid", INVALID_HINTS)


def _channel_data(raw: bytes) -> dict:
    """Decode the channel data and examine the fields that the domain reads.

    Args:
        raw: The JSON text of ``channel.json`` or of a channel response.

    Returns:
        The channel data.

    Raises:
        Failure: The text is not JSON, the channel ID is not valid, or the
            description or the video list has the wrong type.
    """
    try:
        value = json.loads(raw)
    except ValueError:
        raise INVALID_CHANNEL from None
    if not isinstance(value, dict) or not CHANNEL_ID.fullmatch(
        str(value.get("channel_id") or "")
    ):
        raise INVALID_CHANNEL
    if not isinstance(value.get("entries") or [], list) or not isinstance(
        value.get("description") or "", str
    ):
        raise INVALID_CHANNEL
    return value


def _cached_data(raw: bytes | None) -> dict | None:
    """Decode cached channel data; data that is not valid is absent.

    Args:
        raw: The cached JSON text, or None.

    Returns:
        The channel data, or None when it is absent or not valid.
    """
    try:
        return _channel_data(raw) if raw is not None else None
    except Failure:
        return None


def _cached_channel(target: str, cache: Cache) -> dict | None:
    """Find the cached data of a channel ID or a handle.

    Args:
        target: A channel ID, or a handle that starts with ``@``.
        cache: The cache port.

    Returns:
        The channel data, or None when the cache does not have valid data.
    """
    if CHANNEL_ID.fullmatch(target):
        return _cached_data(cache.read(target, CHANNEL))
    handle = target.lower()
    for entry in cache.entries():
        if not CHANNEL_ID.fullmatch(entry.video_id):
            continue
        data = _cached_data(cache.read(entry.video_id, CHANNEL))
        if data and str(data.get("uploader_id") or "").lower() == handle:
            return data
    return None


def requested_videos(data: dict) -> int:
    """Give the number of videos that the request of the data asked for.

    Data without the number, for example from an earlier version, asked for
    10 videos.

    Args:
        data: The channel data.

    Returns:
        The number of requested videos.
    """
    count = data.get(REQUESTED)
    if isinstance(count, int) and not isinstance(count, bool) and count > 0:
        return count
    return VIDEO_REQUEST


def load_channel(target: str, limit: int, downloader: Downloader, cache: Cache) -> dict:
    """Get the data of one channel, from the cache when it has enough videos.

    A video gives its channel through the ``video`` cache. The data is kept
    under the channel ID, so a second call in each form makes no request,
    unless ``limit`` is larger than the number that the cached request asked
    for. The request asks for 10 videos, or ``limit`` when it is larger.

    Args:
        target: A channel ID, a handle that starts with ``@``, or a video ID.
        limit: The number of recent videos to show.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        The channel data, with the most recent videos in ``entries`` and the
        request size in ``requested_videos``.

    Raises:
        Failure: The data cannot be got, or it is not valid.
    """
    if not (CHANNEL_ID.fullmatch(target) or target.startswith("@")):
        info = load_video(target, downloader, cache).info
        target = str(info.get("channel_id") or "")
        if not CHANNEL_ID.fullmatch(target):
            raise Failure("the data of this video names no channel", (DOCTOR_HINT,))
    data = _cached_channel(target, cache)
    if data is not None and limit <= requested_videos(data):
        return data
    if data is not None:
        target = data["channel_id"]
    path = target if target.startswith("@") else f"channel/{target}"
    count = max(VIDEO_REQUEST, limit)
    try:
        raw = downloader.channel(CHANNEL_URL.format(path), count)
    except DownloadError as exc:
        raise channel_failure(exc.text) from exc
    data = _channel_data(raw)
    data[REQUESTED] = count
    cache.write(str(data["channel_id"]), CHANNEL, json.dumps(data).encode())
    return data
