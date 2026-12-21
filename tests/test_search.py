"""`search`, on the recorded responses in tests/fixtures/search/."""

import json

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters import downloader
from youtube_axi.domain.failures import (
    DOCTOR_HINT,
    INVALID_HINTS,
    LIMIT_MESSAGE,
    SANDBOX_HINT,
    START_HINT,
    WAIT_HINT,
)
from youtube_axi.ports import DownloadError, ProgramRun

QUERY = "dough rest between folds"
EMPTY = "zzqmplkvwjx zzqmplkvwjx nnbxqvlkzz 9w3p1"
LESSON = "Chapters001"
OWNER = "UC0000KitchenBenchmark01"
VIDEO_HINT = (
    f"Run `youtube-axi video {LESSON}` to see the metadata and the signals of "
    "the first result"
)
CHANNEL_HINT = (
    f"Run `youtube-axi channel {OWNER}` to see the creator of the first result"
)
RATE_LIMITED = (
    "ERROR: [youtube:search] x: This content isn't available, try again later."
)
NO_NETWORK = (
    "ERROR: [youtube:search] x: Unable to download API page: "
    "<urlopen error [Errno -3] Temporary failure in name resolution>"
)
MORE_HINT = f"Run `youtube-axi search {QUERY} --limit 20` to see up to 20 results"


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def test_results(capsys, fake, cache_home):
    code, out = run(capsys, "search", *QUERY.split())
    assert code == 0
    assert out["query"] == QUERY
    assert out["results"] == [
        {
            "id": LESSON,
            "title": "How We Rest the Dough Between Folds",
            "channel": "Nia Brooks",
            "duration": "11:22",
            "views": 1213517,
        },
        {
            "id": "aBcDeFgHi01",
            "title": "Mara Fenn on Preferment Jars",
            "channel": "Lunar Bench Notes",
            "duration": "2:15",
            "views": 3965,
        },
        {
            "id": "kLmNoPqRs02",
            "title": "How a Loose Speck of Flour Almost Stopped the Bake From Landing",
            "channel": "North Orbit Hobby",
            "duration": "11:45",
            "views": 99,
        },
        {
            "id": "uVwXyZ12303",
            "title": "Bake Day - Kitchen We Have Another Problem",
            "channel": "Lunar Bench Notes",
            "duration": "1:12",
            "views": 1569,
        },
        {
            "id": "z9y8x7w6v04",
            "title": "The Bench Had to Hack Its Own Timer to Save the Loaf",
            "channel": "Signal Shelf Media",
            "duration": "13:08",
            "views": 268,
        },
    ]
    assert out["help"] == [VIDEO_HINT, CHANNEL_HINT, MORE_HINT]
    assert fake.calls == [("search", f"ytsearch5:{QUERY}")]
    assert not cache_home.exists()


def test_a_second_search_requests_again(capsys, fake):
    run(capsys, "search", QUERY)
    run(capsys, "search", QUERY)
    assert fake.requests == 2


def test_the_hints_operate(capsys, fake):
    _, out = run(capsys, "search", QUERY)
    _, video = run(capsys, "video", LESSON)
    assert video["video"]["id"] == LESSON
    _, channel = run(capsys, "channel", OWNER)
    assert channel["channel"]["id"] == OWNER
    code, more = run(capsys, "search", QUERY, "--limit", "20")
    assert (code, len(more["results"])) == (0, 5)
    assert out["help"][2] == MORE_HINT


def test_limit_sets_the_request_and_the_rows(capsys, fake):
    code, out = run(capsys, "search", QUERY, "--limit", "2")
    assert code == 0
    assert [row["id"] for row in out["results"]] == [LESSON, "aBcDeFgHi01"]
    assert fake.calls == [("search", f"ytsearch2:{QUERY}")]
    assert out["help"][2] == MORE_HINT


def test_fewer_results_than_the_limit_give_no_limit_hint(capsys, fake):
    code, out = run(capsys, "search", QUERY, "--limit=10")
    assert code == 0
    assert len(out["results"]) == 5
    assert out["help"] == [VIDEO_HINT, CHANNEL_HINT]


def test_the_largest_limit_gives_no_limit_hint(capsys, fake):
    recorded = json.loads(
        (FIXTURES / "search" / "dough-rest-between-folds.json").read_text()
    )
    entry = recorded["entries"][0]
    fake.searches[QUERY] = {
        "entries": [{**entry, "id": f"{n:011d}"} for n in range(20)]
    }
    code, out = run(capsys, "search", QUERY, "--limit", "20")
    assert (code, len(out["results"])) == (0, 20)
    assert len(out["help"]) == 2


def test_zero_results(capsys, fake):
    code, out = run(capsys, "search", *EMPTY.split())
    assert (code, out) == (
        0,
        {
            "query": EMPTY,
            "results": [],
            "found": "0 (YouTube has no video for this query)",
            "help": [
                "Run `youtube-axi search <other words>` with fewer or different words"
            ],
        },
    )


@pytest.mark.parametrize("value", ["0", "21", "-1", "five", "1000"])
def test_a_limit_out_of_range_is_a_usage_error(capsys, fake, value):
    code, out = run(capsys, "search", QUERY, f"--limit={value}")
    assert code == 2
    assert out["error"] == "--limit needs a whole number from 1 to 20"
    assert fake.calls == []


def test_other_commands_keep_their_limit(capsys, fake):
    code, _ = run(capsys, "find", LESSON, "abort", "--limit", "1000")
    assert code == 0


@pytest.mark.parametrize(
    "args,message",
    [
        ((), "<query>... is required"),
        ((QUERY, " "), "a <query> cannot be empty"),
        ((QUERY, "--limit", "3", "--limit", "4"), "--limit can occur only once"),
    ],
)
def test_usage_errors(capsys, fake, args, message):
    code, out = run(capsys, "search", *args)
    assert (code, out["error"]) == (2, message)
    assert out["flags"] == ["--limit", "--help"]
    assert fake.calls == []


def test_a_word_that_starts_with_a_dash(capsys, fake):
    fake.searches["-ish words"] = {"entries": []}
    code, out = run(capsys, "search", "--", "-ish", "words")
    assert (code, out["query"]) == (0, "-ish words")
    recorded = json.loads(
        (FIXTURES / "search" / "dough-rest-between-folds.json").read_text()
    )
    fake.searches["-ish words"] = recorded
    _, out = run(capsys, "search", "--", "-ish", "words")
    assert out["help"][2] == (
        "Run `youtube-axi search --limit 20 -- -ish words` to see up to 20 results"
    )
    assert fake.calls[-1] == ("search", "ytsearch5:-ish words")


def test_words_with_spaces_become_one_query(capsys, fake):
    fake.searches["guidance computer abort"] = {"entries": []}
    code, out = run(capsys, "search", "guidance  computer", "abort")
    assert (code, out["query"]) == (0, "guidance computer abort")


def test_entries_that_are_not_videos_and_absent_fields(capsys, fake):
    fake.searches[QUERY] = {
        "entries": [
            "text",
            {"id": OWNER, "title": "A channel"},
            {"id": "-Synthet001", "duration": None, "view_count": None},
        ]
    }
    code, out = run(capsys, "search", QUERY)
    assert code == 0
    assert out["results"] == [
        {
            "id": "-Synthet001",
            "title": "unknown",
            "channel": "unknown",
            "duration": "unknown",
            "views": "unknown",
        }
    ]
    assert out["help"] == [
        (
            "Run `youtube-axi video -Synthet001` to see the metadata and the signals of "
            "the first result"
        ),
        "Run `youtube-axi channel -Synthet001` to see the creator of the first result",
    ]


@pytest.mark.parametrize(
    "stderr,message,help",
    [
        (
            RATE_LIMITED,
            LIMIT_MESSAGE,
            [WAIT_HINT],
        ),
        (
            NO_NETWORK,
            "cannot reach YouTube",
            [SANDBOX_HINT, DOCTOR_HINT],
        ),
        ("ERROR: something new", "cannot get the search results", [DOCTOR_HINT]),
        (
            "downloader not found",
            "cannot start the video downloader",
            [START_HINT],
        ),
    ],
)
def test_a_downloader_failure(capsys, fake, stderr, message, help):
    fake.searches[QUERY] = stderr
    code, out = run(capsys, "search", QUERY)
    assert (code, out) == (1, {"error": message, "help": help})
    assert "yt-dlp" not in json.dumps(out)


@pytest.mark.parametrize("raw", [b"not json", b"[1]", b'{"entries": "x"}', b"{}"])
def test_an_invalid_response_is_an_error(capsys, fake, monkeypatch, raw):
    monkeypatch.setattr(fake, "search", lambda query, limit: raw)
    code, out = run(capsys, "search", QUERY)
    assert (code, out) == (
        1,
        {
            "error": "YouTube gave search results that are not valid",
            "help": list(INVALID_HINTS),
        },
    )


def test_search_help(capsys):
    code, out = run(capsys, "search", "--help")
    assert code == 0
    assert out["usage"] == "youtube-axi search <query>... [--limit <n>] [--help]"
    assert out["examples"][0] == "youtube-axi search big buck bunny"


def test_the_search_call_is_the_recorded_invocation():
    class Programs:
        def __init__(self, result):
            self.result, self.calls = result, []

        def run(self, argv, timeout):
            self.calls.append(list(argv))
            return self.result

    recorded = json.loads(
        (FIXTURES / "search" / "dough-rest-between-folds.json").read_text()
    )
    programs = Programs(ProgramRun(0, '{"entries": []}'))
    assert downloader.YtDlp(programs).search(QUERY, 5) == b'{"entries": []}'
    assert programs.calls == [recorded["_fixture"]["command"]]
    stderr = "WARNING: retry\nERROR: [youtube:search] x: HTTP Error 429\n"
    for result, text in [
        (None, "downloader not found"),
        (ProgramRun(-1, timed_out=True), "network failure: the downloader timed out"),
        (ProgramRun(1, "", stderr), "ERROR: [youtube:search] x: HTTP Error 429"),
    ]:
        with pytest.raises(DownloadError) as caught:
            downloader.YtDlp(Programs(result)).search(QUERY, 5)
        assert caught.value.text == text
