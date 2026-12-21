"""Each error and each usage error with its hint, and each complete hint run.

One table pairs each row of the downloader table, each other failure and
each usage error with its hints. The test then runs each hint that is a
complete command, on the fixtures, the fake downloader, a fake host for
`doctor`, a fake frame cutter and a temporary home directory. A hint that
tells the agent to run the same command again runs the same command after
the cause is removed. A hint with a placeholder, for example `<video>`, is
not run; its command is parsed with a sample value in place of the
placeholder. A hint without a command says that no command can help.
"""

import dataclasses
import json
import re
import shlex
from collections.abc import Callable
from pathlib import Path

import pytest
from fake_downloader import FIXTURES, FakeDownloader
from fake_transcriber import model_files, transcriber
from test_doctor import FakePrograms, host
from test_frames import FakeCutter as FailingCutter
from test_full import FakeClock, FakeCutter
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.cli.arguments import FIRST_WORDS, _parse
from youtube_axi.domain.caption_record import RECORD_FILE
from youtube_axi.domain.channel import UNKNOWN_CHANNEL_HINT
from youtube_axi.domain.failures import (
    AFTER_END_HINT,
    CLEAR_HINT,
    DOCTOR_HINT,
    DOWNLOADER_FAILURES,
    INVALID_HINTS,
    LIMIT_MESSAGE,
    NO_FIX_HINT,
    OFFLINE_DOCTOR_HINT,
    SANDBOX_HINT,
    START_HINT,
    WAIT_HINT,
)
from youtube_axi.domain.live import LATER_HINT, LIVE_NOW_HINT
from youtube_axi.domain.video import PLAYLIST_HINT
from youtube_axi.ports import DownloadError

LESSON = "Chapters001"  # 11:22, 9 chapters, captions, storyboard 160x90
SONG = "ManualCap01"  # 3:33, no chapters
OWNER = "UC0000KitchenBenchmark01"
QUERY = "dough rest between folds"
PLAYLIST = "https://www.youtube.com/playlist?list=PL0000FixturePlaylist0000000000001"
COMMAND = re.compile(r"`(youtube-axi\b[^`]*)`")
SAMPLES = {"<video>": LESSON, "<term>": "dough", "<other": "dough"}
NETWORK = (SANDBOX_HINT, DOCTOR_HINT)
CUTTER_HINT = "Run `youtube-axi doctor --offline` to examine the frame cutter"
WRITE_HINT = (
    "Run the command again with `XDG_CACHE_HOME=<writable directory>`, or "
    "permit writes to the cache directory"
)
HOME_HELP = "Run `youtube-axi --help` to see the flags and the examples"


def examples(name):
    return f"Run `youtube-axi {name} --help`".replace("  ", " ") + " for the examples"


@dataclasses.dataclass
class Host:
    """The fakes of one test; ``monkeypatch`` makes only the causes."""

    fake: FakeDownloader
    monkeypatch: pytest.MonkeyPatch
    cache_home: Path
    cutter: FakeCutter | FailingCutter = dataclasses.field(default_factory=FakeCutter)


Fault = Callable[[Host], None]


@dataclasses.dataclass(frozen=True)
class Case:
    """One error: the command line, the cause, the output and the hints."""

    name: str
    argv: tuple[str, ...]
    error: str | re.Pattern
    help: tuple[str, ...]
    code: int = 1
    fault: Fault | None = None


def metadata_fails(text: str) -> Fault:
    def fault(env: Host) -> None:
        def fail(video_id):
            raise DownloadError(text)

        env.monkeypatch.setattr(env.fake, "metadata", fail)

    return fault


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def live(status: str, start: int | None = None) -> Fault:
    def fault(env: Host) -> None:
        state = {"live_status": status, "release_timestamp": start}
        env.fake.infos[LESSON] = {**info(LESSON), **state}

    return fault


def bare(env: Host) -> None:
    env.fake.infos[LESSON] = {"id": LESSON, "title": "Bare"}


def channel_fails(env: Host) -> None:
    def fail(url, count):
        raise DownloadError("ERROR: [youtube:tab] x: This channel is unavailable")

    env.monkeypatch.setattr(env.fake, "channel", fail)


def search_fails(env: Host) -> None:
    env.fake.searches[QUERY] = "ERROR: [youtube:search] x: This video is unavailable"


def invalid(env: Host) -> None:
    env.monkeypatch.setattr(env.fake, "metadata", lambda video_id: b"not json")


def read_only(env: Host) -> None:
    env.cache_home.parent.mkdir(parents=True, exist_ok=True)
    env.cache_home.parent.chmod(0o555)


def unreadable(env: Host) -> None:
    def fail(self):
        raise PermissionError(13, "Permission denied")

    env.monkeypatch.setattr(cli.FileCache, "entries", fail)


def unexpected(env: Host) -> None:
    def fail(*args):
        raise KeyError("x")

    env.monkeypatch.setattr(cli.video, "show", fail)


def cutter_fails(env: Host) -> None:
    env.cutter = FailingCutter(fails=True)


def stream_refuses(env: Host) -> None:
    env.cutter = FakeCutter(refusals=2)


def clean(env: Host) -> None:
    """Remove each cause that a fault made."""
    env.monkeypatch.undo()
    if env.cache_home.parent.exists():
        env.cache_home.parent.chmod(0o755)
    env.fake.infos.clear()
    env.fake.searches.clear()
    env.cutter = FakeCutter()


VIDEO_HINT = (
    f"Run `youtube-axi video {LESSON}` to see the title, the channel and the "
    "description"
)
# Each live state, with a command that cannot read the video in that state;
# `video` shows the metadata, and the hint of the state runs the command again
# after the state ends.
LIVE = [
    ("is_live", None, "transcript", (), "this video is live now", LIVE_NOW_HINT),
    ("is_live", None, "comments", (), "this video is live now", LIVE_NOW_HINT),
    (
        "is_upcoming",
        1795197600,
        "find",
        ("dough",),
        "this video has not started; it starts at 2026-11-20 18:00 UTC",
        AFTER_END_HINT,
    ),
    (
        "is_upcoming",
        None,
        "frames",
        (),
        "this video has not started, and the start time is not known",
        AFTER_END_HINT,
    ),
    (
        "post_live",
        None,
        "frames",
        ("--at", "1:00", "--full-size"),
        "this live stream ended a short time ago, and YouTube has not processed it",
        LATER_HINT,
    ),
]
# Each row of the downloader table, with a recorded message where a fixture
# has one, else a message in the form of the downloader.
ROWS = [
    ("PrivateVid1", None, "this video is private", (NO_FIX_HINT,)),
    ("PolicyGone1", None, "this video was removed by YouTube", (NO_FIX_HINT,)),
    ("CopyClaim01", None, "this video is blocked by a copyright claim", (NO_FIX_HINT,)),
    (
        LESSON,
        (
            "ERROR: [youtube] x: This video contains content from WMG, who has "
            "blocked it on copyright grounds"
        ),
        "this video is blocked by a copyright claim",
        (NO_FIX_HINT,),
    ),
    (
        "AgeNoForm01",
        None,
        "this video is restricted by age and needs sign-in",
        (NO_FIX_HINT,),
    ),
    (
        LESSON,
        "ERROR: [youtube] x: This video is age-restricted",
        "this video is restricted by age and needs sign-in",
        (NO_FIX_HINT,),
    ),
    (
        LESSON,
        (
            "ERROR: [youtube] x: This video is available to this channel's members "
            "on level: members-only"
        ),
        "this video is only for channel members",
        (NO_FIX_HINT,),
    ),
    (
        LESSON,
        (
            "ERROR: [youtube] x: Join this channel to get access to members-only "
            "content like this video"
        ),
        "this video is only for channel members",
        (NO_FIX_HINT,),
    ),
    (
        LESSON,
        (
            "ERROR: [youtube] x: The uploader has not made this video available in "
            "your country"
        ),
        "this video is not available in this region",
        (NO_FIX_HINT,),
    ),
    # The messages of the fixtures Upcoming003 and Upcoming004; the hint runs
    # the same command again after the fault is removed.
    (
        LESSON,
        "ERROR: [youtube] x: This live event will begin in 3 hours.",
        (
            "this video has not started; when the command ran, YouTube said "
            "that it starts in 3 hours"
        ),
        (AFTER_END_HINT,),
    ),
    (
        LESSON,
        "ERROR: [youtube] x: Premieres in 2 days",
        (
            "this video has not started; when the command ran, YouTube said "
            "that it starts in 2 days"
        ),
        (AFTER_END_HINT,),
    ),
    # Made by hand: a message without a relative time keeps the row message.
    (
        LESSON,
        "ERROR: [youtube] x: Premiere will begin shortly",
        "this video has not started",
        (AFTER_END_HINT,),
    ),
    (
        LESSON,
        "ERROR: [youtube] x: Sign in to confirm you're not a bot.",
        "YouTube asks for a sign-in to confirm that this is not a bot",
        (DOCTOR_HINT,),
    ),
    (
        LESSON,
        "ERROR: [youtube] x: Please sign in to continue",
        "YouTube asks for a sign-in to confirm that this is not a bot",
        (DOCTOR_HINT,),
    ),
    # A limit that is not a refused caption request: no end time is known, so
    # the texts give none; the downloader text says "up to an hour".
    (
        LESSON,
        "ERROR: The current session has been rate-limited by YouTube for up to an hour",
        (
            "YouTube refused a request from this host because of too many "
            "requests, and gave no end time"
        ),
        ("Run the same command again later; YouTube gives no end time for the limit",),
    ),
    (
        LESSON,
        (
            "ERROR: [youtube] x: Unable to download API page: HTTP Error 429: "
            "Too Many Requests (caused by <HTTPError 429: Too Many Requests>)"
        ),
        LIMIT_MESSAGE,
        (WAIT_HINT,),
    ),
    (
        LESSON,
        "ERROR: [youtube] x: too many requests from this address",
        LIMIT_MESSAGE,
        (WAIT_HINT,),
    ),
    (
        LESSON,
        "ERROR: [youtube] x: This content isn't available, try again later.",
        LIMIT_MESSAGE,
        (WAIT_HINT,),
    ),
    (
        LESSON,
        "network failure: the downloader timed out",
        "cannot reach YouTube",
        NETWORK,
    ),
    (
        LESSON,
        "ERROR: [youtube] x: Unable to download webpage: Remote end closed",
        "cannot reach YouTube",
        NETWORK,
    ),
    (
        LESSON,
        "ERROR: [youtube] x: TransportError: read failed",
        "cannot reach YouTube",
        NETWORK,
    ),
    (LESSON, "ERROR: the read timed out", "cannot reach YouTube", NETWORK),
    (
        LESSON,
        "ERROR: [Errno -3] Temporary failure in name resolution",
        "cannot reach YouTube",
        NETWORK,
    ),
    (LESSON, "ERROR: Connection reset by peer", "cannot reach YouTube", NETWORK),
    ("Unavailabl1", None, "this video is unavailable", (NO_FIX_HINT,)),
    (
        LESSON,
        "downloader not found",
        "cannot start the video downloader",
        (START_HINT,),
    ),
    (
        LESSON,
        "ERROR: something new",
        "cannot get the data of this video",
        (DOCTOR_HINT,),
    ),
]
FAILURES = (
    [
        Case(
            f"row {n}: {message}",
            ("video", video_id),
            message,
            hints,
            fault=metadata_fails(text) if text else None,
        )
        for n, (video_id, text, message, hints) in enumerate(ROWS)
    ]
    + [
        Case(
            f"{status}: {command}",
            (command, LESSON, *extra),
            message,
            (hint, VIDEO_HINT),
            fault=live(status, start),
        )
        for status, start, command, extra, message, hint in LIVE
    ]
    + [
        Case(
            "unknown channel",
            ("channel", "@thishandledoesnotexist-zq9x"),
            "this channel does not exist",
            (UNKNOWN_CHANNEL_HINT,),
        ),
        Case(
            "video without a channel",
            ("channel", LESSON),
            "the data of this video names no channel",
            (DOCTOR_HINT,),
            fault=bare,
        ),
        Case(
            "channel with a video row",
            ("channel", OWNER),
            "cannot get the data of this channel",
            (DOCTOR_HINT,),
            fault=channel_fails,
        ),
        Case(
            "search with a video row",
            ("search", *QUERY.split()),
            "cannot get the search results",
            (DOCTOR_HINT,),
            fault=search_fails,
        ),
        Case(
            "data that is not valid",
            ("video", LESSON),
            "YouTube gave data for this video that is not valid",
            INVALID_HINTS,
            fault=invalid,
        ),
        Case(
            "cache that cannot be written",
            ("video", LESSON),
            re.compile(r"cannot write the cache directory .+: permission denied"),
            (WRITE_HINT, OFFLINE_DOCTOR_HINT),
            fault=read_only,
        ),
        Case(
            "cache that cannot be read",
            ("cache",),
            "cannot read the cache: permission denied",
            (OFFLINE_DOCTOR_HINT,),
            fault=unreadable,
        ),
        Case(
            "unexpected error",
            ("video", LESSON),
            "an unexpected error stopped the command (KeyError)",
            (CLEAR_HINT, OFFLINE_DOCTOR_HINT),
            fault=unexpected,
        ),
        Case(
            "frame cutter that fails",
            ("frames", LESSON, "--at", "1:00"),
            "cannot make the image files",
            (CUTTER_HINT,),
            fault=cutter_fails,
        ),
        Case(
            "stream that refuses two times",
            ("frames", LESSON, "--at", "8:50", "--full-size"),
            "cannot cut a frame from the video stream: the stream refused the request "
            "two times; try again later",
            (
                (
                    f"Run `youtube-axi frames {LESSON} --at 8:50` to see the storyboard "
                    "frames near 8:50"
                ),
            ),
            fault=stream_refuses,
        ),
    ]
)


def usage(name, argv, error, *hints):
    command = argv[0] if argv and argv[0] in cli.COMMANDS else ""
    command = " ".join(argv[:2]) if " ".join(argv[:2]) in cli.COMMANDS else command
    return Case(name, argv, error, hints or (examples(command),), code=2)


LESSON_ENDS = "The video ends at 11:22"
USAGE = [
    usage("unknown command", ("bogus",), "unknown command 'bogus'", HOME_HELP),
    usage("setup", ("setup",), "unknown command 'setup'", FIRST_WORDS["setup"]),
    usage(
        "setup --help",
        ("setup", "--help"),
        "unknown command 'setup'",
        FIRST_WORDS["setup"],
    ),
    usage(
        "unknown flag of the home view",
        ("--bogus",),
        "unknown flag --bogus for `youtube-axi`",
    ),
    usage(
        "unknown flag",
        ("cache", "--bogus"),
        "unknown flag --bogus for `youtube-axi cache`",
    ),
    usage(
        "doctor flag",
        ("doctor", "--bogus"),
        "unknown flag --bogus for `youtube-axi doctor`",
    ),
    usage(
        "setup hooks flag",
        ("setup", "hooks", "--bogus"),
        "unknown flag --bogus for `youtube-axi setup hooks`",
    ),
    usage(
        "version with a command",
        ("video", LESSON, "--version"),
        "--version must be used alone",
    ),
    usage(
        "switch with a value", ("video", LESSON, "--full=1"), "--full takes no value"
    ),
    usage(
        "switch two times",
        ("video", LESSON, "--full", "--full"),
        "--full can occur only once",
    ),
    usage(
        "unexpected argument", ("video", LESSON, "extra"), "unexpected argument 'extra'"
    ),
    usage("absent value", ("comments", LESSON, "--limit"), "--limit needs a value"),
    usage(
        "value two times",
        ("comments", LESSON, "--limit", "5", "--limit", "6"),
        "--limit can occur only once",
    ),
    usage(
        "invalid limit",
        ("find", LESSON, "x", "--limit", "0"),
        "--limit needs a whole number from 1 to 1000",
    ),
    usage(
        "search limit",
        ("search", "x", "--limit", "21"),
        "--limit needs a whole number from 1 to 20",
    ),
    usage("absent video", ("video",), "<video> is required"),
    usage("absent query", ("search",), "<query>... is required"),
    usage("empty term", ("find", LESSON, " "), "a <term> cannot be empty"),
    usage("empty query", ("search", " "), "a <query> cannot be empty"),
    usage(
        "invalid video",
        ("comments", "abc"),
        "invalid <video> 'abc': not a YouTube URL or an 11-character video ID",
    ),
    usage(
        "channel URL as a video",
        ("video", "https://www.youtube.com/@nia-brooks-kitchen"),
        "invalid <video> 'https://www.youtube.com/@nia-brooks-kitchen': it names a channel, "
        "not a video",
        "Run `youtube-axi channel @nia-brooks-kitchen` to see the channel",
    ),
    usage(
        "channel ID as a video",
        ("transcript", f"https://www.youtube.com/channel/{OWNER}"),
        f"invalid <video> 'https://www.youtube.com/channel/{OWNER}': it names a "
        "channel, not a video",
        f"Run `youtube-axi channel {OWNER}` to see the channel",
    ),
    usage(
        "handle as a video",
        ("find", "@nia-brooks-kitchen", "dough"),
        "invalid <video> '@nia-brooks-kitchen': it names a channel, not a video",
        "Run `youtube-axi channel @nia-brooks-kitchen` to see the channel",
    ),
    usage(
        "playlist",
        ("video", PLAYLIST),
        f"invalid <video> {PLAYLIST[:60]!r}: the URL names a playlist and no video",
        PLAYLIST_HINT,
    ),
    usage(
        "invalid channel",
        ("channel", "abc!"),
        "invalid <channel> 'abc!': not a video, a handle that starts with @, a "
        "channel URL or a channel ID",
    ),
    usage(
        "chapter with a range",
        ("transcript", LESSON, "--chapter", "1", "--from", "1:00"),
        "--chapter cannot be used together with --from or --to",
    ),
    usage(
        "full with a chapter",
        ("transcript", LESSON, "--full", "--chapter", "1"),
        "--full cannot be used together with --chapter, --from or --to",
    ),
    usage(
        "invalid language",
        ("transcript", LESSON, "--lang", "e n"),
        "invalid --lang 'e n': use a code like en",
    ),
    usage(
        "invalid chapter",
        ("transcript", LESSON, "--chapter", "0"),
        "invalid --chapter '0': use a number from 1",
    ),
    usage(
        "invalid time",
        ("transcript", LESSON, "--from", "x"),
        "invalid --from 'x': use seconds, m:ss or h:mm:ss",
    ),
    usage(
        "reversed range",
        ("transcript", LESSON, "--from", "2:00", "--to", "1:00"),
        "--from must be before --to",
    ),
    usage(
        "chapter out of range",
        ("transcript", LESSON, "--chapter", "99"),
        "this video has no chapter 99; it has 9 chapters",
        f"This video has chapters 1 to 9; run `youtube-axi transcript {LESSON} "
        "--chapter 9` to read the last chapter",
    ),
    usage(
        "chapter of a video without chapters",
        ("transcript", SONG, "--chapter", "1"),
        "this video has no chapter 1; it has no chapters",
        f"This video has no chapters; run `youtube-axi transcript {SONG}` to read "
        "it from the start",
    ),
    usage(
        "start after the end",
        ("transcript", LESSON, "--from", "20:00"),
        "--from 20:00 is at or after the end of the video (11:22)",
        f"{LESSON_ENDS}; give --from a time before the end, for example "
        f"`youtube-axi transcript {LESSON} --from 11:21`",
    ),
    usage(
        "end after the end",
        ("transcript", LESSON, "--from", "1:00", "--to", "20:00"),
        "--to 20:00 is after the end of the video (11:22)",
        f"{LESSON_ENDS}; run `youtube-axi transcript {LESSON} --from 1:00 --to 11:22`",
    ),
    usage(
        "at with by",
        ("frames", LESSON, "--at", "1:00", "--by", "heatmap"),
        "use --at or --by, not both",
    ),
    usage(
        "window without at", ("frames", LESSON, "--window", "5"), "--window needs --at"
    ),
    usage(
        "unknown method",
        ("frames", LESSON, "--by", "bogus"),
        "--by needs one of: auto, heatmap, comments, chapters, scenes, interval",
    ),
    usage(
        "invalid max",
        ("frames", LESSON, "--max", "0"),
        "--max needs a whole number from 1 to 100",
    ),
    usage(
        "sheet with no sheet",
        ("frames", LESSON, "--sheet", "--no-sheet"),
        "use --sheet or --no-sheet, not both",
    ),
    usage(
        "invalid at",
        ("frames", LESSON, "--at", "4.5"),
        "invalid --at '4.5': use seconds, m:ss or h:mm:ss",
    ),
    usage(
        "invalid window",
        ("frames", LESSON, "--at", "1:00", "--window", "0"),
        "--window needs a whole number from 1 to 60",
    ),
    usage(
        "at after the end",
        ("frames", LESSON, "--at", "11:30"),
        "--at 11:30 is not before the end of the video (11:22)",
        f"{LESSON_ENDS}; give --at a time before the end, for example "
        f"`youtube-axi frames {LESSON} --at 11:21`",
    ),
    usage(
        "full size with sheet",
        ("frames", LESSON, "--full-size", "--sheet"),
        "--full-size writes one file for each frame; do not use --sheet",
    ),
    usage(
        "full size with window",
        ("frames", LESSON, "--at", "1:00", "--window", "5", "--full-size"),
        "--full-size cuts one frame at each --at time; to see more, give more "
        "--at times",
    ),
    usage(
        "full size at after the end",
        ("frames", LESSON, "--at", "11:30", "--full-size"),
        "--at 11:30 is not before the end of the video (11:22)",
        f"{LESSON_ENDS}; give --at a time before the end, for example "
        f"`youtube-axi frames {LESSON} --at 11:21 --full-size`",
    ),
]


@pytest.fixture
def env(monkeypatch, fake, cache_home, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(cli, "LocalPrograms", lambda: FakePrograms(host()))
    with pytest.MonkeyPatch.context() as causes:
        state = Host(fake, causes, cache_home)
        monkeypatch.setattr(cli, "make_cutter", lambda: state.cutter)
        monkeypatch.setattr(cli, "make_clock", FakeClock)
        yield state


def run(capsys, args):
    try:
        code = cli.run(list(args))
    except SystemExit as exc:  # the report of an unexpected error
        code = exc.code
    return code, decode(capsys.readouterr().out)


def hint_commands(hint: str, argv: tuple[str, ...]) -> list[list[str]]:
    """Give the command lines of a hint, without `youtube-axi`."""
    commands = [shlex.split(text)[1:] for text in COMMAND.findall(hint)]
    if "command again" in hint:
        commands.append(list(argv))
    return commands


def check_form(args: list[str]) -> None:
    filled = [next((v for k, v in SAMPLES.items() if a.startswith(k)), a) for a in args]
    assert _parse(filled).name in cli.COMMANDS


@pytest.mark.parametrize("case", FAILURES + USAGE, ids=lambda case: case.name)
def test_each_error_has_its_hint_and_each_complete_hint_operates(case, env, capsys):
    if case.fault:
        case.fault(env)
    code, out = run(capsys, case.argv)
    assert (code, out["help"]) == (case.code, list(case.help))
    if isinstance(case.error, re.Pattern):
        assert case.error.fullmatch(out["error"])
    else:
        assert out["error"] == case.error
    clean(env)
    for hint in case.help:
        commands = hint_commands(hint, case.argv)
        if hint in (NO_FIX_HINT, PLAYLIST_HINT, LIVE_NOW_HINT):
            assert commands == []
            assert "youtube-axi" in hint
        for args in commands:
            if any("<" in arg for arg in args):
                check_form(args)
                continue
            assert run(capsys, args)[0] == 0, (hint, args)


def test_each_row_of_the_downloader_table_has_a_case():
    texts = [text.lower() for _, text, _, _ in ROWS if text]
    recorded = [
        json.loads((FIXTURES / video_id / "downloader.json").read_text())["stderr"]
        for video_id, text, _, _ in ROWS
        if text is None
    ]
    texts += [text.lower() for text in recorded]
    for marker, row in DOWNLOADER_FAILURES:
        assert any(marker in text for text in texts), marker
        assert row in {(message, hints) for _, _, message, hints in ROWS}


def test_each_live_state_has_a_case():
    states = {(status, start is not None) for status, start, *_ in LIVE}
    assert states == {
        ("is_live", False),
        ("is_upcoming", True),
        ("is_upcoming", False),
        ("post_live", False),
    }


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={LESSON}&t=90s",
        f"https://youtu.be/{LESSON}?t=90",
        f"https://www.youtube.com/watch?v={LESSON}&t=1m30s",
        f"https://www.youtube.com/watch?v={LESSON}#t=90",
        f"https://www.youtube.com/embed/{LESSON}?start=90",
    ],
)
def test_the_time_of_a_url_gives_the_transcript_and_frames_hints(url, env, capsys):
    code, out = run(capsys, ("video", url))
    assert (code, out["video"]["id"]) == (0, LESSON)
    transcript, frames = out["help"][:2]
    assert transcript == (
        f"Run `youtube-axi transcript {LESSON} --from 1:30` to read the transcript "
        "from 1:30, the time of the URL"
    )
    assert frames.startswith(
        f"If you can read images, run `youtube-axi frames {LESSON} --at 1:30` "
    )
    for hint in (transcript, frames):
        for args in hint_commands(hint, ()):
            assert run(capsys, args)[0] == 0


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={LESSON}&t=20m",  # after the end
        f"https://www.youtube.com/watch?v={LESSON}&t=abc",  # not a time
        "https://www.youtube.com/watch?v=SmallVid001&t=5",  # no captions, 48x27
    ],
)
def test_a_url_time_without_a_usable_hint_adds_none(url, env, capsys):
    code, out = run(capsys, ("video", url))
    assert code == 0
    assert not any("the time of the URL" in hint for hint in out["help"])
    assert not any("--at" in hint for hint in out["help"])


# 104: in the wait after a refused caption request, each command gives hints
# that operate, and no hint says "again later" without the time of the record.

WAIT_COMMANDS = [
    ("",),
    ("search", QUERY),
    ("channel", LESSON),
    ("video", LESSON),
    ("video", f"https://www.youtube.com/watch?v={LESSON}&t=90s"),
    ("transcript", LESSON),
    ("find", LESSON, "abort"),
    ("comments", LESSON),
    ("frames", LESSON),
    ("frames", LESSON, "--at", "1:00"),
    ("doctor", "--offline"),
]


@pytest.mark.parametrize("argv", WAIT_COMMANDS, ids=" ".join)
def test_each_hint_in_the_wait_after_a_refusal_operates(argv, env, capsys):
    refused_at = FakeClock().now() - 60
    env.cache_home.mkdir(parents=True)
    record = {"requested_at": refused_at, "refused_at": refused_at, "refusals": 1}
    (env.cache_home / RECORD_FILE).write_text(json.dumps(record))
    code, out = run(capsys, argv)
    assert code == 0
    texts = [*out.get("help", []), *out.get("actions", [])]
    assert texts
    for text in texts:
        assert "again later" not in text, text
        assert "one hour" not in text, text
        for args in hint_commands(text, argv):
            if any("<" in arg for arg in args):
                check_form(args)
            elif "--retry" in args:
                assert "only after a change of the network" in text
            elif args[0] != "video" or (FIXTURES / args[1]).exists():
                assert run(capsys, args)[0] == 0, (text, args)
    assert env.fake.caption_requests == 0, "no hint sends a caption request"


# 114: with the local transcriber and its model on the host, the hints of
# `transcript` and `find` in the wait and for a video without captions name
# `transcript --local`, and that command operates with no caption request.

LOCAL_COMMANDS = [
    ("transcript", LESSON),
    ("find", LESSON, "abort"),
    ("transcript", "SmallVid001"),
    ("find", "SmallVid001", "cat"),
]


@pytest.mark.parametrize("argv", LOCAL_COMMANDS, ids=" ".join)
def test_each_local_hint_operates_with_no_caption_request(
    argv, env, capsys, tmp_path, local_programs
):
    ready = transcriber(model_files(tmp_path / "hub"), local_programs)
    env.monkeypatch.setattr(cli, "make_transcriber", lambda: ready)
    if argv[1] == LESSON:
        refused_at = FakeClock().now() - 60
        env.cache_home.mkdir(parents=True)
        record = {"requested_at": refused_at, "refused_at": refused_at, "refusals": 1}
        (env.cache_home / RECORD_FILE).write_text(json.dumps(record))
    code, out = run(capsys, argv)
    assert code == 0
    local = [hint for hint in out["help"] if "--local" in hint]
    assert len(local) == 1
    assert re.search(
        r"it takes approximately \d+( s| min)?( to \d+ (s|min))? on the CPU$", local[0]
    )
    for args in hint_commands(local[0], argv):
        code, made = run(capsys, args)
        assert code == 0, (local[0], args, made)
        assert made["transcript"] == "en (local transcript, model large-v3-turbo)"
    assert env.fake.caption_requests == 0
    assert env.fake.audio_downloads == 1
