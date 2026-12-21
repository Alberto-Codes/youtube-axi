"""The use case of ``video``, and the list of cached videos.

``load_video`` fills the cache once, with the metadata only: it sends no
caption request, and gives the caption track only when the cache has it.
``application/captions.py`` requests a caption track for the commands that
show or search the speech. ``refresh_info`` replaces only the
metadata, for a stream URL that expired. ``video_entries`` selects the
videos of the cache, and ``cached_videos`` gives their titles, for the home
view and ``cache``. ``decode`` reads each JSON document, and ``metadata`` and
``keep_track`` are the one boundary where cache data and responses become
domain data: data that is not valid is never kept, and cached data that is
not valid is absent. ``Video`` gives the caption size without sound markers,
or None when no command read the track.
The metadata of a live video is not kept, because its state changes and
the cache has no expiry.
``ended_video`` and ``refresh_info`` stop with the error that names the live
state, for the commands that read the captions, the comments or the stream.
A local transcript in the cache (``cached_local``) is the track of the
video when no YouTube caption track is in the cache, so that ``video``,
``transcript``, ``find`` and ``frames`` read it with no request.
"""

import dataclasses
import json

from youtube_axi.domain.captions import (
    LOCAL_FILE,
    CaptionTrack,
    caption_text,
    caption_track,
    only_markers,
)
from youtube_axi.domain.channel import CHANNEL_ID
from youtube_axi.domain.failures import (
    INVALID_HINTS,
    Failure,
    downloader_failure,
)
from youtube_axi.domain.live import live_failure, live_state
from youtube_axi.domain.local import LocalRecord, local_from
from youtube_axi.domain.shape import valid_captions, valid_info
from youtube_axi.ports import Cache, CacheEntry, Downloader, DownloadError

INFO = "info.json"
INVALID_DATA = Failure(
    "YouTube gave data for this video that is not valid", INVALID_HINTS
)
NO_DATA = "YouTube returned no data"
INVALID_CAPTIONS = "YouTube returned caption data that is not valid"


@dataclasses.dataclass(frozen=True)
class Video:
    """The data of one video, and of the caption track that a command reads.

    The properties give the caption size, whether the track is automatic,
    and whether its text is only sound markers.

    Attributes:
        info (dict): The metadata.
        track (CaptionTrack | None): The caption track, or None when the
            video has no track in the language.
        captions (dict): The decoded ``json3`` document, empty without a
            track or when the track is not available now.
        unavailable (str | None): The cause when the video has the track, but
            the command cannot get it now; None otherwise.
        retry_at (float | None): The time of the next automatic caption
            request, when a refusal in the record stopped the request.
        waited (float): The seconds that the command waited before the
            caption request, for the spacing of caption requests.
        made (str | None): For a local transcript, how this host made it;
            None for a YouTube caption track.
    """

    info: dict
    track: CaptionTrack | None
    captions: dict
    unavailable: str | None = None
    retry_at: float | None = None
    waited: float = 0.0
    made: str | None = None

    @property
    def unread(self) -> bool:
        """Whether the video has a track that no command read yet.

        Returns:
            True when the track is not in the cache, and no request for it
            failed in this command.
        """
        return bool(self.track) and not self.captions and not self.unavailable

    @property
    def caption_chars(self) -> int | None:
        """The size of the caption text, as ``transcript`` shows it.

        Sound markers of automatic captions are not part of the text.

        Returns:
            The number of characters, 0 without caption data, or None for a
            track that no command read yet.
        """
        if self.unread:
            return None
        return len(caption_text(self.captions, self.automatic))

    @property
    def automatic(self) -> bool:
        """Whether the caption track is automatic, also a translation.

        Returns:
            False without a track.
        """
        return bool(self.track) and self.track.kind == "automatic"

    @property
    def only_markers(self) -> bool:
        """Whether the automatic captions contain only sound markers.

        Returns:
            True when the track has text, but no speech.
        """
        return only_markers(self.captions, self.automatic)


def decode(raw: bytes) -> dict:
    """Decode one JSON object of the downloader or of the cache.

    Args:
        raw: The JSON text.

    Returns:
        The decoded object.

    Raises:
        Failure: The text is not JSON, or it is not an object.
    """
    try:
        value = json.loads(raw)
    except ValueError:
        raise INVALID_DATA from None
    if not isinstance(value, dict):
        raise INVALID_DATA
    return value


def metadata(raw: bytes) -> dict:
    """Decode the metadata and examine the shape that the domain reads.

    Args:
        raw: The JSON text of ``info.json`` or of a metadata response.

    Returns:
        The metadata.

    Raises:
        Failure: The text is not JSON, or a field has the wrong type.
    """
    info = decode(raw)
    if not valid_info(info):
        raise INVALID_DATA
    return info


def _captions(raw: bytes) -> dict | None:
    """Decode a ``json3`` track and examine its shape.

    Args:
        raw: The caption body.

    Returns:
        The decoded track, or None when it is not valid.
    """
    try:
        track = decode(raw)
    except Failure:
        return None
    return track if valid_captions(track) else None


def cached_captions(video_id: str, track: CaptionTrack, cache: Cache) -> dict | None:
    """Read one caption track from the cache. No request occurs.

    Args:
        video_id: The video ID.
        track: The caption track.
        cache: The cache port.

    Returns:
        The decoded track, or None when it is absent or not valid.
    """
    raw = cache.read(video_id, track.file)
    return None if raw is None else _captions(raw)


def keep_track(
    video_id: str, info: dict, track: CaptionTrack, raw: bytes, cache: Cache
) -> Video:
    """Decode the response of a caption request, and keep it when it is valid.

    An empty response or a response that is not valid is the state ``not
    available now`` of the caption signal, not an error.

    Args:
        video_id: The video ID.
        info: The metadata that gives the track URL.
        track: The caption track.
        raw: The response body.
        cache: The cache port.

    Returns:
        The video with the decoded track, or with the cause of its absence.
    """
    captions = _captions(raw)
    if captions is None:
        return Video(info, track, {}, INVALID_CAPTIONS if raw.strip() else NO_DATA)
    cache.write(video_id, track.file, raw)
    return Video(info, track, captions)


def request_info(video_id: str, downloader: Downloader) -> tuple[bytes, dict]:
    """Request the metadata of one video, and examine it.

    Args:
        video_id: The video ID.
        downloader: The downloader port.

    Returns:
        The JSON text and the metadata.

    Raises:
        Failure: The downloader failed, or the data is not valid.
    """
    try:
        raw = downloader.metadata(video_id)
    except DownloadError as exc:
        raise downloader_failure(exc.text) from exc
    return raw, metadata(raw)


def require_ended(video_id: str, info: dict) -> None:
    """Stop a command that cannot read a live video.

    Args:
        video_id: The video ID.
        info: The metadata of the video.

    Raises:
        Failure: The video is live now, has not started, or ended a short
            time ago and is not processed; the error names the state.
    """
    state = live_state(info)
    if state is not None:
        raise live_failure(video_id, state)


def _download(video_id: str, downloader: Downloader, cache: Cache) -> Video:
    """Get the metadata, and keep it in the cache.

    No caption request occurs: ``application/captions.py`` requests the
    track for a command that shows or searches the speech. The metadata of a
    live video is not kept.

    Args:
        video_id: The video ID.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        The video, from the responses.

    Raises:
        Failure: The downloader failed, or the data is not valid.
    """
    raw, info = request_info(video_id, downloader)
    if live_state(info) is not None:
        return Video(info, None, {})
    cache.write(video_id, INFO, raw)
    return Video(info, caption_track(info), {})


def cached_info(video_id: str, cache: Cache) -> dict | None:
    """Read the metadata of one video from the cache. No request occurs.

    Args:
        video_id: The video ID.
        cache: The cache port.

    Returns:
        The metadata, or None when it is absent or not valid.
    """
    raw = cache.read(video_id, INFO)
    if raw is None:
        return None
    try:
        return metadata(raw)
    except Failure:
        return None


def cached_local(video_id: str, cache: Cache) -> LocalRecord | None:
    """Read the local transcript of one video from the cache. No request occurs.

    Args:
        video_id: The video ID.
        cache: The cache port.

    Returns:
        The local transcript, or None when it is absent or not valid.
    """
    raw = cache.read(video_id, LOCAL_FILE)
    try:
        data = None if raw is None else decode(raw)
    except Failure:
        return None
    return None if data is None else local_from(data)


def local_video(info: dict, record: LocalRecord) -> Video:
    """Give a video whose track is a local transcript.

    Args:
        info: The metadata.
        record: The local transcript.

    Returns:
        The video with the track of the kind ``local``, its events and how
        it was made.
    """
    return Video(info, record.track, record.captions, made=record.made)


def _cached(video_id: str, cache: Cache) -> Video | None:
    """Give the cached video, with a YouTube track first, then a local one.

    Args:
        video_id: The video ID.
        cache: The cache port.

    Returns:
        The video, or None without cached metadata.
    """
    info = cached_info(video_id, cache)
    if info is None:
        return None
    track = caption_track(info)
    captions = None if track is None else cached_captions(video_id, track, cache)
    if captions is None:
        local = cached_local(video_id, cache)
        if local is not None:
            return local_video(info, local)
    return Video(info, track, captions or {})


def load_video(video_id: str, downloader: Downloader, cache: Cache) -> Video:
    """Get the data of one video, from the cache when it is there.

    A second call for the same video makes no request. No call sends a
    caption request: the track comes from the cache, or the video has the
    track without its text (``Video.unread``). Cached data that is not valid
    is absent, so it is requested again one time. A live video is never in
    the cache, so each call requests its metadata.

    Args:
        video_id: The video ID.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        The metadata, the caption track and the cached track text.

    Raises:
        Failure: The data cannot be got, or it is not valid.
    """
    video = _cached(video_id, cache)
    return video if video is not None else _download(video_id, downloader, cache)


def ended_video(video_id: str, downloader: Downloader, cache: Cache) -> Video:
    """Get the data of one video that is not live, as ``load_video`` does.

    Args:
        video_id: The video ID.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        The metadata, the caption track and its state.

    Raises:
        Failure: The data cannot be got, or the video is live now, has not
            started, or is not processed; that error names the state.
    """
    video = load_video(video_id, downloader, cache)
    require_ended(video_id, video.info)
    return video


def refresh_info(video_id: str, downloader: Downloader, cache: Cache) -> dict:
    """Request the metadata again and replace ``info.json``.

    The caption and comment files stay in the cache. Metadata that is not
    valid, or that tells that the video is live, is not kept.

    Args:
        video_id: The video ID.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        The new metadata.

    Raises:
        Failure: The downloader failed, the data is not valid, or the video
            is live now, has not started, or is not processed.
    """
    raw, info = request_info(video_id, downloader)
    require_ended(video_id, info)
    cache.write(video_id, INFO, raw)
    return info


def video_entries(entries: list[CacheEntry]) -> list[CacheEntry]:
    """Select the videos from the cache entries.

    Each directory that is not a channel is a video, also a directory with
    data that is not valid. The home view and ``cache`` count with this
    function, so that they give the same number.

    Args:
        entries: The cache entries, newest first.

    Returns:
        The video entries, in the same order.
    """
    return [entry for entry in entries if not CHANNEL_ID.fullmatch(entry.video_id)]


def cached_videos(
    entries: list[CacheEntry], cache: Cache
) -> list[tuple[CacheEntry, str | None]]:
    """Give the title of each cached video.

    An entry without valid metadata has the title None.

    Args:
        entries: The video entries, from ``video_entries``.
        cache: The cache port.

    Returns:
        (entry, title) pairs, in the order of ``entries``.
    """
    found: list[tuple[CacheEntry, str | None]] = []
    for entry in entries:
        try:
            info = cached_info(entry.video_id, cache)
        except OSError:
            info = None
        found.append((entry, None if info is None else str(info.get("title") or "")))
    return found
