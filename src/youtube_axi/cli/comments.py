"""The ``comments`` view: the top comments and the timestamps they cite.

Each list of hints prints as one inline TOON array.

A live video stops with the error that names its state, before any comment
request.
"""

from youtube_axi.adapters.toon import field, table, values
from youtube_axi.application.comments import load_comments
from youtube_axi.application.video import ended_video
from youtube_axi.cli.arguments import Invocation
from youtube_axi.cli.common import cache_error
from youtube_axi.domain.clock import clock
from youtube_axi.domain.comments import Comment, TopComments, comment_text, no_comments
from youtube_axi.ports import Cache, Downloader

COMMENT_LIMIT = 20


def _summary(
    top: TopComments, pool: tuple[Comment, ...], shown: int, total: object
) -> tuple[str, int]:
    """Give the ``comments`` line of all top comments, and the number there is.

    The total of the metadata includes the replies, and the comments are
    only the top-level comments. When the cache has all top-level comments,
    the total minus their number is the number of replies not shown.
    Otherwise, the number of replies is not known.

    Args:
        top: The top comments.
        pool: The comments to show from.
        shown: The number of comments shown.
        total: ``comment_count`` of the metadata.

    Without a total, a request that got as many comments as it asked for
    can have more comments after it.

    Returns:
        The summary, and the number of comments that a larger limit can show.
    """
    # Fewer comments than requested: the cache has all top comments.
    complete = len(top.comments) < top.requested
    if isinstance(total, int) and not complete:
        summary = (
            f"{shown} top-level comments of about {total} total with replies "
            "(YouTube can round it)"
        )
        return summary, max(total, len(pool))
    summary = f"{shown} of {len(pool)} top-level comments"
    if isinstance(total, int):
        replies = total - len(pool)
        if replies > 0:
            noun = "reply" if replies == 1 else "replies"
            summary += f", about {replies} {noun} not shown"
        return f"{summary} (about {total} total, YouTube can round it)", len(pool)
    summary += ", no total in the metadata"
    if complete:
        return summary, len(pool)
    # A full request without a total: at least one more comment can exist.
    return f"{summary}, more comments can exist", len(pool) + 1


def _rows(
    shown: tuple[Comment, ...], full: bool, only_cited: bool
) -> tuple[list[list[str | int]], bool]:
    """Give the rows of the ``top`` table.

    Args:
        shown: The comments to show.
        full: Whether to show the complete text.
        only_cited: Whether the rows start with the times.

    Returns:
        The rows, and whether a text is cut.
    """
    cut_text = False
    rows = []
    for comment in shown:
        text, cut = comment_text(comment.text, full)
        cut_text = cut_text or cut
        row: list[str | int] = [comment.author, comment.likes, text]
        if only_cited:
            row.insert(0, " ".join(clock(t) for t in comment.times))
        rows.append(row)
    return rows, cut_text


def show(
    invocation: Invocation, downloader: Downloader, cache: Cache, limit_max: int
) -> int:
    """Show the top comments of one video, or only those that cite a timestamp.

    Its hints print as one inline TOON array.

    A cut list gives the total and the ``--limit`` hint. A cut text gives the
    ``--full`` hint. Comments that are off are a definite empty state. A
    live video gets no comment request.

    Args:
        invocation: The validated command line; the argument is a video ID.
        downloader: The downloader port.
        cache: The cache port.
        limit_max: The largest ``--limit``.

    Returns:
        0. An empty result is a success.

    Raises:
        Failure: The data cannot be got, the cache cannot be written, or the
            video is live now, has not started, or is not processed.
    """
    video_id = invocation.arguments[0]
    limit = int(invocation.option("--limit") or COMMENT_LIMIT)
    only_cited = "--timestamps" in invocation.flags
    try:
        video = ended_video(video_id, downloader, cache)
        top = load_comments(video_id, video.info, limit, downloader, cache)
    except OSError as exc:
        raise cache_error("write", exc) from exc
    total = video.info.get("comment_count")
    if not top.comments:
        field("comments", no_comments(total))
        return 0
    pool = top.cited if only_cited else top.comments
    shown = pool[:limit]
    if only_cited:
        summary = "0 with timestamps"
        if pool:
            summary = f"{len(shown)} of {len(pool)} with timestamps"
        field("comments", f"{summary} in the top {len(top.comments)}")
        available = len(pool)
    else:
        summary, available = _summary(top, pool, len(shown), total)
        field("comments", summary)
    rows, cut_text = _rows(shown, "--full" in invocation.flags, only_cited)
    columns = ("author", "likes", "text")
    table("top", ("times", *columns) if only_cited else columns, rows)
    command = f"youtube-axi comments {video_id}"
    command += " --timestamps" if only_cited else ""
    hints = []
    if not pool:
        hints.append(f"Run `youtube-axi comments {video_id}` to see the top comments")
    elif len(shown) < available and limit < limit_max:
        more = min(available if only_cited else limit * 2, limit_max)
        hints.append(f"Run `{command} --limit {more}` to see more comments")
    if cut_text:
        if limit != COMMENT_LIMIT:
            command += f" --limit {limit}"
        hints.append(f"Run `{command} --full` to see the complete text of each comment")
    if hints:
        values("help", hints)
    return 0
