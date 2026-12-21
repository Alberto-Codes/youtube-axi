"""The query, the result rows and the failures of ``search``.

The flat search response gives no upload date, so a row has no age.
A failure about a video becomes a failure about the search results, with
the ``doctor`` hint.
"""

from youtube_axi.domain.channel import CHANNEL_ID
from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import DOCTOR_HINT, Failure, downloader_failure
from youtube_axi.domain.video import VIDEO_ID

SEARCH_LIMIT = 5
SEARCH_LIMIT_MAX = 20
SEARCH_DATA = "cannot get the search results"
NO_RESULTS = "0 (YouTube has no video for this query)"


def search_query(words: tuple[str, ...]) -> str:
    """Join the words of the command line into one query.

    Args:
        words: The ``<query>...`` arguments.

    Returns:
        The words with one space between them.
    """
    return " ".join(" ".join(word.split()) for word in words)


def search_failure(text: str) -> Failure:
    """Translate a downloader message about a search into an error.

    The table of ``downloader_failure`` applies, except that a message about
    a video becomes a message about the search results, with the ``doctor``
    hint, because the hints of a video row are about one video.

    Args:
        text: The error message of the downloader.

    Returns:
        The failure, with the hints of the table row or the ``doctor`` hint.
    """
    failure = downloader_failure(text)
    if "this video" in str(failure):
        return Failure(SEARCH_DATA, (DOCTOR_HINT,))
    return failure


def result_rows(
    entries: list, limit: int
) -> list[tuple[str, str, str, str, str | int]]:
    """Give the rows of the ``results`` table, in the order of YouTube.

    An entry without a video ID is not a video, and has no row.

    Args:
        entries: The ``entries`` of the flat search response.
        limit: The maximum number of rows.

    Returns:
        (id, title, channel, duration, views) rows; an absent value is
        ``unknown``.
    """
    rows = []
    for entry in entries:
        if not isinstance(entry, dict) or not VIDEO_ID.fullmatch(str(entry.get("id"))):
            continue
        views = entry.get("view_count")
        duration = entry.get("duration")
        rows.append(
            (
                str(entry["id"]),
                str(entry.get("title") or "unknown").strip(),
                str(entry.get("channel") or entry.get("uploader") or "unknown").strip(),
                clock(duration) if isinstance(duration, int | float) else "unknown",
                views if isinstance(views, int) else "unknown",
            )
        )
    return rows[:limit]


def creator(entries: list, video: str) -> str:
    """Give the ``<channel>`` of one result for the ``channel`` hint.

    Args:
        entries: The ``entries`` of the flat search response.
        video: The video ID of the result.

    Returns:
        The channel ID of the result, or else the video ID.
    """
    for entry in entries:
        if isinstance(entry, dict) and entry.get("id") == video:
            channel_id = str(entry.get("channel_id") or "")
            if CHANNEL_ID.fullmatch(channel_id):
                return channel_id
    return video
