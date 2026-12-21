"""Live streams, premieres and streams that are not processed.

The fixtures are made by hand from the fields of Chapters001: `LiveNow0001`
(`is_live`, duration null, a caption track), `Upcoming001` (`is_upcoming`
with `release_timestamp`), `Upcoming002` (`is_upcoming` without it) and
`PostLive001` (`post_live`). No fixture has a stream URL. `video` shows the
metadata with the `live` field; the other commands name the state, and each
complete hint command operates.

The downloader refuses the metadata of a video that has not started.
`Upcoming003` and `Upcoming004` are downloader messages made by hand
in the form of yt-dlp 2026.10.26; they are not recorded. Each command gives
the relative start time of the YouTube message, and says when it was true.
"""

import json
import re

import pytest
from fake_downloader import FIXTURES
from test_full import FakeCutter
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.cache import FileCache
from youtube_axi.application.video import load_video, refresh_info
from youtube_axi.domain.failures import Failure, downloader_failure
from youtube_axi.domain.live import start_time

LIVE_NOW = "LiveNow0001"
STARTS = "Upcoming001"
NO_START = "Upcoming002"
POST_LIVE = "PostLive001"
COMMAND = re.compile(r"`youtube-axi ([^`]*)`")
NOW_HINT = (
    "No command of youtube-axi reads the captions, the frames or the comments "
    "of a video while it is live"
)
AFTER_END = "Run the same command again after the stream ends"
LATER = "Run the same command again later, after YouTube processes the stream"
NOT_PROCESSED = (
    "the live stream ended a short time ago and YouTube has not processed it"
)
# Each fixture: the `live` field, the cause in the signals, the error of the
# other commands, and the hint of the state.
STATES = {
    LIVE_NOW: ("now", "the video is live now", "this video is live now", NOW_HINT),
    STARTS: (
        "not started; it starts at 2026-11-20 18:00 UTC",
        "the video has not started",
        "this video has not started; it starts at 2026-11-20 18:00 UTC",
        AFTER_END,
    ),
    NO_START: (
        "not started; the start time is not known",
        "the video has not started",
        "this video has not started, and the start time is not known",
        AFTER_END,
    ),
    POST_LIVE: (
        "ended a short time ago; YouTube has not processed the stream",
        NOT_PROCESSED,
        "this live stream ended a short time ago, and YouTube has not processed it",
        LATER,
    ),
}
OTHER_COMMANDS = [
    ("transcript",),
    ("transcript", "--lang", "es"),
    ("find", "space"),
    ("frames",),
    ("frames", "--at", "0:10"),
    ("frames", "--by", "interval", "--full-size"),
    ("comments",),
]


@pytest.fixture(autouse=True)
def cutter(monkeypatch):
    monkeypatch.setattr(cli, "make_cutter", FakeCutter)


def run(capsys, *args):
    code = cli.run(list(args))
    return code, decode(capsys.readouterr().out)


def channel_hint(video_id):
    return (
        f"Run `youtube-axi channel {video_id}` to see the creator description, "
        "links and recent videos"
    )


def video_hint(video_id):
    return (
        f"Run `youtube-axi video {video_id}` to see the title, the channel and the "
        "description"
    )


def assert_hints_operate(capsys, hints):
    for hint in hints:
        for command in COMMAND.findall(hint):
            assert run(capsys, *command.split())[0] == 0, hint


@pytest.mark.parametrize("video_id", list(STATES))
def test_video_shows_the_metadata_and_names_the_state(
    capsys, fake, cache_home, video_id
):
    field, cause, _, hint = STATES[video_id]
    code, out = run(capsys, "video", video_id)
    assert code == 0
    assert out["video"]["live"] == field
    assert list(out["video"])[:4] == ["id", "title", "channel", "live"]
    assert out["video"]["channel"] == "Nia Brooks"
    assert out["video"]["duration"] == "unknown"
    assert out["signals"] == {
        name: f"not read ({cause})"
        for name in ("captions", "chapters", "heatmap", "comments", "storyboard")
    } | {"stream": f"not read ({cause})"}
    assert "chapters" not in out
    assert out["help"] == [hint, channel_hint(video_id)]
    # Only the metadata is requested: no captions, no storyboard, no stream.
    assert fake.calls == [("metadata", video_id)]
    assert not (cache_home / video_id).exists()
    assert_hints_operate(capsys, out["help"])


def test_the_metadata_of_a_live_video_is_requested_each_time(capsys, fake):
    run(capsys, "video", LIVE_NOW)
    run(capsys, "video", LIVE_NOW)
    assert fake.calls == [("metadata", LIVE_NOW)] * 2


def test_a_cut_description_of_a_live_video_gives_the_full_hint(capsys, fake):
    data = json.loads((FIXTURES / LIVE_NOW / "info.json").read_text())
    fake.infos[LIVE_NOW] = data | {"description": "x" * 600}
    code, out = run(capsys, "video", LIVE_NOW)
    assert code == 0
    assert out["video"]["description_size"] == "600 chars and 500 shown"
    assert out["help"] == [
        NOW_HINT,
        f"Run `youtube-axi video {LIVE_NOW} --full` to see the complete description",
        channel_hint(LIVE_NOW),
    ]


@pytest.mark.parametrize("command", OTHER_COMMANDS, ids=" ".join)
@pytest.mark.parametrize("video_id", list(STATES))
def test_the_other_commands_name_the_state(capsys, fake, cache_home, video_id, command):
    _, _, message, hint = STATES[video_id]
    name, *extra = command
    code, out = run(capsys, name, video_id, *extra)
    assert (code, out) == (1, {"error": message, "help": [hint, video_hint(video_id)]})
    assert {call[0] for call in fake.calls} == {"metadata"}
    assert not (cache_home / video_id).exists()
    assert_hints_operate(capsys, out["help"])


def test_channel_operates_for_a_live_video(capsys):
    code, out = run(capsys, "channel", LIVE_NOW)
    assert (code, out["channel"]["name"]) == (0, "Nia Brooks")


def test_new_metadata_that_is_live_is_not_kept(fake, cache_home):
    lesson = "Chapters001"
    load_video(lesson, fake, FileCache(cache_home))
    data = json.loads((FIXTURES / lesson / "info.json").read_text())
    fake.infos[lesson] = data | {"live_status": "is_live"}
    with pytest.raises(Failure, match=r"^this video is live now$"):
        refresh_info(lesson, fake, FileCache(cache_home))
    kept = json.loads((cache_home / lesson / "info.json").read_text())
    assert kept["live_status"] == "not_live"


@pytest.mark.parametrize("value", [None, "1795197600", True])
def test_a_start_time_that_is_not_a_number_is_not_known(value):
    assert start_time({"release_timestamp": value}) is None


REFUSED = {"Upcoming003": "3 hours", "Upcoming004": "2 days"}


def said(time):
    return (
        "this video has not started; when the command ran, YouTube said that "
        f"it starts in {time}"
    )


@pytest.mark.parametrize("command", [("video",), *OTHER_COMMANDS], ids=" ".join)
@pytest.mark.parametrize("video_id", list(REFUSED))
def test_a_refused_video_that_has_not_started_gives_the_time_of_youtube(
    capsys, fake, cache_home, video_id, command
):
    name, *extra = command
    code, out = run(capsys, name, video_id, *extra)
    assert (code, out) == (1, {"error": said(REFUSED[video_id]), "help": [AFTER_END]})
    assert fake.calls == [("metadata", video_id)]
    assert not (cache_home / video_id).exists()


@pytest.mark.parametrize(
    "reason,time",
    [
        ("This live event will begin in a few moments.", "a few moments"),
        ("This live event will begin in 1 minute.", "1 minute"),
        ("Premieres in an hour", "an hour"),
        ("This live event will begin in 45 seconds.", "45 seconds"),
    ],
)
def test_each_relative_time_of_youtube_is_kept(reason, time):
    text = f"ERROR: [youtube] x: {reason}"
    assert str(downloader_failure(text)) == said(time)


@pytest.mark.parametrize(
    "reason",
    ["Premiere will begin shortly", "This live event will begin in https://x.y"],
)
def test_a_message_without_a_relative_time_gives_no_time(reason):
    failure = downloader_failure(f"ERROR: [youtube] x: {reason}")
    assert str(failure) == "this video has not started"
