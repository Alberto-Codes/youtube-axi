"""Stream access: a stream URL that the frame cutter can read now.

``open_stream`` requests the metadata again when the URL of the format
expires soon, and waits until ``available_at``. ``renew_stream`` requests
the metadata again for a URL that the stream refused. ``write_full`` cuts
one full-size frame for each moment, ``WORKERS`` at the same time, renews
the URL a maximum of one time for each command when the stream refuses a
cut, and keeps only the frames in the cache. More cuts at the same time
send more parallel requests from one host, which raises the risk of the
rate limit.
No function here puts a stream URL in an error or a result text.
"""

import dataclasses
import threading
from concurrent.futures import ThreadPoolExecutor

from youtube_axi.application.frames import CUTTER_HINT, FramePorts, ImageFile
from youtube_axi.application.video import refresh_info
from youtube_axi.domain.clock import clock
from youtube_axi.domain.failures import Failure
from youtube_axi.domain.stream import StreamFormat, stream_format
from youtube_axi.ports import CutError, CutFrame, StreamRefused

# The cuts of one call complete before the URL expires: 100 frames of
# approximately 4 s each.
EXPIRY_MARGIN = 600
# The cuts at the same time: the default --max of --full-size. 4 cuts took
# 4.58 s in 4 threads and 16.99 s one after the other, and more
# parallel requests from one host raise the risk of the rate limit.
WORKERS = 4


class RefusedTwice(Exception):
    """The stream refused a cut, and refused it again after a new URL."""


def _wait(chosen: StreamFormat, ports: FramePorts) -> StreamFormat:
    # Wait until YouTube accepts the URL, then give the format back.
    now = ports.clock.now()
    if chosen.available_at is not None and chosen.available_at > now:
        ports.clock.sleep(chosen.available_at - now)
    return chosen


def renew_stream(video_id: str, ports: FramePorts) -> StreamFormat | None:
    """Request the metadata again and wait for the new stream URL.

    The new metadata replaces ``info.json``. The other cache files stay.

    Args:
        video_id: The video ID.
        ports: The ports; the clock waits until ``available_at``.

    Returns:
        The new format, or None when the new metadata has no usable format.

    Raises:
        Failure: The metadata request failed.
    """
    found = stream_format(refresh_info(video_id, ports.downloader, ports.cache))
    return _wait(found, ports) if found else None


def open_stream(
    video_id: str, chosen: StreamFormat, ports: FramePorts
) -> StreamFormat | None:
    """Make the URL of a stream format usable now.

    A URL that expires in less than ``EXPIRY_MARGIN`` seconds causes one new
    metadata request, through ``renew_stream``. A URL without an expiry time
    is used as it is. Then the clock waits until ``available_at``.

    Args:
        video_id: The video ID.
        chosen: The format from the cached metadata.
        ports: The ports; the clock gives the time and waits.

    Returns:
        The format to cut from, or None when the new metadata has no usable
        format.

    Raises:
        Failure: The new metadata request failed.
    """
    if chosen.expire is not None and chosen.expire < ports.clock.now() + EXPIRY_MARGIN:
        return renew_stream(video_id, ports)
    return _wait(chosen, ports)


def _cut(chosen: StreamFormat, moment: int, ports: FramePorts) -> CutFrame:
    """Cut one frame; a refusal of the stream goes to the caller.

    Args:
        chosen: The stream format.
        moment: The time in seconds.
        ports: The ports.

    Returns:
        The frame and the bytes read.

    Raises:
        StreamRefused: The stream refused the request.
        Failure: The frame cutter is absent or failed.
    """
    try:
        return ports.cutter.frame(chosen.url, moment)
    except StreamRefused:
        raise
    except CutError as exc:
        raise Failure(
            f"cannot cut a frame from the video stream: {exc.text}", (CUTTER_HINT,)
        ) from exc


class _Renewal:
    """The stream format of one command, renewed a maximum of one time.

    The cuts run in threads. The lock makes the renewal one metadata
    request for each command, also when two cuts are refused at the same
    time: the second refused cut gets the new format of the first.

    Attributes:
        current (StreamFormat | None): The format of the next cut; None
            when the new metadata has no usable format.
    """

    def __init__(self, video_id: str, chosen: StreamFormat, ports: FramePorts) -> None:
        """Start with the format that ``open_stream`` gave.

        Args:
            video_id: The video ID.
            chosen: The format to cut from.
            ports: The ports.
        """
        self.video_id = video_id
        self.ports = ports
        self.current: StreamFormat | None = chosen
        self.renewed = False
        self.lock = threading.Lock()

    def refused(self, used: StreamFormat) -> StreamFormat | None:
        """Give the format after the stream refused a cut from ``used``.

        Args:
            used: The format of the refused cut.

        Returns:
            The new format, also when another cut renewed it first; None when
            the new metadata has no usable format.

        Raises:
            RefusedTwice: The stream refused a cut from the new format.
            Failure: The metadata request failed.
        """
        with self.lock:
            if self.current is not used:
                return self.current
            if self.renewed:
                raise RefusedTwice
            self.renewed = True
            self.current = renew_stream(self.video_id, self.ports)
            return self.current

    def cut(self, moment: int) -> tuple[StreamFormat, CutFrame] | None:
        """Cut one frame, and renew the format when the stream refuses it.

        Args:
            moment: The time in seconds.

        Returns:
            The format of the cut and the frame, or None when the new metadata
            has no usable format.

        Raises:
            RefusedTwice: The stream refused the cut after the renewal.
            Failure: A request failed, or the frame cutter failed.
        """
        used = self.current
        if used is None:
            return None
        try:
            return used, _cut(used, moment, self.ports)
        except StreamRefused:
            fresh = self.refused(used)
        if fresh is None:
            return None
        try:
            return fresh, _cut(fresh, moment, self.ports)
        except StreamRefused as exc:
            raise RefusedTwice from exc


@dataclasses.dataclass(frozen=True)
class FullImages:
    """The full-size frames of a list of moments.

    Attributes:
        stream (StreamFormat): The format of the command, after a renewal
            the new format.
        files (tuple[ImageFile, ...]): One file for each moment, in order.
        downloaded (int): The bytes read from the stream in this call.
    """

    stream: StreamFormat
    files: tuple[ImageFile, ...]
    downloaded: int


def _name(stem: str, chosen: StreamFormat, moment: int) -> str:
    return f"{stem}-{chosen.format_id}-{moment}s.jpg"


def _cut_all(
    renewal: _Renewal, moments: list[int]
) -> list[tuple[StreamFormat, CutFrame] | None]:
    """Cut the frames in ``WORKERS`` threads, in the order of the moments.

    Each cut waits for a frame cutter process, so the threads give the
    gain. The first error stops the cuts that did not start.

    Args:
        renewal: The format of the command and its renewal.
        moments: The times in seconds that are not in the cache.

    Returns:
        The result of ``_Renewal.cut`` for each moment, in order.

    Raises:
        RefusedTwice: The stream refused a cut two times.
        Failure: A request failed, or the frame cutter failed.
    """
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(renewal.cut, moment) for moment in moments]
        try:
            return [future.result() for future in futures]
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise


def write_full(
    video_id: str,
    chosen: StreamFormat,
    moments: tuple[int, ...],
    stem: str,
    ports: FramePorts,
) -> FullImages | None:
    """Cut one full-size frame for each moment, or use the cached frame.

    When each frame is in the cache, no request occurs and the clock does
    not wait. A cached frame of 0 bytes is absent, and is cut again. The
    clock waits one time, before the cuts. ``WORKERS`` threads cut the
    other frames, and each cut frame goes into the cache. When the stream
    refuses a cut, one new metadata request gives a new URL for all cuts;
    a second refusal stops the command.

    Args:
        video_id: The video ID.
        chosen: The stream format of the cached metadata.
        moments: The times in seconds.
        stem: The kind, the method and the parameters, for example
            ``full-chapters-max4`` or ``full-at``. The format and the time
            follow.
        ports: The ports; the frame cutter must be safe to call from
            threads. The cache writes occur in the calling thread, in order.

    Returns:
        The format, the files in the order of the moments and the bytes
        read; None when new metadata has no usable stream format.

    Raises:
        RefusedTwice: The stream refused a cut two times.
        Failure: A metadata request failed, or the frame cutter failed.
    """
    cache = ports.cache
    if any(not cache.read(video_id, _name(stem, chosen, m)) for m in moments):
        opened = open_stream(video_id, chosen, ports)
        if opened is None:
            return None
        chosen = opened
    found = {m: cache.read(video_id, _name(stem, chosen, m)) for m in moments}
    missing = [m for m in moments if not found[m]]
    renewal = _Renewal(video_id, chosen, ports)
    names = {m: _name(stem, chosen, m) for m in moments}
    downloaded = 0
    for moment, result in zip(missing, _cut_all(renewal, missing), strict=True):
        if result is None:
            return None
        used, cut = result
        names[moment] = _name(stem, used, moment)
        found[moment], downloaded = cut.data, downloaded + cut.downloaded
        cache.write(video_id, names[moment], cut.data)
    files = tuple(
        ImageFile(f"{cache.root}/{video_id}/{names[m]}", clock(m), len(found[m] or b""))
        for m in moments
    )
    return FullImages(renewal.current or chosen, files, downloaded)
