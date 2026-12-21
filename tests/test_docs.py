"""The docs agree with the tool: the command list and the stated facts.

`scripts/check-docs` runs in this process with ``runpy``, on the repository
and on a copy of the docs in a temporary checkout.
"""

import runpy
import shutil
from pathlib import Path

from youtube_axi import cli

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/check-docs"
REFERENCE = "docs/reference/commands.md"


def check(checkout: Path) -> str | None:
    """Run the check from a checkout; give its failure text, or None."""
    script = checkout / "scripts/check-docs"
    if script != CHECK:
        script.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CHECK, script)
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        return str(exc.code)
    return None


def checkout_with(tmp_path: Path, reference: str) -> Path:
    (tmp_path / REFERENCE).parent.mkdir(parents=True)
    (tmp_path / REFERENCE).write_text(reference)
    return tmp_path


def test_the_docs_list_each_command_of_the_tool():
    assert check(ROOT) is None


def test_the_check_fails_when_a_command_is_absent_from_the_docs(tmp_path):
    lines = (ROOT / REFERENCE).read_text().splitlines(keepends=True)
    kept = [line for line in lines if not line.startswith("| `youtube-axi find ")]
    assert len(kept) == len(lines) - 1
    failure = check(checkout_with(tmp_path, "".join(kept)))
    assert failure is not None
    assert "the command list has no row for `find`" in failure


def test_the_check_fails_for_a_stale_commands_example(tmp_path):
    names = ",".join(cli.NAMES)
    stale = (
        (ROOT / REFERENCE)
        .read_text()
        .replace(
            f"commands[{len(cli.NAMES)}]: {names}",
            f"commands[{len(cli.NAMES) - 1}]: {names.removeprefix('search,')}",
        )
    )
    failure = check(checkout_with(tmp_path, stale))
    assert failure is not None
    assert f"{REFERENCE}:" in failure
    assert f"not `commands[{len(cli.NAMES)}]: {names}`" in failure


def test_the_check_fails_for_a_command_that_the_tool_does_not_have(tmp_path):
    extra = (
        (ROOT / REFERENCE)
        .read_text()
        .replace(
            "| `youtube-axi frames <video>` |",
            "| `youtube-axi playlist <url>` | List a playlist | | Planned |\n"
            "| `youtube-axi frames <video>` |",
        )
    )
    failure = check(checkout_with(tmp_path, extra))
    assert failure is not None
    assert "`playlist`, a command that the tool does not have" in failure
