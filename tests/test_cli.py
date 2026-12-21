"""The command skeleton: home view, help, version, usage errors and failures."""

import ast
import os
import statistics
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest
from toon_decoder import decode

from youtube_axi import _version, cli, entry
from youtube_axi.domain import Failure
from youtube_axi.entry import main

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
COMMANDS = [
    "search",
    "video",
    "cache",
    "cache clear",
    "doctor",
    "setup hooks",
    "channel",
    "comments",
    "transcript",
    "find",
    "frames",
]
SCRIPT = Path(sys.executable).with_name("youtube-axi")


def invoke(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == "", "the skeleton writes nothing to stderr"
    return code, decode(captured.out)


def console(*args):
    return subprocess.run(
        [str(SCRIPT), *args], capture_output=True, text=True, check=False
    )


def test_home_view_identifies_the_tool(capsys):
    code, out = invoke(capsys)
    assert code == 0
    assert out["description"] == cli.DESCRIPTION
    assert out["bin"]
    assert out["help"] == list(cli.HOME_HELP)
    assert (
        out["help"][-1] == "Run `youtube-axi --help` to see the flags and the examples"
    )


def test_home_view_collapses_the_home_directory(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "argv", [str(tmp_path / ".local/bin/youtube-axi")])
    _, out = invoke(capsys)
    assert out["bin"] == "~/.local/bin/youtube-axi"


def test_home_view_keeps_a_path_outside_home(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "bin/youtube-axi")])
    _, out = invoke(capsys)
    assert out["bin"] == str(tmp_path / "bin/youtube-axi")


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_is_a_concise_reference(capsys, flag):
    code, out = invoke(capsys, flag)
    assert code == 0
    assert out["usage"] == "youtube-axi [--compact] [--help] [--version]"
    assert [row["flag"] for row in out["flags"]] == ["--compact", "--version", "--help"]
    assert out["commands"] == COMMANDS
    assert 2 <= len(out["examples"]) <= 3


def test_help_examples_name_only_operating_invocations(capsys):
    _, out = invoke(capsys, "--help")
    for example in out["examples"]:
        args = example.split()[1:]
        assert cli.run(args) == 0
    capsys.readouterr()


@pytest.mark.parametrize("flag", ["--version", "-v", "-V"])
def test_version_prints_only_the_version(capsys, flag):
    assert cli.run([flag]) == 0
    assert capsys.readouterr().out == f"{VERSION}\n"


@pytest.mark.parametrize(
    "args,message",
    [
        (["--bogus"], "unknown flag --bogus for `youtube-axi`"),
        (["--bogus=1"], "unknown flag --bogus for `youtube-axi`"),
        (["--help", "-x"], "unknown flag -x for `youtube-axi`"),
        (["--version", "--help"], "--version must be used alone"),
        (["--help", "-v"], "-v must be used alone"),
        (["--help=yes"], "--help takes no value"),
    ],
)
def test_unknown_or_misused_flags_list_the_valid_flags(capsys, args, message):
    code, out = invoke(capsys, *args)
    assert code == 2
    assert out["error"] == message
    assert out["usage"] == "youtube-axi [--compact] [--help] [--version]"
    assert out["flags"] == ["--compact", "--version", "--help"]
    assert out["help"] == ["Run `youtube-axi --help` for the examples"]


def test_an_unexpected_argument_is_a_usage_error(capsys):
    code, out = invoke(capsys, "--help", "extra")
    assert (code, out["error"]) == (2, "unexpected argument 'extra'")


@pytest.mark.parametrize(
    "args",
    [
        ["video", "--", "-Synthet001"],
        ["video", "-Synthet001"],
        ["video", "--full", "--", "https://youtu.be/-Synthet001"],
    ],
)
def test_a_video_id_after_the_end_of_the_flags(args):
    assert cli._parse(args).arguments == ("-Synthet001",)


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["video", "--", "--full"], "invalid <video> '--full': "),
        (["video", "--", "ManualCap01", "--full"], "unexpected argument '--full'"),
        (["cache", "--", "--help"], "unexpected argument '--help'"),
        (["video", "ManualCap01", "--full", "--full"], "--full can"),
        (["frames", "ManualCap01", "--max", "5", "--max", "6"], "--max can"),
        (["frames", "ManualCap01", "--by=heatmap", "--by", "scenes"], "--by can"),
        (["frames", "ManualCap01", "--sheet", "--sheet"], "--sheet can"),
        (["transcript", "ManualCap01", "--lang", "en", "--lang", "de"], "--lang can"),
        (
            ["comments", "ManualCap01", "--timestamps", "--timestamps"],
            "--timestamps can",
        ),
        (["setup", "hooks", "--uninstall", "--uninstall"], "--uninstall can"),
    ],
)
def test_a_flag_two_times_and_a_misplaced_end_of_flags_are_usage_errors(
    capsys, fake, args, message
):
    code, out = invoke(capsys, *args)
    assert code == 2
    assert out["error"].startswith(message)
    if message.endswith(" can"):
        assert out["error"] == f"{message} occur only once"
    assert fake.calls == []


def test_at_can_occur_more_than_once():
    invocation = cli._parse(["frames", "ManualCap01", "--at", "1:00", "--at=2:00"])
    assert invocation.values("--at") == ("1:00", "2:00")


DEMO = cli.Command(
    "youtube-axi demo [--full]",
    "A later command",
    (("--full", "show everything"),),
    ("youtube-axi demo", "youtube-axi demo --full"),
)


def test_a_later_command_gets_its_own_help(monkeypatch, capsys):
    monkeypatch.setitem(cli.COMMANDS, "demo", DEMO)
    code, out = invoke(capsys, "demo", "--help")
    assert code == 0
    assert out == {
        "description": "A later command",
        "usage": "youtube-axi demo [--full]",
        "flags": [
            {"flag": "--full", "detail": "show everything"},
            {"flag": "--help", "detail": "show this reference (also -h)"},
        ],
        "examples": ["youtube-axi demo", "youtube-axi demo --full"],
    }


def test_a_later_command_lists_its_own_flags(monkeypatch, capsys):
    monkeypatch.setitem(cli.COMMANDS, "demo", DEMO)
    code, out = invoke(capsys, "demo", "--bogus")
    assert code == 2
    assert out["error"] == "unknown flag --bogus for `youtube-axi demo`"
    assert out["flags"] == ["--full", "--help"]
    assert out["help"] == ["Run `youtube-axi demo --help` for the examples"]


def test_unknown_command_is_a_usage_error(capsys):
    code, out = invoke(capsys, "watch", "-Synthet001")
    assert code == 2
    assert out["error"] == "unknown command 'watch'"
    assert out["commands"] == COMMANDS


def test_the_first_word_of_a_two_word_command_is_not_a_command(capsys):
    code, out = invoke(capsys, "setup")
    assert (code, out["error"]) == (2, "unknown command 'setup'")
    assert out["commands"] == COMMANDS


VIDEO = cli.Command(
    "youtube-axi watch <video> [--full]",
    "A later command with an argument",
    (("--full", "show everything"),),
    ("youtube-axi watch abc", "youtube-axi watch abc --full"),
    ("<video>",),
)


def test_a_later_command_receives_its_argument_and_switches(monkeypatch, capsys):
    monkeypatch.setitem(cli.COMMANDS, "watch", VIDEO)
    seen = []
    monkeypatch.setattr(cli, "_dispatch", lambda inv: seen.append(inv) or 0)
    assert cli.run(["watch", "-Synthet001", "--full"]) == 0
    assert seen == [cli.Invocation("watch", ("-Synthet001",), frozenset({"--full"}))]


@pytest.mark.parametrize(
    "args,message",
    [
        (["watch"], "<video> is required"),
        (["watch", "ManualCap01", "def"], "unexpected argument 'def'"),
        (["watch", "ManualCap01", "--full=yes"], "--full takes no value"),
    ],
)
def test_a_later_command_validates_its_arguments(monkeypatch, capsys, args, message):
    monkeypatch.setitem(cli.COMMANDS, "watch", VIDEO)
    code, out = invoke(capsys, *args)
    assert (code, out["error"]) == (2, message)
    assert out["usage"] == "youtube-axi watch <video> [--full]"


def test_help_does_not_need_the_argument(monkeypatch, capsys):
    monkeypatch.setitem(cli.COMMANDS, "watch", VIDEO)
    code, out = invoke(capsys, "watch", "--help")
    assert (code, out["usage"]) == (0, "youtube-axi watch <video> [--full]")


def test_a_failure_is_structured_on_stdout_with_exit_1(monkeypatch, capsys):
    def fail(name):
        raise Failure("this video is private", ("Run `youtube-axi --help`",))

    monkeypatch.setattr(cli, "_dispatch", fail)
    code, out = invoke(capsys)
    assert code == 1
    assert out == {
        "error": "this video is private",
        "help": ["Run `youtube-axi --help`"],
    }


def test_a_failure_without_hints_prints_only_the_error(monkeypatch, capsys):
    def fail(name):
        raise Failure("no hint")

    monkeypatch.setattr(cli, "_dispatch", fail)
    code, out = invoke(capsys)
    assert (code, out) == (1, {"error": "no hint"})


def test_console_script_rejects_an_unknown_flag():
    result = console("--bogus")
    assert result.returncode == 2
    assert result.stderr == ""
    assert decode(result.stdout)["flags"] == ["--compact", "--version", "--help"]


def test_console_script_version_flags_print_one_identical_line():
    outputs = [console(flag) for flag in ("-v", "-V", "--version")]
    assert {r.returncode for r in outputs} == {0}
    assert {r.stdout for r in outputs} == {f"{VERSION}\n"}


def test_console_script_home_view():
    result = console()
    assert result.returncode == 0
    assert decode(result.stdout)["bin"].endswith("youtube-axi")


def test_version_fast_path_does_not_import_the_commands():
    probe = (
        "import sys; sys.argv = ['youtube-axi', '--version'];"
        "from youtube_axi.entry import main; code = main();"
        "print(code, 'youtube_axi.cli' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )
    assert result.stdout == f"{VERSION}\n0 False\n"


def test_the_version_constant_is_the_project_version_and_imports_nothing():
    source = (ROOT / "src/youtube_axi/_version.py").read_text()
    tree = ast.parse(source)
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]
    assert _version.VERSION == VERSION


# The version path may take at most this multiple of the interpreter start.
# Before the constant it took about 4 times; the constant gives about 1 time.
START_MULTIPLE = 2.0
START_RUNS = 15


def test_the_version_path_is_near_the_interpreter_start():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COV", "PYTHON"))}
    bare, version = [], []
    for _ in range(START_RUNS):
        for argv, times in (
            ([sys.executable, "-c", "pass"], bare),
            ([str(SCRIPT), "--version"], version),
        ):
            start = time.perf_counter()
            subprocess.run(argv, capture_output=True, check=True, env=env)
            times.append(time.perf_counter() - start)
    ratio = statistics.median(version) / statistics.median(bare)
    assert ratio < START_MULTIPLE, f"--version takes {ratio:.1f} times the start"


def test_entry_runs_the_cli_for_other_arguments(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["youtube-axi", "--bogus"])
    assert main() == 2
    assert decode(capsys.readouterr().out)["error"].startswith("unknown flag")


@pytest.mark.parametrize(
    "args,flag",
    [
        (["--compact", "--compact"], "--compact"),
        (["cache", "--list", "--list"], "--list"),
        (["channel", "@nia-brooks-kitchen", "--limit", "5", "--limit", "6"], "--limit"),
    ],
)
def test_the_new_flags_can_occur_only_once(capsys, args, flag):
    code, out = invoke(capsys, *args)
    assert (code, out["error"]) == (2, f"{flag} can occur only once")


def test_windows_utf8_restart_preserves_launcher(monkeypatch, tmp_path):
    launcher = str(tmp_path / "program files" / "youtube-axi.exe")
    monkeypatch.setattr(
        entry,
        "sys",
        SimpleNamespace(
            platform="win32",
            flags=SimpleNamespace(utf8_mode=0),
            executable=sys.executable,
            argv=[launcher, "--compact"],
        ),
    )
    run = subprocess.run

    def child(command, env):
        result = run(command, env=env, capture_output=True, text=True, check=True)
        assert decode(result.stdout)["bin"] == launcher
        return result.returncode

    monkeypatch.setattr(subprocess, "call", child)
    assert entry.main() == 0
