"""`frames --by auto`, `--by heatmap` and `--by comments` on the fixtures.

The tests remove one signal at a time from the fixture video, and `auto`
falls through each method of the order in docs/reference/signals.md. A
fake frame cutter records each call; the fake downloader counts each
request and never contacts the network.
"""

import json
import re
import shlex

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.domain import auto, moments
from youtube_axi.domain.comments import Comment, TopComments
from youtube_axi.domain.frames import Selection, storyboard
from youtube_axi.ports import CutFrame, CutImage

LESSON = "Chapters001"  # heatmap, 7 comments with timestamps, 9 chapters, sb0
SONG = "ManualCap01"  # heatmap, no comment with a timestamp, no chapters
TINY = "SmallVid001"  # no heatmap, no chapters, sb0 48x27
NOW = 1794540000.0
COMMENTS_HINT = (
    f"Run `youtube-axi frames {LESSON} --by comments` to get the top 100 "
    "comments and see the moments that they cite"
)
HEATMAP_TIMES = [
    "0:03",
    "1:04",
    "2:06",
    "2:53",
    "3:48",
    "4:29",
    "5:23",
    "5:58",
    "7:40",
    "8:41",
    "9:56",
    "11:18",
]


class FakeCutter:
    """The ``FrameCutter`` port: labels on sheets, flat grey copies, frames."""

    def __init__(self):
        """Start without calls."""
        self.sheets = []
        self.greys = 0
        self.frames = []

    def sheet(self, images, tiles, columns):
        self.sheets.append([tile.label for tile in tiles])
        return CutImage(json.dumps(self.sheets[-1]).encode(), True)

    def grey(self, images, sizes):
        self.greys += 1
        return [bytes(width * height) for width, height in sizes]

    def frame(self, url, seconds):
        self.frames.append(seconds)
        return CutFrame(f"jpeg {seconds}".encode(), 1000)


class FakeClock:
    """The ``Clock`` port: a fixed time, and no wait."""

    def now(self):
        return NOW

    def sleep(self, seconds):
        pass


@pytest.fixture
def cutter(monkeypatch):
    fake = FakeCutter()
    monkeypatch.setattr(cli, "make_cutter", lambda: fake)
    monkeypatch.setattr(cli, "make_clock", FakeClock)
    return fake


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "googlevideo" not in captured.out
    return code, decode(captured.out)


def run_hint(capsys, hint):
    # The command between the backticks of a hint, as an agent runs it.
    words = shlex.split(hint.split("`")[1])
    assert words[0] == "youtube-axi"
    return run(capsys, *words[1:])


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def replace_info(fake, cache_home, video_id, variant):
    # The cache and the downloader both give the variant.
    fake.infos[video_id] = variant
    (cache_home / video_id / "info.json").write_text(json.dumps(variant))


def skipped(out):
    return [(row["method"], row["reason"]) for row in out.get("skipped", [])]


def test_auto_reaches_each_method_when_signals_go_one_at_a_time(
    capsys, fake, cutter, cache_home
):
    run(capsys, "comments", LESSON)
    _, out = run(capsys, "frames", LESSON)
    assert out["frames"] == "12 from heatmap (auto: the heatmap has 100 points)"
    assert "skipped" not in out
    assert [row["time"] for row in out["moments"]] == HEATMAP_TIMES
    assert re.search(
        r"/sheet-heatmap-max12-sb0-[0-9a-f]{8}-1\.jpg$", out["files"][0]["path"]
    )

    variant = info(LESSON)
    variant["heatmap"] = None
    replace_info(fake, cache_home, LESSON, variant)
    _, out = run(capsys, "frames", LESSON)
    assert out["frames"] == "5 from comments (auto: 7 comments cite 5 moments)"
    assert skipped(out) == [("heatmap", moments.NO_HEATMAP)]
    assert [row["time"] for row in out["moments"]] == [
        "1:40",
        "2:18",
        "3:28",
        "4:28",
        "7:37",
    ]

    (cache_home / LESSON / "comments.json").unlink()
    _, out = run(capsys, "frames", LESSON)
    assert out["frames"] == "9 from chapters (auto: the video has 9 chapters)"
    assert skipped(out) == [
        ("heatmap", moments.NO_HEATMAP),
        ("comments", "the cache has no comments"),
    ]
    assert out["help"][0] == COMMENTS_HINT

    variant["chapters"] = None
    replace_info(fake, cache_home, LESSON, variant)
    _, out = run(capsys, "frames", LESSON)
    assert out["frames"].startswith("12 from scenes (auto: ")
    assert skipped(out)[2] == ("chapters", "the creator added no chapters")
    assert cutter.greys == 1

    variant["formats"] = [f for f in variant["formats"] if f.get("ext") != "mhtml"]
    replace_info(fake, cache_home, LESSON, variant)
    _, out = run(capsys, "frames", LESSON, "--full-size")
    assert out["frames"] == "4 from interval (auto: 1 frame per 170.5 s)"
    assert skipped(out)[3] == (
        "scenes",
        "YouTube made no seek-bar images for this video",
    )
    assert len(cutter.frames) == 4
    assert [call for call in fake.calls if call[0] == "comments"] == [
        ("comments", LESSON)
    ], "only the comments command made a comment request"


def test_auto_makes_no_comment_request_and_no_stream_request(
    capsys, fake, cutter, cache_home
):
    variant = info(LESSON)
    variant["heatmap"] = []
    fake.infos[LESSON] = variant
    _, out = run(capsys, "frames", LESSON)
    assert out["frames"].startswith("9 from chapters (auto: ")
    assert [kind for kind, _ in fake.calls if kind == "comments"] == []
    assert cutter.frames == []
    assert not (cache_home / LESSON / "comments.json").exists()


def test_the_comment_hint_gets_the_comments_one_time(capsys, fake, cutter):
    variant = info(LESSON)
    variant["heatmap"] = []
    fake.infos[LESSON] = variant
    _, out = run(capsys, "frames", LESSON)
    code, first = run_hint(capsys, out["help"][0])
    assert code == 0
    assert first["frames"] == "5 from comments (7 comments cite 5 moments)"
    assert fake.limits == [100]
    requests = fake.requests
    _, second = run(capsys, "frames", LESSON, "--by", "comments")
    assert second == first
    assert fake.requests == requests
    _, after = run(capsys, "frames", LESSON)
    assert after["frames"] == "5 from comments (auto: 7 comments cite 5 moments)"


def test_heatmap_without_a_heatmap_is_an_empty_state(capsys, fake, cutter):
    variant = info(SONG)
    variant["heatmap"] = []
    fake.infos[SONG] = variant
    code, out = run(capsys, "frames", SONG, "--by", "heatmap")
    assert (code, out) == (
        0,
        {
            "frames": "0 from heatmap (YouTube has no replay data for this video)",
            "source": "storyboard 320x180 and 1 frame per 2 s",
            "help": [
                (
                    f"Run `youtube-axi frames {SONG} --by scenes` to see frames where "
                    "the picture changes"
                )
            ],
        },
    )
    assert cutter.sheets == []
    code, hinted = run_hint(capsys, out["help"][0])
    assert code == 0
    assert hinted["frames"].startswith("12 from scenes")


def test_comments_without_a_timestamp_is_an_empty_state(capsys, fake, cutter):
    code, out = run(capsys, "frames", SONG, "--by", "comments")
    assert code == 0
    assert (
        out["frames"] == "0 from comments (0 of the top 20 comments cite a timestamp)"
    )
    assert out["help"] == [
        (
            f"Run `youtube-axi frames {SONG} --by heatmap` to see frames at the "
            "moments that viewers watch again"
        )
    ]
    assert fake.limits == [100]
    assert cutter.sheets == []
    code, hinted = run_hint(capsys, out["help"][0])
    assert code == 0
    assert hinted["frames"].startswith("12 from heatmap")
    fake.comment_lists[LESSON] = []
    _, off = run(capsys, "frames", LESSON, "--by", "comments")
    assert off["frames"] == "0 from comments (YouTube gave no comment for this video)"
    assert off["help"][0].startswith(f"Run `youtube-axi frames {LESSON} --by heatmap")


def test_chapters_without_chapters_hints_a_method_that_runs(capsys, cutter):
    _, out = run(capsys, "frames", SONG, "--by", "chapters")
    assert out["frames"] == "0 from chapters (the creator added no chapters)"
    code, hinted = run_hint(capsys, out["help"][0])
    assert code == 0
    assert hinted["frames"].startswith("12 from heatmap")


def test_scenes_without_a_usable_storyboard_hints_a_method_that_runs(capsys, cutter):
    _, out = run(capsys, "frames", TINY, "--by", "scenes", "--full-size")
    assert out["frames"] == (
        "0 from scenes (the storyboard frames are 48x27, too small to compare)"
    )
    assert out["help"] == [
        (
            f"Run `youtube-axi frames {TINY} --by interval --full-size` to cut "
            "full-size frames at equal intervals"
        )
    ]
    code, hinted = run_hint(capsys, out["help"][0])
    assert code == 0
    assert hinted["frames"].startswith("4 from interval")


def test_heatmap_and_comments_cut_full_size_frames_at_the_exact_times(capsys, cutter):
    _, out = run(capsys, "frames", LESSON, "--by", "comments", "--full-size")
    # 3:28 has fewer citing comments than 7:37.
    assert sorted(cutter.frames) == [100, 138, 268, 457]
    assert out["files"][0]["path"].endswith("/full-comments-max4-136-100s.jpg")
    _, out = run(capsys, "frames", LESSON, "--full-size")
    assert out["frames"] == (
        "4 from heatmap (auto: the heatmap has 100 points, the 4 highest of 6 peaks)"
    )
    assert sorted(cutter.frames[4:]) == [3, 126, 358, 678]
    assert "skipped" not in out


def test_the_heatmap_rules():
    points = [(0, 0.5), (10, 0.2), (20, 0.9), (30, 0.9), (40, 0.1), (50, 0.4)]
    assert moments.peaks(points, 10) == [20, 30, 0, 50]
    assert moments.peaks(points, 25) == [20, 50]
    variant = {"duration": 600, "heatmap": []}
    variant["heatmap"] = [
        {"start_time": i * 6, "end_time": i * 6 + 6, "value": v}
        for i, v in enumerate([1, 0, 0.9, 0, 0.8, 0, 0.7, 0, 0.6])
    ]
    # 600 / (2 x 2) = 150 s, so only the highest peak stays.
    assert moments.heatmap_selection(variant, 2).moments == (3,)
    # 600 / (2 x 100) = 3 s, raised to 10 s: the peaks are 12 s apart.
    wide = moments.heatmap_selection(variant, 100)
    assert wide.moments == (3, 15, 27, 39, 51)
    assert wide.reason == "the heatmap has 9 points"
    variant["duration"] = 60
    three = moments.heatmap_selection(variant, 3)
    assert three.moments == (3, 15, 27)
    assert three.reason == "the heatmap has 9 points, the 3 highest of 5 peaks"
    assert moments.heatmap_points({"heatmap": [None, {"start_time": 4}]}) == [(4, 0)]


def test_the_comment_rules():
    cited = [(100, 102), (101,), (100,), (300,), (300,), (50,), (115,)]
    # 100, 101 and 102 are one moment; 115 is 15 s after 100.
    assert moments.comment_groups(cited) == [(1, 50), (3, 100), (1, 115), (2, 300)]
    top = TopComments(
        100, tuple(Comment("@a", 0, "x", times) for times in [*cited, ()])
    )
    found = moments.comment_selection(top, 2, None)
    assert found.moments == (100, 300)
    assert found.reason == "7 comments cite 4 moments, the 2 most cited"
    tie = moments.comment_selection(top, 3, None)
    assert tie.moments == (50, 100, 300), "the earlier moment at the same count"
    end = TopComments(100, (Comment("@a", 0, "at 3:33", (213,)),))
    assert moments.comment_selection(end, 12, 213).moments == (212,)


def test_the_order_rules():
    board = storyboard(info(LESSON))
    bare = {"duration": 100}
    few = TopComments(100, (Comment("@a", 0, "1:00", (60,)),) * 2)
    one = TopComments(100, (Comment("@a", 0, "1:00", (60,)),))
    assert auto.absence("comments", bare, board, few) == (
        "2 comments cite a timestamp, fewer than 3"
    )
    assert auto.absence("comments", bare, board, one) == (
        "1 comment cites a timestamp, fewer than 3"
    )
    single = {"duration": 100, "chapters": [{"start_time": 0}]}
    assert auto.absence("chapters", single, board, None) == (
        "the video has 1 chapter, fewer than 2"
    )

    def no_scenes(_):
        return Selection("scenes", "", ())

    named = auto.choose(bare, board, (None, no_scenes), ("comments", 12))
    assert named.moments == ()
    assert named.reason == "the cache has no comments"
    assert named.alternative == "scenes"
    found = auto.choose(single, board, (one, no_scenes), ("comments", 12))
    assert found.moments == (60,)


def test_the_image_hint_names_the_method_of_auto():
    variant = info(LESSON)
    variant["heatmap"] = []
    top = TopComments(100, (Comment("@a", 0, "1:00 2:00", (60, 120)),) * 3)
    hint = auto.image_hint(variant, LESSON, top) or ""
    assert f"`youtube-axi frames {LESSON} --by auto`" in hint
    assert "2 frames of 160x90 from the comments" in hint
    variant["chapters"] = []
    hint = auto.image_hint(variant, LESSON, None) or ""
    assert "12 frames of 160x90 where the picture changes" in hint


GUIDE = "Chapters003"  # 19 chapters, no heatmap, 4 comments cite 4 moments


def test_comments_that_do_not_agree_give_way_to_the_chapters(capsys, cutter):
    # The comments: 4 comments, 0 likes, 4 different moments.
    assert run(capsys, "comments", GUIDE)[0] == 0
    code, out = run(capsys, "frames", GUIDE)
    assert code == 0
    assert out["frames"] == (
        "12 from chapters (auto: the video has 19 chapters, 12 at equal steps)"
    )
    assert skipped(out) == [
        ("heatmap", "YouTube has no replay data for this video"),
        (
            "comments",
            "4 comments cite 4 moments, and no 2 comments cite the same moment",
        ),
    ]
    # --by comments by name still gives the 4 moments.
    _, named = run(capsys, "frames", GUIDE, "--by", "comments")
    assert named["frames"] == "4 from comments (4 comments cite 4 moments)"


def test_comments_that_cite_the_same_moment_are_used_by_auto(
    capsys, fake, cache_home, cutter
):
    # Chapters001 without its heatmap: 2 comments cite 4:28, 2 cite 7:37.
    run(capsys, "comments", LESSON)
    variant = info(LESSON)
    variant["heatmap"] = []
    replace_info(fake, cache_home, LESSON, variant)
    code, out = run(capsys, "frames", LESSON)
    assert code == 0
    assert out["frames"] == "5 from comments (auto: 7 comments cite 5 moments)"
    assert skipped(out) == [("heatmap", "YouTube has no replay data for this video")]


def test_the_agreement_rule_of_auto():
    board = storyboard(info(LESSON))
    bare = {"duration": 600}

    def cite(*times):
        return TopComments(100, tuple(Comment("@a", 0, "x", (time,)) for time in times))

    apart = cite(60, 120, 180)
    assert auto.absence("comments", bare, board, apart) == (
        "3 comments cite 3 moments, and no 2 comments cite the same moment"
    )
    # 60 and 65 are one moment (COMMENT_GROUP), so 2 comments agree.
    assert auto.absence("comments", bare, board, cite(60, 65, 180)) is None
    assert auto.absence("comments", bare, board, cite(60, 60, 60)) is None
    # Still a minimum of 3 comments with a timestamp.
    assert auto.absence("comments", bare, board, cite(60, 60)) == (
        "2 comments cite a timestamp, fewer than 3"
    )
    name, _ = auto.first_method(bare, board, apart)
    assert name == "scenes"
