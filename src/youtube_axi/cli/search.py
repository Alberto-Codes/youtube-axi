"""The ``search`` view: the query, the results and the hints to the first one.

Each list of hints prints as one inline TOON array.

YouTube gives no total for a search, so the view states the shown rows only.
"""

import shlex

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.search import search_videos
from youtube_axi.cli.arguments import Invocation
from youtube_axi.domain.search import (
    NO_RESULTS,
    SEARCH_LIMIT,
    SEARCH_LIMIT_MAX,
    creator,
    result_rows,
    search_query,
)
from youtube_axi.ports import Downloader

NO_RESULTS_HINT = "Run `youtube-axi search <other words>` with fewer or different words"


def _again(query: str, limit: int) -> str:
    """Write the ``search`` command for the same query with a new limit.

    Each word of the query is one argument, quoted for the shell when
    necessary. A word that starts with ``-`` needs ``--`` before the words.

    Args:
        query: The query words.
        limit: The new ``--limit``.

    Returns:
        The command line.
    """
    words = query.split()
    quoted = " ".join(shlex.quote(word) for word in words)
    if any(word.startswith("-") for word in words):
        return f"youtube-axi search --limit {limit} -- {quoted}"
    return f"youtube-axi search {quoted} --limit {limit}"


def show(invocation: Invocation, downloader: Downloader) -> int:
    """Find videos for a query, with one request and without the cache.

    Its hints print as one inline TOON array.

    The first result gets the ``video`` and the ``channel`` hints. A full
    page below the largest limit gets the ``--limit`` hint. No result is a
    definite empty state.

    Args:
        invocation: The validated command line; the arguments are the words
            of the query.
        downloader: The downloader port.

    Returns:
        0. An empty result is a success.

    Raises:
        Failure: The search results cannot be got.
    """
    query = search_query(invocation.arguments)
    limit = int(invocation.option("--limit") or SEARCH_LIMIT)
    entries = search_videos(query, limit, downloader)
    rows = result_rows(entries, limit)
    field("query", query)
    table("results", ("id", "title", "channel", "duration", "views"), rows)
    if not rows:
        field("found", NO_RESULTS)
        values("help", [NO_RESULTS_HINT])
        return 0
    first = rows[0][0]
    hints = [
        (
            f"Run `youtube-axi video {first}` to see the metadata and the signals of "
            "the first result"
        ),
        (
            f"Run `youtube-axi channel {creator(entries, first)}` to see the creator "
            "of the first result"
        ),
    ]
    if len(rows) == limit < SEARCH_LIMIT_MAX:
        hints.append(
            f"Run `{_again(query, SEARCH_LIMIT_MAX)}` to see up to "
            f"{SEARCH_LIMIT_MAX} results"
        )
    values("help", hints)
    return 0
