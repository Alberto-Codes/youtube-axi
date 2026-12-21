"""`frames`, its domain rules and its frame cutter, on the fixtures.

A fake frame cutter records each call. One test runs the real frame cutter on
the recorded storyboard fragment, and skips when the program is absent.
"""

import dataclasses
import json
import re
import shutil
import struct

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.frames import FfmpegCutter
from youtube_axi.adapters.programs import LocalPrograms
from youtube_axi.domain import auto, strip
from youtube_axi.domain import frames as rules
from youtube_axi.domain.captions import Paragraph
from youtube_axi.ports import CutError, CutImage, DownloadError, ProgramRun

LESSON = "Chapters001"  # 9 chapters, sb0 160x90, 5x5 frames, 6 fragments
SONG = "ManualCap01"  # no chapters, sb0 320x180, 3x3 frames, 12 fragments
TINY = "SmallVid001"  # sb0 48x27, no captions
CUTTER_HINT = "Run `youtube-axi doctor --offline` to examine the frame cutter"
FLAGS = [
    "--by",
    "--max",
    "--sheet",
    "--no-sheet",
    "--at",
    "--window",
    "--full-size",
    "--help",
]
LESSON_TIMES = ["0:05", "0:41", "1:50", "3:54", "5:10", "6:07", "7:36", "8:50", "10:42"]


class FakeCutter:
    """The ``FrameCutter`` port: a JPEG-like text that names each tile."""

    def __init__(self, labelled=True, fails=False):
        """Keep the label state and whether each call fails."""
        self.labelled = labelled
        self.fails = fails
        self.calls = []

    def sheet(self, images, tiles, columns):
        self.calls.append((len(images), list(tiles), columns))
        if self.fails:
            raise CutError("the frame cutter did not make the image")
        data = json.dumps([tile.label for tile in tiles]).encode()
        return CutImage(data, self.labelled)


@pytest.fixture
def cutter(monkeypatch):
    fake = FakeCutter()
    monkeypatch.setattr(cli, "make_cutter", lambda: fake)
    return fake


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def full_hint(video_id, time):
    return (
        "If you must read text on the screen, run "
        f"`youtube-axi frames {video_id} --at {time} --full-size` to cut "
        f"1 frame of 1280x720 at {time} from the video stream, about 500000 bytes"
    )


def full_auto_hint(video_id, count=4, source="at equal intervals", size="1280x720"):
    return (
        f"If you can read images, run `youtube-axi frames {video_id} --full-size` "
        f"to see {count} full-size frames of {size} {source}, cut from the video "
        f"stream, about {count * 500000} bytes"
    )


def shown_source(size, seconds):
    """The ``source`` line of an output with storyboard frames."""
    return (
        f"storyboard {size} and 1 frame per {seconds} s; "
        f"each frame shows a moment in the {seconds} s after its label"
    )


def without_stream(variant):
    variant["formats"] = [f for f in variant["formats"] if f.get("ext") == "mhtml"]
    return variant


def storyboard_urls(fake):
    return [url for kind, url in fake.calls if kind == "fetch" and "/sb/" in url]


def test_chapters_make_one_sheet_with_the_moments(capsys, fake, cutter, cache_home):
    run(capsys, "transcript", LESSON)  # frames shows the text of a cached track
    code, out = run(capsys, "frames", LESSON, "--by", "chapters")
    assert code == 0
    assert out["frames"] == "9 from chapters (the video has 9 chapters)"
    assert out["source"] == shown_source("160x90", "4.9")
    seconds = (5, 41, 110, 234, 310, 367, 456, 530, 642)
    digest = rules.moments_digest(seconds)
    path = cache_home / LESSON / f"sheet-chapters-max12-sb0-{digest}-1.jpg"
    assert out["files"] == [
        {"path": str(path), "covers": "0:05-10:42", "bytes": path.stat().st_size}
    ]
    assert path.is_absolute()
    assert [row["time"] for row in out["moments"]] == LESSON_TIMES
    assert [row["chapter"] for row in out["moments"]] == list(range(1, 10))
    assert out["moments"][0]["text"].startswith(
        "mark the dough length on the slate before the next fold"
    )
    assert len(out["moments"][0]["text"]) <= rules.TEXT_LIMIT + 1
    assert out["help"][0] == (
        f"Run `youtube-axi frames {LESSON} --by interval --max 20` "
        "to see 20 frames at equal intervals"
    )
    (count, tiles, columns) = cutter.calls[0]
    assert (count, columns, len(cutter.calls)) == (6, 4, 1)
    assert [t.label for t in tiles] == LESSON_TIMES
    # 0:05 is frame 1 of fragment 0: column 1, row 0.
    assert (tiles[0].image, tiles[0].x, tiles[0].y) == (0, 160, 0)
    fragments = [
        f["url"]
        for f in next(f for f in info(LESSON)["formats"] if f["format_id"] == "sb0")[
            "fragments"
        ]
    ]
    assert storyboard_urls(fake) == fragments


def test_a_second_call_makes_no_request_and_cuts_nothing(
    capsys, fake, cutter, cache_home
):
    first = run(capsys, "frames", LESSON, "--by", "chapters")
    requests = fake.requests
    second = run(capsys, "frames", LESSON, "--by", "chapters")
    assert first == second
    assert fake.requests == requests
    assert len(cutter.calls) == 1
    names = sorted(p.name for p in (cache_home / LESSON).iterdir())
    assert "storyboard.sb0.0.webp" in names
    assert "storyboard.sb0.5.webp" in names


def test_a_cached_sheet_of_another_selection_is_not_used(
    capsys, fake, cutter, cache_home
):
    # The same method and --max with other moments, for example after a new
    # selection rule or new metadata: the old sheet does not show them.
    _, first = run(capsys, "frames", LESSON, "--by", "chapters")
    variant = info(LESSON)
    variant["chapters"] = variant["chapters"][:4]
    fake.infos[LESSON] = variant
    (cache_home / LESSON / "info.json").write_text(json.dumps(variant))
    _, second = run(capsys, "frames", LESSON, "--by", "chapters")
    assert second["frames"] == "4 from chapters (the video has 4 chapters)"
    assert len(cutter.calls) == 2
    assert second["files"][0]["path"] != first["files"][0]["path"]
    assert [t.label for t in cutter.calls[1][1]] == LESSON_TIMES[:4]
    # The same selection again uses its own sheet, without a cut.
    assert run(capsys, "frames", LESSON, "--by", "chapters")[1] == second
    assert len(cutter.calls) == 2


def test_interval_gives_equal_intervals(capsys, fake, cutter, cache_home):
    run(capsys, "transcript", SONG)  # frames shows the text of a cached track
    code, out = run(capsys, "frames", SONG, "--by", "interval")
    assert code == 0
    assert out["frames"] == "12 from interval (1 frame per 17.8 s)"
    assert out["source"] == shown_source("320x180", "2")
    assert re.search(
        r"/sheet-interval-max12-sb0-[0-9a-f]{8}-1\.jpg$", out["files"][0]["path"]
    )
    assert [row["chapter"] for row in out["moments"]] == ["-"] * 12
    assert out["moments"][0]["time"] == "0:08"
    assert out["moments"][1]["text"].startswith("♪")
    assert out["help"] == [
        (
            f"Run `youtube-axi frames {SONG} --by scenes` to see the moments "
            "where the picture changes"
        ),
        (
            f"Run `youtube-axi transcript {SONG} --from 0:08 --to 3:24` "
            "to read the text between the first and the last frame"
        ),
        (
            f"If you can read images, run `youtube-axi frames {SONG} --at 0:08` "
            "to see 10 frames of 320x180 near 0:08 on 1 contact sheet, "
            "about 110000 bytes"
        ),
        full_hint(SONG, "0:08"),
    ]


def test_more_than_20_frames_make_several_sheets(capsys, cutter):
    code, out = run(capsys, "frames", SONG, "--by", "interval", "--max", "25")
    assert code == 0
    digest = rules.moments_digest(
        tuple(
            int(row["time"].split(":")[0]) * 60 + int(row["time"].split(":")[1])
            for row in out["moments"]
        )
    )
    assert [f["path"].rsplit("/", 1)[1] for f in out["files"]] == [
        f"sheet-interval-max25-sb0-{digest}-1.jpg",
        f"sheet-interval-max25-sb0-{digest}-2.jpg",
    ]
    assert [len(tiles) for _, tiles, _ in cutter.calls] == [20, 5]


def test_no_sheet_writes_one_file_for_each_frame(capsys, cutter):
    code, out = run(
        capsys, "frames", LESSON, "--by", "chapters", "--max", "3", "--no-sheet"
    )
    assert code == 0
    assert (
        out["frames"] == "3 from chapters (the video has 9 chapters, 3 at equal steps)"
    )
    names = [f["path"].rsplit("/", 1)[1] for f in out["files"]]
    assert names == [
        "frame-chapters-max3-sb0-5s.jpg",
        "frame-chapters-max3-sb0-310s.jpg",
        "frame-chapters-max3-sb0-642s.jpg",
    ]
    assert [f["covers"] for f in out["files"]] == ["0:05", "5:10", "10:42"]
    assert [columns for _, _, columns in cutter.calls] == [1, 1, 1]


def test_interval_with_chapters_hints_the_chapters(capsys, cutter):
    _, out = run(capsys, "frames", LESSON, "--by", "interval", "--max", "2")
    assert out["frames"] == "2 from interval (1 frame per 341 s)"
    assert out["help"][1] == (
        f"Run `youtube-axi frames {LESSON} --by chapters` to see one frame "
        "for each chapter"
    )


def test_chapters_of_a_video_without_chapters_is_an_empty_state(capsys, cutter):
    code, out = run(capsys, "frames", SONG, "--by", "chapters")
    assert code == 0
    assert out == {
        "frames": "0 from chapters (the creator added no chapters)",
        "source": "storyboard 320x180 and 1 frame per 2 s",
        "help": [
            (
                f"Run `youtube-axi frames {SONG} --by heatmap` to see frames at "
                "the moments that viewers watch again"
            )
        ],
    }
    assert cutter.calls == []


def test_a_storyboard_of_48x27_is_too_small(capsys, fake, cutter, cache_home):
    code, out = run(capsys, "frames", TINY)
    assert code == 0
    assert out == {
        "frames": "0 (the storyboard frames are 48x27, too small to show a layout)",
        "source": "storyboard 48x27 and 1 frame per 0.05 s",
        "help": [
            (
                f"Run `youtube-axi video {TINY}` to see the metadata and the "
                "signals of the video"
            ),
            full_auto_hint(TINY),
        ],
    }
    assert storyboard_urls(fake) == []
    assert sorted(p.name for p in (cache_home / TINY).iterdir()) == ["info.json"]


def test_a_video_without_a_storyboard_is_an_empty_state(capsys, fake, cutter):
    variant = info(LESSON)
    variant["formats"] = [f for f in variant["formats"] if f.get("ext") != "mhtml"]
    fake.infos[LESSON] = variant
    code, out = run(capsys, "frames", LESSON)
    assert code == 0
    assert out["frames"] == "0 (YouTube made no seek-bar images for this video)"
    assert "source" not in out
    assert cutter.calls == []


def test_without_labels_the_file_is_plain_and_the_output_says_so(
    capsys, monkeypatch, cache_home
):
    plain = FakeCutter(labelled=False)
    monkeypatch.setattr(cli, "make_cutter", lambda: plain)
    _, out = run(capsys, "frames", SONG, "--by", "interval", "--max", "2")
    assert re.search(
        r"/sheet-interval-max2-sb0-[0-9a-f]{8}-1-plain\.jpg$", out["files"][0]["path"]
    )
    assert out["note"] == (
        "the frames have no time labels; the moments table gives their times in order"
    )
    assert out["help"][-1] == CUTTER_HINT
    again = run(capsys, "frames", SONG, "--by", "interval", "--max", "2")[1]
    assert again == out
    assert len(plain.calls) == 1


def test_a_failed_cut_is_an_error(capsys, monkeypatch):
    monkeypatch.setattr(cli, "make_cutter", lambda: FakeCutter(fails=True))
    code, out = run(capsys, "frames", SONG)
    assert (code, out) == (
        1,
        {"error": "cannot make the image files", "help": [CUTTER_HINT]},
    )


def test_a_failed_fragment_request_is_a_downloader_failure(
    capsys, monkeypatch, fake, cutter
):
    fetch = fake.fetch

    def refuse_storyboards(url):
        if "/sb/" in url:
            raise DownloadError("network failure: no route to host")
        return fetch(url)

    monkeypatch.setattr(fake, "fetch", refuse_storyboards)
    code, out = run(capsys, "frames", SONG)
    assert code == 1
    assert out["error"] == "cannot reach YouTube"
    assert cutter.calls == []


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (
            ["--by", "replays"],
            "--by needs one of: auto, heatmap, comments, chapters, scenes, interval",
        ),
        (["--max", "0"], "--max needs a whole number from 1 to 100"),
        (["--max", "101"], "--max needs a whole number from 1 to 100"),
        (["--sheet", "--no-sheet"], "use --sheet or --no-sheet, not both"),
        (["--at", "1:00", "--by", "interval"], "use --at or --by, not both"),
        (["--window", "5"], "--window needs --at"),
        (["--at", "4.5"], "invalid --at '4.5': use seconds, m:ss or h:mm:ss"),
        (
            ["--at", "1:00", "--window", "0"],
            "--window needs a whole number from 1 to 60",
        ),
        (
            ["--at", "1:00", "--window", "61"],
            "--window needs a whole number from 1 to 60",
        ),
        (["--at", "1:00", "--max", "0"], "--max needs a whole number from 1 to 100"),
    ],
)
def test_invalid_flags_are_usage_errors(capsys, fake, cutter, args, message):
    code, out = run(capsys, "frames", LESSON, *args)
    assert (code, out["error"]) == (2, message)
    assert out["flags"] == FLAGS
    assert fake.calls == []


def test_the_rules_of_the_moments():
    assert rules._spread(9, 3) == [0, 4, 8]
    assert rules._spread(9, 1) == [0]
    assert rules._spread(2, 12) == [0, 1]
    short = {"duration": 20, "chapters": [{"start_time": 0, "end_time": 6}]}
    assert rules._chapter_moments(short, 12) == [3]
    board = rules.storyboard(info(LESSON))
    assert board is not None
    assert board.frames == 138
    assert rules.locate(board, 10_000) == (5, 2 * 160, 2 * 90)
    assert rules.chapter_at({"chapters": []}, 5) == "-"


def test_the_text_of_a_moment():
    items = [Paragraph(0, "a " * 100), Paragraph(30, "late")]
    assert rules.text_at([], 5) == "-"
    assert rules.text_at(items, 31) == "late"
    cut = rules.text_at(items, 0)
    assert cut.endswith(" ...")
    assert len(cut) <= rules.TEXT_LIMIT + 1
    assert rules.text_at([Paragraph(0, "x" * 200)], 0) == "x" * 117 + " ..."


def test_the_image_hint_needs_a_usable_storyboard():
    # 48x27 is too small: the hint is the full-size hint of auto.
    assert auto.image_hint(info(TINY), TINY, None) == full_auto_hint(TINY)
    no_stream = without_stream(info(TINY))
    assert auto.image_hint(no_stream, TINY, None) is None
    no_chapters = info(SONG)
    assert "on 1 contact sheet" in (auto.image_hint(no_chapters, SONG, None) or "")
    one_frame = info(TINY)
    one_frame["formats"][0]["width"] = 400
    hint = auto.image_hint(one_frame, TINY, None) or ""
    assert "12 frames of 400x27 where the picture changes" in hint
    many = info(LESSON)
    many["duration"] = 0
    many["heatmap"] = []
    many["chapters"] = [
        {"start_time": i * 10, "end_time": i * 10 + 10} for i in range(30)
    ]
    assert "12 frames of 160x90 from the chapters" in (
        auto.image_hint(many, LESSON, None) or ""
    )


class ScriptedPrograms:
    """The ``Programs`` port: a list of exit codes; code 0 writes the output."""

    def __init__(self, codes):
        """Keep the exit code of each run, in order; None is an absent program."""
        self.codes = list(codes)
        self.calls = []

    def run(self, argv, timeout):
        self.calls.append(list(argv))
        code = self.codes.pop(0)
        if code is None:
            return None
        if code == 0:
            with open(argv[-1], "wb") as target:
                target.write(b"jpeg")
        return ProgramRun(code)


def tile(n=0):
    return rules.Tile(0, n * 160, 0, 160, 90, "0:05")


def test_the_cutter_writes_without_labels_when_labels_fail():
    programs = ScriptedPrograms([1, 0])
    cut = FfmpegCutter(programs).sheet([b"webp"], [tile(), tile(1)], 2)
    assert cut == CutImage(b"jpeg", False)
    labelled, plain = (" ".join(argv) for argv in programs.calls)
    assert "drawtext=text='0\\:05'" in labelled
    assert "drawtext" not in plain
    assert "tile=2x1" in plain


def test_the_cutter_reports_an_absent_program_and_a_failure():
    with pytest.raises(CutError, match="absent"):
        FfmpegCutter(ScriptedPrograms([None])).sheet([b"webp"], [tile()], 1)
    with pytest.raises(CutError, match="did not make"):
        FfmpegCutter(ScriptedPrograms([1, 1])).sheet([b"webp"], [tile()], 1)


def jpeg_size(data):
    # Read the width and the height from the first SOF marker of a JPEG file.
    index = 2
    while index < len(data):
        marker, length = (
            data[index + 1],
            struct.unpack(">H", data[index + 2 : index + 4])[0],
        )
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[index + 5 : index + 9])
            return width, height
        index += 2 + length
    raise AssertionError("no SOF marker")


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="the frame cutter is absent")
def test_the_real_cutter_makes_a_labelled_sheet_of_12_frames():
    fragment = (FIXTURES / LESSON / "storyboard.sb0.0.webp").read_bytes()
    tiles = [
        rules.Tile(0, (n % 5) * 160, (n // 5) * 90, 160, 90, f"0:{n * 5:02d}")
        for n in range(12)
    ]
    cut = FfmpegCutter(LocalPrograms()).sheet([fragment], tiles, 4)
    assert cut.labelled
    assert cut.data[:2] == b"\xff\xd8"
    width, height = jpeg_size(cut.data)
    assert (width, height) == (4 * 160 + 3 * 2, 3 * 90 + 2 * 2)
    assert ((width + 2) // 162) * ((height + 2) // 92) == 12


@pytest.mark.parametrize(
    ("count", "width", "height", "measured"),
    [
        # Sheets of few frames: video, video and find.
        (4, 320, 180, 48346),
        (9, 320, 180, 90143),
        (3, 320, 180, 34826),
        # Chapters001 at 160x90, of the earlier table.
        (12, 160, 90, 61840),
        (20, 160, 90, 92193),
    ],
)
def test_the_estimate_of_the_reported_sheets_is_in_the_tolerance(
    count, width, height, measured
):
    estimate = rules.sheet_bytes(count, width, height)
    assert LOW * estimate <= measured <= HIGH * estimate
    assert len(str(estimate).rstrip("0")) <= 2


def test_each_sheet_has_a_fixed_cost():
    # 2000 for each sheet, 2600 + 0.14 for each pixel for each frame.
    assert rules.sheet_bytes(1, 160, 90) == 6600
    assert rules.sheet_bytes(12, 320, 180) == 130000
    # Two sheets: 4000 + 21 x 4616 = 100936.
    assert rules.sheet_bytes(21, 160, 90) == 100000
    assert rules.sheet_bytes(4, 101, 180) == 23000


# The real size of a sheet is from LOW to HIGH times the estimate (commands.md).
LOW, HIGH = 0.4, 1.25
SHEET_FIXTURES = [LESSON, SONG, "Chapters003", "ManualCap02", "VertShort01"]


def fixture_sheet(video_id, count):
    # The middle frames of `count` equal parts of the recorded first fragment.
    board = rules.storyboard(info(video_id))
    assert board is not None
    fragment = (FIXTURES / video_id / "storyboard.sb0.0.webp").read_bytes()
    cells = min(board.columns * board.rows, board.frames)
    step = cells / count
    tiles = []
    for n in range(count):
        cell = int((n + 0.5) * step)
        row, column = divmod(cell, board.columns)
        tiles.append(
            rules.Tile(
                0,
                column * board.width,
                row * board.height,
                board.width,
                board.height,
                f"0:{cell:02d}",
            )
        )
    cut = FfmpegCutter(LocalPrograms()).sheet(
        [fragment], tiles, rules.sheet_columns(count)
    )
    return board, cut


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="the frame cutter is absent")
@pytest.mark.parametrize("video_id", SHEET_FIXTURES)
def test_the_estimate_is_in_the_tolerance_for_each_fixture_sheet(video_id):
    # A full sheet, and the sheets of few frames, which cost more for each frame.
    for count in (1, 4, 12, rules.SHEET_LIMIT):
        board, cut = fixture_sheet(video_id, count)
        assert cut.labelled
        estimate = rules.sheet_bytes(count, board.width, board.height)
        ratio = len(cut.data) / estimate
        assert LOW <= ratio <= HIGH, (video_id, count, len(cut.data), estimate)


def test_a_small_estimate_keeps_its_digits():
    assert rules.sheet_bytes(0, 160, 90) == 0


AT_154 = [144, 149, 154, 159, 164]  # the strip of 2:34
AT_310 = [297, 302, 307, 312, 317]  # the strip of 5:10


def strip_name(at, moments, window=10, limit=12, number=1):
    digest = rules.moments_digest(tuple(moments))
    return f"sheet-at{at}-window{window}-max{limit}-sb0-{digest}-{number}.jpg"


def test_one_time_gives_a_strip_of_the_frames_near_it(capsys, cutter, cache_home):
    code, out = run(capsys, "frames", LESSON, "--at", "2:34")
    assert code == 0
    assert out["frames"] == "5 at 2:34 (10 s before and after each time)"
    assert out["source"] == shown_source("160x90", "4.9")
    path = cache_home / LESSON / strip_name(154, AT_154)
    assert out["files"] == [
        {"path": str(path), "covers": "2:24-2:44", "bytes": path.stat().st_size}
    ]
    times = ["2:24", "2:29", "2:34", "2:39", "2:44"]
    assert [row["time"] for row in out["moments"]] == times
    assert [row["chapter"] for row in out["moments"]] == [3] * 5
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 2:24 --to 2:49` "
            "to read the text of the strip"
        ),
        full_hint(LESSON, "2:34"),
    ]
    ((_, tiles, columns),) = cutter.calls
    assert [t.label for t in tiles] == times
    assert columns == 4
    # The frames 29 to 33 of fragment 1 (25 frames each): row 0 and row 1.
    assert [(t.x, t.y) for t in tiles] == [
        (4 * 160, 0),
        (0, 90),
        (160, 90),
        (2 * 160, 90),
        (3 * 160, 90),
    ]


def test_the_strip_size_follows_the_storyboard_interval(capsys, cutter):
    _, out = run(capsys, "frames", SONG, "--at", "1:00")
    assert out["frames"] == "11 at 1:00 (10 s before and after each time)"
    assert out["source"] == shown_source("320x180", "2")
    board = rules.storyboard(info(LESSON))
    assert board is not None
    slow = dataclasses.replace(board, fps=1 / 9.9)
    assert len(strip.strip_moments(slow, 300, 10, 12).moments) == 3


def test_two_times_give_two_strips(capsys, cutter):
    code, out = run(
        capsys, "frames", LESSON, "--at", "2:34", "--at=5:10", "--at", "154"
    )
    assert code == 0
    assert out["frames"] == (
        "5 at 2:34 and 5 at 5:10 (10 s before and after each time)"
    )
    names = [f["path"].rsplit("/", 1)[1] for f in out["files"]]
    assert names == [strip_name(154, AT_154), strip_name(310, AT_310)]
    assert [f["covers"] for f in out["files"]] == ["2:24-2:44", "4:57-5:17"]
    assert len(out["moments"]) == 10
    assert len(cutter.calls) == 2


def test_a_window_that_passes_the_start_or_the_end(capsys, cutter):
    _, start = run(capsys, "frames", LESSON, "--at", "0:03")
    assert start["frames"] == (
        "3 at 0:03 (10 s before and after each time; "
        "the start of the video cuts 0:03 to 0:00-0:10)"
    )
    assert start["files"][0]["covers"] == "0:00-0:10"
    _, end = run(capsys, "frames", LESSON, "--at", "11:20")
    # The last frame starts at 11:17.1: the window of 11:20 ends at 11:18.
    assert end["frames"] == (
        "3 at 11:20 (10 s before and after each time; "
        "the end of the video cuts 11:20 to 11:08-11:18)"
    )
    assert end["files"][0]["covers"] == "11:08-11:18"
    assert end["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 11:08` "
            "to read the text of the strip"
        ),
        full_hint(LESSON, "11:20"),
    ]


def test_max_keeps_the_frames_nearest_the_time(capsys, cutter):
    _, out = run(capsys, "frames", SONG, "--at", "1:00", "--window", "30", "--max", "4")
    assert out["frames"] == "4 of 31 at 1:00 (30 s before and after each time)"
    assert out["files"][0]["path"].endswith(
        "/" + strip_name(60, [58, 60, 62, 64], 30, 4)
    )
    # The starts are 0:57.2, 0:59.2, 1:01.1 and 1:03.1: 0:55.2 is farther from
    # 1:00 than 1:03.1.
    assert [row["time"] for row in out["moments"]] == ["0:58", "1:00", "1:02", "1:04"]
    _, two = run(capsys, "frames", SONG, "--at", "1:00", "--max", "2")
    assert [row["time"] for row in two["moments"]] == ["1:00", "1:02"]


def test_max_keeps_the_frame_of_the_time_and_then_the_nearest_starts():
    def strip_of(at, limit, window=10):
        board = rules.Storyboard("sb0", 320, 180, 3, 3, 1 / 9.9, (("u", 297),))
        return strip.strip_moments(board, at, window, limit)

    # The frames start at 0:49.5, 0:59.4 and 1:09.3: 1:09.3 is nearer to 1:00.
    assert strip_of(60, 2).moments == (60, 70)
    assert strip_of(60, 3).moments == (50, 60, 70)
    # 1:09 is in the frame of 0:59.4, although the next frame starts nearer.
    assert strip_of(69, 1).moments == (60,)
    assert strip_of(60, 2).summary == "2 of 3 at 1:00"
    assert strip_of(60, 2).cut is None


def test_the_line_gives_the_real_range_of_a_cut_window():
    board = rules.Storyboard("sb0", 320, 180, 3, 3, 0.5, (("u", 20),))
    both = strip.strip_moments(board, 10, 30, 12)
    assert both.edges == ("start", "end")
    assert strip.strips_line([both], 30) == (
        "9 at 0:10 (30 s before and after each time; "
        "the start and the end of the video cut 0:10 to 0:00-0:16)"
    )
    middle = strip.strip_moments(board, 10, 2, 12)
    assert strip.strips_line([middle, both], 2) == (
        "3 at 0:10 and 9 at 0:10 (2 s before and after each time; "
        "the start and the end of the video cut 0:10 to 0:00-0:16)"
    )


def test_no_sheet_gives_one_file_for_each_frame_of_the_strip(capsys, cutter):
    _, out = run(capsys, "frames", LESSON, "--at", "2:34", "--max", "2", "--no-sheet")
    names = [f["path"].rsplit("/", 1)[1] for f in out["files"]]
    assert names == [
        "frame-at154-window10-max2-sb0-154s.jpg",
        "frame-at154-window10-max2-sb0-159s.jpg",
    ]


def test_a_time_at_or_after_the_end_is_a_usage_error(capsys, cutter):
    code, out = run(capsys, "frames", LESSON, "--at", "11:22")
    assert (code, out["error"]) == (
        2,
        "--at 11:22 is not before the end of the video (11:22)",
    )
    assert out["flags"] == FLAGS
    assert cutter.calls == []


def test_a_strip_without_a_storyboard_is_an_empty_state(capsys, fake, cutter):
    variant = info(LESSON)
    variant["formats"] = [f for f in variant["formats"] if f.get("ext") != "mhtml"]
    fake.infos[LESSON] = variant
    code, out = run(capsys, "frames", LESSON, "--at", "2:34")
    assert code == 0
    assert out == {
        "frames": "0 (YouTube made no seek-bar images for this video)",
        "help": [
            (
                f"Run `youtube-axi video {LESSON}` to see the metadata and the "
                "signals of the video"
            ),
            full_hint(LESSON, "2:34"),
        ],
    }
    assert cutter.calls == []
    _, small = run(capsys, "frames", TINY, "--at", "0:01")
    assert small["frames"] == (
        "0 (the storyboard frames are 48x27, too small to show a layout)"
    )
    assert small["help"][-1] == full_hint(TINY, "0:01")


def test_a_strip_without_captions_or_labels(capsys, monkeypatch, fake):
    plain = FakeCutter(labelled=False)
    monkeypatch.setattr(cli, "make_cutter", lambda: plain)
    variant = without_stream(info(SONG))
    variant["subtitles"], variant["automatic_captions"] = {}, {}
    fake.infos[SONG] = variant
    _, out = run(capsys, "frames", SONG, "--at", "1:00", "--max", "1")
    assert out["frames"] == "1 of 11 at 1:00 (10 s before and after each time)"
    # 105: a video without a caption track gives the state, not `-`.
    assert out["captions"] == "0 tracks (the video has no captions)"
    assert out["moments"] == [{"time": "1:00", "chapter": "-"}]
    assert out["files"][0]["path"].endswith("-1-plain.jpg")
    assert out["help"] == [CUTTER_HINT]


def test_the_strip_hint_needs_a_usable_storyboard():
    assert strip.strip_hint(None, LESSON, 5) is None
    assert strip.strip_hint(rules.storyboard(info(TINY)), TINY, 1) is None


def test_a_strip_without_captions_has_no_help(capsys, fake, cutter):
    variant = without_stream(info(SONG))
    variant["subtitles"], variant["automatic_captions"] = {}, {}
    fake.infos[SONG] = variant
    _, out = run(capsys, "frames", SONG, "--at", "1:00")
    assert out["frames"] == "11 at 1:00 (10 s before and after each time)"
    assert "help" not in out
    assert "note" not in out


# 105: captions that the command did not read give their state one time, and
# the moments have no text column; `-` stays the text of a moment without
# speech in a track that the command read. 107: frames sends no caption
# request, so a track that is not in the cache is "not read", with the
# transcript hints that read it.

NOT_READ = (
    "en (automatic), not read (frames sends no caption request; run the "
    "`transcript` hint to read the track)"
)


class GreyCutter(FakeCutter):
    """A cutter that also makes flat grey copies, for ``--by scenes``."""

    def grey(self, images, sizes):
        return [bytes(width * height) for width, height in sizes]


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("--by", "heatmap"),
        ("--by", "comments"),
        ("--by", "chapters"),
        ("--by", "scenes"),
        ("--by", "interval"),
        ("--at", "2:34"),
        ("--at", "0:03", "--at", "8:50", "--no-sheet"),
    ],
)
def test_unread_captions_give_the_state_and_moments_without_text(
    capsys, fake, monkeypatch, args
):
    monkeypatch.setattr(cli, "make_cutter", GreyCutter)
    fake.captions[LESSON] = b""
    cli.run(["transcript", LESSON])  # refused: the empty response is not kept
    capsys.readouterr()
    cli.run(["frames", LESSON, *args])
    raw = capsys.readouterr().out
    out = decode(raw)
    assert out["captions"] == NOT_READ
    assert raw.count("captions:") == 1
    assert re.search(r"^moments\[\d+\]\{time,chapter\}:$", raw, re.MULTILINE)
    assert out["moments"]
    assert all(set(row) == {"time", "chapter"} for row in out["moments"])
    assert fake.caption_requests == 1, "only transcript requested the track"
    keys = list(out)
    assert keys.index("files") < keys.index("captions") < keys.index("moments")


@pytest.mark.parametrize("args", [(), ("--by", "chapters"), ("--at", "2:34")])
def test_read_captions_give_no_state_and_keep_the_text(capsys, cutter, args):
    run(capsys, "transcript", LESSON)
    code, out = run(capsys, "frames", LESSON, *args)
    assert code == 0
    assert "captions" not in out
    assert all(set(row) == {"time", "chapter", "text"} for row in out["moments"])
    assert all(row["text"] != "-" for row in out["moments"])
    assert any("youtube-axi transcript" in hint for hint in out["help"])


def test_a_cold_frames_names_the_unread_track_and_keeps_the_transcript_hint(
    capsys, fake, cutter
):
    code, out = run(capsys, "frames", LESSON, "--by", "chapters")
    assert code == 0
    assert out["captions"] == NOT_READ
    assert [set(row) for row in out["moments"]] == [{"time", "chapter"}] * 9
    assert (
        f"Run `youtube-axi transcript {LESSON} --chapter 1` to read the text of a "
        "chapter"
    ) in out["help"]
    assert fake.caption_requests == 0
    run(capsys, "transcript", LESSON)
    _, out = run(capsys, "frames", LESSON, "--by", "chapters")
    assert "captions" not in out
    assert all(row["text"] != "-" for row in out["moments"])
