"""The storyboard size rule: 159x90 and vertical frames show a layout.

The fixtures ManualCap02 (159x90) and VertShort01 (a Short, 101x180) keep
the metadata without stream URLs and the first storyboard fragment.
"""

import json
import re
import shutil

import pytest
from fake_downloader import FIXTURES
from test_frames import FakeCutter, jpeg_size, shown_source
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.frames import FfmpegCutter
from youtube_axi.adapters.programs import LocalPrograms
from youtube_axi.domain import auto
from youtube_axi.domain import frames as rules
from youtube_axi.domain.stream import stream_format

WIDE = "ManualCap02"  # sb0 159x90, heatmap, no chapters, 4:42
SHORT = "VertShort01"  # sb0 101x180, sb1 50x90, sb3 48x27, heatmap, 0:37
TINY = "SmallVid001"  # sb0 48x27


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


def board(video_id):
    found = rules.storyboard(info(video_id))
    assert found is not None
    return found


def test_the_limit_is_on_the_frame_area():
    def sized(width, height):
        return rules.Storyboard("sb0", width, height, 5, 5, 0.5, (("u", 50),))

    assert not sized(159, 90).too_small
    assert not sized(101, 180).too_small
    assert not sized(160, 90).too_small
    assert sized(48, 27).too_small
    assert sized(80, 45).too_small
    assert sized(50, 90).too_small


def test_the_tallest_frames_of_a_short_are_selected():
    short = board(SHORT)
    assert (short.format_id, short.size) == ("sb0", "101x180")
    assert board(WIDE).size == "159x90"


@pytest.mark.parametrize(
    ("video_id", "count", "source", "size"),
    [
        (
            WIDE,
            5,
            shown_source("159x90", "2"),
            (159, 90),
        ),
        (
            SHORT,
            4,
            shown_source("101x180", "0.97"),
            (101, 180),
        ),
    ],
)
def test_frames_gives_a_sheet(capsys, cutter, video_id, count, source, size):
    code, out = run(capsys, "frames", video_id)
    assert code == 0
    assert out["frames"] == (f"{count} from heatmap (auto: the heatmap has 100 points)")
    assert out["source"] == source
    assert len(out["files"]) == 1
    assert re.search(r"-sb0-[0-9a-f]{8}-1\.jpg$", out["files"][0]["path"])
    _, tiles, columns = cutter.calls[0]
    assert {(tile.width, tile.height) for tile in tiles} == {size}
    assert columns == rules.SHEET_COLUMNS


def test_video_hints_the_storyboard_frames_of_a_short(capsys):
    code, out = run(capsys, "video", SHORT)
    assert code == 0
    assert out["help"][-1] == (
        f"If you can read images, run `youtube-axi frames {SHORT} --by auto` to "
        "see 4 frames of 101x180 from the heatmap on 1 contact sheet, "
        "about 23000 bytes"
    )


def test_a_refused_storyboard_hints_the_default_full_size_frames(capsys, cutter):
    code, out = run(capsys, "frames", TINY)
    assert code == 0
    hint = out["help"][-1]
    assert f"`youtube-axi frames {TINY} --full-size`" in hint
    assert "4 full-size frames of 1280x720" in hint
    assert hint.endswith("about 2000000 bytes")


def test_the_full_size_hint_names_the_method_of_auto():
    variant = info(WIDE)
    variant["formats"] = [
        {**f, "width": 48, "height": 27} if f.get("ext") == "mhtml" else f
        for f in variant["formats"]
    ]
    assert auto.image_hint(variant, WIDE, None) == (
        f"If you can read images, run `youtube-axi frames {WIDE} --full-size` to "
        "see 4 full-size frames of 1280x720 from the heatmap, cut from the video "
        "stream, about 2000000 bytes"
    )


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="the frame cutter is absent")
def test_the_real_cutter_makes_a_sheet_of_vertical_frames():
    fragment = (FIXTURES / SHORT / "storyboard.sb0.0.webp").read_bytes()
    tiles = [
        rules.Tile(0, (n % 3) * 101, (n // 3) * 180, 101, 180, f"0:{n:02d}")
        for n in range(9)
    ]
    cut = FfmpegCutter(LocalPrograms()).sheet([fragment], tiles, 4)
    assert cut.labelled
    # 4 columns and 3 rows, with a line of 2 pixels between the frames. A
    # frame of odd width keeps its full width of 101 pixels.
    assert jpeg_size(cut.data) == (4 * 101 + 3 * 2, 3 * 180 + 2 * 2)


def test_the_short_cuts_full_size_frames_of_720_lines_on_the_shorter_side():
    chosen = stream_format(info(SHORT))
    assert chosen is not None
    assert (chosen.format_id, chosen.size, chosen.codec) == ("247", "720x1280", "vp9")
