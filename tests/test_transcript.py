"""`transcript` and its domain rules, on the fixtures in tests/fixtures/."""

import json
import types

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli, domain
from youtube_axi.domain.caption_record import SPACING
from youtube_axi.ports import DownloadError

LESSON = "Chapters001"  # automatic captions of the first 3 chapters, 9 chapters
SONG = "ManualCap01"  # manual captions, no chapters
SILENT = "SmallVid001"  # no captions
EXPIRE = 1794564241  # the `expire` value of the caption URLs of SONG
USAGE = (
    "youtube-axi transcript <video> [--chapter <n> | --from <time> --to <time>]"
    " [--full] [--lang <code>] [--timestamps] [--retry] [--local] [--help]"
)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Fix the time one hour before the caption URLs of the fixtures expire."""
    now = types.SimpleNamespace(value=EXPIRE - 3600)
    monkeypatch.setattr(cli, "time", types.SimpleNamespace(time=lambda: now.value))
    return now


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def captions(video_id):
    return json.loads((FIXTURES / video_id / "captions.en.json3").read_text())


def long_captions(copies=3):
    """The automatic captions of LESSON, repeated each 3:49 from 0:00.

    The fixture covers only 3:49 of 11:22. Three copies make a transcript of
    more than 6000 characters over the whole video. Each copy gets a distinct
    marker so later parts do not repeat the exact paragraph text of earlier
    parts.
    """
    events = []
    for copy in range(copies):
        for event in captions(LESSON)["events"]:
            moved = dict(event, tStartMs=event.get("tStartMs", 0) + copy * 229_000)
            segs = moved.get("segs")
            if copy and segs:
                moved = dict(moved, segs=[dict(seg) for seg in segs])
                moved["segs"][-1] = dict(
                    moved["segs"][-1],
                    utf8=moved["segs"][-1].get("utf8", "") + f" copy{copy}",
                )
            events.append(moved)
    return json.dumps({"events": events}).encode()


def paragraphs(video_id, automatic):
    return domain.paragraphs(captions(video_id), automatic)


def test_automatic_captions_show_completely(capsys, fake):
    code, out = run(capsys, "transcript", LESSON)
    assert code == 0
    assert out["transcript"] == "en (automatic)"
    assert out["size"] == "3775 chars"
    assert "shown" not in out and "help" not in out
    assert out["text"][0].startswith(
        "greetings this is Nia Brooks speaking from the kitchen bench"
    )
    starts = tuple(c["start_time"] for c in info(LESSON)["chapters"])
    expected = domain.paragraphs(captions(LESSON), True, starts)
    assert out["text"] == [item.text for item in expected]
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"]


def test_manual_captions_show_completely(capsys):
    code, out = run(capsys, "transcript", SONG)
    assert code == 0
    assert out["transcript"] == "en (manual)"
    assert out["text"][0] == "[♪♪♪]"
    assert out["text"][1].startswith(
        "♪ Soft rain taps the copper roof ♪ ♪ Puddles bloom along the lane ♪"
    )
    assert out["size"] == f"{domain.text_size(paragraphs(SONG, False))} chars"


def test_the_flattened_automatic_captions_have_no_repeated_line():
    lines = [text for _, _, text in domain._events(captions(LESSON), True)]
    assert len(lines) == len(set(lines))
    flat = domain.caption_text(captions(LESSON), True)
    assert "\n" not in flat
    assert (
        flat.count("greetings this is Nia Brooks speaking from the kitchen bench") == 1
    )


def test_rolling_duplicates_of_automatic_captions_are_removed():
    # Variant: roll-up events that show the line before again, and a line
    # that grows in place, as in other automatic tracks.
    rolling = {
        "events": [
            {"tStartMs": 0, "segs": [{"utf8": "the first line"}]},
            {"tStartMs": 1000, "segs": [{"utf8": "the first line\nthe second"}]},
            {"tStartMs": 2000, "segs": [{"utf8": "the first line\nthe second"}]},
            {"tStartMs": 3000, "segs": [{"utf8": "the second line"}]},
            {"tStartMs": 3500, "segs": [{"utf8": "the second line\nthe third"}]},
        ]
    }
    assert domain.caption_text(rolling, True) == (
        "the first line the second line the third"
    )
    # A manual track keeps a repeated line: a chorus is not a duplicate.
    assert domain.caption_text(rolling, False).count("the first line") == 3


def test_a_paragraph_starts_at_a_pause_and_before_500_characters():
    items = paragraphs(LESSON, True)
    assert all(len(item.text) <= domain.PARAGRAPH_LIMIT for item in items)
    assert len(items) > 3
    # SONG has a pause of more than 2 s after the first event.
    first, second = paragraphs(SONG, False)[:2]
    assert (first.start, first.text) == (1.36, "[♪♪♪]")
    assert second.start == 18.64


def test_a_paragraph_starts_at_each_chapter():
    starts = tuple(c["start_time"] for c in info(LESSON)["chapters"])
    items = domain.paragraphs(captions(LESSON), True, starts)
    events = domain._events(captions(LESSON), True)
    for chapter in starts[1:3]:
        first = min(start for start, _, _ in events if start >= chapter)
        assert first in [item.start for item in items]


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("0", 0), ("272", 272), ("4:32", 272), ("0:05", 5), ("1:04:32", 3872)],
)
def test_the_time_parser(text, seconds):
    assert domain.parse_time(text) == seconds


@pytest.mark.parametrize("text", ["", "4:5", "1:60", "-1", "1.5", "1:00:00:00", "a"])
def test_the_time_parser_rejects_other_forms(text):
    with pytest.raises(ValueError, match="use seconds, m:ss or h:mm:ss"):
        domain.parse_time(text)


def test_a_chapter_with_timestamps(capsys):
    code, out = run(capsys, "transcript", LESSON, "--chapter", "2", "--timestamps")
    assert code == 0
    assert out["shown"] == "chapter 2, 0:36-1:45, Feeding the culture"
    assert out["size"].startswith("3775 chars and ")
    assert out["text"][0].startswith(
        "0:36 this quiet bake is the kindest morning ritual for tired cooks"
    )
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --chapter 3 --timestamps` to read"
            " the next chapter"
        ),
        (
            f"Run `youtube-axi transcript {LESSON} --full --timestamps` to read all"
            " 3775 chars (about 900 tokens)"
        ),
        (
            f"If you can read images, run `youtube-axi frames {LESSON} --at 0:36` "
            "to see 5 frames of 160x90 near 0:36 on 1 contact sheet, about 25000 bytes"
        ),
    ]


def test_a_time_range(capsys):
    code, out = run(capsys, "transcript", LESSON, "--from", "1:00", "--to", "120")
    assert code == 0
    assert out["shown"] == "1:00-2:00"
    assert out["text"][0].startswith(
        "the crust turns deep brown and the crumb stays open with a gentle sour note"
    )
    shown = int(out["size"].split(" and ")[1].split()[0])
    assert shown == domain.text_size(
        [domain.Paragraph(0, text) for text in out["text"]]
    )
    assert out["help"][0] == (
        f"Run `youtube-axi transcript {LESSON} --from 2:00 --to 3:00`"
        " to read the next part"
    )


def test_a_range_from_a_time_to_the_end(capsys):
    code, out = run(capsys, "transcript", LESSON, "--from", "3:40")
    assert code == 0
    assert out["shown"] == "3:40-11:22"
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --full` to read all 3775 chars"
            " (about 900 tokens)"
        )
    ]
    code, out = run(capsys, "transcript", LESSON, "--to", "10:00")
    assert out["shown"] == "0:00-10:00"
    assert out["help"][0] == (
        f"Run `youtube-axi transcript {LESSON} --from 10:00` to read the next part"
    )


def test_a_long_transcript_shows_whole_chapters_to_6000_characters(capsys, fake):
    # Variant of LESSON: the caption track covers the whole video.
    fake.captions[LESSON] = long_captions()
    code, out = run(capsys, "transcript", LESSON)
    assert code == 0
    total = int(out["size"].split()[0])
    assert total > domain.TRANSCRIPT_LIMIT
    assert out["shown"] == "chapters 1-4, 0:00-5:05"
    assert out["text"][0].startswith(
        "greetings this is Nia Brooks speaking from the kitchen bench"
    )
    assert [row["n"] for row in out["chapters"]] == list(range(5, 10))
    shown = int(out["size"].split(" and ")[1].split()[0])
    assert shown <= domain.TRANSCRIPT_LIMIT
    # Chapter 5 does not fit: the part does not cut it.
    assert shown + 1 + out["chapters"][0]["chars"] > domain.TRANSCRIPT_LIMIT
    sizes = sum(row["chars"] for row in out["chapters"])
    assert shown + sizes + len(out["chapters"]) == total
    assert out["help"] == [
        f"Run `youtube-axi transcript {LESSON} --chapter 5` to read the next chapter",
        (
            f"Run `youtube-axi transcript {LESSON} --full` to read all {total} chars"
            f" (about {domain.tokens(total)} tokens)"
        ),
    ]
    code, out = run(capsys, "transcript", LESSON, "--full")
    assert int(out["size"].split()[0]) == total
    assert "shown" not in out and "help" not in out


def test_a_first_chapter_above_6000_characters_shows_that_chapter(capsys, fake):
    # Variant of LESSON: chapter 1 covers 0:00-10:00, more than 6000 chars.
    variant = info(LESSON)
    variant["chapters"] = [
        {"start_time": 0, "end_time": 600, "title": "The long first part"},
        {"start_time": 600, "end_time": 682, "title": "The end"},
    ]
    fake.infos[LESSON] = variant
    fake.captions[LESSON] = long_captions()
    code, out = run(capsys, "transcript", LESSON)
    assert code == 0
    assert out["shown"] == "chapter 1, 0:00-10:00, The long first part"
    shown = int(out["size"].split(" and ")[1].split()[0])
    assert shown > domain.TRANSCRIPT_LIMIT
    assert [row["n"] for row in out["chapters"]] == [2]
    assert out["help"][0].endswith("--chapter 2` to read the next chapter")


def test_a_long_transcript_without_chapters_shows_6000_characters(capsys, fake):
    # Variant of LESSON without chapters, and with captions for the whole video.
    variant = info(LESSON)
    # Four copies of 3:49 make three parts of a maximum of 6000 characters.
    variant.update(chapters=None, duration=916)
    fake.infos[LESSON] = variant
    fake.captions[LESSON] = long_captions(4)
    code, out = run(capsys, "transcript", LESSON)
    assert code == 0
    total, _, rest = out["size"].partition(" chars and ")
    shown = int(rest.split()[0])
    assert shown <= domain.TRANSCRIPT_LIMIT < int(total)
    assert "chapters" not in out
    start, _, end = out["shown"].partition("-")
    assert start == "0:00"
    hint = out["help"][0]
    assert hint.startswith(f"Run `youtube-axi transcript {LESSON} --from {end} --to ")
    tokens = domain.tokens(int(total))
    assert out["help"][1].endswith(f"to read all {total} chars (about {tokens} tokens)")
    # The next part starts where this part ends, and has a maximum of 6000 too.
    flags = hint.split("`")[1].split()[3:]
    code, following = run(capsys, "transcript", LESSON, *flags)
    assert code == 0
    assert following["shown"] == f"{flags[1]}-{flags[3]}"
    size = int(following["size"].split(" and ")[1].split()[0])
    assert 0 < size <= domain.TRANSCRIPT_LIMIT
    assert following["text"][0] not in out["text"]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (
            ["--from", "11:22"],
            "--from 11:22 is at or after the end of the video (11:22)",
        ),
        (["--from", "1:00:00"], "--from 1:00:00 is at or after the end of the video"),
        (["--to", "11:23"], "--to 11:23 is after the end of the video (11:22)"),
        (["--chapter", "10"], "this video has no chapter 10; it has 9 chapters"),
    ],
)
def test_a_range_outside_the_video_is_a_usage_error(capsys, args, message):
    code, out = run(capsys, "transcript", LESSON, *args)
    assert code == 2
    assert out["error"].startswith(message)
    assert out["usage"] == USAGE


def test_a_chapter_of_a_video_without_chapters_is_a_usage_error(capsys):
    code, out = run(capsys, "transcript", SONG, "--chapter", "1")
    assert (code, out["error"]) == (
        2,
        "this video has no chapter 1; it has no chapters",
    )


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--chapter", "2", "--from", "1:00"], "--chapter cannot be used together"),
        (["--chapter", "2", "--to", "1:00"], "--chapter cannot be used together"),
        (["--full", "--chapter", "1"], "--full cannot be used together"),
        (["--full", "--from", "0:10"], "--full cannot be used together"),
        (["--full", "--to", "0:10"], "--full cannot be used together"),
        (["--from", "2:00", "--to", "1:00"], "--from must be before --to"),
        (["--from", "1:00", "--to", "60"], "--from must be before --to"),
        (["--from", "1:5"], "invalid --from '1:5': use seconds, m:ss or h:mm:ss"),
        (["--to=x"], "invalid --to 'x': use seconds, m:ss or h:mm:ss"),
        (["--chapter", "0"], "invalid --chapter '0': use a number from 1"),
        (["--chapter", "two"], "invalid --chapter 'two': use a number from 1"),
        (["--lang", "e n"], "invalid --lang 'e n': use a code like en"),
        (["--chapter"], "--chapter needs a value"),
        (["--lang="], "invalid --lang '': use a code like en"),
        (["--timestamps=yes"], "--timestamps takes no value"),
        (["--bogus"], "unknown flag --bogus for `youtube-axi transcript`"),
    ],
)
def test_each_invalid_flag_is_a_usage_error_before_any_request(
    capsys, fake, args, message
):
    code, out = run(capsys, "transcript", LESSON, *args)
    assert code == 2
    assert out["error"].startswith(message)
    assert out["flags"] == [
        "--chapter",
        "--from",
        "--to",
        "--full",
        "--lang",
        "--timestamps",
        "--retry",
        "--local",
        "--help",
    ]
    assert fake.requests == 0


def test_an_absent_language_lists_the_languages(capsys):
    code, out = run(capsys, "transcript", SONG, "--lang", "fr")
    assert code == 0
    assert out == {
        "transcript": "0 caption tracks in fr for this video",
        "languages": ["en", "de-DE", "ja", "pt-BR", "es-419", "en-orig"],
        "help": [
            f"Run `youtube-axi transcript {SONG} --lang en` to read the captions in en"
        ],
    }


def test_a_video_without_captions_is_an_empty_state(capsys, fake):
    for args in ([], ["--lang", "en"]):
        code, out = run(capsys, "transcript", SILENT, *args)
        assert (code, out) == (
            0,
            {
                "transcript": "0 caption tracks for this video",
                "help": [
                    (
                        f"Run `youtube-axi video {SILENT}` to see the description and"
                        " the chapters"
                    )
                ],
            },
        )
    assert fake.calls == [("metadata", SILENT)]


def test_a_second_call_makes_no_request(capsys, fake, cache_home):
    run(capsys, "video", LESSON)
    # video sends no caption request; transcript sends one.
    assert fake.requests == 1
    first = run(capsys, "transcript", LESSON, "--chapter", "2")
    second = run(capsys, "transcript", f"https://youtu.be/{LESSON}", "--chapter", "2")
    assert first == second
    assert fake.requests == 2


def test_a_different_language_is_got_one_time(capsys, test_clock, fake, cache_home):
    # Variant of SONG: the German track is the English track with other text.
    german = captions(SONG)
    german["events"][1]["segs"] = [{"utf8": "Wir sind keine Fremden"}]
    run(capsys, "transcript", SONG)
    fake.captions[SONG] = json.dumps(german).encode()
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", SONG, "--lang", "de", "--timestamps")
    assert code == 0
    assert out["transcript"] == "de-DE (manual)"
    assert out["text"][1].startswith("0:18 Wir sind keine Fremden")
    kinds = [(kind, "lang=de-DE" in url) for kind, url in fake.calls]
    assert kinds == [("metadata", False), ("fetch", False), ("fetch", True)]
    again = run(capsys, "transcript", SONG, "--lang", "de-DE", "--timestamps")
    assert again == (code, out)
    assert len(fake.calls) == 3
    assert (cache_home / SONG / "captions.de-DE.json3").exists()


def test_an_expired_caption_url_gets_new_metadata_first(
    capsys, test_clock, fake, clock
):
    run(capsys, "transcript", SONG)
    fake.captions[SONG] = json.dumps(captions(SONG)).encode()
    clock.value = EXPIRE + 1
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", SONG, "--lang", "ja")
    assert code == 0
    assert out["transcript"] == "ja (manual)"
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"] * 2


def test_an_expired_url_without_the_language_in_the_new_metadata(capsys, fake, clock):
    run(capsys, "transcript", SONG)
    variant = info(SONG)
    del variant["subtitles"]["ja"]
    fake.infos[SONG] = variant
    clock.value = EXPIRE + 1
    code, out = run(capsys, "transcript", SONG, "--lang", "ja")
    assert code == 0
    assert out["transcript"] == "0 caption tracks in ja for this video"
    assert "ja" not in out["languages"]


def test_a_failed_request_for_a_language_is_a_caption_state(capsys, test_clock, fake):
    run(capsys, "transcript", SONG)
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", SONG, "--lang", "ja")
    assert code == 0
    assert out == {
        "transcript": "ja (manual), not available now (cannot reach YouTube)",
        "help": [
            (
                f"Run `youtube-axi transcript {SONG} --lang ja` again later to request "
                "the captions again"
            )
        ],
    }


def test_a_failed_metadata_request_for_a_language_is_an_error(
    capsys, fake, clock, monkeypatch
):
    run(capsys, "transcript", SONG)
    clock.value = EXPIRE + 1

    def refuse(video_id):
        raise DownloadError("network failure")

    monkeypatch.setattr(fake, "metadata", refuse)
    code, out = run(capsys, "transcript", SONG, "--lang", "ja")
    assert (code, out["error"]) == (1, "cannot reach YouTube")


@pytest.mark.parametrize(
    ("code", "key"),
    [("en", "en"), ("en-US", "en"), ("EN", "en"), ("de", "de-DE"), ("pt", "pt-BR")],
)
def test_the_language_compares_the_primary_subtag(code, key):
    track = domain.language_track(info(SONG), code)
    assert track is not None
    assert (track.language, track.kind) == (key, "manual")
    automatic = domain.language_track(info(LESSON), code)
    assert automatic is None or (automatic.language, automatic.kind) == (
        "en",
        "automatic",
    )


def test_expired_reads_the_expire_parameter():
    url = info(SONG)["subtitles"]["en"][0]["url"]
    assert not domain.expired(url, EXPIRE - 1)
    assert domain.expired(url, EXPIRE)
    assert not domain.expired("https://example.invalid/track", EXPIRE)


def test_transcript_help(capsys):
    code, out = run(capsys, "transcript", "--help")
    assert code == 0
    assert out["usage"] == USAGE
    assert [row["flag"] for row in out["flags"]] == [
        "--chapter <n>",
        "--from <time>",
        "--to <time>",
        "--full",
        "--lang <code>",
        "--timestamps",
        "--retry",
        "--local",
        "--help",
    ]
    assert len(out["examples"]) == 3
