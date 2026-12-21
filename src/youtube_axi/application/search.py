"""The use case of ``search``: one search request, without the cache.

A search result changes with time, so the results are not kept.
"""

import json

from youtube_axi.domain.failures import INVALID_HINTS, Failure
from youtube_axi.domain.search import search_failure
from youtube_axi.ports import Downloader, DownloadError

INVALID_SEARCH = Failure(
    "YouTube gave search results that are not valid", INVALID_HINTS
)


def search_videos(query: str, limit: int, downloader: Downloader) -> list:
    """Get the results of one search, in one request.

    Args:
        query: The query words.
        limit: The maximum number of results.
        downloader: The downloader port.

    Returns:
        The ``entries`` of the response, in the order of YouTube.

    Raises:
        Failure: The downloader failed, or the response is not valid.
    """
    try:
        raw = downloader.search(query, limit)
    except DownloadError as exc:
        raise search_failure(exc.text) from exc
    try:
        value = json.loads(raw)
    except ValueError:
        raise INVALID_SEARCH from None
    entries = value.get("entries") if isinstance(value, dict) else None
    if not isinstance(entries, list):
        raise INVALID_SEARCH
    return entries
