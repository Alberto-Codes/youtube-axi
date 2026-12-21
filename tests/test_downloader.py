"""The downloader adapter, the cache adapter and the domain rules they feed.

The downloader adapter runs with a fake ``Programs`` port and a replaced
``urlopen``; no test runs the downloader or contacts the network.
"""

import io
import json
import urllib.error
from email.message import Message
from pathlib import Path

import pytest
from fake_downloader import FIXTURES

from youtube_axi import domain
from youtube_axi.adapters import downloader
from youtube_axi.adapters.cache import FileCache, cache_root
from youtube_axi.domain.failures import LIMIT_MESSAGE
from youtube_axi.ports import DownloadError, ProgramRun


def recorded(video_id):
    return json.loads((FIXTURES / video_id / "downloader.json").read_text())


class Programs:
    """A ``Programs`` port that returns one fixed result and records each call."""

    def __init__(self, result):
        """Keep the result that each call returns."""
        self.result = result
        self.calls = []

    def run(self, argv, timeout):
        self.calls.append(list(argv))
        return self.result


def test_the_metadata_call_is_the_recorded_invocation():
    programs = Programs(ProgramRun(0, '{"id": "x"}'))
    assert downloader.YtDlp(programs).metadata("Chapters001") == b'{"id": "x"}'
    assert programs.calls == [[*recorded("AgeRestrict")["command"][:-1], "Chapters001"]]


def test_a_failed_call_gives_the_last_error_line():
    stderr = recorded("PrivateVid1")["stderr"]
    warning = "WARNING: [youtube] a warning\n"
    programs = Programs(ProgramRun(1, "", warning + stderr))
    with pytest.raises(DownloadError) as caught:
        downloader.YtDlp(programs).metadata("PrivateVid1")
    assert caught.value.text.startswith("ERROR: [youtube] PrivateVid1: Private video.")


@pytest.mark.parametrize(
    "stderr,text",
    [
        ("WARNING: only a warning\n", "WARNING: only a warning"),
        ("", "the downloader failed without a message"),
    ],
)
def test_last_error_without_an_error_line(stderr, text):
    assert downloader.last_error(stderr) == text


@pytest.mark.parametrize(
    "result,message",
    [
        (None, "cannot start the video downloader"),
        (ProgramRun(-1, timed_out=True), "cannot reach YouTube"),
    ],
)
def test_a_program_that_cannot_run(result, message):
    with pytest.raises(DownloadError) as caught:
        downloader.YtDlp(Programs(result)).metadata("Chapters001")
    assert str(domain.downloader_failure(caught.value.text)) == message


def test_fetch_returns_the_body(monkeypatch):
    monkeypatch.setattr(
        downloader.urllib.request,
        "urlopen",
        lambda url, timeout: io.BytesIO(b"body"),
    )
    assert downloader.YtDlp(Programs(None)).fetch("https://example.invalid/") == b"body"


@pytest.mark.parametrize(
    "exc,message",
    [
        (
            urllib.error.HTTPError("u", 429, "Too Many", Message(), None),
            LIMIT_MESSAGE,
        ),
        (
            urllib.error.HTTPError("u", 404, "Not Found", Message(), None),
            "this video is unavailable",
        ),
        (urllib.error.URLError("Name or service not known"), "cannot reach YouTube"),
        (TimeoutError("timed out"), "cannot reach YouTube"),
    ],
)
def test_fetch_failures_are_translated(monkeypatch, exc, message):
    def fail(url, timeout):
        raise exc

    monkeypatch.setattr(downloader.urllib.request, "urlopen", fail)
    with pytest.raises(DownloadError) as caught:
        downloader.YtDlp(Programs(None)).fetch("https://example.invalid/")
    assert str(domain.downloader_failure(caught.value.text)) == message


@pytest.mark.parametrize(
    "text,message",
    [
        (
            "ERROR: [youtube] x: Sign in to confirm you're not a bot. Use --cookies",
            "YouTube asks for a sign-in to confirm that this is not a bot",
        ),
        (
            (
                "ERROR: [youtube] x: This content isn't available, try again later. "
                "The current session has been rate-limited by YouTube for up to an hour"
            ),
            LIMIT_MESSAGE,
        ),
        (
            (
                "ERROR: [youtube] x: The uploader has not made this video available "
                "in your country"
            ),
            "this video is not available in this region",
        ),
        (
            (
                "ERROR: [youtube] x: Join this channel to get access to members-only "
                "content like this video"
            ),
            "this video is only for channel members",
        ),
        (
            "ERROR: [youtube] x: This live event will begin in 3 hours.",
            (
                "this video has not started; when the command ran, YouTube said "
                "that it starts in 3 hours"
            ),
        ),
        (
            "ERROR: [youtube] x: Premieres in 2 days",
            (
                "this video has not started; when the command ran, YouTube said "
                "that it starts in 2 days"
            ),
        ),
        (
            "ERROR: [youtube] x: Premiere will begin shortly",
            "this video has not started",
        ),
        (
            (
                "ERROR: [youtube] x: Unable to download API page: <urlopen error "
                "[Errno -3] Temporary failure in name resolution>"
            ),
            "cannot reach YouTube",
        ),
        ("ERROR: something new", "cannot get the data of this video"),
    ],
)
def test_the_translation_table(text, message):
    # tests/test_hints.py pairs each row with its hints and runs them.
    assert str(domain.downloader_failure(text)) == message


def track(ext="json3", url="u"):
    return [{"ext": "srv1", "url": "x"}, {"ext": ext, "url": url}]


@pytest.mark.parametrize(
    "info,expected",
    [
        ({}, None),
        ({"subtitles": {"en": track("vtt")}}, None),
        ({"subtitles": {"en": "bad"}}, None),
        (
            {"language": "de", "subtitles": {"fr": track(url="f")}},
            domain.CaptionTrack("fr", "manual", "f"),
        ),
        (
            {"automatic_captions": {"en": track(url="a"), "fr-orig": track(url="o")}},
            domain.CaptionTrack("fr-orig", "automatic", "o"),
        ),
        (
            {"language": "fr-FR", "automatic_captions": {"fr-orig": track(url="o")}},
            domain.CaptionTrack("fr-orig", "automatic", "o"),
        ),
        (
            {
                "language": "en-US",
                "subtitles": {"de": track(url="d")},
                "automatic_captions": {"en-orig": track(url="o"), "en": track(url="e")},
            },
            domain.CaptionTrack("en", "automatic", "e"),
        ),
    ],
)
def test_caption_track_selection(info, expected):
    assert domain.caption_track(info) == expected


def test_clock_values():
    assert [domain.clock(s) for s in (None, 0, 59.9, 272, 3872)] == [
        "unknown",
        "0:00",
        "0:59",
        "4:32",
        "1:04:32",
    ]


def test_storyboard_without_a_frame_rate():
    info = {"formats": [{"ext": "mhtml", "width": 48, "height": 27}]}
    storyboard = dict(domain.signals(info, None, 0))["storyboard"]
    assert storyboard == "48x27 and the interval is not given"


def test_cache_root_follows_xdg(tmp_path):
    home = Path("/home/u")
    assert cache_root({}, home) == home / ".cache/youtube-axi"
    assert cache_root({"XDG_CACHE_HOME": "rel"}, home) == home / ".cache/youtube-axi"
    xdg = str(tmp_path)
    assert cache_root({"XDG_CACHE_HOME": xdg}, home) == tmp_path / "youtube-axi"


def test_file_cache_round_trip(tmp_path):
    cache = FileCache(tmp_path / "c")
    assert cache.read("Chapters001", "info.json") is None
    assert cache.entries() == []
    cache.write("Chapters001", "info.json", b"{}")
    assert cache.read("Chapters001", "info.json") == b"{}"
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "c" / "link").symlink_to(tmp_path / "elsewhere")
    assert [e.video_id for e in cache.entries()] == ["Chapters001"]
    assert list((tmp_path / "c" / "Chapters001").iterdir()) == [
        tmp_path / "c" / "Chapters001" / "info.json"
    ]
    cache.clear()
    cache.clear()
    assert not (tmp_path / "c").exists()
    assert (tmp_path / "elsewhere").exists()


def test_fetch_refuses_a_file_url(monkeypatch):
    opened = []
    monkeypatch.setattr(
        downloader.urllib.request, "urlopen", lambda url, timeout: opened.append(url)
    )
    url = (FIXTURES / "Chapters001" / "info.json").as_uri()
    with pytest.raises(DownloadError) as caught:
        downloader.YtDlp(Programs(None)).fetch(url)
    assert opened == []
    assert str(domain.downloader_failure(caught.value.text)) == (
        "this video is unavailable"
    )
