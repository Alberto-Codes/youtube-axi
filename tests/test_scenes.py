"""`frames --by scenes`: the selection rules, the empty states and the cutter.

A fake frame cutter gives grey copies with known changes, so that the tests
know each score. One test makes a small video with cuts at known times with
the real frame cutter, packs its frames like a storyboard fragment, and
skips when the program is absent.
"""

import json
import re
import shutil

import pytest
from fake_downloader import FIXTURES, FakeDownloader
from test_frames import shown_source
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.cache import FileCache, FileRecord
from youtube_axi.adapters.clock import SystemClock
from youtube_axi.adapters.frames import FfmpegCutter
from youtube_axi.adapters.programs import LocalPrograms
from youtube_axi.application.frames import FramePorts, select
from youtube_axi.domain import scenes
from youtube_axi.domain.frames import Storyboard, moments_digest, storyboard
from youtube_axi.ports import CutError, CutFrame, CutImage, ProgramRun

LESSON = "Chapters001"  # 9 chapters, sb0 160x90, 5x5 frames, 6 fragments
SONG = "ManualCap01"  # no chapters, sb0 320x180, 3x3 frames
TINY = "SmallVid001"  # sb0 48x27
CUTTER_HINT = "Run `youtube-axi doctor --offline` to examine the frame cutter"


def lesson_level(index):
    # Presenter (50), insert (200), presenter, slide (120), presenter.
    if 20 <= index < 40:
        return 200
    if 60 <= index < 100:
        return 120
    return 50


class FakeCutter:
    """The ``FrameCutter`` port: grey copies from a level for each frame."""

    def __init__(self, level=lesson_level, fails=False):
        """Keep the level of each frame number and whether ``grey`` fails."""
        self.level = level
        self.fails = fails
        self.greys = []
        self.sheets = []
        self.frames = []
        self.board = None

    def sheet(self, images, tiles, columns):
        self.sheets.append([tile.label for tile in tiles])
        return CutImage(json.dumps(self.sheets[-1]).encode(), True)

    def grey(self, images, sizes):
        self.greys.append((len(images), list(sizes)))
        if self.fails:
            raise CutError("the frame cutter did not make the image")
        return grey_copies(self.board, sizes, self.level)

    def frame(self, url, seconds):
        self.frames.append(seconds)
        return CutFrame(f"jpeg {seconds}".encode(), 1000)


def grey_copies(board, sizes, level):
    # Each thumbnail of the grid has the level of its frame number.
    width, height = scenes.thumb_size(board)
    copies, first = [], 0
    for count, (grid_width, grid_height) in zip(
        scenes.fragment_frames(board), sizes, strict=True
    ):
        data = bytearray(grid_width * grid_height)
        for cell in range(count):
            row, column = divmod(cell, board.columns)
            for y in range(height):
                start = (row * height + y) * grid_width + column * width
                data[start : start + width] = bytes([level(first + cell)]) * width
        copies.append(bytes(data))
        first += count
    return copies


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def lesson_board():
    found = storyboard(info(LESSON))
    assert found is not None
    return found


@pytest.fixture
def cutter(monkeypatch):
    fake = FakeCutter()
    fake.board = lesson_board()
    monkeypatch.setattr(cli, "make_cutter", lambda: fake)
    return fake


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "googlevideo" not in captured.out
    return code, decode(captured.out)


def board(frames=10, columns=5, fps=0.5):
    rows = 5
    duration = frames / fps
    return Storyboard("sb0", 160, 90, columns, rows, fps, (("u", duration),))


def thumbs(*levels):
    return [bytes([level]) * 4 for level in levels]


def test_a_change_is_a_score_of_03_or_more_the_largest_first():
    found = scenes.changes(thumbs(0, 0, 29, 29, 30, 130, 129, 229))
    # 2: 0.29 is no change; 4: 0.01; 5: 1.0; 7: 1.0; 3: 0.0.
    assert found == [5, 7]
    assert scenes.changes(thumbs(0, 30)) == [1]
    assert scenes.changes(thumbs(0, 255)) == [1]
    assert scenes.score(bytes([0]), bytes([255])) == 1.0


def test_a_change_almost_equal_to_a_kept_change_is_removed():
    levels = thumbs(50, 200, 50, 120, 50, 59, 60)
    found = scenes.changes(levels)
    assert found == [1, 2, 3, 4]
    # 4 (50) equals 2 (50); 6 (60) is 0.1 from 2 and is not a change.
    assert scenes.distinct(levels, found, 10) == [1, 2, 3]
    assert scenes.distinct(levels, found, 2) == [1, 2]


def test_the_longest_gap_gets_its_middle_frame_the_earlier_gap_first():
    assert scenes.fill_gaps([], 10, 3) == [4, 7, 1]
    assert scenes.fill_gaps([5], 10, 3) == [2, 7]
    assert scenes.fill_gaps([0, 9], 10, 4) == [4, 6]
    assert scenes.fill_gaps([0, 1, 2], 3, 12) == []


def test_select_scenes_names_the_changes_and_the_fill():
    sb = board(frames=10)
    levels = thumbs(50, 50, 200, 200, 50, 50, 50, 50, 50, 50)
    filled = scenes.select_scenes(sb, levels, 4)
    assert filled.method == "scenes"
    assert filled.summary == "4 from scenes (2 changes above 0.3 and 2 to fill gaps)"
    # Changes at frames 2 and 4; fills at 7 (gap 4..10), then 0 (gap -1..2).
    assert filled.moments == (0, 4, 8, 14)
    exact = scenes.select_scenes(sb, levels, 2)
    assert exact.summary == "2 from scenes (2 changes above 0.3)"
    cut = scenes.select_scenes(sb, levels, 1)
    assert cut.summary == "1 from scenes (the 1 largest of 2 changes above 0.3)"
    flat = scenes.select_scenes(sb, thumbs(*[9] * 10), 3)
    assert flat.summary == "3 from scenes (0 changes above 0.3 and 3 to fill gaps)"


def test_a_moment_is_the_first_whole_second_of_its_frame():
    lesson = lesson_board()
    assert [scenes.frame_start(lesson, i) for i in (0, 1, 20)] == [0, 5, 99]


def test_the_grids_have_only_the_rows_with_frames():
    lesson = lesson_board()
    assert scenes.thumb_size(lesson) == (32, 18)
    assert scenes.fragment_frames(lesson) == [25] * 5 + [13]
    assert scenes.grid_sizes(lesson) == [(160, 90)] * 5 + [(160, 54)]


def test_thumbnails_need_the_size_of_the_grid():
    sb = board(frames=7)
    copies = grey_copies(sb, scenes.grid_sizes(sb), lambda i: i * 10)
    cut = scenes.thumbnails(sb, copies)
    assert [t[0] for t in cut] == [0, 10, 20, 30, 40, 50, 60]
    assert {len(t) for t in cut} == {32 * 18}
    with pytest.raises(ValueError, match="size of its grid"):
        scenes.thumbnails(sb, [copies[0][:-1]])


def test_scenes_selects_the_changes_and_fills_the_gaps(capsys, cutter, cache_home):
    code, out = run(capsys, "frames", LESSON, "--by", "scenes")
    assert code == 0
    assert out["frames"] == "12 from scenes (3 changes above 0.3 and 9 to fill gaps)"
    assert out["source"] == shown_source("160x90", "4.9")
    name = out["files"][0]["path"].rsplit("/", 1)[1]
    assert re.fullmatch(r"sheet-scenes-max12-sb0-[0-9a-f]{8}-1\.jpg", name)
    assert out["files"][0]["path"] == str(cache_home / LESSON / name)
    times = [row["time"] for row in out["moments"]]
    # The changes at frames 20, 40 and 60; frame 100 returns to frame 40.
    assert {"1:39", "3:18", "4:57"} <= set(times)
    assert "8:15" not in times
    assert times == sorted(times, key=lambda t: [int(p) for p in t.split(":")])
    assert cutter.greys == [(6, [(160, 90)] * 5 + [(160, 54)])]
    assert out["help"][0] == (
        f"Run `youtube-axi frames {LESSON} --by chapters` to see one frame for "
        "each chapter"
    )


def test_more_changes_than_max_keeps_the_largest(capsys, cutter):
    _, out = run(capsys, "frames", LESSON, "--by", "scenes", "--max", "2")
    assert out["frames"] == "2 from scenes (the 2 largest of 4 changes above 0.3)"
    assert [row["time"] for row in out["moments"]] == ["1:39", "3:18"]
    # 1:39 and 3:18 are 99 and 198 seconds.
    digest = moments_digest((99, 198))
    assert out["files"][0]["path"].endswith(f"/sheet-scenes-max2-sb0-{digest}-1.jpg")


def test_a_second_call_makes_no_request(capsys, fake, cutter):
    first = run(capsys, "frames", LESSON, "--by", "scenes", "--max", "2")
    requests = fake.requests
    assert run(capsys, "frames", LESSON, "--by", "scenes", "--max", "2") == first
    assert fake.requests == requests


def test_interval_hints_scenes(capsys, cutter):
    _, out = run(capsys, "frames", SONG, "--by", "interval")
    assert out["help"][0] == (
        f"Run `youtube-axi frames {SONG} --by scenes` to see the moments where "
        "the picture changes"
    )


def test_a_failed_comparison_is_an_error(capsys, monkeypatch):
    monkeypatch.setattr(cli, "make_cutter", lambda: FakeCutter(fails=True))
    code, out = run(capsys, "frames", LESSON, "--by", "scenes")
    assert (code, out) == (
        1,
        {"error": "cannot compare the storyboard frames", "help": [CUTTER_HINT]},
    )


def test_a_small_storyboard_gives_the_storyboard_empty_state(capsys, cutter):
    code, out = run(capsys, "frames", TINY, "--by", "scenes")
    assert code == 0
    assert out["frames"] == (
        "0 (the storyboard frames are 48x27, too small to show a layout)"
    )
    assert out["help"][-1].startswith(
        f"If you can read images, run `youtube-axi frames {TINY} --full-size` "
        "to see 4 full-size frames"
    )
    assert cutter.greys == []


def test_full_size_scenes_without_a_usable_storyboard_hints_interval(capsys, cutter):
    code, out = run(capsys, "frames", TINY, "--by", "scenes", "--full-size")
    assert code == 0
    assert out == {
        "frames": "0 from scenes (the storyboard frames are 48x27, too small to compare)",
        "source": "storyboard 48x27 and 1 frame per 0.05 s",
        "help": [
            (
                f"Run `youtube-axi frames {TINY} --by interval --full-size` to cut "
                "full-size frames at equal intervals"
            )
        ],
    }
    assert cutter.frames == []
    # The hint runs as written.
    hinted = out["help"][0].split("`")[1].split()[1:]
    code, after = run(capsys, *hinted)
    assert code == 0
    assert after["frames"].startswith("4 from interval")
    assert len(after["files"]) == 4


def test_full_size_scenes_without_storyboard_and_stream_hints_video(
    capsys, fake, cutter
):
    variant = info(TINY)
    variant["formats"] = []
    fake.infos[TINY] = variant
    code, out = run(capsys, "frames", TINY, "--by", "scenes", "--full-size")
    assert code == 0
    assert out["frames"].startswith("0 full-size (")
    assert out["help"] == [
        (
            f"Run `youtube-axi video {TINY}` to see the metadata and the signals "
            "of the video"
        )
    ]


def test_full_size_scenes_cuts_the_scene_moments(capsys, cutter, cache_home):
    code, out = run(
        capsys, "frames", LESSON, "--by", "scenes", "--max", "2", "--full-size"
    )
    assert code == 0
    assert out["frames"] == "2 from scenes (the 2 largest of 4 changes above 0.3)"
    assert sorted(cutter.frames) == [99, 198]
    assert [f["covers"] for f in out["files"]] == ["1:39", "3:18"]
    assert out["files"][0]["path"].rsplit("/", 1)[1].startswith("full-scenes-max2-")


def test_scenes_is_in_the_usage_error(capsys):
    code, out = run(capsys, "frames", LESSON, "--by", "replays")
    assert code == 2
    assert out["error"] == (
        "--by needs one of: auto, heatmap, comments, chapters, scenes, interval"
    )


class OneFragment(FakeDownloader):
    """The ``Downloader`` port for one generated fragment."""

    def __init__(self, image):
        """Keep the image that each fetch gives."""
        super().__init__()
        self.image = image
        self.fetches = 0

    def fetch(self, url):
        self.fetches += 1
        return self.image


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="the frame cutter is absent")
def test_the_real_cutter_finds_the_cuts_of_a_generated_video(tmp_path):
    # Black, white at 9 s, black at 19 s, grey at 29 s, black at 39 s, to 50 s.
    programs = LocalPrograms()
    # A storyboard fragment is a WebP or a JPEG file.
    video, grid = tmp_path / "cuts.mkv", tmp_path / "grid.jpg"
    parts = [("black", 9), ("white", 10), ("black", 10), ("gray", 10), ("black", 11)]
    inputs = []
    for color, seconds in parts:
        inputs += ["-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=10:d={seconds}"]
    joined = "".join(f"[{n}:v]" for n in range(len(parts)))
    made = programs.run(
        [
            *("ffmpeg", "-nostdin", "-v", "error", *inputs),
            *("-filter_complex", f"{joined}concat=n={len(parts)}:v=1:a=0"),
            *("-c:v", "ffv1", "-y", str(video)),
        ],
        60,
    )
    assert made is not None and made.code == 0, made
    # The storyboard of the video: 1 frame each 2 s, 160x90, 5x5 in one image.
    packed = programs.run(
        [
            *("ffmpeg", "-nostdin", "-v", "error", "-i", str(video)),
            *("-vf", "fps=0.5,scale=160:90,tile=5x5", "-frames:v", "1"),
            *("-q:v", "2"),
            *("-y", str(grid)),
        ],
        60,
    )
    assert packed is not None and packed.code == 0, packed
    metadata = {
        "duration": 50,
        "formats": [
            {
                "format_id": "sb0",
                "ext": "mhtml",
                "width": 160,
                "height": 90,
                "columns": 5,
                "rows": 5,
                "fps": 0.5,
                "fragments": [{"url": "https://sb.invalid/sb/x/0", "duration": 50}],
            }
        ],
    }
    downloader = OneFragment(grid.read_bytes())
    ports = FramePorts(
        downloader,
        FileCache(tmp_path / "cache"),
        FfmpegCutter(programs),
        SystemClock(),
        FileRecord(tmp_path / "cache"),
    )
    sb = storyboard(metadata)
    # --max 4 keeps 1 place for the gaps: the last part gets 40 s.
    cuts = select("x", metadata, sb, ("scenes", 4), ports)
    assert cuts.moments == (10, 20, 30, 40)
    assert cuts.summary == (
        "4 from scenes (the 3 largest of 4 changes above 0.3 and 1 to fill gaps)"
    )
    filled = select("x", metadata, sb, ("scenes", 6), ports)
    assert filled.summary == "6 from scenes (3 changes above 0.3 and 3 to fill gaps)"
    assert filled.moments == (4, 10, 14, 20, 30, 40)
    assert downloader.fetches == 1


class FailingPrograms:
    """The ``Programs`` port: an absent program, or a run that fails."""

    def __init__(self, run):
        """Keep the result of each run: None for an absent program."""
        self.result = run
        self.calls = []

    def run(self, argv, timeout):
        self.calls.append(list(argv))
        return self.result


def test_the_grey_copies_report_an_absent_program_and_a_failure():
    with pytest.raises(CutError, match="absent"):
        FfmpegCutter(FailingPrograms(None)).grey([b"webp"], [(32, 18)])
    failing = FailingPrograms(ProgramRun(1))
    with pytest.raises(CutError, match="did not make"):
        FfmpegCutter(failing).grey([b"webp", b"webp"], [(32, 18), (32, 18)])
    argv = " ".join(failing.calls[0])
    assert "[1:v]scale=32:18:flags=area,format=gray[g1]" in argv
    assert argv.count("-f rawvideo") == 2
