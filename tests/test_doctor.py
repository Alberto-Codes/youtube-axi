"""`doctor` and `doctor --offline`: the programs and the reachability, faked.

No test runs an external program or contacts the network.
"""

import json
import subprocess
from pathlib import Path

import pytest
from fake_transcriber import model_files, transcriber
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters import programs as programs_adapter
from youtube_axi.adapters.programs import LocalPrograms
from youtube_axi.domain.caption_record import FIRST_WAIT, NO_REFUSAL, RECORD_FILE
from youtube_axi.ports import ProgramRun

INFO = Path(__file__).parent / "fixtures/ManualCap01/info.json"
PROBE = "YE7VzlLtp-4"
VERBOSE = (
    "[debug] yt-dlp version stable@2026.10.26 from yt-dlp/yt-dlp [c91f8de0b]\n"
    "[debug] Optional libraries: Cryptodome-3.24.1, brotli-1.2.1, "
    "curl_cffi-0.17.0, websockets-17.3, yt_dlp_ejs-{ejs}\n"
    "[debug] JS runtimes: deno-2.9.8\n"
)
BOT_CHECK = (
    f"ERROR: [youtube] {PROBE}: Sign in to confirm you're not a bot. "
    "Use --cookies-from-browser or --cookies for the authentication.\n"
)
REFUSED = (
    f"ERROR: [youtube] {PROBE}: Unable to download API page: "
    "<urlopen error [Errno 111] Connection refused>\n"
)


def probe_metadata() -> str:
    """Return ManualCap01 metadata with the live probe id."""
    data = json.loads(INFO.read_text())
    data["id"] = PROBE
    data["display_id"] = PROBE
    return json.dumps(data)


PROTOCOLS = "Supported file protocols:\nInput:\n  file\n  https\nOutput:\n  file\n"
DECODERS = (
    "Decoders:\n ------\n VFS..D h264                 H.264\n"
    " VFS..D vp9                  Google VP9\n"
)


@pytest.fixture(autouse=True)
def local_model(monkeypatch, tmp_path, local_programs):
    """Put the model of the local transcriber on the host of each test."""
    ready = transcriber(model_files(tmp_path / "hub"), local_programs)
    monkeypatch.setattr(cli, "make_transcriber", lambda: ready)
    return ready


def host(metadata=None):
    """Return the program results of a correct host, keyed by command line."""
    runs = {
        "yt-dlp --version": ProgramRun(0, "2026.10.26\n"),
        "yt-dlp --ignore-config -v": ProgramRun(2, "", VERBOSE.format(ejs="0.8.0")),
        "deno --version": ProgramRun(0, "deno 2.9.8 (stable, release)\nv8 15.0\n"),
        "node --version": ProgramRun(0, "v26.13.1\n"),
        "ffmpeg -version": ProgramRun(
            0, "ffmpeg version 9.0.2 Copyright (c) 2000-2026 the FFmpeg developers\n"
        ),
        "metadata": metadata or ProgramRun(0, probe_metadata()),
        "labels": ProgramRun(0),
        "ffmpeg -hide_banner -protocols": ProgramRun(0, PROTOCOLS),
        "ffmpeg -hide_banner -decoders": ProgramRun(0, DECODERS),
        "whisper-ctranslate2 --version": ProgramRun(0, "whisper-ctranslate2 0.5.9\n"),
    }
    return runs


class FakePrograms:
    """The ``Programs`` port from a table of results; it records each call."""

    def __init__(self, runs):
        """Keep the table of results by command line."""
        self.runs = runs
        self.calls = []

    def run(self, argv, timeout):
        self.calls.append(tuple(argv))
        key = " ".join(argv)
        if "-J" in argv:
            assert tuple(argv) == (
                "yt-dlp",
                "--ignore-config",
                "--no-progress",
                "-J",
                "--skip-download",
                "--",
                PROBE,
            )
            key = "metadata"
        if "lavfi" in argv:
            key = "labels"
        return self.runs[key]


def doctor(monkeypatch, capsys, runs, *flags):
    fake = FakePrograms(runs)
    monkeypatch.setattr(cli, "LocalPrograms", lambda: fake)
    code = cli.run(["doctor", *flags])
    captured = capsys.readouterr()
    assert captured.err.startswith("doctor: ")
    assert captured.out.rstrip().splitlines()[-1].startswith("problems: ")
    return code, decode(captured.out), fake


def states(out):
    return {row["program"]: row["state"] for row in out["programs"]}


def test_a_correct_host_has_no_problem(monkeypatch, capsys):
    code, out, fake = doctor(monkeypatch, capsys, host())
    assert code == 0
    assert out["programs"] == [
        {
            "program": "yt-dlp",
            "purpose": "downloader",
            "version": "2026.10.26",
            "state": "correct",
        },
        {
            "program": "yt-dlp-ejs",
            "purpose": "JavaScript component",
            "version": "0.8.0",
            "state": "correct",
        },
        {
            "program": "deno",
            "purpose": "JavaScript runtime",
            "version": "2.9.8",
            "state": "correct",
        },
        {
            "program": "ffmpeg",
            "purpose": "frame cutter",
            "version": "9.0.2",
            "state": "correct",
        },
        {
            "program": "whisper-ctranslate2",
            "purpose": "local transcriber (optional)",
            "version": "0.5.9",
            "state": "correct",
        },
    ]
    assert out["reachability"] == "correct"
    assert out["local_model"] == "correct"
    assert "optional" not in out
    assert "actions" not in out
    assert out["help"] == [
        cli.VIDEO_HINT,
        "Run `youtube-axi --help` to see the commands",
    ]
    assert out["problems"] == 0
    assert all(not call[0].startswith(("brew", "uv")) for call in fake.calls)


def test_an_absent_frame_cutter_and_a_bot_check_match_the_reference(
    monkeypatch, capsys
):
    runs = host(metadata=ProgramRun(1, "", BOT_CHECK))
    runs["ffmpeg -version"] = None
    code, out, _ = doctor(monkeypatch, capsys, runs)
    assert code == 0
    assert states(out)["ffmpeg"] == "absent"
    assert out["programs"][3]["version"] == "none"
    assert out["reachability"] == "bot check"
    assert out["actions"] == [
        (
            "Install ffmpeg 9.0.2 or newer: `brew install ffmpeg`. Without Homebrew, "
            "use the package manager of the operating system."
        ),
        (
            "YouTube demands sign-in from this host, or limits its requests, and "
            "gives no end time. Wait, or use a different network."
        ),
    ]
    assert out["help"] == ["Run `youtube-axi doctor` again after each action"]
    assert out["problems"] == 2


def test_an_absent_downloader_has_one_action_with_its_component_and_no_request(
    monkeypatch, capsys
):
    runs = host()
    runs["yt-dlp --version"] = None
    runs["yt-dlp --ignore-config -v"] = None
    code, out, fake = doctor(monkeypatch, capsys, runs)
    assert code == 0
    assert states(out)["yt-dlp"] == "absent"
    assert states(out)["yt-dlp-ejs"] == "absent"
    assert out["reachability"] == "not checked"
    assert out["actions"] == [
        (
            "Install yt-dlp 2026.10.26 or newer: `brew install yt-dlp`. Without "
            'Homebrew: `uv tool install --upgrade "yt-dlp[default]"`.'
        ),
    ]
    assert out["problems"] == 1
    assert fake.calls[0] == ("yt-dlp", "--version")
    assert all(call[0] != "yt-dlp" for call in fake.calls[1:])


@pytest.mark.parametrize(
    ("key", "run", "program", "minimum"),
    [
        ("yt-dlp --version", ProgramRun(0, "2025.12.31\n"), "yt-dlp", "2026.10.26"),
        (
            "yt-dlp --ignore-config -v",
            ProgramRun(0, VERBOSE.format(ejs="0.7.9")),
            "yt-dlp-ejs",
            "0.8.0",
        ),
        ("deno --version", ProgramRun(0, "deno 2.2.12 (stable)\n"), "deno", "2.3.0"),
        (
            "ffmpeg -version",
            ProgramRun(0, "ffmpeg version n7.1 Copyright\n"),
            "ffmpeg",
            "9.0.2",
        ),
    ],
)
def test_a_program_that_is_too_old_needs_an_update_to_the_minimum(
    monkeypatch, capsys, key, run, program, minimum
):
    runs = host()
    runs[key] = run
    code, out, _ = doctor(monkeypatch, capsys, runs)
    assert code == 0
    assert states(out)[program] == "too old"
    assert [s for s in states(out).values() if s != "correct"] == ["too old"]
    assert len(out["actions"]) == 1
    assert out["actions"][0].startswith(
        f"Update {program} to {minimum} or newer: `brew install "
    )
    assert out["problems"] == 1


def test_a_refused_network_is_a_network_failure(monkeypatch, capsys):
    code, out, _ = doctor(
        monkeypatch, capsys, host(metadata=ProgramRun(1, "", REFUSED))
    )
    assert code == 0
    assert set(states(out).values()) == {"correct"}
    assert out["reachability"] == "network failure"
    assert out["actions"] == [
        (
            "Examine the network connection of this host. A sandbox without "
            "network access is a possible cause. Permit network access for "
            "youtube-axi."
        )
    ]
    assert out["problems"] == 1


def test_a_writable_cache_is_no_problem(monkeypatch, capsys, cache_home):
    _, out, _ = doctor(monkeypatch, capsys, host())
    assert out["cache"] == {"directory": str(cache_home), "state": "writable"}
    assert cache_home.is_dir()
    assert list(cache_home.iterdir()) == []


def test_a_cache_that_is_not_writable_is_a_problem(monkeypatch, capsys, cache_home):
    cache_home.parent.mkdir()
    cache_home.parent.chmod(0o555)
    try:
        _, out, _ = doctor(monkeypatch, capsys, host())
    finally:
        cache_home.parent.chmod(0o755)
    assert out["cache"] == {"directory": str(cache_home), "state": "not writable"}
    assert out["actions"] == [
        (
            "Permit writes to the cache directory, or set "
            "`XDG_CACHE_HOME=<writable directory>` for each command."
        )
    ]
    assert out["help"] == ["Run `youtube-axi doctor` again after each action"]
    assert out["problems"] == 1


@pytest.mark.parametrize(
    "run",
    [
        ProgramRun(-1, timed_out=True),
        ProgramRun(0, "not json"),
        ProgramRun(0, '{"id": "other"}'),
    ],
)
def test_a_timeout_or_wrong_metadata_is_a_network_failure(monkeypatch, capsys, run):
    _, out, _ = doctor(monkeypatch, capsys, host(metadata=run))
    assert out["reachability"] == "network failure"
    assert out["problems"] == 1


def test_a_rate_limit_is_a_refusal_by_youtube(monkeypatch, capsys):
    stderr = (
        f"ERROR: [youtube] {PROBE}: This content isn't available, try again later\n"
    )
    _, out, _ = doctor(monkeypatch, capsys, host(metadata=ProgramRun(1, "", stderr)))
    assert out["reachability"] == "bot check"


def test_node_alone_is_reported_but_the_action_is_deno(monkeypatch, capsys):
    runs = host()
    runs["deno --version"] = None
    _, out, _ = doctor(monkeypatch, capsys, runs)
    runtime = out["programs"][2]
    assert (runtime["program"], runtime["version"]) == ("node", "26.13.1")
    assert runtime["state"] == "not enabled"
    assert out["actions"][0].startswith(
        "Install deno 2.3.0 or newer: `brew install deno`."
    )
    assert out["problems"] == 1


def test_an_old_node_alone_is_too_old(monkeypatch, capsys):
    runs = host()
    runs["deno --version"] = None
    runs["node --version"] = ProgramRun(0, "v20.11.0\n")
    _, out, _ = doctor(monkeypatch, capsys, runs)
    assert out["programs"][2]["state"] == "too old"
    assert out["actions"][0].startswith("Install deno 2.3.0 or newer: ")


def test_no_runtime_is_an_absent_deno(monkeypatch, capsys):
    runs = host()
    runs["deno --version"] = None
    runs["node --version"] = None
    _, out, _ = doctor(monkeypatch, capsys, runs)
    assert out["programs"][2]["program"] == "deno"
    assert out["programs"][2]["state"] == "absent"


@pytest.mark.parametrize(
    "run", [ProgramRun(1, "", "boom"), ProgramRun(0, "ffmpeg version N-118000-g1")]
)
def test_a_program_without_a_version_is_a_problem(monkeypatch, capsys, run):
    runs = host()
    runs["ffmpeg -version"] = run
    _, out, _ = doctor(monkeypatch, capsys, runs)
    assert states(out)["ffmpeg"] == "unknown version"
    assert out["problems"] == 1


def test_a_component_absent_from_the_libraries_line_is_absent(monkeypatch, capsys):
    runs = host()
    runs["yt-dlp --ignore-config -v"] = ProgramRun(
        0, "", "[debug] Optional libraries: brotli-1.2.1, certifi-2026.10.23\n"
    )
    _, out, _ = doctor(monkeypatch, capsys, runs)
    assert states(out)["yt-dlp-ejs"] == "absent"
    assert out["actions"][0].startswith(
        "Install yt-dlp-ejs 0.8.0 or newer: `brew install yt-dlp`."
    )


def test_doctor_has_its_own_help_and_rejects_a_flag(capsys):
    assert cli.run(["doctor", "--help"]) == 0
    out = decode(capsys.readouterr().out)
    assert out["usage"] == "youtube-axi doctor [--offline] [--help]"
    assert cli.run(["doctor", "--fix"]) == 2
    out = decode(capsys.readouterr().out)
    assert out["error"] == "unknown flag --fix for `youtube-axi doctor`"
    assert out["flags"] == ["--offline", "--help"]


def test_the_adapter_reports_an_absent_program(monkeypatch):
    monkeypatch.setattr(programs_adapter.shutil, "which", lambda name: None)
    assert LocalPrograms().run(("yt-dlp", "--version"), 1) is None


def test_the_adapter_collects_the_output_without_input(monkeypatch):
    seen = {}

    def fake_run(argv, **options):
        seen.update(argv=argv, **options)
        return subprocess.CompletedProcess(argv, 3, "out", "err")

    monkeypatch.setattr(programs_adapter.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(programs_adapter.subprocess, "run", fake_run)
    assert LocalPrograms().run(("deno", "--version"), 5) == ProgramRun(3, "out", "err")
    assert seen["argv"] == ["/bin/deno", "--version"]
    assert seen["stdin"] is subprocess.DEVNULL
    assert seen["timeout"] == 5


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (subprocess.TimeoutExpired("yt-dlp", 1), ProgramRun(-1, timed_out=True)),
        (PermissionError(13, "Permission denied"), None),
    ],
)
def test_the_adapter_reports_a_timeout_and_a_start_failure(
    monkeypatch, error, expected
):
    def fake_run(argv, **options):
        raise error

    monkeypatch.setattr(programs_adapter.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(programs_adapter.subprocess, "run", fake_run)
    assert LocalPrograms().run(("yt-dlp", "--version"), 1) == expected


def test_a_downloader_that_cannot_start_for_the_request_is_not_checked(
    monkeypatch, capsys
):
    runs = host()
    runs["metadata"] = None
    _, out, _ = doctor(monkeypatch, capsys, runs)
    assert out["reachability"] == "not checked"
    assert out["problems"] == 0


def bot_check_without_ffmpeg():
    runs = host(metadata=ProgramRun(1, "", BOT_CHECK))
    runs["ffmpeg -version"] = None
    return runs


@pytest.mark.parametrize(
    ("runs", "writable", "flags"),
    [
        (host(), True, ()),
        (bot_check_without_ffmpeg(), True, ()),
        (host(metadata=ProgramRun(1, "", REFUSED)), False, ()),
        (host(), True, ("--offline",)),
    ],
)
def test_each_reference_example_is_the_output(
    monkeypatch, capsys, tmp_path, runs, writable, flags
):
    monkeypatch.delenv("XDG_CACHE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli.FileCache, "writable", lambda self: writable)
    monkeypatch.setattr(cli, "LocalPrograms", lambda: FakePrograms(runs))
    assert cli.run(["doctor", *flags]) == 0
    text = capsys.readouterr().out
    reference = (Path(__file__).parents[1] / "docs/reference/commands.md").read_text()
    assert f"```\n{text}```" in reference


def test_the_tutorial_shows_the_complete_output_of_doctor(
    monkeypatch, capsys, tmp_path
):
    monkeypatch.delenv("XDG_CACHE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli.FileCache, "writable", lambda self: True)
    monkeypatch.setattr(cli, "LocalPrograms", lambda: FakePrograms(host()))
    assert cli.run(["doctor"]) == 0
    captured = capsys.readouterr()
    tutorial = (Path(__file__).parents[1] / "docs/tutorials/first-video.md").read_text()
    step = tutorial.split("## 1. Check the installation\n", 1)[1].split("\n## ", 1)[0]
    assert step.split("```\n")[2] == captured.out
    assert f"`{captured.err.rstrip()}` on stderr" in step


def test_a_frame_cutter_without_labels_is_a_problem(monkeypatch, capsys):
    runs = host()
    runs["labels"] = ProgramRun(8, "", "No such filter: 'drawtext'\n")
    code, out, fake = doctor(monkeypatch, capsys, runs)
    assert code == 0
    assert out["frame_labels"] == "absent"
    assert out["actions"] == [
        (
            "Install an ffmpeg with the drawtext filter and a font: `brew install "
            "ffmpeg`. Without Homebrew, install a font and an ffmpeg build with "
            "libfreetype and fontconfig."
        )
    ]
    assert out["problems"] == 1
    probe = next(call for call in fake.calls if "lavfi" in call)
    assert "drawtext=text='0\\:05':fontsize=12" in probe


def test_an_absent_frame_cutter_has_no_label_check(monkeypatch, capsys):
    runs = host()
    runs["ffmpeg -version"] = None
    _, out, fake = doctor(monkeypatch, capsys, runs)
    assert out["frame_labels"] == "not checked"
    assert out["stream_frames"] == "not checked"
    assert not any("lavfi" in call for call in fake.calls)
    assert not any("-decoders" in call for call in fake.calls)


@pytest.mark.parametrize(
    ("key", "text"),
    [
        ("ffmpeg -hide_banner -protocols", "Input:\n  file\nOutput:\n  https\n"),
        ("ffmpeg -hide_banner -decoders", " VFS..D h264    H.264\n"),
    ],
)
def test_a_frame_cutter_without_https_or_vp9_is_a_problem(
    monkeypatch, capsys, key, text
):
    runs = host()
    runs[key] = ProgramRun(0, text)
    _, out, _ = doctor(monkeypatch, capsys, runs)
    assert out["stream_frames"] == "absent"
    assert out["actions"] == [
        (
            "Install an ffmpeg with HTTPS input and the VP9 decoder: `brew install "
            "ffmpeg`. Without Homebrew, install an ffmpeg build with TLS support."
        )
    ]
    assert out["problems"] == 1


def test_offline_makes_no_request_and_examines_the_rest(monkeypatch, capsys):
    fake = FakePrograms(host())
    monkeypatch.setattr(cli, "LocalPrograms", lambda: fake)
    assert cli.run(["doctor", "--offline"]) == 0
    captured = capsys.readouterr()
    out = decode(captured.out)
    assert captured.err == "doctor: examining the programs and the cache\n"
    assert not any("-J" in call for call in fake.calls)
    assert any("lavfi" in call for call in fake.calls)
    assert any("-decoders" in call for call in fake.calls)
    assert set(states(out).values()) == {"correct"}
    assert out["reachability"] == "not checked"
    assert (out["frame_labels"], out["stream_frames"]) == ("correct", "correct")
    assert out["cache"]["state"] == "writable"
    assert out["help"] == [
        cli.VIDEO_HINT,
        "Run `youtube-axi doctor` to also examine the network",
    ]
    assert out["problems"] == 0


def test_offline_with_a_problem_names_the_offline_form_again(monkeypatch, capsys):
    runs = host()
    runs["ffmpeg -version"] = None
    _, out, fake = doctor(monkeypatch, capsys, runs, "--offline")
    assert not any("-J" in call for call in fake.calls)
    assert out["actions"][0].startswith("Install ffmpeg 9.0.2 or newer: ")
    assert out["help"] == ["Run `youtube-axi doctor --offline` again after each action"]
    assert out["problems"] == 1


def test_offline_two_times_is_a_usage_error(capsys):
    assert cli.run(["doctor", "--offline", "--offline"]) == 2
    out = decode(capsys.readouterr().out)
    assert out["error"] == "--offline can occur only once"


def test_the_default_table_has_four_fields(monkeypatch, capsys):
    monkeypatch.setattr(cli, "LocalPrograms", lambda: FakePrograms(host()))
    assert cli.run(["doctor"]) == 0
    header = capsys.readouterr().out.splitlines()[0]
    assert header == "programs[5]{program,purpose,version,state}:"


# 104: the caption state comes from the record of caption requests, apart
# from the reachability, and doctor sends no caption request.

REFUSED_AT = 1794556800  # 2026-11-13 08:00 UTC, the start of the test clock
LIMITED = (
    "limited (YouTube refused a caption request from this host at 2026-11-13 "
    "08:00 UTC; the next caption request is at 2026-11-13 14:00 UTC)"
)
WAIT_ACTION = (
    "Wait until 2026-11-13 14:00 UTC for the next caption request. `video`, "
    "`comments`, `frames`, `channel` and `search` send no caption request and "
    "operate now. Use `youtube-axi transcript <video> --retry` only after a "
    "change of the network."
)


def refusal(root):
    root.mkdir(parents=True, exist_ok=True)
    record = {
        "requested_at": REFUSED_AT,
        "video": "Chapters001",
        "refused_at": REFUSED_AT,
        "refusals": 1,
    }
    (root / RECORD_FILE).write_text(json.dumps(record))


@pytest.mark.parametrize("flags", [(), ("--offline",)])
def test_a_refusal_in_its_wait_is_a_caption_problem(
    monkeypatch, capsys, cache_home, fake, flags
):
    refusal(cache_home)
    _, out, programs = doctor(monkeypatch, capsys, host(), *flags)
    assert out["reachability"] in ("correct", "not checked")
    assert out["captions"] == LIMITED
    assert out["actions"] == [WAIT_ACTION]
    assert out["problems"] == 1
    assert fake.caption_requests == 0 and fake.calls == []
    assert not any("timedtext" in " ".join(call) for call in programs.calls)


def test_without_a_refusal_the_caption_state_claims_nothing(monkeypatch, capsys, fake):
    _, out, _ = doctor(monkeypatch, capsys, host())
    assert out["captions"] == NO_REFUSAL
    assert "correct" not in out["captions"]
    assert out["problems"] == 0
    assert fake.calls == []


def test_a_refusal_after_its_wait_is_no_problem(
    monkeypatch, capsys, cache_home, test_clock, fake
):
    refusal(cache_home)
    test_clock.advance(FIRST_WAIT)
    _, out, _ = doctor(monkeypatch, capsys, host())
    assert out["captions"] == (
        "wait ended (YouTube refused a caption request from this host at "
        "2026-11-13 08:00 UTC; the next transcript or find sends one caption "
        "request)"
    )
    assert "actions" not in out
    assert out["problems"] == 0
    assert fake.calls == []


def test_a_record_that_cannot_be_read_is_not_checked(monkeypatch, capsys, cache_home):
    (cache_home / RECORD_FILE).mkdir(parents=True)
    _, out, _ = doctor(monkeypatch, capsys, host(), "--offline")
    assert out["captions"] == (
        "not checked (cannot read the record of caption requests)"
    )
    assert out["problems"] == 0


def test_the_reference_example_of_a_refusal_is_the_output(
    monkeypatch, capsys, tmp_path
):
    monkeypatch.delenv("XDG_CACHE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cli.FileCache, "writable", lambda self: True)
    monkeypatch.setattr(cli, "LocalPrograms", lambda: FakePrograms(host()))
    refusal(tmp_path / ".cache/youtube-axi")
    assert cli.run(["doctor", "--offline"]) == 0
    text = capsys.readouterr().out
    reference = (Path(__file__).parents[1] / "docs/reference/commands.md").read_text()
    assert f"```\n{text}```" in reference
