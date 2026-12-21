"""`channel`, on the fixture in tests/fixtures/UC0000KitchenBenchmark01/."""

import json

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli, domain
from youtube_axi.adapters import downloader
from youtube_axi.application.channel import requested_videos
from youtube_axi.domain.channel import UNKNOWN_CHANNEL_HINT
from youtube_axi.domain.failures import DOCTOR_HINT, NO_FIX_HINT, START_HINT
from youtube_axi.ports import DownloadError, ProgramRun

DOCTOR = [DOCTOR_HINT]
OFFLINE = [
    "Run `youtube-axi doctor --offline` if you think that this result is incorrect"
]
SANDBOX = (
    "If this session is in a sandbox, permit network access for `youtube-axi`; "
    "a sandbox without network access is a possible cause"
)
NETWORK = [SANDBOX, *DOCTOR]
AGAIN = "Run the same command again later; it requests the data again"
LESSON = "Chapters001"
OWNER = "UC0000KitchenBenchmark01"
BY_ID = f"https://www.youtube.com/channel/{OWNER}/videos"
BY_HANDLE = "https://www.youtube.com/@nia-brooks-kitchen/videos"
NEWEST = "ChanEntry01"
FIRST_TEN = "the first 10, YouTube gives no total"


def more_hint(limit):
    return (
        f"Run `youtube-axi channel {OWNER} --limit {limit}` to see more recent videos"
    )


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def recorded():
    return json.loads((FIXTURES / OWNER / "channel.json").read_text())


def test_from_a_video(capsys, fake, cache_home):
    code, out = run(capsys, "channel", LESSON)
    description = recorded()["description"]
    assert code == 0
    assert out["channel"] == {
        "id": OWNER,
        "name": "Nia Brooks",
        "handle": "@nia-brooks-kitchen",
        "subscribers": "about 1870000 (YouTube can round it)",
        "description": description[:500],
        "description_size": "632 chars and 500 shown",
    }
    assert out["links"] == domain.NO_LINKS
    assert len(out["videos"]) == 10
    assert out["videos"][0] == {
        "id": NEWEST,
        "title": "Talking Bake Plans With a Visiting Miller at MAX POWER",
        "duration": "33:58",
        "views": 153000,
    }
    assert out["help"] == [
        f"Run `youtube-axi channel {OWNER} --full` to see the complete description",
        (
            f"Run `youtube-axi video {NEWEST}` to see the metadata and the signals "
            "of a recent video"
        ),
        more_hint(20),
    ]
    assert out["recent"] == FIRST_TEN
    # The video gives the channel ID; no caption request.
    assert [kind for kind, _ in fake.calls] == ["metadata", "channel"]
    assert fake.calls[-1] == ("channel", BY_ID)
    assert fake.counts == [10]
    cached = json.loads((cache_home / OWNER / "channel.json").read_text())
    assert cached == recorded() | {"requested_videos": 10}


@pytest.mark.parametrize("handle", ["@nia-brooks-kitchen", "@Nia-Brooks-Kitchen"])
def test_from_a_handle(capsys, fake, handle):
    code, out = run(capsys, "channel", handle, "--full")
    assert code == 0
    assert out["channel"]["id"] == OWNER
    assert out["channel"]["description"] == recorded()["description"]
    assert out["channel"]["description_size"] == "632 chars"
    assert out["help"][1:] == [more_hint(20)]
    assert fake.calls == [("channel", f"https://www.youtube.com/{handle}/videos")]


@pytest.mark.parametrize(
    "form,url",
    [
        ("https://www.youtube.com/@nia-brooks-kitchen", BY_HANDLE),
        ("youtube.com/@nia-brooks-kitchen/videos", BY_HANDLE),
        ("https://m.youtube.com/@nia-brooks-kitchen/featured?si=x", BY_HANDLE),
        (f"https://www.youtube.com/channel/{OWNER}", BY_ID),
        (f"http://youtube.com/channel/{OWNER}/videos#top", BY_ID),
        (OWNER, BY_ID),
    ],
)
def test_from_a_channel_url(capsys, fake, form, url):
    code, out = run(capsys, "channel", form)
    assert code == 0
    assert out["channel"]["name"] == "Nia Brooks"
    assert fake.calls == [("channel", url)]


@pytest.mark.parametrize(
    "form", [LESSON, f"https://youtu.be/{LESSON}", "@nia-brooks-kitchen", OWNER]
)
def test_a_second_call_makes_no_request(capsys, fake, form):
    first = run(capsys, "channel", form)
    requests = fake.requests
    assert run(capsys, "channel", form) == first
    assert fake.requests == requests


def test_each_form_uses_the_cache_of_the_other_forms(capsys, fake):
    first = run(capsys, "channel", LESSON)
    requests = fake.requests
    for form in ("@NIA-BROOKS-KITCHEN", f"https://www.youtube.com/channel/{OWNER}"):
        assert run(capsys, "channel", form) == first
    assert fake.requests == requests


def test_an_unknown_handle(capsys, fake, cache_home):
    code, out = run(capsys, "channel", "@thishandledoesnotexist-zq9x")
    assert (code, out) == (
        1,
        {"error": "this channel does not exist", "help": [UNKNOWN_CHANNEL_HINT]},
    )
    assert fake.calls == [
        ("channel", "https://www.youtube.com/@thishandledoesnotexist-zq9x/videos")
    ]
    assert not cache_home.exists()


def test_a_damaged_entry_of_another_channel_does_not_block_a_handle(
    capsys, fake, cache_home
):
    other = cache_home / "UCaaaaaaaaaaaaaaaaaaaaaa"
    other.mkdir(parents=True)
    (other / "channel.json").write_text("{")
    (cache_home / "UCbbbbbbbbbbbbbbbbbbbbbb").mkdir()
    (cache_home / LESSON).mkdir()
    code, _ = run(capsys, "channel", "@nia-brooks-kitchen")
    assert code == 0
    assert fake.calls == [("channel", BY_HANDLE)]


def test_links_come_from_the_description(capsys, fake):
    variant = recorded()
    variant["description"] = (
        "Support me: https://www.patreon.com/example-nia-brooks.\n"
        "Site (www.example.com/nia-brooks), again https://www.patreon.com/example-nia-brooks"
    )
    fake.channels[OWNER] = variant
    _, out = run(capsys, "channel", OWNER)
    assert out["links"] == [
        "https://www.patreon.com/example-nia-brooks",
        "www.example.com/nia-brooks",
    ]
    assert out["channel"]["description_size"] == f"{len(variant['description'])} chars"
    assert out["help"] == [
        (
            f"Run `youtube-axi video {NEWEST}` to see the metadata and the signals "
            "of a recent video"
        ),
        more_hint(20),
    ]


def test_absent_fields_have_a_cause(capsys, fake):
    fake.channels[OWNER] = {
        "channel_id": OWNER,
        "title": "Bare - Videos",
        "entries": [
            {
                "id": "aaaaaaaaaaa",
                "title": "Live",
                "duration": None,
                "view_count": None,
            },
            {"title": "no id"},
        ],
    }
    code, out = run(capsys, "channel", OWNER)
    assert code == 0
    assert out["channel"] == {
        "id": OWNER,
        "name": "unknown",
        "handle": "none (the channel has no handle)",
        "subscribers": "unknown (YouTube hides the count for this channel)",
        "description": "",
        "description_size": "0 chars",
    }
    assert out["videos"] == [
        {
            "id": "aaaaaaaaaaa",
            "title": "Live",
            "duration": "unknown",
            "views": "unknown",
        }
    ]


def test_a_channel_without_videos(capsys, fake):
    fake.channels[OWNER] = {"channel_id": OWNER, "channel": "Empty", "entries": []}
    code, out = run(capsys, "channel", OWNER)
    assert code == 0
    assert out["videos"] == []
    assert out["recent"] == "0 (the channel has no public videos)"
    assert "help" not in out


@pytest.mark.parametrize("raw", [b"not json", b"[1]", b'{"channel_id": "x"}'])
def test_invalid_channel_data_is_an_error(capsys, fake, monkeypatch, cache_home, raw):
    monkeypatch.setattr(fake, "channel", lambda url, count: raw)
    code, out = run(capsys, "channel", OWNER)
    assert (code, out) == (
        1,
        {"error": "the data of this channel is not valid", "help": [AGAIN, *OFFLINE]},
    )
    assert not cache_home.exists()


def test_a_video_without_a_channel_id(capsys, fake):
    fake.infos[LESSON] = {"id": LESSON, "title": "Bare"}
    code, out = run(capsys, "channel", LESSON)
    assert (code, out["error"]) == (1, "the data of this video names no channel")
    assert [kind for kind, _ in fake.calls] == ["metadata"]


def test_a_video_failure_is_reported(capsys, fake):
    code, out = run(capsys, "channel", "PrivateVid1")
    assert (code, out) == (1, {"error": "this video is private", "help": [NO_FIX_HINT]})


@pytest.mark.parametrize(
    "text,message",
    [
        (
            (
                "ERROR: [youtube:tab] UC0000KitchenBenchmark01AA/videos: Unable to "
                "download API page: HTTP Error 400: Bad Request"
            ),
            "this channel does not exist",
        ),
        ("ERROR: [youtube:tab] x: This channel is unavailable", domain.CHANNEL_DATA),
        ("ERROR: something new", domain.CHANNEL_DATA),
        ("network failure: the downloader timed out", "cannot reach YouTube"),
        ("downloader not found", "cannot start the video downloader"),
    ],
)
def test_a_downloader_failure_is_about_the_channel(
    capsys, fake, monkeypatch, text, message
):
    def fail(url, count):
        raise DownloadError(text)

    monkeypatch.setattr(fake, "channel", fail)
    code, out = run(capsys, "channel", OWNER)
    help = {
        "cannot reach YouTube": NETWORK,
        "cannot start the video downloader": [START_HINT],
        "this channel does not exist": [UNKNOWN_CHANNEL_HINT],
    }
    assert (code, out) == (1, {"error": message, "help": help.get(message, DOCTOR)})
    assert "yt-dlp" not in json.dumps(out)


def test_a_cache_that_cannot_be_written_is_an_error(capsys, monkeypatch):
    def refuse(self, key, name, data):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli.FileCache, "write", refuse)
    code, out = run(capsys, "channel", OWNER)
    assert (code, out["error"]) == (1, "cannot write the cache: permission denied")


@pytest.mark.parametrize(
    "form",
    [
        "abc",
        "@ab",
        "https://www.youtube.com/c/nia-brooks-kitchen",
        "https://vimeo.com/@nia-brooks-kitchen",
        "UCshort",
    ],
)
def test_an_invalid_channel_is_a_usage_error(capsys, fake, form):
    code, out = run(capsys, "channel", form)
    assert code == 2
    assert out["error"] == (
        f"invalid <channel> {form!r}: not a video, a handle that starts with @, "
        "a channel URL or a channel ID"
    )
    assert out["flags"] == ["--limit", "--full", "--help"]
    assert fake.calls == []


def test_a_video_id_that_starts_with_a_dash(capsys, fake):
    variant = json.loads((FIXTURES / LESSON / "info.json").read_text())
    variant["id"] = "-Synthet001"
    fake.infos["-Synthet001"] = variant
    code, _ = run(capsys, "channel", "-Synthet001")
    assert code == 0
    assert fake.calls[0] == ("metadata", "-Synthet001")


def test_channel_help(capsys):
    code, out = run(capsys, "channel", "--help")
    assert code == 0
    assert out["usage"] == (
        "youtube-axi channel <channel> [--limit <n>] [--full] [--help]"
    )
    assert out["examples"][0] == "youtube-axi channel YE7VzlLtp-4"


def test_a_cached_channel_is_not_a_video(capsys, cache_home):
    run(capsys, "channel", LESSON)
    _, home = run(capsys)
    assert home["cached"] == 1
    assert home["videos"] == [
        {"id": LESSON, "title": "How We Rest the Dough Between Folds"}
    ]
    _, cache = run(capsys, "cache")
    assert (cache["videos"], cache["channels"]) == (1, 1)


def test_the_channel_call_is_the_recorded_invocation():
    class Programs:
        def __init__(self, result):
            self.result, self.calls = result, []

        def run(self, argv, timeout):
            self.calls.append(list(argv))
            return self.result

    programs = Programs(ProgramRun(0, '{"channel_id": "x"}'))
    assert downloader.YtDlp(programs).channel(BY_HANDLE, 10) == b'{"channel_id": "x"}'
    assert programs.calls == [
        [
            "yt-dlp",
            "--ignore-config",
            "--no-progress",
            "-J",
            "--flat-playlist",
            "--playlist-items",
            "1:10",
            "--",
            BY_HANDLE,
        ]
    ]
    stderr = "WARNING: retry\nERROR: [youtube:tab] @x/videos: HTTP Error 404\n"
    for result, text in [
        (None, "downloader not found"),
        (ProgramRun(-1, timed_out=True), "network failure: the downloader timed out"),
        (ProgramRun(1, "", stderr), "ERROR: [youtube:tab] @x/videos: HTTP Error 404"),
    ]:
        with pytest.raises(DownloadError) as caught:
            downloader.YtDlp(Programs(result)).channel(BY_HANDLE, 10)
        assert caught.value.text == text
    programs = Programs(ProgramRun(0, "{}"))
    downloader.YtDlp(programs).channel(BY_HANDLE, 30)
    assert programs.calls[0][5:8] == ["--playlist-items", "1:30", "--"]


def many(count, **fields):
    """The recorded channel with `count` recent videos, newest first."""
    entries = [
        {"id": f"vid{n:08d}", "title": f"t{n}", "duration": 60, "view_count": n}
        for n in range(count)
    ]
    return recorded() | {"entries": entries} | fields


def test_limit_gets_more_videos_and_keeps_them_in_the_cache(capsys, fake, cache_home):
    fake.channels[OWNER] = many(45)
    code, out = run(capsys, "channel", OWNER, "--limit", "30")
    assert code == 0
    assert [v["id"] for v in out["videos"]] == [f"vid{n:08d}" for n in range(30)]
    assert out["recent"] == "the first 30, YouTube gives no total"
    assert out["help"][-1] == more_hint(60)
    assert fake.counts == [30]
    cached = json.loads((cache_home / OWNER / "channel.json").read_text())
    assert (len(cached["entries"]), cached["requested_videos"]) == (30, 30)
    _, fewer = run(capsys, "channel", "@nia-brooks-kitchen", "--limit", "5")
    assert len(fewer["videos"]) == 5
    assert fewer["recent"] == "the first 5, YouTube gives no total"
    assert fake.counts == [30], "a smaller limit uses the cache"
    run(capsys, "channel", OWNER, "--limit", "40")
    assert fake.counts == [30, 40], "a larger limit gets the data again"


def test_a_channel_with_fewer_videos_than_asked_is_complete(capsys, fake):
    fake.channels[OWNER] = many(4)
    _, out = run(capsys, "channel", OWNER)
    assert len(out["videos"]) == 4
    assert "recent" not in out
    assert not any("--limit" in hint for hint in out["help"])
    _, two = run(capsys, "channel", OWNER, "--limit", "2")
    assert two["recent"] == "2 of 4"
    assert two["help"][-1] == more_hint(4)
    assert fake.counts == [10]


def test_the_total_of_the_data_is_given(capsys, fake):
    fake.channels[OWNER] = many(10, playlist_count=512)
    _, out = run(capsys, "channel", OWNER)
    assert out["recent"] == "10 of 512"
    assert out["help"][-1] == more_hint(20)


def test_a_total_equal_to_the_list_is_not_a_cut(capsys, fake):
    fake.channels[OWNER] = many(10, playlist_count=10)
    _, out = run(capsys, "channel", OWNER)
    assert "recent" not in out
    assert not any("--limit" in hint for hint in out["help"])


def test_the_largest_limit_has_no_hint_for_more(capsys, fake):
    fake.channels[OWNER] = many(1000)
    _, out = run(capsys, "channel", OWNER, "--limit", "1000")
    assert len(out["videos"]) == 1000
    assert out["recent"] == "the first 1000, YouTube gives no total"
    assert not any("--limit" in hint for hint in out["help"])
    assert run(capsys, "channel", OWNER, "--limit", "1001")[0] == 2


def test_a_cached_channel_of_an_earlier_version_counts_as_ten(capsys, fake, cache_home):
    (cache_home / OWNER).mkdir(parents=True)
    (cache_home / OWNER / "channel.json").write_bytes(
        (FIXTURES / OWNER / "channel.json").read_bytes()
    )
    _, out = run(capsys, "channel", OWNER)
    assert out["recent"] == FIRST_TEN
    assert fake.calls == []
    fake.channels[OWNER] = many(20)
    _, more = run(capsys, "channel", OWNER, "--limit", "20")
    assert len(more["videos"]) == 20
    assert fake.counts == [20]


@pytest.mark.parametrize("count", [0, -1, True, "10"])
def test_a_request_size_that_is_not_valid_counts_as_ten(count):
    assert requested_videos({"requested_videos": count}) == 10
