"""Caption responses and cache data that are not valid, on the fixtures.

An empty caption response is a state of the caption signal. Cached data
that is not valid is absent and is got again one time; data that stays not
valid is a structured error, and an unexpected error is never a traceback.
"""

import json

import pytest
from fake_downloader import FIXTURES
from test_frames import FakeCutter
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.application import video as video_use_case
from youtube_axi.domain.caption_record import SPACING

LESSON = "Chapters001"  # automatic captions in en, 9 chapters
OWNER = "UC0000KitchenBenchmark01"
EMPTY = "en (automatic), not available now (YouTube returned no data)"
OFFLINE = (
    "Run `youtube-axi doctor --offline` if you think that this result is incorrect"
)
AGAIN = "Run the same command again later; it requests the data again"
INVALID = {
    "error": "YouTube gave data for this video that is not valid",
    "help": [AGAIN, OFFLINE],
}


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


def info(video_id=LESSON):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def kinds(fake):
    return [kind for kind, _ in fake.calls]


def test_an_empty_caption_response_is_a_caption_state(capsys, fake, cache_home):
    fake.captions[LESSON] = b""
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out["transcript"]) == (0, EMPTY)
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["signals"]["captions"] == "en (automatic) size not read"
    assert out["signals"]["chapters"] == 9
    assert out["signals"]["storyboard"] == "160x90 and 1 frame per 4.9 s"
    assert (cache_home / LESSON / "info.json").exists()
    assert not (cache_home / LESSON / "captions.en.json3").exists()


def test_other_commands_operate_without_the_captions(capsys, fake, cutter):
    fake.captions[LESSON] = b""
    code, out = run(capsys, "frames", LESSON, "--by", "chapters")
    assert code == 0
    assert out["frames"] == "9 from chapters (the video has 9 chapters)"
    assert len(out["files"]) == 1
    assert out["captions"].startswith("en (automatic), not read (")
    assert [set(row) for row in out["moments"]] == [{"time", "chapter"}] * 9
    assert run(capsys, "comments", LESSON)[0] == 0
    assert run(capsys, "channel", LESSON)[0] == 0


def test_transcript_gives_the_state_and_a_later_call_fills_the_cache(
    capsys, test_clock, fake, cache_home
):
    fake.captions[LESSON] = b""
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out) == (
        0,
        {
            "transcript": EMPTY,
            "help": [
                (
                    f"Run `youtube-axi transcript {LESSON}` again later to request "
                    "the captions again"
                )
            ],
        },
    )
    # One metadata request and one caption request; no loop.
    assert kinds(fake) == ["metadata", "fetch"]
    del fake.captions[LESSON]
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out["transcript"]) == (0, "en (automatic)")
    # The cached metadata has a caption URL that did not expire.
    assert kinds(fake) == ["metadata", "fetch", "fetch"]
    assert (cache_home / LESSON / "captions.en.json3").exists()
    run(capsys, "video", LESSON)
    assert fake.requests == 3


def test_find_examines_the_description_and_gives_the_state(capsys, fake):
    fake.captions[LESSON] = b""
    code, out = run(capsys, "find", LESSON, "zzzz")
    assert code == 0
    assert out["matches"] == (
        "0 for 'zzzz' in the description (the captions are not available now)"
    )
    assert out["captions"] == EMPTY
    assert out["help"][0] == (
        f"Run `youtube-axi find {LESSON} zzzz` again later to also examine "
        "the transcript"
    )
    assert "note" not in out


@pytest.mark.parametrize(
    "body",
    [b"not json", b"[1]", b'{"events": "x"}', b'{"events": [{"segs": [1]}]}'],
)
def test_a_caption_response_that_is_not_valid_is_not_kept(
    capsys, fake, cache_home, body
):
    fake.captions[LESSON] = body
    code, out = run(capsys, "transcript", LESSON)
    assert code == 0
    assert out["transcript"] == (
        "en (automatic), not available now "
        "(YouTube returned caption data that is not valid)"
    )
    assert not (cache_home / LESSON / "captions.en.json3").exists()


def damage(cache_home, name, text):
    (cache_home / LESSON / name).write_text(text)


@pytest.mark.parametrize(
    "command,change",
    [
        ("video", {"subtitles": [1]}),
        ("transcript", {"chapters": "x"}),
        ("frames", {"formats": "x"}),
        ("video", {"heatmap": [{"value": "x"}]}),
        ("video", {"automatic_captions": {"en": [{"url": 1}]}}),
        ("frames", {"formats": [{"ext": "mhtml", "fragments": [1]}]}),
    ],
)
def test_cached_metadata_with_a_wrong_shape_is_got_again(
    capsys, fake, cache_home, cutter, command, change
):
    run(capsys, "video", LESSON)
    damage(cache_home, "info.json", json.dumps({**info(), **change}))
    code, _ = run(capsys, command, LESSON)
    assert code == 0
    assert kinds(fake).count("metadata") == 2
    assert json.loads((cache_home / LESSON / "info.json").read_text()) == info()


@pytest.mark.parametrize(
    "change", [{"subtitles": [1]}, {"chapters": "x"}, {"formats": "x"}]
)
def test_a_metadata_response_with_a_wrong_shape_is_an_error(
    capsys, fake, cache_home, change
):
    fake.infos[LESSON] = {**info(), **change}
    code, out = run(capsys, "video", LESSON)
    assert (code, out) == (1, INVALID)
    assert not cache_home.exists()


def test_a_truncated_info_json_is_got_again_one_time(capsys, fake, cache_home):
    run(capsys, "video", LESSON)
    raw = (cache_home / LESSON / "info.json").read_text()
    damage(cache_home, "info.json", raw[: len(raw) // 2])
    code, out = run(capsys, "video", LESSON)
    assert (code, out["video"]["id"]) == (0, LESSON)
    assert kinds(fake) == ["metadata"] * 2


def test_cached_data_that_stays_not_valid_is_a_structured_error(
    capsys, fake, monkeypatch, cache_home
):
    run(capsys, "video", LESSON)
    damage(cache_home, "info.json", "{")
    monkeypatch.setattr(fake, "metadata", lambda video_id: b'{"chapters": "x"}')
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out) == (1, INVALID)
    # The response that is not valid is not kept.
    assert (cache_home / LESSON / "info.json").read_text() == "{"


def test_a_damaged_caption_file_is_got_again(capsys, test_clock, fake, cache_home):
    run(capsys, "transcript", LESSON)
    damage(cache_home, "captions.en.json3", '{"events": [')
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out["transcript"]) == (0, "en (automatic)")
    assert kinds(fake) == ["metadata", "fetch", "fetch"]
    assert json.loads((cache_home / LESSON / "captions.en.json3").read_text())


def test_damaged_channel_data_is_got_again(capsys, fake, cache_home):
    run(capsys, "channel", OWNER)
    (cache_home / OWNER / "channel.json").write_text('{"channel_id": ')
    code, out = run(capsys, "channel", OWNER)
    assert out["channel"]["id"] == OWNER
    assert code == 0
    assert kinds(fake) == ["channel", "channel"]


def test_channel_data_with_a_wrong_shape_is_an_error(capsys, fake):
    fake.channels[OWNER] = {"channel_id": OWNER, "entries": 5}
    code, out = run(capsys, "channel", OWNER)
    assert (code, out) == (
        1,
        {"error": "the data of this channel is not valid", "help": [AGAIN, OFFLINE]},
    )


def test_an_unexpected_error_is_a_structured_error(capsys, monkeypatch):
    def broken(*args):
        raise KeyError("secret detail")

    monkeypatch.setattr(video_use_case, "caption_track", broken)
    with pytest.raises(SystemExit) as stop:
        cli.run(["video", LESSON])
    captured = capsys.readouterr()
    assert stop.value.code == 1
    assert captured.err == ""
    assert "Traceback" not in captured.out
    assert decode(captured.out) == {
        "error": "an unexpected error stopped the command (KeyError)",
        "help": [
            (
                "Run `youtube-axi cache clear` to remove the cached data, then run "
                "the same command again"
            ),
            OFFLINE,
        ],
    }


def test_the_home_view_and_cache_count_a_damaged_entry_the_same(capsys, cache_home):
    run(capsys, "video", LESSON)
    damage(cache_home, "info.json", "{")
    _, home = run(capsys)
    _, cache = run(capsys, "cache")
    assert home["cached"] == cache["videos"] == 1
    assert home["videos"] == []


def test_the_same_language_is_not_requested_again_in_one_call(capsys, fake):
    fake.captions[LESSON] = b""
    code, out = run(capsys, "transcript", LESSON, "--lang", "en")
    assert (code, out["transcript"]) == (0, EMPTY)
    assert out["help"][0].startswith(f"Run `youtube-axi transcript {LESSON} --lang en`")
    assert kinds(fake) == ["metadata", "fetch"]


def test_the_home_view_counts_an_entry_that_it_cannot_read(capsys, cache_home):
    (cache_home / LESSON / "info.json").mkdir(parents=True)
    (cache_home / LESSON / "info.json" / "x").write_text("x")
    _, home = run(capsys)
    assert (home["cached"], home["videos"]) == (1, [])
