"""`video`, `cache` and the home view, on the fixtures in tests/fixtures/."""

import copy
import json
import os
import sys
from pathlib import Path

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.domain.caption_record import SPACING
from youtube_axi.domain.failures import DOCTOR_HINT, NO_FIX_HINT

DOCTOR = [DOCTOR_HINT]
OFFLINE = [
    "Run `youtube-axi doctor --offline` if you think that this result is incorrect"
]
LESSON = "Chapters001"
SANDBOX = (
    "If this session is in a sandbox, permit network access for `youtube-axi`; "
    "a sandbox without network access is a possible cause"
)
NETWORK = [SANDBOX, *DOCTOR]
ROOT = Path(__file__).resolve().parents[1]
CLEAR_HINT = "Run `youtube-axi cache clear` to remove the cache"
LIST_HINT = (
    "Run `youtube-axi cache --list` to see the id and the title of each cached video"
)


def all_hint(count):
    return f"Run `youtube-axi cache --list` to see all {count} cached videos"


AGAIN = "Run the same command again later; it requests the data again"
INVALID = "YouTube gave data for this video that is not valid"
TRANSCRIPT_HINT = "Run `youtube-axi transcript {}` to read the transcript"
FIND_HINT = (
    "Run `youtube-axi find {} <term>` to find the times of a word "
    "in the transcript and the description"
)


def channel_hint(video_id):
    return (
        f"Run `youtube-axi channel {video_id}` to see the creator description, "
        "links and recent videos"
    )


IMAGE_HINTS = {
    "Chapters001": "12 frames of 160x90 from the heatmap on 1 contact sheet, "
    "about 57000 bytes",
    "ManualCap01": "12 frames of 320x180 from the heatmap on 1 contact sheet, "
    "about 130000 bytes",
}


def image_hint(video_id):
    return (
        f"If you can read images, run `youtube-axi frames {video_id} --by auto` "
        "to see " + IMAGE_HINTS[video_id]
    )


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def test_a_video_with_all_signals(capsys, fake):
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["video"] == {
        "id": LESSON,
        "title": "How We Rest the Dough Between Folds",
        "channel": "Nia Brooks",
        "duration": "11:22",
        "uploaded": "2017-08-31",
        "views": 1213516,
        "description": info(LESSON)["description"],
        "description_size": "497 chars",
    }
    assert out["signals"] == {
        "captions": "en (automatic) size not read",
        "chapters": 9,
        "heatmap": "100 points",
        "comments": "about 1600 total (YouTube can round it) and timestamps not read",
        "storyboard": "160x90 and 1 frame per 4.9 s",
        "stream": "available",
    }
    assert out["chapters"][0] == {
        "n": 1,
        "start": "0:00",
        "title": "The sticky starter jar",
    }
    assert len(out["chapters"]) == 9
    assert out["help"] == [
        TRANSCRIPT_HINT.format(LESSON),
        FIND_HINT.format(LESSON),
        channel_hint(LESSON),
        (
            f"Run `youtube-axi comments {LESSON}` to see the top comments "
            "and the timestamps that they cite"
        ),
        image_hint(LESSON),
    ]
    # 107: video sends no caption request; the size comes after transcript.
    assert [kind for kind, _ in fake.calls] == ["metadata"]
    run(capsys, "transcript", LESSON)
    code, out = run(capsys, "video", LESSON)
    assert out["signals"]["captions"] == "en (automatic) 3775 chars"
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"]


def test_a_second_call_makes_no_request(capsys, fake, cache_home):
    first = run(capsys, "video", LESSON)
    requests = fake.requests
    second = run(capsys, "video", f"https://youtu.be/{LESSON}")
    assert first == second
    assert fake.requests == requests == 1
    assert sorted(p.name for p in (cache_home / LESSON).iterdir()) == ["info.json"]


def test_a_cached_video_without_its_caption_track_sends_no_request(
    capsys, fake, cache_home
):
    run(capsys, "transcript", LESSON)
    (cache_home / LESSON / "captions.en.json3").unlink()
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["signals"]["captions"] == "en (automatic) size not read"
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"]


def test_manual_captions_and_a_cut_description(capsys):
    run(capsys, "transcript", "ManualCap01")
    code, out = run(capsys, "video", "ManualCap01")
    assert code == 0
    assert len(out["video"]["description"]) == 500
    assert out["video"]["description_size"] == "2351 chars and 500 shown"
    assert (
        out["signals"]["captions"] == "en (manual) 1940 chars and 4 other manual tracks"
    )
    assert out["signals"]["chapters"] == "0 (the creator added no chapters)"
    assert out["signals"]["storyboard"] == "320x180 and 1 frame per 2 s"
    assert "chapters" not in out
    assert out["help"] == [
        TRANSCRIPT_HINT.format("ManualCap01"),
        FIND_HINT.format("ManualCap01"),
        "Run `youtube-axi video ManualCap01 --full` to see the complete description",
        channel_hint("ManualCap01"),
        (
            "Run `youtube-axi comments ManualCap01` to see the top comments "
            "and the timestamps that they cite"
        ),
        image_hint("ManualCap01"),
    ]


def test_full_shows_the_complete_description(capsys):
    code, out = run(capsys, "video", "ManualCap01", "--full")
    assert code == 0
    assert out["video"]["description"] == info("ManualCap01")["description"]
    assert out["video"]["description_size"] == "2351 chars"
    assert out["help"] == [
        TRANSCRIPT_HINT.format("ManualCap01"),
        FIND_HINT.format("ManualCap01"),
        channel_hint("ManualCap01"),
        (
            "Run `youtube-axi comments ManualCap01` to see the top comments "
            "and the timestamps that they cite"
        ),
        image_hint("ManualCap01"),
    ]


def test_a_video_without_captions_chapters_or_heatmap(capsys, fake):
    code, out = run(capsys, "video", "SmallVid001")
    assert code == 0
    assert out["video"]["description"] == ""
    assert out["signals"] == {
        "captions": "0 tracks (the video has no captions)",
        "chapters": "0 (the creator added no chapters)",
        "heatmap": "0 points (YouTube has no replay data for this video)",
        "comments": "about 15 total (YouTube can round it) and timestamps not read",
        "storyboard": "48x27 and 1 frame per 0.05 s",
        "stream": "available",
    }
    assert [kind for kind, _ in fake.calls] == ["metadata"]
    assert TRANSCRIPT_HINT.format("SmallVid001") not in out["help"]
    assert out["help"][0] == FIND_HINT.format("SmallVid001")
    # 48x27 is too small to show a layout, and the stream is usable.
    assert out["help"][-1] == (
        "If you can read images, run `youtube-axi frames SmallVid001 --full-size` "
        "to see 4 full-size frames of 1280x720 at equal intervals, cut from the "
        "video stream, about 2000000 bytes"
    )
    assert sum("frames" in hint for hint in out["help"]) == 1


def test_a_new_video_without_a_heatmap(capsys, fake):
    # Variant of Chapters001: a new upload, before YouTube has replay data.
    variant = info(LESSON)
    variant.update(heatmap=None, upload_date="20261112", view_count=12)
    fake.infos[LESSON] = variant
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["signals"]["heatmap"] == (
        "0 points (YouTube has no replay data for this video)"
    )
    assert out["signals"]["chapters"] == 9
    assert out["video"]["uploaded"] == "2026-11-12"


def test_a_video_without_a_storyboard(capsys, fake):
    # Variant of Chapters001 without the storyboard formats, as MeasZoo0001.
    variant = info(LESSON)
    variant["formats"] = [f for f in variant["formats"] if f["ext"] != "mhtml"]
    fake.infos[LESSON] = variant
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["signals"]["storyboard"] == (
        "none (YouTube made no seek-bar images for this video)"
    )


@pytest.mark.parametrize(
    "change,stream",
    [
        ({"_has_drm": True}, "none (the video has DRM)"),
        ({}, "none (YouTube gave no video format)"),
    ],
)
def test_a_video_without_a_stream(capsys, fake, change, stream):
    variant = info(LESSON)
    variant["formats"] = [f for f in variant["formats"] if f["ext"] == "mhtml"]
    variant.update(change)
    fake.infos[LESSON] = variant
    _, out = run(capsys, "video", LESSON)
    assert out["signals"]["stream"] == stream


def test_metadata_without_optional_fields(capsys, fake):
    fake.infos[LESSON] = {"id": LESSON, "title": "Bare", "duration": 3725}
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["video"]["duration"] == "1:02:05"
    assert out["video"]["uploaded"] == out["video"]["views"] == "unknown"
    assert out["video"]["channel"] == "unknown"
    assert out["signals"]["comments"] == (
        "no total in the metadata and timestamps not read"
    )


def test_an_age_restricted_video_that_gives_data(capsys, fake):
    # The fixture has no caption file; the test gives a small json3 body.
    body = {"events": [{"segs": [{"utf8": "Hello"}, {"utf8": " there"}]}, {}]}
    fake.captions["AgeRestrict"] = json.dumps(body).encode()
    run(capsys, "transcript", "AgeRestrict")
    code, out = run(capsys, "video", "AgeRestrict")
    assert code == 0
    assert out["video"]["title"] == ("Crest of the Ember Vale - Trail of Ash Trailer")
    assert (
        out["signals"]["captions"] == "en (manual) 11 chars and 13 other manual tracks"
    )
    assert out["signals"]["comments"] == (
        "no total in the metadata and timestamps not read"
    )
    assert out["signals"]["stream"] == "available"


FAILURES = {
    "PrivateVid1": "this video is private",
    "PolicyGone1": "this video was removed by YouTube",
    "TosRemoved1": "this video was removed by YouTube",
    "Unavailabl1": "this video is unavailable",
    "CopyClaim01": "this video is blocked by a copyright claim",
    "AgeNoForm01": "this video is restricted by age and needs sign-in",
}


def test_each_recorded_failure_has_a_case():
    recorded = {
        path.parent.name
        for path in FIXTURES.glob("*/downloader.json")
        if json.loads(path.read_text())["exit_code"] != 0
    }
    # The messages of a video that has not started are made by
    # hand; tests/test_live.py tests them.
    assert recorded == set(FAILURES) | {"Upcoming003", "Upcoming004"}


@pytest.mark.parametrize("video_id,message", sorted(FAILURES.items()))
def test_a_recorded_failure_is_an_error_about_the_video(
    capsys, cache_home, video_id, message
):
    code, out = run(capsys, "video", video_id)
    assert code == 1
    assert out == {"error": message, "help": [NO_FIX_HINT]}
    assert not (cache_home / video_id).exists()


def test_a_failed_caption_request_is_a_caption_state(
    capsys, test_clock, fake, cache_home
):
    run(capsys, "transcript", "AgeRestrict")
    code, out = run(capsys, "video", "AgeRestrict")
    assert out["signals"]["captions"] == (
        "en (manual) size not read and 13 other manual tracks"
    ), "video shows no state of a request that failed in another command"
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", "AgeRestrict")
    out["signals"] = {"captions": out["transcript"]}
    assert code == 0
    assert out["signals"]["captions"] == (
        "en (manual), not available now (cannot reach YouTube)"
    )
    assert (cache_home / "AgeRestrict" / "info.json").exists()
    assert not (cache_home / "AgeRestrict" / "captions.en.json3").exists()


@pytest.mark.parametrize("raw", [b"not json", b"[1, 2]"])
def test_invalid_metadata_is_an_error(capsys, fake, monkeypatch, cache_home, raw):
    monkeypatch.setattr(fake, "metadata", lambda video_id: raw)
    code, out = run(capsys, "video", LESSON)
    assert (code, out) == (1, {"error": INVALID, "help": [AGAIN, *OFFLINE]})
    assert not cache_home.exists()


WRITE_HINT = (
    "Run the command again with `XDG_CACHE_HOME=<writable directory>`, or "
    "permit writes to the cache directory"
)


def test_a_cache_that_cannot_be_written_names_the_directory(capsys, cache_home):
    cache_home.parent.mkdir()
    cache_home.parent.chmod(0o555)
    try:
        code, out = run(capsys, "video", LESSON)
    finally:
        cache_home.parent.chmod(0o755)
    assert (code, out) == (
        1,
        {
            "error": f"cannot write the cache directory {cache_home}: "
            "permission denied",
            "help": [WRITE_HINT, *OFFLINE],
        },
    )
    assert not cache_home.exists()


def test_a_write_error_without_a_directory_keeps_both_hints(capsys, monkeypatch):
    def refuse(self, video_id, name, data):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli.FileCache, "write", refuse)
    code, out = run(capsys, "video", LESSON)
    assert (code, out) == (
        1,
        {
            "error": "cannot write the cache: permission denied",
            "help": [WRITE_HINT, *OFFLINE],
        },
    )


def test_a_cache_that_drops_the_data_answers_from_the_responses(
    capsys, test_clock, fake, monkeypatch
):
    monkeypatch.setattr(cli.FileCache, "write", lambda *args: None)
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out["size"].split(" and ")[0]) == (0, "3775 chars")
    test_clock.advance(SPACING)  # the spacing of caption requests
    run(capsys, "transcript", LESSON)
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"] * 2


@pytest.mark.parametrize(
    "form",
    [
        "-Synthet001",
        "https://www.youtube.com/watch?v=-Synthet001",
        "https://www.youtube.com/watch?feature=share&v=-Synthet001&t=42s",
        "https://www.youtube.com/watch?list=PL123&v=-Synthet001&index=2",
        "youtube.com/watch?v=-Synthet001",
        "http://m.youtube.com/watch?v=-Synthet001#t=1",
        "https://music.youtube.com/watch?v=-Synthet001",
        "https://youtu.be/-Synthet001",
        "https://youtu.be/-Synthet001?si=abc&t=10",
        "https://www.youtube.com/shorts/-Synthet001",
        "https://www.youtube.com/embed/-Synthet001?start=5",
        "https://www.youtube-nocookie.com/embed/-Synthet001",
        "https://www.youtube.com/live/-Synthet001?feature=share",
    ],
)
def test_each_accepted_form_of_video(capsys, fake, form):
    variant = info(LESSON)
    variant["id"] = "-Synthet001"
    fake.infos["-Synthet001"] = variant
    code, out = run(capsys, "video", form, "--full")
    assert code == 0
    assert out["video"]["id"] == "-Synthet001"
    assert fake.calls[0] == ("metadata", "-Synthet001")


@pytest.mark.parametrize(
    "form,cause",
    [
        ("abc", "not a YouTube URL or an 11-character video ID"),
        ("ManualCap01x", "not a YouTube URL or an 11-character video ID"),
        ("https://vimeo.com/123", "not a YouTube URL or an 11-character video ID"),
        (
            "https://www.youtube.com/playlist?list=PL0000FixturePlaylist0000000000001",
            "the URL names a playlist and no video",
        ),
        ("https://www.youtube.com/watch?v=short", "the URL names no valid video ID"),
        ("https://youtu.be/", "the URL names no valid video ID"),
        (
            "https://www.youtube.com/@nia-brooks-kitchen",
            "it names a channel, not a video",
        ),
    ],
)
def test_an_invalid_video_is_a_usage_error(capsys, fake, form, cause):
    code, out = run(capsys, "video", form)
    assert code == 2
    assert out["error"] == f"invalid <video> {form[:60]!r}: {cause}"
    assert out["usage"] == "youtube-axi video <video> [--full] [--help]"
    assert out["flags"] == ["--full", "--help"]
    assert fake.calls == []


@pytest.mark.parametrize(
    "args,message",
    [
        (["video"], "<video> is required"),
        (["video", "--bogus"], "unknown flag --bogus for `youtube-axi video`"),
        (
            ["video", LESSON, "-Synthet001"],
            "unknown flag -Synthet001 for `youtube-axi video`",
        ),
        (["video", LESSON, "--full=1"], "--full takes no value"),
        (["cache", "extra"], "unexpected argument 'extra'"),
    ],
)
def test_video_and_cache_validate_their_arguments(capsys, fake, args, message):
    code, out = run(capsys, *args)
    assert (code, out["error"]) == (2, message)
    assert fake.calls == []


def test_video_help(capsys):
    code, out = run(capsys, "video", "--help")
    assert code == 0
    assert [row["flag"] for row in out["flags"]] == ["--full", "--help"]
    assert out["examples"][0] == "youtube-axi video YE7VzlLtp-4"


def test_cache_reports_the_directory_videos_and_size(capsys, cache_home):
    run(capsys, "video", LESSON)
    run(capsys, "video", "SmallVid001")
    code, out = run(capsys, "cache")
    size = sum(p.stat().st_size for p in cache_home.rglob("*") if p.is_file())
    assert code == 0
    assert out == {
        "cache": str(cache_home),
        "videos": 2,
        "channels": 0,
        "bytes": size,
        "help": [LIST_HINT, CLEAR_HINT],
    }


def test_cache_clear_removes_the_cache(capsys, fake, cache_home):
    run(capsys, "video", LESSON)
    size = sum(p.stat().st_size for p in cache_home.rglob("*") if p.is_file())
    code, out = run(capsys, "cache", "clear")
    assert (code, out) == (
        0,
        {
            "cleared": str(cache_home),
            "videos": 1,
            "channels": 0,
            "bytes": size,
        },
    )
    assert not cache_home.exists()
    run(capsys, "video", LESSON)
    assert fake.requests == 2, "after a clear the next call gets new data"


def test_an_empty_cache_is_a_success(capsys, cache_home):
    assert run(capsys, "cache") == (
        0,
        {"cache": str(cache_home), "videos": 0, "channels": 0, "bytes": 0},
    )
    assert run(capsys, "cache", "clear") == (
        0,
        {
            "cleared": str(cache_home),
            "videos": 0,
            "channels": 0,
            "bytes": 0,
            "note": "the cache was already empty (no-op)",
        },
    )


def test_a_second_clear_is_a_no_op_with_a_note(capsys, cache_home):
    run(capsys, "video", LESSON)
    first = run(capsys, "cache", "clear")
    assert first[0] == 0
    assert first[1]["videos"] == 1
    assert "note" not in first[1]
    code, second = run(capsys, "cache", "clear")
    assert code == 0
    assert second == {
        "cleared": str(cache_home),
        "videos": 0,
        "channels": 0,
        "bytes": 0,
        "note": "the cache was already empty (no-op)",
    }


def test_a_cache_that_cannot_be_removed_is_an_error(capsys, monkeypatch):
    def refuse(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli.FileCache, "clear", refuse)
    code, out = run(capsys, "cache", "clear")
    assert (code, out["error"]) == (1, "cannot remove the cache: permission denied")


def test_the_home_view_lists_the_newest_cached_videos(capsys, cache_home):
    run(capsys, "video", LESSON)
    run(capsys, "video", "SmallVid001")
    os.utime(cache_home / LESSON / "info.json", (1, 1))
    (cache_home / "broken").mkdir()
    (cache_home / "broken" / "info.json").write_text("{")
    (cache_home / "partial").mkdir()
    (cache_home / "stray.txt").write_text("")
    code, out = run(capsys)
    assert code == 0
    # Each video directory counts, as in `cache`; only valid metadata shows.
    assert out["cached"] == 4
    assert run(capsys, "cache")[1]["videos"] == 4
    assert out["videos"] == [
        {"id": "SmallVid001", "title": "fxptestclip-a"},
        {"id": LESSON, "title": "How We Rest the Dough Between Folds"},
    ]
    assert out["shown"] == "2 of 4"
    assert out["help"] == [all_hint(4), *cli.HOME_HELP]


def cache_videos(cache_home, count):
    """Write `count` videos with titles; video000000 is the newest."""
    for n in range(count):
        folder = cache_home / f"video{n:06d}"
        folder.mkdir(parents=True)
        (folder / "info.json").write_text(json.dumps({"title": f"t{n}"}))
        os.utime(folder / "info.json", (1000 - n, 1000 - n))
    return [{"id": f"video{n:06d}", "title": f"t{n}"} for n in range(count)]


def test_the_home_view_shows_ten_of_twelve_and_names_the_list(capsys, cache_home):
    videos = cache_videos(cache_home, 12)
    _, out = run(capsys)
    assert list(out) == ["bin", "description", "cached", "shown", "videos", "help"]
    assert (out["cached"], out["shown"]) == (12, "10 of 12")
    assert out["videos"] == videos[:10]
    assert out["help"] == [all_hint(12), *cli.HOME_HELP]
    code, listed = run(capsys, "cache", "--list")
    assert code == 0
    assert listed["videos"] == out["cached"] == len(listed["list"])
    assert listed["list"] == videos
    assert listed["help"] == [CLEAR_HINT]


def test_a_home_view_of_ten_videos_is_not_cut(capsys, cache_home):
    cache_videos(cache_home, 10)
    _, out = run(capsys)
    assert (out["cached"], len(out["videos"])) == (10, 10)
    assert "shown" not in out
    assert out["help"] == list(cli.HOME_HELP)


def test_cache_list_shows_each_video_also_one_that_is_not_valid(capsys, cache_home):
    run(capsys, "video", LESSON)
    run(capsys, "channel", LESSON)
    (cache_home / "partial").mkdir()
    os.utime(cache_home / LESSON / "info.json", (1, 1))
    code, out = run(capsys, "cache", "--list")
    assert code == 0
    assert (out["videos"], out["channels"]) == (2, 1)
    assert out["list"] == [
        {"id": LESSON, "title": "How We Rest the Dough Between Folds"},
        {"id": "partial", "title": "unknown (the cached metadata is not valid)"},
    ]


def test_an_empty_cache_list_is_a_definite_empty_table(capsys, cache_home):
    assert run(capsys, "cache", "--list") == (
        0,
        {
            "cache": str(cache_home),
            "videos": 0,
            "channels": 0,
            "bytes": 0,
            "list": [],
        },
    )


def test_cache_help_names_the_list_flag(capsys):
    code, out = run(capsys, "cache", "--help")
    assert code == 0
    assert out["usage"] == "youtube-axi cache [--list] [--help]"
    assert [row["flag"] for row in out["flags"]] == ["--list", "--help"]
    assert run(capsys, "cache", "clear", "--list")[0] == 2


def test_the_compact_view_counts_like_cache_and_reads_no_metadata(
    capsys, cache_home, monkeypatch
):
    cache_videos(cache_home, 12)
    (cache_home / "UC0000KitchenBenchmark01").mkdir()
    assert run(capsys, "cache")[1]["videos"] == 12

    def refuse(*args):
        raise AssertionError("the compact view reads no metadata")

    monkeypatch.setattr(cli.FileCache, "read", refuse)
    code, out = run(capsys, "--compact")
    assert code == 0
    assert list(out) == ["bin", "description", "cached", "help"]
    assert out["cached"] == 12
    assert out["help"] == [cli.VIDEO_HINT]


# The stated limit of docs/reference/commands.md, "Compact view".
COMPACT_LIMIT = 400


def test_the_compact_view_is_below_the_stated_byte_limit(
    capsys, monkeypatch, cache_home
):
    cache_videos(cache_home, 12)
    long_path = "/" + "p" * 87 + "/youtube-axi"
    assert len(long_path) == 100
    monkeypatch.setattr(sys, "argv", [long_path])
    assert cli.run(["--compact"]) == 0
    text = capsys.readouterr().out
    assert len(text.encode()) <= COMPACT_LIMIT
    assert decode(text)["bin"] == long_path


def test_the_docs_state_the_compact_view_that_the_tool_prints(
    capsys, monkeypatch, tmp_path, cache_home
):
    reference = (ROOT / "docs/reference/commands.md").read_text()
    section = reference.split("### Compact view\n", 1)[1].split("\n## ", 1)[0]
    assert f"a maximum of {COMPACT_LIMIT} bytes" in section
    example = section.split("```\n", 2)[1]
    assert f"This example has {len(example.encode())} bytes." in section
    cache_videos(cache_home, 12)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "argv", [str(tmp_path / ".local/bin/youtube-axi")])
    assert cli.run(["--compact"]) == 0
    assert capsys.readouterr().out == example


def test_the_compact_view_survives_an_unreadable_cache(capsys, monkeypatch):
    def refuse(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli.FileCache, "entries", refuse)
    code, out = run(capsys, "--compact")
    assert code == 0
    assert list(out) == ["bin", "description", "help"]


def test_the_home_view_without_a_cache(capsys):
    _, out = run(capsys)
    assert (out["cached"], out["videos"]) == (0, [])


def test_the_home_view_survives_an_unreadable_cache(capsys, monkeypatch):
    def refuse(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli.FileCache, "entries", refuse)
    code, out = run(capsys)
    assert code == 0
    assert "cached" not in out and "videos" not in out


def test_fixtures_contain_no_stream_url():
    for path in FIXTURES.glob("*/info.json"):
        data = copy.deepcopy(json.loads(path.read_text()))
        for fmt in data.get("formats", []):
            url = fmt["url"]
            assert (
                "sn-fixture" in url
                or "ytimg.com" in url
                or (url.startswith("https://stream.invalid/"))
            )
