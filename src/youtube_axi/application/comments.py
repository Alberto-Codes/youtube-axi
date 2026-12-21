"""The use case of ``comments``, and the cached comments that ``video`` reads.

``cached_comments`` gives ``video`` the comment signal without a request.
Cached comments that are not valid are absent, so ``comments`` gets them
again.
"""

import json

from youtube_axi.application.video import decode
from youtube_axi.domain.comments import Comment, TopComments, top_comments
from youtube_axi.domain.failures import Failure, downloader_failure
from youtube_axi.ports import Cache, Downloader, DownloadError

COMMENTS = "comments.json"
COMMENT_REQUEST = 100


def _comment_cache(top: TopComments) -> bytes:
    comments = [
        {
            "author": c.author,
            "likes": c.likes,
            "text": c.text,
            "timestamps": list(c.times),
        }
        for c in top.comments
    ]
    return json.dumps({"requested": top.requested, "comments": comments}).encode()


def cached_comments(video_id: str, cache: Cache) -> TopComments | None:
    """Read the top comments of one video from the cache. No request occurs.

    Cached comments that are not valid are absent, for example when a key is
    missing or a value has the wrong type or cannot be read as a number.
    ``comments`` then gets them again.

    Args:
        video_id: The video ID.
        cache: The cache port.

    Returns:
        The comments, or None when the cache has no valid comments of the
        video.
    """
    raw = cache.read(video_id, COMMENTS)
    if raw is None:
        return None
    try:
        data = decode(raw)
        comments = tuple(
            Comment(
                str(c["author"]),
                int(c["likes"]),
                str(c["text"]),
                tuple(int(t) for t in c["timestamps"]),
            )
            for c in data["comments"]
        )
        return TopComments(int(data["requested"]), comments)
    except (Failure, KeyError, TypeError, ValueError):
        return None


def load_comments(
    video_id: str, info: dict, limit: int, downloader: Downloader, cache: Cache
) -> TopComments:
    """Get the top comments of one video, from the cache when it has enough.

    The request asks for 100 comments, or ``limit`` when it is larger. A
    second call makes no request, unless ``limit`` is larger than the number
    that the cached request asked for. The comment response does not replace
    ``info.json``, because its ``comment_count`` is not the total.

    Args:
        video_id: The video ID.
        info: The metadata of the video, for the duration.
        limit: The number of comments to show.
        downloader: The downloader port.
        cache: The cache port.

    Returns:
        The comments, top first, with their timestamps.

    Raises:
        Failure: The downloader failed, or the data is not valid.
    """
    top = cached_comments(video_id, cache)
    if top is not None and limit <= top.requested:
        return top
    requested = max(COMMENT_REQUEST, limit)
    try:
        raw = downloader.comments(video_id, requested)
    except DownloadError as exc:
        raise downloader_failure(exc.text) from exc
    top = top_comments(decode(raw), requested, info.get("duration"))
    cache.write(video_id, COMMENTS, _comment_cache(top))
    return top
