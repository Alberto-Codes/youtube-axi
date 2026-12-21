"""The ``Programs`` port with ``subprocess``: run an external program on PATH.

``doctor`` and the downloader adapter use this module.
"""

import shutil
import subprocess
from collections.abc import Sequence

from youtube_axi.ports import ProgramRun


class LocalPrograms:
    """The ``Programs`` port on this host."""

    def run(self, argv: Sequence[str], timeout: float) -> ProgramRun | None:
        """Run one program without input and collect its output.

        Args:
            argv: The program name and its arguments.
            timeout: The maximum time in seconds.

        Returns:
            The result, or None when the program is not on PATH or cannot start.
        """
        found = shutil.which(argv[0])
        if found is None:
            return None
        try:
            done = subprocess.run(
                [found, *argv[1:]],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return ProgramRun(code=-1, timed_out=True)
        except OSError:
            return None
        return ProgramRun(done.returncode, done.stdout, done.stderr)
