"""Keep each test away from the real cache, network, clock and programs.

The programs are the downloader and the local transcriber.
"""

import types

import pytest
from fake_downloader import FakeDownloader
from fake_transcriber import FakeLocalPrograms, transcriber

from youtube_axi import cli

# 2026-11-13 08:00 UTC: the start time of the test clock.
START = 1794556800


class TestClock:
    """The ``Clock`` port: a fixed time that each wait and ``advance`` move."""

    __test__ = False

    def __init__(self, now: float = START) -> None:
        """Start at a fixed time, without a wait."""
        self.time = now
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.time += seconds

    def advance(self, seconds: float) -> None:
        self.time += seconds


@pytest.fixture(autouse=True)
def cache_home(monkeypatch, tmp_path):
    """Point the cache at a temporary directory, also for console scripts."""
    home = tmp_path / "xdg-cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(home))
    return home / "youtube-axi"


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    """Replace the downloader adapter with the fixture reader."""
    downloader = FakeDownloader()
    monkeypatch.setattr(cli, "make_downloader", lambda: downloader)
    return downloader


@pytest.fixture(autouse=True)
def local_programs(monkeypatch, tmp_path):
    """Replace the local transcriber: by default not on PATH, and no model.

    A test that makes a local transcript replaces ``cli.make_transcriber``
    with one that has the program and the model.
    """
    programs = FakeLocalPrograms()
    absent = transcriber(tmp_path / "empty-hub", programs, program=False)
    monkeypatch.setattr(cli, "make_transcriber", lambda: absent)
    return programs


@pytest.fixture(autouse=True)
def test_clock(monkeypatch):
    """Replace the clock, so that no test reads the real time or sleeps.

    ``cli.time`` gives the same start time, before the earliest ``expire``
    of the recorded caption URLs (2026-11-13 10:03 UTC).
    """
    clock = TestClock()
    monkeypatch.setattr(cli, "make_clock", lambda: clock)
    monkeypatch.setattr(cli, "time", types.SimpleNamespace(time=clock.now))
    return clock
