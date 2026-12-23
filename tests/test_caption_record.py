"""The record of caption requests, on the fixtures and the test clock.

After a refused caption request (HTTP 429), no command sends a caption
request until the wait ends; the wait grows after each refusal that
follows; ``transcript --retry`` sends one request. Only ``transcript``
and ``find`` request a caption track, and two requests for different videos
are ``SPACING`` seconds apart. The fake downloader counts each caption
request, and the test clock never sleeps.
"""

import json
import threading

import pytest
from fake_downloader import FIXTURES, RATE_LIMITED, FakeDownloader
from fake_transcriber import SETUP_HINT
from test_find import with_chapter_lines
from test_frames import FakeCutter
from test_full import FakeCutter as FullCutter
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.cache import LOCK_FILE, FileCache, FileRecord
from youtube_axi.application.captions import (
    HOLD_PROGRESS,
    CaptionGate,
    caption_record,
    request_track,
)
from youtube_axi.domain.caption_record import (
    FIRST_WAIT,
    LONGEST_WAIT,
    OPERATING,
    RECORD_FILE,
    SPACING,
    CaptionRecord,
    continue_hint,
    record_fields,
    record_from,
)
from youtube_axi.domain.captions import caption_track
from youtube_axi.ports import DownloadError

LESSON = "Chapters001"  # automatic captions in en
SONG = "ManualCap01"  # manual captions in en
GUIDE = "Chapters003"  # manual en-US and 175 translations
REFUSED = (
    "YouTube refused a caption request from this host at 2026-11-13 08:00 UTC; "
    "the next caption request is at 2026-11-13 14:00 UTC"
)


@pytest.fixture(autouse=True)
def cutter(monkeypatch):
    fake = FakeCutter()
    monkeypatch.setattr(cli, "make_cutter", lambda: fake)
    return fake


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    return code, decode(captured.out), captured.err


def record(cache_home):
    return caption_record(FileRecord(cache_home))


def refuse_once(capsys, fake, test_clock):
    fake.refusing = True
    _, out, _ = run(capsys, "transcript", LESSON)
    assert out["transcript"] == f"en (automatic), not available now ({REFUSED})"
    assert fake.caption_requests == 1
    fake.refusing = False
    test_clock.advance(SPACING)


# 103: no caption request while a refusal is new.


def test_after_a_refusal_more_commands_send_no_caption_request(
    capsys, fake, test_clock, cache_home
):
    refuse_once(capsys, fake, test_clock)
    _, out, _ = run(capsys, "transcript", LESSON)
    assert out["transcript"] == f"en (automatic), not available now ({REFUSED})"
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON}` after 2026-11-13 14:00 UTC to "
            "request the captions"
        ),
        SETUP_HINT,
        (
            f"Run `youtube-axi transcript {LESSON} --retry` only after a change of "
            "the network; it sends one caption request now"
        ),
        continue_hint(LESSON),
    ]
    _, out, _ = run(capsys, "find", LESSON, "abort")
    assert out["captions"] == f"en (automatic), not available now ({REFUSED})"
    _, out, _ = run(capsys, "transcript", SONG)
    assert out["transcript"] == f"en (manual), not available now ({REFUSED})"
    _, out, _ = run(capsys, "video", SONG)
    assert out["signals"]["captions"] == f"en (manual), not available now ({REFUSED})"
    assert fake.caption_requests == 1, "three more commands, two videos, 0 requests"
    saved = json.loads((cache_home / RECORD_FILE).read_text())
    assert saved == {
        "requested_at": 1794556800.0,
        "video": LESSON,
        "refused_at": 1794556800.0,
        "refusals": 1,
    }


def test_after_the_wait_one_request_and_a_second_refusal_waits_longer(
    capsys, fake, test_clock, cache_home
):
    refuse_once(capsys, fake, test_clock)
    test_clock.advance(FIRST_WAIT)
    fake.refusing = True
    _, out, _ = run(capsys, "transcript", LESSON)
    assert fake.caption_requests == 2, "the wait ended: one request"
    assert out["transcript"].endswith(
        "from this host at 2026-11-13 14:01 UTC; the next caption request is at "
        "2026-11-14 02:01 UTC)"
    ), "the second refusal waits 12 hours"
    assert record(cache_home).refusals == 2
    test_clock.advance(FIRST_WAIT)
    run(capsys, "transcript", LESSON)
    assert fake.caption_requests == 2, "6 hours are not the wait of the second"
    test_clock.advance(FIRST_WAIT)
    fake.refusing = False
    _, out, _ = run(capsys, "transcript", LESSON)
    assert out["transcript"] == "en (automatic)"
    assert fake.caption_requests == 3
    assert record(cache_home).refusals == 0, "a request that operates ends the wait"


def test_the_retry_flag_sends_one_request_in_the_wait(
    capsys, fake, test_clock, cache_home
):
    refuse_once(capsys, fake, test_clock)
    _, out, _ = run(capsys, "transcript", LESSON, "--retry")
    assert out["transcript"] == "en (automatic)"
    assert fake.caption_requests == 2
    assert record(cache_home) == CaptionRecord(1794556860.0, LESSON, None, 0)
    run(capsys, "transcript", LESSON, "--retry")
    assert fake.caption_requests == 2, "the track is cached now"


def test_a_refused_retry_doubles_the_wait(capsys, fake, test_clock, cache_home):
    refuse_once(capsys, fake, test_clock)
    fake.refusing = True
    _, out, _ = run(capsys, "transcript", LESSON, "--retry")
    assert fake.caption_requests == 2
    assert out["transcript"].endswith(
        "at 2026-11-13 08:01 UTC; the next caption request is at 2026-11-13 20:01 UTC)"
    )


def test_a_cached_track_operates_in_the_wait(capsys, fake, test_clock):
    run(capsys, "transcript", SONG)
    test_clock.advance(SPACING)
    fake.refusing = True
    run(capsys, "transcript", LESSON)
    assert fake.caption_requests == 2
    code, out, _ = run(capsys, "transcript", SONG)
    assert (code, out["transcript"]) == (0, "en (manual)")
    _, out, _ = run(capsys, "video", SONG)
    assert out["signals"]["captions"].startswith("en (manual) 1940 chars")
    assert fake.caption_requests == 2


def test_cache_clear_keeps_the_record(capsys, fake, test_clock, cache_home):
    refuse_once(capsys, fake, test_clock)
    (cache_home / "stray.tmp").write_bytes(b"")
    run(capsys, "cache", "clear")
    assert not (cache_home / LESSON).exists()
    assert sorted(p.name for p in cache_home.iterdir()) == [RECORD_FILE, LOCK_FILE]
    assert record(cache_home).refusals == 1
    _, out, _ = run(capsys, "transcript", LESSON)
    assert out["transcript"] == f"en (automatic), not available now ({REFUSED})"
    assert fake.caption_requests == 1


# 107: few caption requests before a refusal.


def test_cold_commands_that_do_not_show_the_speech_send_no_caption_request(
    capsys, fake
):
    _, out, _ = run(capsys, "search", "dough rest between folds")
    assert out["help"][0].startswith("Run `youtube-axi video ")
    _, out, _ = run(capsys, "video", LESSON)
    assert out["signals"]["captions"] == "en (automatic) size not read"
    assert run(capsys, "comments", LESSON)[0] == 0
    _, out, _ = run(capsys, "channel", LESSON)
    assert any(hint.startswith("Run `youtube-axi video ") for hint in out["help"])
    _, out, _ = run(capsys, "frames", SONG, "--by", "interval")
    assert out["captions"].startswith("en (manual), not read (")
    assert all("text" not in row for row in out["moments"])
    assert any(f"transcript {SONG} --from" in hint for hint in out["help"])
    assert run(capsys, "frames", SONG, "--at", "1:00")[0] == 0
    assert fake.caption_requests == 0


def test_two_new_videos_have_the_spacing_and_the_output_names_the_wait(
    capsys, fake, test_clock
):
    _, first, err = run(capsys, "transcript", LESSON)
    assert "wait" not in first and err == ""
    test_clock.advance(15)
    _, second, err = run(capsys, "transcript", SONG)
    assert test_clock.sleeps == [SPACING - 15]
    assert second["wait"] == (
        "45 s before the caption request, because the caption requests of this "
        "host go one at a time and 60 s apart"
    )
    assert err == "youtube-axi: waiting 45 s before the caption request\n"
    requests = [i for i, (kind, _) in enumerate(fake.calls) if kind == "fetch"]
    assert len(requests) == 2


def test_a_short_wait_is_not_named(capsys, fake, test_clock):
    run(capsys, "transcript", LESSON)
    test_clock.advance(SPACING - 1)
    _, out, err = run(capsys, "find", SONG, "never")
    assert test_clock.sleeps == [1]
    assert "wait" not in out and err == ""


def test_a_translation_request_also_waits_for_the_spacing(capsys, fake, test_clock):
    run(capsys, "transcript", SONG)
    _, out, err = run(capsys, "transcript", SONG, "--lang", "de")
    assert test_clock.sleeps == [SPACING]
    assert out["wait"].startswith("60 s before the caption request")
    assert err == "youtube-axi: waiting 60 s before the caption request\n"
    assert fake.caption_requests == 2


def test_a_refused_translation_is_sent_again_only_after_the_spacing(
    capsys, fake, test_clock, cache_home
):
    # A refused translation does not go into the record (yt-dlp #13831: a
    # short limit for translations), but each request waits for the spacing.
    run(capsys, "transcript", GUIDE)
    fake.refusing = True
    for _ in range(3):
        _, out, _ = run(capsys, "transcript", GUIDE, "--lang", "af")
        assert out["transcript"].endswith("(YouTube refused the machine translation)")
    assert test_clock.sleeps == [SPACING] * 3, "60 s before each new request"
    assert fake.caption_requests == 4
    assert record(cache_home).refusals == 0


# The lock: commands at the same time hold the record one at a time.


class HeldDownloader(FakeDownloader):
    """Blocks the first caption request until a second command waits."""

    def __init__(self, clock, refuse_first=False):
        """Count on the test clock; refuse the first request when asked."""
        super().__init__()
        self.clock = clock
        self.refuse_first = refuse_first
        self.fetching = threading.Event()
        self.waiting = threading.Event()
        self.stamps = []

    def fetch(self, url):
        self.stamps.append(self.clock.now())
        if len(self.stamps) == 1:
            self.fetching.set()
            assert self.waiting.wait(10), "the second command did not wait"
            if self.refuse_first:
                self.calls.append(("fetch", url))
                raise DownloadError(RATE_LIMITED)
        return super().fetch(url)


def two_commands(cache_home, test_clock, downloader):
    """Run a caption request for LESSON and one for SONG at the same time."""
    results, lines = {}, []

    def progress(line):
        lines.append(line)
        downloader.waiting.set()

    def request(video_id):
        info = json.loads((FIXTURES / video_id / "info.json").read_text())
        track = caption_track(info)
        assert track is not None
        gate = CaptionGate(FileRecord(cache_home), test_clock, progress)
        cache = FileCache(cache_home)
        results[video_id] = request_track(
            video_id, info, track, downloader, cache, gate
        )

    first = threading.Thread(target=request, args=(LESSON,))
    first.start()
    assert downloader.fetching.wait(10)
    second = threading.Thread(target=request, args=(SONG,))
    second.start()
    first.join(10)
    second.join(10)
    return results, lines


def test_parallel_commands_send_one_at_a_time_with_the_spacing(
    fake, test_clock, cache_home
):
    downloader = HeldDownloader(test_clock)
    results, lines = two_commands(cache_home, test_clock, downloader)
    assert results[LESSON].captions and results[SONG].captions
    assert downloader.stamps[1] - downloader.stamps[0] >= SPACING
    assert lines == [HOLD_PROGRESS, "waiting 60 s before the caption request"]
    assert results[SONG].waited >= SPACING


def test_after_a_refusal_in_one_parallel_command_the_other_sends_nothing(
    fake, test_clock, cache_home
):
    downloader = HeldDownloader(test_clock, refuse_first=True)
    results, lines = two_commands(cache_home, test_clock, downloader)
    assert results[LESSON].retry_at is not None
    assert results[SONG].unavailable == results[LESSON].unavailable
    assert len(downloader.stamps) == 1, "the second command sent 0 requests"
    assert lines == [HOLD_PROGRESS]


# The record and its file.


def test_the_wait_doubles_to_the_longest_wait():
    waits = [CaptionRecord(0, None, 0, n).wait for n in range(6)]
    assert waits == [0, FIRST_WAIT, 2 * FIRST_WAIT, 4 * FIRST_WAIT] + [LONGEST_WAIT] * 2
    assert CaptionRecord(0, None, 0, 10**6).wait == LONGEST_WAIT


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"refused_at": "x", "refusals": 3},
        {"refused_at": 5, "refusals": True},
        {"refused_at": None, "refusals": 2},
        {"requested_at": [], "video": 3},
    ],
)
def test_a_record_with_wrong_fields_has_no_refusal(data):
    found = record_from(data)
    assert found.retry_at is None and found.refusals == 0


def test_the_record_file_round_trips():
    original = CaptionRecord(10.0, LESSON, 20.0, 2)
    assert record_from(record_fields(original)) == original


@pytest.mark.parametrize("raw", [b"{", b"[1]", b"null"])
def test_a_damaged_record_file_is_an_empty_record(cache_home, raw):
    cache_home.mkdir(parents=True)
    (cache_home / RECORD_FILE).write_bytes(raw)
    assert record(cache_home) == CaptionRecord()


def test_request_track_itself_sends_nothing_in_the_wait(
    capsys, fake, test_clock, cache_home
):
    refuse_once(capsys, fake, test_clock)
    info = json.loads((cache_home / LESSON / "info.json").read_text())
    gate = CaptionGate(FileRecord(cache_home), test_clock, print)
    track = caption_track(info)
    assert track is not None
    found = request_track(LESSON, info, track, fake, cli.make_cache(), gate)
    assert found.unavailable == REFUSED
    assert fake.caption_requests == 1


# 104: the texts of a refused caption request name the caption requests,
# give the times of the record and no duration, and name the commands that
# operate; each hint in the wait gives the time of the next caption request.

AFTER = "after 2026-11-13 14:00 UTC"
CONTINUE = (
    f"Run `youtube-axi comments {LESSON}` or `youtube-axi channel {LESSON}`; "
    "`video`, `comments`, `frames`, `channel` and `search` send no caption "
    "request and operate now"
)


def test_a_refused_caption_request_names_the_caption_requests_and_no_duration(
    capsys, fake, test_clock
):
    fake.refusing = True
    _, out, _ = run(capsys, "transcript", LESSON)
    assert out["transcript"] == f"en (automatic), not available now ({REFUSED})"
    assert "caption request" in out["transcript"]
    assert "2026-11-13 08:00 UTC" in out["transcript"], "the time of the refusal"
    assert out["help"][-1] == CONTINUE
    assert continue_hint(LESSON) == CONTINUE and OPERATING in CONTINUE
    text = json.dumps(out)
    assert "hour" not in text and "limits the requests" not in text


def test_find_in_the_wait_gives_the_time_of_the_record(capsys, fake, test_clock):
    refuse_once(capsys, fake, test_clock)
    _, out, _ = run(capsys, "find", LESSON, "abort")
    assert out["captions"] == f"en (automatic), not available now ({REFUSED})"
    assert out["help"][:3] == [
        f"Run `youtube-axi find {LESSON} abort` {AFTER} to also examine the transcript",
        SETUP_HINT,
        CONTINUE,
    ]
    assert not any("again later" in hint for hint in out["help"])
    assert fake.caption_requests == 1


def test_find_in_the_wait_gives_the_time_for_the_part_of_a_chapter_hit(
    capsys, fake, test_clock
):
    fake.infos[GUIDE] = with_chapter_lines()
    refuse_once(capsys, fake, test_clock)
    _, out, _ = run(capsys, "find", GUIDE, "sigmoid")
    assert "chapter_hits" in out, "a chapter line has a time also in the wait"
    part = [hint for hint in out["help"] if "to read the part" in hint]
    assert part == [
        (
            f"Run `youtube-axi transcript {GUIDE} --from 16:50 --to 17:30` {AFTER} "
            "to read the part of the first hits"
        )
    ]


def test_video_in_the_wait_gives_the_time_in_its_caption_hints(
    capsys, fake, test_clock
):
    refuse_once(capsys, fake, test_clock)
    url = f"https://www.youtube.com/watch?v={LESSON}&t=90s"
    _, out, _ = run(capsys, "video", url)
    assert out["signals"]["captions"] == (
        f"en (automatic), not available now ({REFUSED})"
    )
    assert out["help"][0] == (
        f"Run `youtube-axi transcript {LESSON} --from 1:30` {AFTER} to read the "
        "transcript from 1:30, the time of the URL"
    )
    assert (
        f"Run `youtube-axi transcript {LESSON}` {AFTER} to read the transcript"
        in (out["help"])
    )
    assert (
        f"Run `youtube-axi find {LESSON} <term>` to find the times of a word in "
        f"the description, and {AFTER} in the transcript"
    ) in out["help"]
    assert fake.caption_requests == 1


@pytest.mark.parametrize(
    "args",
    [
        ("frames", LESSON, "--by", "chapters"),
        ("frames", LESSON, "--at", "1:00"),
        ("frames", LESSON, "--at", "1:00", "--full-size"),
    ],
)
def test_frames_in_the_wait_gives_the_state_of_the_record_and_no_transcript_hint(
    capsys, fake, test_clock, monkeypatch, args
):
    monkeypatch.setattr(cli, "make_cutter", FullCutter)
    refuse_once(capsys, fake, test_clock)
    code, out, _ = run(capsys, *args)
    assert code == 0
    assert out["captions"] == f"en (automatic), not available now ({REFUSED})"
    hints = out.get("help", [])
    assert not any("youtube-axi transcript" in hint for hint in hints)
    assert fake.caption_requests == 1


def test_after_the_wait_the_hints_have_no_time(capsys, fake, test_clock):
    refuse_once(capsys, fake, test_clock)
    test_clock.advance(FIRST_WAIT)
    _, out, _ = run(capsys, "video", LESSON)
    assert out["signals"]["captions"] == "en (automatic) size not read"
    assert (
        f"Run `youtube-axi transcript {LESSON}` to read the transcript" in (out["help"])
    )
    _, out, _ = run(capsys, "frames", LESSON, "--by", "chapters")
    assert out["captions"].startswith("en (automatic), not read (")
