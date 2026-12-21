"""`frames --by scenes` covers the complete video, on recorded thumbnails.

The fixtures ``thumbnails.sb0.json`` of Chapters003 and Chapters001 keep
constructed grey thumbnails with planned scene changes. A fake frame cutter
packs them back into grey copies of the fragments, so that the command
compares those frames without the fragments and without the program.
"""

import base64
import itertools
import json
import zlib

import pytest
from fake_downloader import FIXTURES
from test_frames import shown_source
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.domain import scenes
from youtube_axi.domain.clock import clock
from youtube_axi.domain.frames import storyboard
from youtube_axi.ports import CutImage

GUIDE = "Chapters003"  # 23:14, sb0 320x180, 1 frame per 9.9 s, 141 frames
LESSON = "Chapters001"  # 11:22, sb0 160x90, 1 frame per 4.9 s, 138 frames


def board(video_id):
    found = storyboard(json.loads((FIXTURES / video_id / "info.json").read_text()))
    assert found is not None
    return found


def recorded(video_id):
    data = json.loads((FIXTURES / video_id / "thumbnails.sb0.json").read_text())
    raw = zlib.decompress(base64.b64decode(data["thumbnails"]))
    size = data["width"] * data["height"]
    thumbs = [raw[i : i + size] for i in range(0, len(raw), size)]
    assert len(thumbs) == data["frames"] == board(video_id).frames
    return thumbs


def grids(video_id):
    # The inverse of scenes.thumbnails: one grey copy for each fragment.
    sb, thumbs = board(video_id), recorded(video_id)
    width, height = scenes.thumb_size(sb)
    copies, first = [], 0
    for count, (grid_width, grid_height) in zip(
        scenes.fragment_frames(sb), scenes.grid_sizes(sb), strict=True
    ):
        data = bytearray(grid_width * grid_height)
        for cell in range(count):
            row, column = divmod(cell, sb.columns)
            for y in range(height):
                start = (row * height + y) * grid_width + column * width
                data[start : start + width] = thumbs[first + cell][
                    y * width : (y + 1) * width
                ]
        copies.append(bytes(data))
        first += count
    return copies


class RecordedCutter:
    """The ``FrameCutter`` port: the recorded grey copies of one video."""

    def __init__(self, video_id):
        """Keep the grey copies of the video."""
        self.copies = grids(video_id)

    def sheet(self, images, tiles, columns):
        return CutImage(json.dumps([tile.label for tile in tiles]).encode(), True)

    def grey(self, images, sizes):
        assert len(images) == len(self.copies)
        return self.copies


def run(capsys, monkeypatch, video_id, *args):
    monkeypatch.setattr(cli, "make_cutter", lambda: RecordedCutter(video_id))
    code = cli.run(["frames", video_id, "--by", "scenes", *args])
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def seconds(text):
    minutes, _, rest = text.partition(":")
    return int(minutes) * 60 + int(rest)


def longest_part(times, duration):
    # The longest part without a frame: also before the first frame and
    # after the last frame.
    edges = [0, *times, duration]
    return max(b - a for a, b in itertools.pairwise(edges))


@pytest.mark.parametrize("limit", [12, 20])
def test_the_scene_sheet_of_guide_covers_the_complete_video(capsys, monkeypatch, limit):
    # Before the cover rule, --max 20 gave 20 frames from 1:29 to 16:59 only.
    code, out = run(capsys, monkeypatch, GUIDE, "--max", str(limit))
    assert code == 0
    duration = int(board(GUIDE).duration)
    times = [seconds(row["time"]) for row in out["moments"]]
    assert len(times) == limit
    # The stated limit: 2 x duration / --max.
    assert longest_part(times, duration) <= 2 * duration / limit
    # Constructed thumbnails keep a late moment near the end of the video.
    assert times[-1] >= 19 * 60
    assert "no frame" not in out["frames"]


def test_the_frames_line_of_guide_names_the_changes_and_the_fill(capsys, monkeypatch):
    _, out = run(capsys, monkeypatch, GUIDE, "--max", "20")
    assert out["frames"] == (
        "20 from scenes (the 14 largest of 42 changes above 0.3 and 6 to fill gaps)"
    )
    assert out["source"] == shown_source("320x180", "9.9")


def test_the_inserts_of_lesson_stay_apart(capsys, monkeypatch):
    # The inserts at 0:40, 1:00 and 1:05 are three moments (EQUAL_SCORE).
    _, out = run(capsys, monkeypatch, LESSON)
    times = [row["time"] for row in out["moments"]]
    assert {"0:40", "1:00", "1:05"} <= set(times)
    assert out["frames"] == (
        "12 from scenes (the 8 largest of 41 changes above 0.3 and 4 to fill gaps)"
    )
    assert longest_part([seconds(t) for t in times], 682) <= 2 * 682 / 12


def test_a_long_part_without_a_frame_is_named():
    guide = scenes.select_scenes(board(GUIDE), recorded(GUIDE), 8)
    assert guide.reason == (
        "the 6 largest of 42 changes above 0.3 and 2 to fill gaps; "
        "no frame from 13:41 to 23:14"
    )
    lesson = scenes.select_scenes(board(LESSON), recorded(LESSON), 20)
    assert lesson.reason.endswith("; no frame from 7:01 to 8:15")


def test_the_gap_statement_rule():
    # 2 x 600 / 4 = 300 s.
    assert scenes.uncovered((100, 400), 600, 4) is None
    assert scenes.uncovered((100, 450), 600, 4) == "no frame from 1:40 to 7:30"
    assert scenes.uncovered((400,), 600, 4) == f"no frame from 0:00 to {clock(400)}"
    assert scenes.uncovered((), 600, 1) is None


def test_a_third_of_max_is_for_the_gaps():
    sb = board(GUIDE)
    thumbs = recorded(GUIDE)
    for limit, changes in [(1, 1), (2, 2), (3, 2), (12, 8), (20, 14)]:
        found = scenes.select_scenes(sb, thumbs, limit)
        assert found.reason.startswith(f"the {changes} largest of 42 changes")
