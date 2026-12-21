"""Storyboard fragments, sheets and frames that are empty or damaged.

A fragment response that is not a complete image is not kept. A cached
fragment that is not a complete image is absent, and one new request gets it.
A cached sheet or frame of 0 bytes is made again.
"""

import pytest
from fake_downloader import FIXTURES
from test_frames import FakeCutter, ScriptedPrograms, tile
from test_full import FakeClock
from test_full import FakeCutter as StreamCutter
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.frames import FfmpegCutter
from youtube_axi.domain.images import valid_fragment
from youtube_axi.ports import CutError, ProgramRun

LESSON = "Chapters001"  # sb0 160x90, 6 fragments
FRAGMENT = (FIXTURES / LESSON / "storyboard.sb0.0.webp").read_bytes()
INVALID = {
    "error": "YouTube gave data for this video that is not valid",
    "help": [
        "Run the same command again later; it requests the data again",
        "Run `youtube-axi doctor --offline` if you think that this result is incorrect",
    ],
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


def fragment_requests(fake):
    return [url for kind, url in fake.calls if kind == "fetch" and "/sb/" in url]


def test_the_fragment_rule():
    assert valid_fragment(FRAGMENT)
    assert not valid_fragment(b"")
    assert not valid_fragment(FRAGMENT[:-1])
    assert not valid_fragment(FRAGMENT[:12])
    assert not valid_fragment(b"<html>error</html>")
    jpeg = b"\xff\xd8\xff\xe0" + bytes(100) + b"\xff\xd9"
    assert valid_fragment(jpeg)
    assert valid_fragment(jpeg + bytes(4)), "padding after the end marker"
    assert not valid_fragment(jpeg[:-2])


def test_an_empty_fragment_response_is_not_kept(
    capsys, monkeypatch, fake, cutter, cache_home
):
    fetch = fake.fetch
    monkeypatch.setattr(fake, "fetch", lambda url: b"" if "/sb/" in url else fetch(url))
    code, out = run(capsys, "frames", LESSON, "--by", "chapters")
    assert (code, out) == (1, INVALID)
    assert not list((cache_home / LESSON).glob("storyboard.*"))
    assert cutter.calls == []
    # The next command gets a good response and makes the sheet.
    monkeypatch.setattr(fake, "fetch", fetch)
    code, out = run(capsys, "frames", LESSON, "--by", "chapters")
    assert code == 0
    assert out["frames"] == "9 from chapters (the video has 9 chapters)"
    assert len(out["files"]) == 1
    assert (cache_home / LESSON / "storyboard.sb0.0.webp").read_bytes() == FRAGMENT


@pytest.mark.parametrize("damage", [b"", FRAGMENT[: len(FRAGMENT) // 2]])
def test_a_damaged_cached_fragment_causes_one_new_request(
    capsys, fake, cutter, cache_home, damage
):
    run(capsys, "frames", LESSON, "--by", "chapters")
    before = fragment_requests(fake)
    assert len(before) == 6
    (cache_home / LESSON / "storyboard.sb0.0.webp").write_bytes(damage)
    code, out = run(capsys, "frames", LESSON, "--by", "interval", "--max", "20")
    assert code == 0
    assert out["frames"].startswith("20 from interval")
    assert fragment_requests(fake)[len(before) :] == [before[0]]
    assert (cache_home / LESSON / "storyboard.sb0.0.webp").read_bytes() == FRAGMENT


def test_a_damaged_fragment_that_stays_damaged_is_an_error(
    capsys, monkeypatch, fake, cutter, cache_home
):
    run(capsys, "frames", LESSON, "--by", "chapters")
    (cache_home / LESSON / "storyboard.sb0.0.webp").write_bytes(b"RIFF")
    fetch = fake.fetch

    def cut_short(url):
        # The fake records the request; YouTube gives a part of the image.
        data = fetch(url)
        return data[:100] if "/sb/" in url else data

    monkeypatch.setattr(fake, "fetch", cut_short)
    code, out = run(capsys, "frames", LESSON, "--by", "interval")
    assert (code, out) == (1, INVALID)
    # One new request for the fragment, and no loop.
    assert len(fragment_requests(fake)) == 7
    assert (cache_home / LESSON / "storyboard.sb0.0.webp").read_bytes() == b"RIFF"


def test_a_cached_sheet_of_0_bytes_is_made_again(capsys, fake, cutter, cache_home):
    _, first = run(capsys, "frames", LESSON, "--by", "chapters")
    sheet = cache_home / LESSON / first["files"][0]["path"].rsplit("/", 1)[1]
    sheet.write_bytes(b"")
    requests = fake.requests
    code, again = run(capsys, "frames", LESSON, "--by", "chapters")
    assert code == 0
    assert again == first
    assert len(cutter.calls) == 2
    assert fake.requests == requests, "the fragments come from the cache"
    assert sheet.stat().st_size > 0


def test_a_cached_full_size_frame_of_0_bytes_is_cut_again(
    capsys, monkeypatch, fake, cache_home
):
    stream_cutter = StreamCutter()
    monkeypatch.setattr(cli, "make_cutter", lambda: stream_cutter)
    monkeypatch.setattr(cli, "make_clock", FakeClock)
    _, first = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    frame = cache_home / LESSON / first["files"][0]["path"].rsplit("/", 1)[1]
    frame.write_bytes(b"")
    code, again = run(capsys, "frames", LESSON, "--at", "8:50", "--full-size")
    assert code == 0
    assert again["files"] == first["files"]
    assert len(stream_cutter.frames) == 2
    assert frame.stat().st_size > 0


class EmptyOutput(ScriptedPrograms):
    """The ``Programs`` port: each run succeeds and writes an empty file."""

    def run(self, argv, timeout):
        self.calls.append(list(argv))
        with open(argv[-1], "wb"):
            pass
        return ProgramRun(0)


def test_the_cutter_does_not_give_an_empty_image():
    with pytest.raises(CutError, match="did not make"):
        FfmpegCutter(EmptyOutput([])).sheet([FRAGMENT], [tile()], 1)
    with pytest.raises(CutError, match="did not make"):
        FfmpegCutter(EmptyOutput([])).frame("https://stream.invalid/x", 5)
