"""`frames --full-size`: stream frames through a fake cutter and a fake clock.

The fakes never contact the network and never sleep. The stream URLs of the
variants are placeholders below ``stream.invalid``. One test cuts frames from
a small video that it makes with the real frame cutter, and skips when the
program is absent.
"""

import itertools
import json
import re
import shutil
import threading

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.frames import FfmpegCutter
from youtube_axi.adapters.programs import LocalPrograms
from youtube_axi.application import stream as stream_use
from youtube_axi.domain.stream import full_hint, stream_format
from youtube_axi.ports import (
    CutError,
    CutFrame,
    CutImage,
    ProgramRun,
    StreamRefused,
)

LESSON = "Chapters001"  # 9 chapters, sb0 160x90 at 1 frame per 4.9 s
SONG = "ManualCap01"  # no chapters
TINY = "SmallVid001"  # storyboard 48x27
NOW = 1794540000.0
FRAME_BYTES = 300000
CHAPTERS = [5, 234, 367, 642]  # 4 of 9 chapters, at equal steps


class FakeCutter:
    """The ``FrameCutter`` port: a JPEG-like text that names the time.

    The cuts run in threads, so a lock guards the record of the calls.
    """

    def __init__(self, error=None, refusals=0, refused=(), barrier=None):
        """Keep the error of each cut and the refusals.

        ``refusals`` refuses the first calls; ``refused`` refuses each call
        to one of these URLs, or each (URL, seconds) cut. A ``barrier``
        makes the calls to a refused URL wait for each other, so that they
        are refused at the same time.
        """
        self.error = error
        self.refusals = refusals
        self.refused = set(refused)
        self.barrier = barrier
        self.frames = []
        self.sheets = 0
        self.lock = threading.Lock()

    def sheet(self, images, tiles, columns):
        # Only the storyboard call that fills the cache before a test.
        self.sheets += 1
        return CutImage(b"sheet", True)

    def frame(self, url, seconds):
        with self.lock:
            self.frames.append((url, seconds))
            refuse = (
                len(self.frames) <= self.refusals
                or url in self.refused
                or (url, seconds) in self.refused
            )
        if refuse:
            if self.barrier is not None and url in self.refused:
                self.barrier.wait(timeout=10)
            raise StreamRefused("the stream refused the request")
        if self.error:
            raise CutError(self.error)
        return CutFrame(f"jpeg {seconds}".encode(), FRAME_BYTES)


class LastFirstCutter(FakeCutter):
    """A cutter whose cuts end in the reverse order of the moments.

    Each cut waits until the cuts of all later moments ended. Thus the
    command must put the files in the order of the moments itself.
    """

    def __init__(self, moments):
        """Keep the moments of the command."""
        super().__init__()
        self.moments = list(moments)
        self.ended = []
        self.changed = threading.Condition()

    def frame(self, url, seconds):
        later = set(self.moments[self.moments.index(seconds) + 1 :])
        with self.changed:
            assert self.changed.wait_for(lambda: later <= set(self.ended), 10)
        cut = super().frame(url, seconds)
        with self.changed:
            self.ended.append(seconds)
            self.changed.notify_all()
        return cut


class FakeClock:
    """The ``Clock`` port: a fixed time that each wait moves forward."""

    def __init__(self, now=NOW):
        """Start at a fixed time, without a wait."""
        self.time = now
        self.sleeps = []

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.time += seconds


@pytest.fixture
def cutter(monkeypatch):
    fake = FakeCutter()
    monkeypatch.setattr(cli, "make_cutter", lambda: fake)
    return fake


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(cli, "make_clock", lambda: fake)
    return fake


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "googlevideo" not in captured.out
    assert "stream.invalid" not in captured.out
    return code, decode(captured.out)


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def stream(format_id, codec, height, expire=None, available_at=None, **extra):
    query = f"?itag={format_id}" + (f"&expire={expire}" if expire else "")
    return {
        "format_id": format_id,
        "vcodec": codec,
        "acodec": "none",
        "height": height,
        "width": height * 16 // 9,
        "protocol": "https",
        "url": f"https://stream.invalid/videoplayback{query}",
        "available_at": available_at,
        **extra,
    }


def with_streams(variant, *formats):
    boards = [f for f in variant["formats"] if f.get("ext") == "mhtml"]
    variant["formats"] = boards + list(formats)
    return variant


def names(out):
    return [f["path"].rsplit("/", 1)[1] for f in out["files"]]


def test_at_cuts_one_frame_at_each_exact_time(capsys, fake, cutter, clock, cache_home):
    code, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--at", "3:54", "--full-size"
    )
    assert code == 0
    assert out["frames"] == "2 at 8:50 and 3:54 (one frame at each time)"
    assert out["source"] == "video stream 1280x720 (h264)"
    assert names(out) == ["full-at-136-530s.jpg", "full-at-136-234s.jpg"]
    assert [f["covers"] for f in out["files"]] == ["8:50", "3:54"]
    path = cache_home / LESSON / names(out)[0]
    assert out["files"][0]["path"] == str(path)
    assert out["files"][0]["bytes"] == path.stat().st_size
    assert out["downloaded"] == 2 * FRAME_BYTES
    assert [row["time"] for row in out["moments"]] == ["8:50", "3:54"]
    assert [row["chapter"] for row in out["moments"]] == [8, 4]
    assert [seconds for _, seconds in cutter.frames] == [530, 234]
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 8:50 --to 9:00` "
            "to read the text after the first time"
        )
    ]
    assert clock.sleeps == []
    assert not [call for call in fake.calls if "/sb/" in call[1]]
    assert cutter.sheets == 0
    _, end = run(capsys, "frames", LESSON, "--at", "11:15", "--full-size")
    assert end["help"][0].endswith(
        "--from 11:15` to read the text after the first time"
    )


def test_a_method_cuts_its_selection_times_with_a_default_of_4(capsys, cutter, clock):
    code, out = run(capsys, "frames", LESSON, "--by", "chapters", "--full-size")
    assert code == 0
    assert out["frames"] == (
        "4 from chapters (the video has 9 chapters, 4 at equal steps)"
    )
    assert names(out) == [f"full-chapters-max4-136-{s}s.jpg" for s in CHAPTERS]
    assert [row["chapter"] for row in out["moments"]] == [1, 4, 6, 9]
    assert out["help"][0].startswith(f"Run `youtube-axi frames {LESSON} --by interval")
    more = run(
        capsys, "frames", LESSON, "--by", "chapters", "--full-size", "--max", "2"
    )[1]
    assert names(more) == [
        "full-chapters-max2-136-5s.jpg",
        "full-chapters-max2-136-642s.jpg",
    ]


def test_full_size_needs_no_storyboard(capsys, fake, cutter, clock):
    code, out = run(capsys, "frames", TINY, "--full-size")
    assert code == 0
    assert out["frames"].startswith("4 from interval")
    assert len(names(out)) == 4
    assert all(n.startswith("full-interval-max4-136-") for n in names(out))
    assert "help" not in out
    _, at = run(capsys, "frames", TINY, "--at", "0:02", "--full-size")
    assert names(at) == ["full-at-136-2s.jpg"]
    bare = info(LESSON)
    bare["formats"] = [f for f in bare["formats"] if f.get("ext") != "mhtml"]
    fake.infos[LESSON] = bare
    _, out = run(capsys, "frames", LESSON, "--by", "interval", "--full-size")
    assert out["frames"].startswith("4 from interval")
    assert "help" not in out
    assert not [call for call in fake.calls if "/sb/" in call[1]]


def test_a_second_call_makes_no_request_and_does_not_wait(capsys, fake, clock, cutter):
    variant = with_streams(info(LESSON), stream("247", "vp9", 720, None, NOW + 5))
    fake.infos[LESSON] = variant
    first = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert clock.sleeps == [5]
    requests, cuts = fake.requests, len(cutter.frames)
    _, second = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert (fake.requests, len(cutter.frames), clock.sleeps) == (requests, cuts, [5])
    assert second["files"] == first[1]["files"]
    assert second["downloaded"] == 0


def test_an_expired_url_causes_one_new_metadata_request(
    capsys, fake, cutter, clock, cache_home
):
    old = stream("247", "vp9", 720, expire=int(NOW) - 60, available_at=NOW - 7200)
    fake.infos[LESSON] = with_streams(info(LESSON), old)
    run(capsys, "frames", LESSON, "--at", "8:50")
    captions = cache_home / LESSON / "captions.en.json3"
    assert not captions.exists(), "frames sends no caption request"
    fresh = stream("247", "vp9", 720, expire=int(NOW) + 21600, available_at=NOW + 5)
    fake.infos[LESSON] = with_streams(info(LESSON), fresh)
    before = len(fake.calls)
    code, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--at", "2:34", "--full-size"
    )
    assert code == 0
    assert fake.calls[before:] == [("metadata", LESSON)]
    assert clock.sleeps == [5]
    assert {url for url, _ in cutter.frames} == {fresh["url"]}
    cached = json.loads((cache_home / LESSON / "info.json").read_text())
    assert [f["url"] for f in cached["formats"] if f["format_id"] == "247"] == [
        fresh["url"]
    ]
    assert not captions.exists()
    assert out["source"] == "video stream 1280x720 (vp9)"
    assert len(out["files"]) == 2


def test_a_url_that_expires_in_the_margin_is_requested_again(
    capsys, fake, clock, cutter
):
    soon = stream("247", "vp9", 720, expire=int(NOW) + 300)
    fake.infos[LESSON] = with_streams(info(LESSON), soon)
    run(capsys, "frames", LESSON, "--at", "8:50")
    before = len(fake.calls)
    run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert fake.calls[before:] == [("metadata", LESSON)]


def test_a_refused_url_is_renewed_one_time(
    capsys, monkeypatch, fake, clock, cache_home
):
    old = stream("247", "vp9", 720, available_at=NOW - 60)
    refusing = FakeCutter(refused=[old["url"]])
    monkeypatch.setattr(cli, "make_cutter", lambda: refusing)
    fake.infos[LESSON] = with_streams(info(LESSON), old)
    run(capsys, "frames", LESSON, "--at", "8:50")
    captions = cache_home / LESSON / "captions.en.json3"
    assert not captions.exists(), "frames sends no caption request"
    fresh = stream("248", "vp9", 720, available_at=NOW + 6)
    fake.infos[LESSON] = with_streams(info(LESSON), fresh)
    before = len(fake.calls)
    code, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--at", "3:54", "--full-size"
    )
    assert code == 0
    assert fake.calls[before:] == [("metadata", LESSON)]
    assert clock.sleeps == [6]
    # A cut that starts after the renewal uses the new URL at once.
    assert (old["url"], 530) in refusing.frames or (old["url"], 234) in refusing.frames
    assert sorted(c for c in refusing.frames if c[0] == fresh["url"]) == [
        (fresh["url"], 234),
        (fresh["url"], 530),
    ]
    assert names(out) == ["full-at-248-530s.jpg", "full-at-248-234s.jpg"]
    assert out["downloaded"] == 2 * FRAME_BYTES
    assert (cache_home / LESSON / names(out)[0]).exists()
    assert not captions.exists()


def test_a_stream_that_refuses_two_times_is_an_error(
    capsys, monkeypatch, fake, clock, cache_home
):
    refusing = FakeCutter(refusals=2)
    monkeypatch.setattr(cli, "make_cutter", lambda: refusing)
    code, out = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert code == 1
    assert out == {
        "error": (
            "cannot cut a frame from the video stream: the stream refused the "
            "request two times; try again later"
        ),
        "help": [
            (
                f"Run `youtube-axi frames {LESSON} --at 8:50` to see the storyboard "
                "frames near 8:50"
            )
        ],
    }
    assert [kind for kind, _ in fake.calls].count("metadata") == 2
    assert len(refusing.frames) == 2
    assert not [p for p in (cache_home / LESSON).iterdir() if p.name.endswith(".jpg")]
    monkeypatch.setattr(cli, "make_cutter", lambda: FakeCutter(refusals=100))
    _, tiny = run(capsys, "frames", TINY, "--full-size")
    assert tiny["help"] == [
        (
            f"Run `youtube-axi video {TINY}` to see the metadata and the signals "
            "of the video"
        )
    ]


def test_two_cuts_refused_at_the_same_time_renew_the_url_one_time(
    capsys, monkeypatch, fake, clock
):
    old = stream("247", "vp9", 720, available_at=NOW - 60)
    fresh = stream("248", "vp9", 720, available_at=NOW + 6)
    refusing = FakeCutter(refused=[old["url"]], barrier=threading.Barrier(2))
    monkeypatch.setattr(cli, "make_cutter", lambda: refusing)
    fake.infos[LESSON] = with_streams(info(LESSON), old)
    run(capsys, "frames", LESSON, "--at", "8:50")
    fake.infos[LESSON] = with_streams(info(LESSON), fresh)
    before = len(fake.calls)
    code, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--at", "3:54", "--full-size"
    )
    assert code == 0
    assert fake.calls[before:] == [("metadata", LESSON)]
    assert clock.sleeps == [6]
    assert sorted(refusing.frames) == [
        (old["url"], 234),
        (old["url"], 530),
        (fresh["url"], 234),
        (fresh["url"], 530),
    ]
    assert names(out) == ["full-at-248-530s.jpg", "full-at-248-234s.jpg"]
    assert out["source"] == "video stream 1280x720 (vp9)"


def test_parallel_cuts_refused_after_the_renewal_are_an_error(
    capsys, monkeypatch, fake, clock, cache_home
):
    refusing = FakeCutter(refusals=100)
    monkeypatch.setattr(cli, "make_cutter", lambda: refusing)
    code, out = run(capsys, "frames", LESSON, "--by", "chapters", "--full-size")
    assert code == 1
    assert out["error"] == (
        "cannot cut a frame from the video stream: the stream refused the "
        "request two times; try again later"
    )
    assert [kind for kind, _ in fake.calls].count("metadata") == 2
    assert not [p for p in (cache_home / LESSON).iterdir() if p.name.endswith(".jpg")]


def test_the_files_keep_the_moment_order_when_the_cuts_end_last_first(
    capsys, monkeypatch, fake, clock
):
    seconds = [530, 234, 5, 642]
    cutter = LastFirstCutter(seconds)
    monkeypatch.setattr(cli, "make_cutter", lambda: cutter)
    fake.infos[LESSON] = with_streams(
        info(LESSON), stream("247", "vp9", 720, None, NOW + 5)
    )
    times = ["8:50", "3:54", "0:05", "10:42"]
    args = [flag for time in times for flag in ("--at", time)]
    code, out = run(capsys, "frames", LESSON, *args, "--full-size")
    assert code == 0
    # One wait for available_at, before the cuts.
    assert clock.sleeps == [5]
    assert cutter.ended == seconds[::-1]
    assert names(out) == [f"full-at-247-{s}s.jpg" for s in seconds]
    assert [f["covers"] for f in out["files"]] == times
    assert [row["time"] for row in out["moments"]] == times
    assert out["downloaded"] == 4 * FRAME_BYTES


def test_a_cached_frame_makes_no_cut(capsys, cutter, clock, cache_home):
    run(capsys, "frames", LESSON, "--at", "3:54", "--full-size")
    assert cutter.frames[-1][1] == 234
    cutter.frames.clear()
    _, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--at", "3:54", "--full-size"
    )
    assert [seconds for _, seconds in cutter.frames] == [530]
    assert names(out) == ["full-at-136-530s.jpg", "full-at-136-234s.jpg"]
    assert out["files"][1]["bytes"] == len(b"jpeg 234")
    assert out["downloaded"] == FRAME_BYTES


def test_a_video_without_a_usable_stream_is_an_empty_state(
    capsys, fake, cutter, clock, cache_home
):
    audio_only = stream("140", "none", 0)
    muxed = stream("18", "avc1.42001E", 360, acodec="mp4a.40.2")
    hls = stream("232", "avc1.4D401F", 720, protocol="m3u8_native")
    fake.infos[SONG] = with_streams(info(SONG), audio_only, muxed, hls)
    code, out = run(capsys, "frames", SONG, "--full-size")
    assert code == 0
    assert out == {
        "frames": "0 full-size (YouTube gave no video format of 720 lines or fewer)",
        "help": [
            (
                f"Run `youtube-axi frames {SONG} --by heatmap --max 4` to see the "
                "storyboard frames of the same moments"
            )
        ],
    }
    assert cutter.frames == []
    assert not [p for p in (cache_home / SONG).iterdir() if p.name.endswith(".jpg")]
    drm = with_streams(info(LESSON))
    drm["_has_drm"] = True
    fake.infos[LESSON] = drm
    _, out = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert out["frames"] == "0 full-size (the video has DRM)"
    assert out["help"] == [
        (
            f"Run `youtube-axi frames {LESSON} --at 8:50` to see the "
            "storyboard frames near 8:50"
        )
    ]


def test_new_metadata_without_a_usable_stream_is_the_empty_state(
    capsys, fake, cutter, clock
):
    old = stream("247", "vp9", 720, expire=int(NOW) - 60)
    fake.infos[LESSON] = with_streams(info(LESSON), old)
    run(capsys, "frames", LESSON)
    fake.infos[LESSON] = with_streams(info(LESSON))
    _, out = run(capsys, "frames", LESSON, "--full-size")
    assert out["frames"].startswith("0 full-size")
    assert cutter.frames == []


def test_new_metadata_after_a_refusal_without_a_stream_is_the_empty_state(
    capsys, monkeypatch, fake, clock
):
    monkeypatch.setattr(cli, "make_cutter", lambda: FakeCutter(refusals=1))
    run(capsys, "frames", LESSON)
    fake.infos[LESSON] = with_streams(info(LESSON))
    _, out = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert out["frames"].startswith("0 full-size")
    # One worker: the second cut starts after the renewal found no format.
    monkeypatch.setattr(stream_use, "WORKERS", 1)
    single = FakeCutter(refusals=1)
    monkeypatch.setattr(cli, "make_cutter", lambda: single)
    run(capsys, "frames", SONG)
    fake.infos[SONG] = with_streams(info(SONG))
    _, out = run(capsys, "frames", SONG, "--at", "0:30", "--at", "1:00", "--full-size")
    assert out["frames"].startswith("0 full-size")
    assert len(single.frames) == 1


def test_a_cut_refused_after_another_cut_renewed_the_url_is_an_error(
    capsys, monkeypatch, fake, clock
):
    # One worker: the cut of 3:54 starts with the new URL, which refuses it.
    monkeypatch.setattr(stream_use, "WORKERS", 1)
    old = stream("247", "vp9", 720, available_at=NOW - 60)
    fresh = stream("248", "vp9", 720, available_at=NOW - 60)
    refusing = FakeCutter(refused=[old["url"], (fresh["url"], 234)])
    monkeypatch.setattr(cli, "make_cutter", lambda: refusing)
    fake.infos[LESSON] = with_streams(info(LESSON), old)
    run(capsys, "frames", LESSON, "--at", "8:50")
    fake.infos[LESSON] = with_streams(info(LESSON), fresh)
    code, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--at", "3:54", "--full-size"
    )
    assert code == 1
    assert out["error"].endswith(
        "the stream refused the request two times; try again later"
    )
    assert refusing.frames == [
        (old["url"], 530),
        (fresh["url"], 530),
        (fresh["url"], 234),
    ]
    assert [kind for kind, _ in fake.calls].count("metadata") == 2


def test_chapters_without_chapters_is_the_empty_state(capsys, fake, cutter, clock):
    _, out = run(capsys, "frames", SONG, "--by", "chapters", "--full-size")
    assert out["frames"] == "0 from chapters (the creator added no chapters)"
    assert cutter.frames == []


@pytest.mark.parametrize(
    "cause",
    ["the frame cutter did not make the image", "the frame cutter is absent"],
)
def test_a_failed_cut_is_an_error_without_the_url(capsys, monkeypatch, clock, cause):
    failing = FakeCutter(error=cause)
    monkeypatch.setattr(cli, "make_cutter", lambda: failing)
    code, out = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert code == 1
    assert out == {
        "error": f"cannot cut a frame from the video stream: {cause}",
        "help": ["Run `youtube-axi doctor --offline` to examine the frame cutter"],
    }


def test_full_size_with_sheet_or_window_is_a_usage_error(capsys, fake, cutter, clock):
    code, out = run(capsys, "frames", LESSON, "--full-size", "--sheet")
    assert code == 2
    assert out["error"] == (
        "--full-size writes one file for each frame; do not use --sheet"
    )
    code, out = run(
        capsys, "frames", LESSON, "--at", "8:50", "--window", "5", "--full-size"
    )
    assert code == 2
    assert out["error"] == (
        "--full-size cuts one frame at each --at time; to see more, give more "
        "--at times"
    )
    assert fake.requests == 0
    code, out = run(capsys, "frames", LESSON, "--at", "11:30", "--full-size")
    assert code == 2
    assert fake.requests == 1  # the metadata; frames sends no caption request


def test_the_format_rule():
    def chosen(*formats):
        found = stream_format({"formats": list(formats)})
        return found.format_id if found else None

    h264, vp9, av1 = (
        stream("136", "avc1.4D401F", 720),
        stream("247", "vp9", 720),
        stream("398", "av01.0.05M.08", 720),
    )
    assert chosen(h264, av1, vp9, stream("248", "vp9", 1080)) == "247"
    assert chosen(h264, av1) == "398"
    assert chosen(stream("244", "vp09.00.30.08", 480), stream("135", "avc1", 480)) == (
        "244"
    )
    assert chosen(stream("137", "avc1", 1080), stream("134", "avc1", 360)) == "134"
    assert chosen(stream("137", "avc1", 1080)) is None
    # The lines are the shorter side: 720x1280 has 720 lines, 1080x1920 has
    # 1080 and is too large.
    tall = stream("247", "vp9", 1280, width=720)
    taller = stream("248", "vp9", 1920, width=1080)
    assert chosen(stream("243", "vp9", 640, width=360), tall, taller) == "247"
    assert chosen(stream("1", "hev1", 720)) is None
    assert chosen({**vp9, "url": "http://stream.invalid/x"}) is None
    found = stream_format({"formats": [stream("247", "vp9", 720, 99, 98)]})
    assert found is not None
    assert (found.expire, found.available_at, found.size) == (99, 98.0, "1280x720")
    assert "stream.invalid" not in repr(found)
    assert full_hint(None, LESSON, 5) is None


class StderrPrograms:
    """The ``Programs`` port: one result; code 0 writes the output file."""

    def __init__(self, code, stderr=""):
        """Keep the exit code and the log of the run; None is absent."""
        self.code, self.stderr = code, stderr
        self.calls = []

    def run(self, argv, timeout):
        self.calls.append(list(argv))
        if self.code is None:
            return None
        if self.code == 0:
            with open(argv[-1], "wb") as target:
                target.write(b"jpeg")
        return ProgramRun(self.code, "", self.stderr)


def test_the_cutter_counts_the_bytes_read_and_names_no_url():
    url = "https://stream.invalid/videoplayback?itag=247"
    log = (
        "[AVIOContext @ 0x1] Statistics: 120 bytes written, 0 seeks, 1 writeouts\n"
        "[AVIOContext @ 0x2] Statistics: 513020 bytes read, 1 seeks\n"
    )
    programs = StderrPrograms(0, log)
    cut = FfmpegCutter(programs).frame(url, 530)
    assert cut == CutFrame(b"jpeg", 513020)
    argv = programs.calls[0]
    assert argv[argv.index("-ss") + 1] == "530"
    assert argv.index("-ss") < argv.index("-i")
    assert argv[argv.index("-i") + 1] == url
    refused = f"[https @ 0x1] HTTP error 403 Forbidden\nError opening input {url}\n"
    with pytest.raises(StreamRefused) as caught:
        FfmpegCutter(StderrPrograms(8, refused)).frame(url, 530)
    assert caught.value.text == "the stream refused the request"
    with pytest.raises(CutError, match="absent"):
        FfmpegCutter(StderrPrograms(None)).frame(url, 530)
    with pytest.raises(CutError, match="did not make"):
        FfmpegCutter(StderrPrograms(1, "Invalid data")).frame(url, 530)


def brightness(programs, path):
    # The mean luma of one image, from the signalstats filter of the cutter.
    done = programs.run(
        [
            *("ffmpeg", "-nostdin", "-hide_banner", "-i", str(path)),
            *("-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG"),
            *("-f", "null", "-"),
        ],
        30,
    )
    assert done is not None
    match = re.search(r"YAVG=([\d.]+)", done.stderr)
    assert match, done.stderr
    return float(match.group(1))


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="the frame cutter is absent")
def test_the_real_cutter_cuts_the_frame_of_the_exact_second(tmp_path):
    # Each second of the video has its own grey level; key frames each 2 s.
    programs = LocalPrograms()
    video = tmp_path / "steps.mkv"
    made = programs.run(
        [
            *("ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i"),
            "color=c=black:s=64x48:r=10:d=5,format=gray,geq=lum='30+50*floor(T)'",
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "20", "-pix_fmt", "yuv420p"),
            str(video),
        ],
        60,
    )
    assert made is not None and made.code == 0, made
    cutter = FfmpegCutter(programs)
    levels = []
    for second in range(5):
        cut = cutter.frame(str(video), second)
        assert cut.data[:2] == b"\xff\xd8"
        assert cut.downloaded > 0
        image = tmp_path / f"cut-{second}.jpg"
        image.write_bytes(cut.data)
        levels.append(brightness(programs, image))
    steps = [b - a for a, b in itertools.pairwise(levels)]
    assert all(step > 30 for step in steps), levels


# 105: refused captions give their state one time, and moments without text.


@pytest.mark.parametrize(
    "args", [("--at", "8:50", "--at", "3:54"), ("--by", "chapters")]
)
def test_refused_captions_give_the_state_with_full_size_frames(
    capsys, fake, cutter, clock, args
):
    fake.captions[LESSON] = b""
    code, out = run(capsys, "frames", LESSON, *args, "--full-size")
    assert code == 0
    assert out["captions"] == (
        "en (automatic), not read (frames sends no caption request; run the "
        "`transcript` hint to read the track)"
    )
    assert out["moments"]
    assert all(set(row) == {"time", "chapter"} for row in out["moments"])
    assert any("youtube-axi transcript" in hint for hint in out.get("help", []))
    assert fake.caption_requests == 0
