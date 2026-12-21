"""Console entry point; a version probe does not load the commands.

The CLI module loads in ``main`` only after the version check.

On Windows, the default text encoding is a legacy code page, which cannot
write most of the text of a video or a post. ``main`` then starts the tool
again in the UTF-8 mode of Python, so that the output, the files and the
text of the external programs are all UTF-8, as on Linux and macOS.
The child receives the original launcher path for session hooks.
"""

import os
import sys

from youtube_axi._version import answer

# Remove Python's -c placeholder so hooks and the home view see the launcher.
UTF8_START = (
    "import sys; sys.argv.pop(0); from youtube_axi.entry import main; "
    "raise SystemExit(main())"
)


def main() -> int:
    """Answer a bare version flag, or else load and run the CLI.

    The CLI and subprocess modules load after the version check. A version
    probe does not import the commands. On Windows, without the UTF-8 mode
    of Python, the tool starts again with the original argument list and
    returns the exit code of the UTF-8 process.

    Returns:
        The process exit code.
    """
    args = sys.argv[1:]
    if answer(args):
        return 0
    if sys.platform == "win32" and not sys.flags.utf8_mode:
        import subprocess

        environ = dict(os.environ, PYTHONUTF8="1")
        command = [sys.executable, "-c", UTF8_START, *sys.argv]
        return subprocess.call(command, env=environ)
    from youtube_axi.cli import run

    return run(args)
