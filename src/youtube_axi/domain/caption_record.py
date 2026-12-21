"""The record of caption requests: the wait after a refusal, and the spacing.

YouTube limits caption requests for each host, and each refused request can
make the limit longer. ``CaptionRecord`` keeps the last caption request and
the refusals in sequence. While a refusal is new (``limited``), no caption
request goes out. The wait is ``FIRST_WAIT`` after the first refusal and
doubles after each refusal that follows, to ``LONGEST_WAIT``. Two caption
requests of the host are ``SPACING`` seconds apart, also for one video. The
record file is ``RECORD_FILE`` in the cache; ``record_fields`` and
``record_from`` give its fields. ``after`` and ``continue_hint`` give the hints in the wait,
and ``doctor_state`` the caption state of ``doctor``.
No measurement gives a better value for ``SPACING``.
"""

from __future__ import annotations

import dataclasses
import datetime

RECORD_FILE = "caption-requests.json"
# The minimum time between two caption requests of the host, for the same
# video or for different videos. No measurement gives a better value.
SPACING = 60
# The output names a wait that is longer than this time, in seconds.
NOTICE = 2
FIRST_WAIT = 6 * 3600
LONGEST_WAIT = 48 * 3600
# YouTube refuses only the caption requests of the host; these commands
# send none.
OPERATING = (
    "`video`, `comments`, `frames`, `channel` and `search` send no caption "
    "request and operate now"
)
# doctor sends no caption request, so it cannot say that captions operate.
NO_REFUSAL = "no refusal in the record (doctor sends no caption request)"


@dataclasses.dataclass(frozen=True)
class CaptionRecord:
    """The recent caption requests of this host, from the cache.

    Attributes:
        requested_at (float | None): The Unix time of the last caption
            request, or None.
        video (str | None): The video ID of the last caption request.
        refused_at (float | None): The Unix time of the last refusal
            (HTTP 429), or None after a request that operated.
        refusals (int): The refusals in sequence, 0 after a request that
            operated.
    """

    requested_at: float | None = None
    video: str | None = None
    refused_at: float | None = None
    refusals: int = 0

    @property
    def wait(self) -> int:
        """The wait after the last refusal, in seconds.

        Returns:
            ``FIRST_WAIT``, doubled for each refusal after the first, to
            ``LONGEST_WAIT``; 0 without a refusal.
        """
        if self.refusals < 1:
            return 0
        return min(FIRST_WAIT * 2 ** min(self.refusals - 1, 8), LONGEST_WAIT)

    @property
    def retry_at(self) -> float | None:
        """The time of the next automatic caption request after a refusal.

        Returns:
            The Unix time, or None without a refusal.
        """
        if self.refused_at is None:
            return None
        return self.refused_at + self.wait

    def limited(self, now: float) -> bool:
        """Tell whether a refusal stops each caption request now.

        Args:
            now: The current Unix time.

        Returns:
            True before ``retry_at``.
        """
        return self.retry_at is not None and now < self.retry_at

    def spacing(self, now: float) -> float:
        """Give the wait before the next caption request of the host.

        The spacing applies also to the same video, so that a refused
        translation cannot go out again and again without a pause.

        Args:
            now: The current Unix time.

        Returns:
            The seconds to ``SPACING`` after the last request; 0 after
            that time or without a request.
        """
        if self.requested_at is None:
            return 0.0
        return max(0.0, self.requested_at + SPACING - now)

    def requested(self, video_id: str, now: float) -> CaptionRecord:
        """Record a caption request.

        Args:
            video_id: The video of the request.
            now: The Unix time of the request.

        Returns:
            The new record.
        """
        return dataclasses.replace(self, requested_at=now, video=video_id)

    def refused(self, now: float) -> CaptionRecord:
        """Record a refusal (HTTP 429) of the last caption request.

        Args:
            now: The Unix time of the refusal.

        Returns:
            The new record, with one more refusal in sequence.
        """
        return dataclasses.replace(self, refused_at=now, refusals=self.refusals + 1)

    def answered(self) -> CaptionRecord:
        """Record a caption request that YouTube did not refuse.

        Returns:
            The new record, without refusals.
        """
        return dataclasses.replace(self, refused_at=None, refusals=0)


def record_fields(record: CaptionRecord) -> dict:
    """Give the fields of the record file.

    Args:
        record: The record.

    Returns:
        The JSON object of ``RECORD_FILE``.
    """
    return dataclasses.asdict(record)


def _time(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def record_from(data: dict) -> CaptionRecord:
    """Read the record from the fields of the record file.

    A field with the wrong type is absent.

    Args:
        data: The JSON object of ``RECORD_FILE``.

    Returns:
        The record.
    """
    video = data.get("video")
    refusals = data.get("refusals")
    refused_at = _time(data.get("refused_at"))
    valid = isinstance(refusals, int) and not isinstance(refusals, bool)
    count = max(refusals, 0) if valid else 0
    return CaptionRecord(
        _time(data.get("requested_at")),
        video if isinstance(video, str) else None,
        refused_at if count else None,
        count if refused_at is not None else 0,
    )


def utc(seconds: float) -> str:
    """Write a Unix time for the output.

    Args:
        seconds: The Unix time.

    Returns:
        For example ``2026-11-13 08:00 UTC``.
    """
    moment = datetime.datetime.fromtimestamp(seconds, datetime.UTC)
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def limit_cause(record: CaptionRecord) -> str:
    """Give the cause of a caption track that a refusal stops.

    Args:
        record: A record with a refusal.

    Returns:
        For example ``YouTube refused a caption request from this host at
        2026-11-13 08:00 UTC; the next caption request is at 2026-11-13
        14:00 UTC``.
    """
    refused = utc(record.refused_at or 0)
    after = utc(record.retry_at or 0)
    return (
        f"YouTube refused a caption request from this host at {refused}; "
        f"the next caption request is at {after}"
    )


def spacing_note(seconds: float) -> str | None:
    """Give the ``wait`` field for a wait before a caption request.

    The wait is for another command that holds the record, and for the
    spacing after the last caption request of the host.

    Args:
        seconds: The wait.

    Returns:
        The text for a wait longer than ``NOTICE``, or None.
    """
    if seconds <= NOTICE:
        return None
    return (
        f"{round(seconds)} s before the caption request, because the caption "
        f"requests of this host go one at a time and {SPACING} s apart"
    )


def after(record_time: float | None) -> str:
    """Give the time words of a hint for a command that needs a caption request.

    Args:
        record_time: The time of the next caption request (``retry_at``), or
            None without a new refusal.

    Returns:
        For example `` after 2026-11-13 14:00 UTC``, or an empty text.
    """
    return "" if record_time is None else f" after {utc(record_time)}"


def continue_hint(video_id: str) -> str:
    """Give the hint to the commands that operate in the wait after a refusal.

    YouTube refuses only the caption requests of the host, so the commands
    that send no caption request continue to operate.

    Args:
        video_id: The video ID.

    Returns:
        The hint with ``comments`` and ``channel`` for the video, and the
        names of all commands that send no caption request.
    """
    return (
        f"Run `youtube-axi comments {video_id}` or `youtube-axi channel "
        f"{video_id}`; {OPERATING}"
    )


def doctor_state(record: CaptionRecord, now: float) -> tuple[str, str | None]:
    """Give the caption state of ``doctor`` from the record, and its action.

    ``doctor`` sends no caption request, so without a refusal in the record
    the state does not say that caption requests operate. A refusal in its
    wait is a problem with an action. A refusal after its wait is not a
    problem: the next caption request is the test, and a new refusal waits
    longer.

    Args:
        record: The record of caption requests.
        now: The current Unix time.

    Returns:
        The value of the ``captions`` line, and the action or None.
    """
    if record.refused_at is None or record.retry_at is None:
        return NO_REFUSAL, None
    if record.limited(now):
        action = (
            f"Wait until {utc(record.retry_at)} for the next caption request. "
            f"{OPERATING}. Use `youtube-axi transcript "
            "<video> --retry` only after a change of the network."
        )
        return f"limited ({limit_cause(record)})", action
    return (
        f"wait ended (YouTube refused a caption request from this host at "
        f"{utc(record.refused_at)}; the next transcript or find sends one "
        "caption request)"
    ), None
