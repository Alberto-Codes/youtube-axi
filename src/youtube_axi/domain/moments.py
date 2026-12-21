"""The rules of ``frames --by heatmap`` and ``frames --by comments``.

``heatmap_selection`` takes the highest peaks of the ``heatmap`` list of the
metadata, with a minimum distance between them: the duration divided by
2 x ``--max``, and not less than ``PEAK_DISTANCE`` seconds.
``comment_selection`` takes the timestamps that the most comments cite;
timestamps less than ``COMMENT_GROUP`` seconds after the start of a group
are one moment. ``docs/reference/signals.md`` gives the rules.
"""

from collections import Counter

from youtube_axi.domain.comments import TopComments
from youtube_axi.domain.frames import Selection

PEAK_DISTANCE = 10
COMMENT_GROUP = 10
NO_HEATMAP = "YouTube has no replay data for this video"
NO_COMMENT = "YouTube gave no comment for this video"


def heatmap_points(info: dict) -> list[tuple[int, float]]:
    """Read the heatmap of the metadata as (moment, value) pairs.

    Args:
        info: The metadata of the video.

    Returns:
        The middle of each point, rounded down to a whole second, and its
        value, in time order. Empty without a heatmap.
    """
    points = []
    for item in info.get("heatmap") or []:
        if not isinstance(item, dict):
            continue
        start = float(item.get("start_time") or 0)
        end = float(item.get("end_time") or start)
        points.append((int((start + end) / 2), float(item.get("value") or 0)))
    return sorted(points)


def peaks(points: list[tuple[int, float]], distance: float) -> list[int]:
    """Give the peaks of the heatmap, the highest first, a distance apart.

    A peak has a value equal to or larger than each adjacent point. A peak
    nearer than ``distance`` to a peak that is already kept is removed.

    Args:
        points: (moment, value) pairs in time order.
        distance: The minimum distance in seconds between two peaks.

    Returns:
        The moments of the kept peaks, the highest first; the earlier peak
        first at the same value.
    """
    found = []
    for index, (moment, value) in enumerate(points):
        before = points[index - 1][1] if index else value
        after = points[index + 1][1] if index + 1 < len(points) else value
        if value >= before and value >= after:
            found.append((value, moment))
    kept: list[int] = []
    for _, moment in sorted(found, key=lambda peak: (-peak[0], peak[1])):
        if all(abs(moment - other) >= distance for other in kept):
            kept.append(moment)
    return kept


def heatmap_selection(info: dict, limit: int) -> Selection:
    """Select the highest peaks of the heatmap.

    Args:
        info: The metadata of the video.
        limit: The maximum number of moments, ``--max``.

    Returns:
        The ``heatmap`` selection; no moment without a heatmap.
    """
    points = heatmap_points(info)
    if not points:
        return Selection("heatmap", NO_HEATMAP, ())
    duration = float(info.get("duration") or 0)
    found = peaks(points, max(duration / (2 * limit), PEAK_DISTANCE))
    reason = f"the heatmap has {len(points)} points"
    if len(found) > limit:
        reason += f", the {limit} highest of {len(found)} peaks"
    return Selection("heatmap", reason, tuple(sorted(found[:limit])))


def comment_groups(cited: list[tuple[int, ...]]) -> list[tuple[int, int]]:
    """Group the timestamps of the comments into moments.

    A group starts at its first timestamp, in time order, and contains each
    timestamp less than ``COMMENT_GROUP`` seconds after that start.

    Args:
        cited: The timestamps of each comment that cites one.

    Returns:
        (count, moment) of each group in time order. The count is the number
        of comments that cite a timestamp of the group. The moment is the
        timestamp that the most comments cite, the earlier one at the same
        number.
    """
    citing = Counter(time for times in cited for time in set(times))
    groups: list[list[int]] = []
    for time in sorted(citing):
        if groups and time - groups[-1][0] < COMMENT_GROUP:
            groups[-1].append(time)
        else:
            groups.append([time])
    found = []
    for group in groups:
        members = set(group)
        count = sum(1 for times in cited if members & set(times))
        moment = min(group, key=lambda time: (-citing[time], time))
        found.append((count, moment))
    return found


def comment_selection(
    top: TopComments, limit: int, duration: float | None
) -> Selection:
    """Select the timestamps that the most comments cite.

    Args:
        top: The top comments.
        limit: The maximum number of moments, ``--max``.
        duration: The duration of the video, or None. A moment at the end
            moves to the last whole second before it.

    Returns:
        The ``comments`` selection; no moment when no comment cites a
        timestamp.
    """
    if not top.comments:
        return Selection("comments", NO_COMMENT, ())
    cited = [comment.times for comment in top.cited]
    if not cited:
        reason = f"0 of the top {len(top.comments)} comments cite a timestamp"
        return Selection("comments", reason, ())
    groups = comment_groups(cited)
    ranked = sorted(groups, key=lambda group: (-group[0], group[1]))[:limit]
    last = int(duration) - 1 if duration else None
    moments = sorted(
        {moment if last is None else max(min(moment, last), 0) for _, moment in ranked}
    )
    reason = f"{len(cited)} comments cite {len(groups)} moments"
    if len(groups) > limit:
        reason += f", the {limit} most cited"
    return Selection("comments", reason, tuple(moments))
