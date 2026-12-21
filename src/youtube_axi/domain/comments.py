"""The top comments of ``comments`` and the timestamps that they cite.

The top comments are the top-level comments; a reply is left out. A cut
text ends with ``CUT_MARK``, the same mark as the text of ``frames``.

``video`` uses the comment signal of this module when the cache has the
top comments.
"""

import dataclasses
import re

from youtube_axi.domain.clock import SECONDS_PER_HOUR, SECONDS_PER_MINUTE

COMMENT_TEXT_LIMIT = 200
CUT_MARK = " ..."
TIMESTAMP = re.compile(r"(?<![\d:])(\d{1,2}):([0-5]\d)(?::([0-5]\d))?(?![\d:])")
COMMENTS_OFF = "0 (comments are off for this video)"
NO_COMMENT = "0 (YouTube gave no comment for this video)"


def timestamps(text: str, duration: float | None) -> tuple[int, ...]:
    """Find the ``m:ss`` and ``h:mm:ss`` values that a comment cites.

    A value that is larger than the duration is not a timestamp. A value that
    is part of a longer number with colons is not a timestamp. Without a
    duration, each value is a timestamp.

    Args:
        text: The text of one comment.
        duration: The duration of the video in seconds, or None.

    Returns:
        The times in seconds, in the order of the text, each time once.
    """
    found: list[int] = []
    for match in TIMESTAMP.finditer(text):
        first, second, third = match.groups()
        if third is None:
            seconds = int(first) * SECONDS_PER_MINUTE + int(second)
        else:
            seconds = (
                int(first) * SECONDS_PER_HOUR
                + int(second) * SECONDS_PER_MINUTE
                + int(third)
            )
        if duration is not None and seconds > duration:
            continue
        if seconds not in found:
            found.append(seconds)
    return tuple(found)


@dataclasses.dataclass(frozen=True)
class Comment:
    """One top comment of a video.

    Attributes:
        author (str): The author handle, for example ``@nia-brooks-kitchen``.
        likes (int): The number of likes that YouTube gives.
        text (str): The complete text.
        times (tuple[int, ...]): The timestamps that the text cites, in
            seconds.
    """

    author: str
    likes: int
    text: str
    times: tuple[int, ...]


@dataclasses.dataclass(frozen=True)
class TopComments:
    """The top comments of a video, as the cache keeps them.

    Attributes:
        requested (int): The number of comments that the request asked for.
        comments (tuple[Comment, ...]): The comments, top first. There are
            fewer than ``requested`` when the video has fewer comments.
    """

    requested: int
    comments: tuple[Comment, ...]

    @property
    def cited(self) -> tuple[Comment, ...]:
        """The comments that cite a timestamp.

        Returns:
            The comments with timestamps, top first.
        """
        return tuple(comment for comment in self.comments if comment.times)


def top_comments(response: dict, requested: int, duration: float | None) -> TopComments:
    """Read the top comments from a comment response of the downloader.

    A reply is left out. The response gives no total; the total comes from
    the metadata.

    Args:
        response: The decoded comment response.
        requested: The number of comments that the request asked for.
        duration: The duration of the video in seconds, or None.

    Returns:
        The comments with their timestamps.
    """
    comments = []
    for entry in response.get("comments") or []:
        if not isinstance(entry, dict) or entry.get("parent", "root") != "root":
            continue
        text = str(entry.get("text") or "")
        likes = entry.get("like_count")
        comments.append(
            Comment(
                str(entry.get("author") or "unknown"),
                likes if isinstance(likes, int) else 0,
                text,
                timestamps(text, duration),
            )
        )
    return TopComments(requested, tuple(comments))


def no_comments(total: object) -> str:
    """Give the definite empty state when YouTube gives no comment.

    Args:
        total: ``comment_count`` of the metadata.

    Returns:
        Comments off without a total, or else no comment from YouTube.
    """
    return NO_COMMENT if isinstance(total, int) else COMMENTS_OFF


def comment_signal(total: object, top: TopComments) -> str:
    """Give the ``comments`` signal when the cache has the top comments.

    Args:
        total: ``comment_count`` of the metadata.
        top: The cached top comments.

    Returns:
        The total, the number with timestamps and the number in the cache.
    """
    if not top.comments:
        return no_comments(total)
    start = (
        f"about {total} total" if isinstance(total, int) else "no total in the metadata"
    )
    return f"{start}, {len(top.cited)} with timestamps in the top {len(top.comments)}"


def comment_text(text: str, full: bool) -> tuple[str, bool]:
    """Prepare the text of one comment for a row.

    Each sequence of white space becomes one space. A cut text ends at a
    space with the mark `` ...``, and with the mark it has a maximum of
    ``COMMENT_TEXT_LIMIT`` characters.

    Args:
        text: The complete text.
        full: Whether to show the complete text.

    Returns:
        The text, and whether it is cut.
    """
    flat = " ".join(text.split())
    if full or len(flat) <= COMMENT_TEXT_LIMIT:
        return flat, False
    end = COMMENT_TEXT_LIMIT - len(CUT_MARK)
    space = flat.rfind(" ", 0, end + 1)
    return flat[: space if space > 0 else end] + CUT_MARK, True
