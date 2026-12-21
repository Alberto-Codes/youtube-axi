"""`comments` and the comment signal of `video`, on the fixtures in tests/fixtures/.

Chapters001 has 100 top comments, 7 of which cite a timestamp. ManualCap01 has
20 top comments without a timestamp. SmallVid001 has 3 top comments. Each
other case is a variant that a test derives from these fixtures.
"""

import json

import pytest
from fake_downloader import FIXTURES
from test_video import FIND_HINT, TRANSCRIPT_HINT, channel_hint, image_hint
from toon_decoder import decode

from youtube_axi import cli, domain
from youtube_axi.adapters import downloader
from youtube_axi.domain.failures import LIMIT_MESSAGE, WAIT_HINT
from youtube_axi.ports import DownloadError, ProgramRun

LESSON = "Chapters001"
CITED = [
    ("1:40", "@viewer-example-011"),
    ("7:37", "@viewer-example-016"),
    ("4:32", "@viewer-example-027"),
    ("4:28", "@viewer-example-049"),
    ("3:28", "@viewer-example-054"),
    ("2:18", "@viewer-example-077"),
    ("7:37", "@viewer-example-093"),
]


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def fixture(video_id, name):
    return json.loads((FIXTURES / video_id / name).read_text())


def comment(text, likes=1, **extra):
    return {"author": "@viewer", "like_count": likes, "text": text, **extra}


def test_the_top_comments_are_a_cut_list_with_the_total_and_the_hints(capsys, fake):
    code, out = run(capsys, "comments", LESSON)
    assert code == 0
    assert out["comments"] == (
        "20 top-level comments of about 1600 total with replies (YouTube can round it)"
    )
    first = fixture(LESSON, "comments.json")["comments"][0]
    assert out["top"][0] == {
        "author": "@viewer-example-001",
        "likes": 2900,
        "text": " ".join(first["text"].split()),
    }
    assert len(out["top"]) == 20
    cut = [row["text"] for row in out["top"] if row["text"].endswith(" ...")]
    assert len(cut) == 4, "4 of the first 20 comments have more than 200 characters"
    assert max(len(text) for text in cut) <= 200
    assert out["top"][4]["text"] == (
        "This talk is a clear walkthrough of why a stalled preferment chain "
        "matters for anyone who bakes systems. It covers noisy jars, heat "
        "limits, confused timers, forced restarts, and the need for a ..."
    )
    assert out["help"] == [
        f"Run `youtube-axi comments {LESSON} --limit 40` to see more comments",
        (
            f"Run `youtube-axi comments {LESSON} --full` "
            "to see the complete text of each comment"
        ),
    ]
    # No caption request for a cold video.
    assert [kind for kind, _ in fake.calls] == ["metadata", "comments"]
    assert fake.limits == [100], "sort top, a cap of 100, no replies"


def test_full_shows_the_complete_text(capsys):
    code, out = run(capsys, "comments", LESSON, "--full", "--limit", "100")
    assert code == 0
    assert out["comments"] == (
        "100 top-level comments of about 1600 total with replies (YouTube can round it)"
    )
    assert max(len(row["text"]) for row in out["top"]) > 200
    assert not any(row["text"].endswith(" ...") for row in out["top"])
    assert out["help"] == [
        f"Run `youtube-axi comments {LESSON} --limit 200` to see more comments"
    ]


def test_comments_that_cite_timestamps(capsys):
    code, out = run(capsys, "comments", LESSON, "--timestamps")
    assert code == 0
    assert out["comments"] == "7 of 7 with timestamps in the top 100"
    assert [(row["times"], row["author"]) for row in out["top"]] == CITED
    assert out["help"] == [
        (
            f"Run `youtube-axi comments {LESSON} --timestamps --full` "
            "to see the complete text of each comment"
        )
    ]


def test_a_cut_list_of_comments_with_timestamps(capsys):
    code, out = run(capsys, "comments", LESSON, "--timestamps", "--limit=5")
    assert code == 0
    assert out["comments"] == "5 of 7 with timestamps in the top 100"
    assert [(row["times"], row["author"]) for row in out["top"]] == CITED[:5]
    assert out["help"] == [
        (
            f"Run `youtube-axi comments {LESSON} --timestamps --limit 7` "
            "to see more comments"
        )
    ]


def test_comments_without_timestamps(capsys):
    code, out = run(capsys, "comments", "ManualCap01", "--timestamps")
    assert code == 0
    assert out["comments"] == "0 with timestamps in the top 20"
    assert out["top"] == []
    assert out["help"] == [
        "Run `youtube-axi comments ManualCap01` to see the top comments"
    ]


def test_a_video_with_replies_gives_the_replies_not_shown(capsys):
    # SmallVid001: 3 top-level comments of a total of 15. The request asks
    # for no reply, so the cache has all top-level comments and 12 replies
    # are not shown.
    code, out = run(capsys, "comments", "SmallVid001")
    assert code == 0
    assert out["comments"] == (
        "3 of 3 top-level comments, about 12 replies not shown "
        "(about 15 total, YouTube can round it)"
    )
    assert [row["text"] for row in out["top"]] == [
        "Sample top-level note from the uploader.",
        "Second top-level note for the fixture.",
        "Fixture probe.",
    ]
    assert "help" not in out, "the cache has every top comment, no text is cut"


def test_one_cut_row_gives_the_mark_and_the_full_hint(capsys, fake):
    # Variant of Chapters001: all 2 top-level comments, one of 250 characters.
    long = "word " * 50
    fake.comment_lists[LESSON] = [comment(long), comment("short")]
    _, out = run(capsys, "comments", LESSON)
    assert out["comments"] == (
        "2 of 2 top-level comments, about 1598 replies not shown "
        "(about 1600 total, YouTube can round it)"
    )
    assert [row["text"] for row in out["top"]] == [
        " ".join(["word"] * 39) + " ...",
        "short",
    ]
    assert len(out["top"][0]["text"]) == 198, "cut at a space, 200 with the mark"
    assert out["help"] == [
        (
            f"Run `youtube-axi comments {LESSON} --full` "
            "to see the complete text of each comment"
        )
    ]


def test_a_text_without_spaces_is_cut_at_the_limit(capsys, fake):
    fake.comment_lists[LESSON] = [comment("x" * 300)]
    _, out = run(capsys, "comments", LESSON)
    assert out["top"][0]["text"] == "x" * 196 + " ..."


def test_no_reply_when_the_total_is_the_number_of_comments(capsys, fake):
    # Variant of SmallVid001: a total of 3 for 3 top-level comments.
    variant = fixture("SmallVid001", "info.json")
    variant["comment_count"] = 3
    fake.infos["SmallVid001"] = variant
    _, out = run(capsys, "comments", "SmallVid001", "--limit", "2")
    assert out["comments"] == (
        "2 of 3 top-level comments (about 3 total, YouTube can round it)"
    )
    assert out["help"] == [
        "Run `youtube-axi comments SmallVid001 --limit 4` to see more comments"
    ], "no text is cut: no --full hint"


def test_a_timestamp_larger_than_the_duration_is_ignored(capsys, fake):
    # Variant of Chapters001 (11:22): one comment cites a time after the end.
    fake.comment_lists[LESSON] = [
        comment("the best part is 12:30 and 1:02:03"),
        comment("see 11:22, and again at 0:05, 11:22 and 1:2:3:45"),
    ]
    code, out = run(capsys, "comments", LESSON, "--timestamps")
    assert code == 0
    assert out["comments"] == "1 of 1 with timestamps in the top 2"
    assert out["top"][0]["times"] == "11:22 0:05"


def test_timestamps_rule():
    assert domain.timestamps("at 4:32, 1:04:32 and 04:32", 4000) == (272, 3872)
    assert domain.timestamps("12:30 and 99:59", 682) == ()
    assert domain.timestamps("12:30 and 99:59", None) == (750, 5999)
    assert domain.timestamps("16:9, 1:2:3:45, 10:60, 3:281", 4000) == ()


def test_comments_that_are_off_are_a_definite_empty_state(capsys, fake, cache_home):
    # Variant of Chapters001 with comments off: no total and no comment.
    variant = fixture(LESSON, "info.json")
    del variant["comment_count"]
    fake.infos[LESSON] = variant
    fake.comment_lists[LESSON] = []
    code, out = run(capsys, "comments", LESSON)
    assert (code, out) == (0, {"comments": "0 (comments are off for this video)"})
    _, out = run(capsys, "video", LESSON)
    assert out["signals"]["comments"] == "0 (comments are off for this video)"
    assert out["help"] == [
        TRANSCRIPT_HINT.format(LESSON),
        FIND_HINT.format(LESSON),
        channel_hint(LESSON),
        image_hint(LESSON),
    ], "no comments hint: comments off"
    run(capsys, "comments", LESSON, "--timestamps")
    assert fake.limits == [100], "the empty result is in the cache"


def test_a_total_without_comments(capsys, fake):
    fake.comment_lists[LESSON] = []
    _, out = run(capsys, "comments", LESSON)
    assert out == {"comments": "0 (YouTube gave no comment for this video)"}


def test_metadata_without_a_total(capsys, fake):
    # Variant of ManualCap01 without comment_count.
    variant = fixture("ManualCap01", "info.json")
    del variant["comment_count"]
    fake.infos["ManualCap01"] = variant
    _, out = run(capsys, "comments", "ManualCap01", "--limit", "5")
    assert out["comments"] == "5 of 20 top-level comments, no total in the metadata"
    _, out = run(capsys, "video", "ManualCap01")
    assert out["signals"]["comments"] == (
        "no total in the metadata, 0 with timestamps in the top 20"
    )


def lesson_without_a_total(fake):
    # Variant of Chapters001 without comment_count.
    variant = fixture(LESSON, "info.json")
    del variant["comment_count"]
    fake.infos[LESSON] = variant


def test_a_full_request_without_a_total_gives_the_limit_hint(capsys, fake):
    lesson_without_a_total(fake)
    _, out = run(capsys, "comments", LESSON, "--limit", "100")
    assert fake.limits == [100]
    assert out["comments"] == (
        "100 of 100 top-level comments, no total in the metadata, "
        "more comments can exist"
    )
    assert out["help"][0] == (
        f"Run `youtube-axi comments {LESSON} --limit 200` to see more comments"
    )


def test_a_short_request_without_a_total_gives_no_limit_hint(capsys, fake):
    lesson_without_a_total(fake)
    fake.comment_lists[LESSON] = fixture(LESSON, "comments.json")["comments"][:60]
    _, out = run(capsys, "comments", LESSON, "--limit", "100")
    assert fake.limits == [100]
    assert out["comments"] == "60 of 60 top-level comments, no total in the metadata"
    assert not any("--limit 200" in hint for hint in out.get("help", []))
    assert not any("more comments" in hint for hint in out.get("help", []))


def test_replies_are_left_out(capsys, fake):
    fake.comment_lists[LESSON] = [
        comment("a top comment at 1:00"),
        comment("a reply at 2:00", parent="Ugx123"),
        comment("a comment without likes", likes=None),
    ]
    _, out = run(capsys, "comments", LESSON)
    assert [(row["text"], row["likes"]) for row in out["top"]] == [
        ("a top comment at 1:00", 1),
        ("a comment without likes", 0),
    ]


def test_the_video_signal_changes_after_comments(capsys, fake, cache_home):
    _, before = run(capsys, "video", LESSON)
    assert before["signals"]["comments"] == (
        "about 1600 total (YouTube can round it) and timestamps not read"
    )
    assert before["help"] == [
        TRANSCRIPT_HINT.format(LESSON),
        FIND_HINT.format(LESSON),
        channel_hint(LESSON),
        (
            f"Run `youtube-axi comments {LESSON}` to see the top comments "
            "and the timestamps that they cite"
        ),
        image_hint(LESSON),
    ]
    info = (cache_home / LESSON / "info.json").read_bytes()
    run(capsys, "comments", LESSON)
    assert (cache_home / LESSON / "info.json").read_bytes() == info
    requests = fake.requests
    _, after = run(capsys, "video", LESSON)
    assert fake.requests == requests, "video reads the comments from the cache"
    assert after["signals"]["comments"] == (
        "about 1600 total, 7 with timestamps in the top 100"
    )
    assert after["help"] == [
        TRANSCRIPT_HINT.format(LESSON),
        FIND_HINT.format(LESSON),
        channel_hint(LESSON),
        (
            f"Run `youtube-axi comments {LESSON} --timestamps` "
            "to see the 7 comments that cite a timestamp"
        ),
        image_hint(LESSON),
    ]


def test_the_video_hints_after_comments_without_timestamps(capsys):
    run(capsys, "comments", "ManualCap01")
    _, out = run(capsys, "video", "ManualCap01")
    assert out["signals"]["comments"] == (
        "about 2400000 total, 0 with timestamps in the top 20"
    )
    assert out["help"] == [
        TRANSCRIPT_HINT.format("ManualCap01"),
        FIND_HINT.format("ManualCap01"),
        "Run `youtube-axi video ManualCap01 --full` to see the complete description",
        channel_hint("ManualCap01"),
        "Run `youtube-axi comments ManualCap01` to see the top comments",
        image_hint("ManualCap01"),
    ]


def test_the_cache_keeps_the_comments_and_their_timestamps(capsys, fake, cache_home):
    run(capsys, "comments", LESSON)
    kept = json.loads((cache_home / LESSON / "comments.json").read_text())
    assert kept["requested"] == 100
    assert len(kept["comments"]) == 100
    assert kept["comments"][10] == {
        "author": "@viewer-example-011",
        "likes": 263,
        "text": "The person at 1:40 looks like they just woke up for an emergency "
        "shift.",
        "timestamps": [100],
    }
    requests = fake.requests
    run(capsys, "comments", LESSON, "--timestamps", "--limit", "100")
    assert fake.requests == requests, "a second call makes no request"
    run(capsys, "comments", LESSON, "--limit", "150")
    assert fake.limits == [100, 150], "a larger limit requests the comments again"
    assert (
        json.loads((cache_home / LESSON / "comments.json").read_text())["requested"]
        == 150
    )


def test_a_failed_comment_request_is_an_error(capsys, fake, monkeypatch, cache_home):
    def refuse(video_id, limit):
        raise DownloadError("ERROR: The current session has been rate-limited")

    monkeypatch.setattr(fake, "comments", refuse)
    code, out = run(capsys, "comments", LESSON)
    assert (code, out) == (
        1,
        {
            "error": LIMIT_MESSAGE,
            "help": [WAIT_HINT],
        },
    )
    assert not (cache_home / LESSON / "comments.json").exists()


@pytest.mark.parametrize(
    "raw", ['{"requested": 100}', '{"requested": "x"}', "[]", "{", ""]
)
def test_invalid_cached_comments_are_got_again(capsys, fake, cache_home, raw):
    run(capsys, "video", LESSON)
    (cache_home / LESSON / "comments.json").write_text(raw)
    code, out = run(capsys, "video", LESSON)
    assert code == 0
    assert out["signals"]["comments"].endswith("and timestamps not read")
    code, out = run(capsys, "comments", LESSON)
    assert code == 0
    assert out["comments"]
    assert [kind for kind, _ in fake.calls].count("comments") == 1
    assert json.loads((cache_home / LESSON / "comments.json").read_text())["comments"]


def test_a_cache_that_cannot_be_written_is_an_error(capsys, monkeypatch):
    def refuse(self, video_id, name, data):
        raise PermissionError(13, "Permission denied")

    run(capsys, "video", LESSON)
    monkeypatch.setattr(cli.FileCache, "write", refuse)
    code, out = run(capsys, "comments", LESSON)
    assert (code, out["error"]) == (1, "cannot write the cache: permission denied")


@pytest.mark.parametrize(
    "args,message",
    [
        (["comments"], "<video> is required"),
        (["comments", LESSON, "--limit"], "--limit needs a value"),
        (
            ["comments", LESSON, "--limit", "0"],
            "--limit needs a whole number from 1 to 1000",
        ),
        (
            ["comments", LESSON, "--limit=abc"],
            "--limit needs a whole number from 1 to 1000",
        ),
        (
            ["comments", LESSON, "--limit", "1001"],
            "--limit needs a whole number from 1 to 1000",
        ),
        (["comments", LESSON, "--full=1"], "--full takes no value"),
        (
            ["comments", LESSON, "--replies"],
            "unknown flag --replies for `youtube-axi comments`",
        ),
    ],
)
def test_comments_validates_its_arguments(capsys, fake, args, message):
    code, out = run(capsys, *args)
    assert (code, out["error"]) == (2, message)
    assert out["flags"] == ["--limit", "--timestamps", "--full", "--help"]
    assert fake.calls == []


def test_comments_help(capsys):
    code, out = run(capsys, "comments", "--help")
    assert code == 0
    assert [row["flag"] for row in out["flags"]] == [
        "--limit <n>",
        "--timestamps",
        "--full",
        "--help",
    ]
    assert out["examples"][0] == "youtube-axi comments YE7VzlLtp-4"
    _, home = run(capsys, "--help")
    assert "comments" in home["commands"]


def test_the_comment_call_is_the_recorded_invocation():
    programs_calls = []

    class Programs:
        def run(self, argv, timeout):
            programs_calls.append(list(argv))
            return ProgramRun(0, '{"comments": []}')

    assert downloader.YtDlp(Programs()).comments("-Synthet001", 150) == (
        b'{"comments": []}'
    )
    args = fixture(LESSON, "comments.json")["extractor_args"].replace("100", "150")
    assert programs_calls == [
        [
            "yt-dlp",
            "--ignore-config",
            "--no-progress",
            "-J",
            "--skip-download",
            "--write-comments",
            "--extractor-args",
            args,
            "--",
            "-Synthet001",
        ]
    ]


@pytest.mark.parametrize(
    "result,text",
    [
        (None, "downloader not found"),
        (ProgramRun(0, timed_out=True), "network failure: the downloader timed out"),
        (
            ProgramRun(1, "", "ERROR: [youtube] x: Video unavailable\n"),
            "ERROR: [youtube] x: Video unavailable",
        ),
    ],
)
def test_a_failed_comment_call(result, text):
    class Programs:
        def run(self, argv, timeout):
            return result

    with pytest.raises(DownloadError) as caught:
        downloader.YtDlp(Programs()).comments(LESSON, 100)
    assert caught.value.text == text
