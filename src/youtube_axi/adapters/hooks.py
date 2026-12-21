"""The harness files below the home directory, and the hook command.

Only ``youtube-axi setup hooks`` uses this module.
"""

import os
import shlex
import shutil
import uuid
from pathlib import Path

NAME = "youtube-axi"


def hook_command(executable: Path) -> str:
    """Make the command that the session hook runs.

    Args:
        executable: The binary that runs the setup.

    Returns:
        ``youtube-axi`` when that name on PATH is this binary, or else the
        absolute path of the binary.
    """
    found = shutil.which(NAME)
    if found and Path(found).resolve() == executable.resolve():
        return NAME
    return shlex.quote(str(executable.absolute()))


class HomeFiles:
    """The ``ConfigFiles`` port on the real file system.

    A file that is written again keeps its mode. ``remove`` deletes a file,
    and ``exists`` finds the configuration directory of a harness.

    Attributes:
        home (Path): The home directory.
    """

    def __init__(self, home: Path) -> None:
        """Keep the home directory.

        Args:
            home: The home directory.
        """
        self.home = home

    def read(self, path: str) -> str | None:
        """Read one file.

        Args:
            path: File path relative to the home directory.

        Returns:
            The text, or None when the file does not exist.
        """
        target = self.home / path
        return target.read_text() if target.exists() else None

    def write(self, path: str, text: str) -> None:
        """Replace one file atomically, and make its directories.

        The temporary file has mode 600 from its start, so that no other
        user can read the text. It then gets the mode of the file that it
        replaces. A new file keeps mode 600.

        Args:
            path: File path relative to the home directory.
            text: The new content.
        """
        target = self.home / path
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            with open(os.open(partial, flags, 0o600), "w") as stream:
                stream.write(text)
            if target.exists():
                shutil.copymode(target, partial)
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)

    def remove(self, path: str) -> None:
        """Delete one file.

        Args:
            path: File path relative to the home directory.
        """
        (self.home / path).unlink()

    def exists(self, path: str) -> bool:
        """Tell whether a file or a directory exists.

        Args:
            path: Path relative to the home directory.

        Returns:
            True when the path exists.
        """
        return (self.home / path).exists()

    def linked(self, path: str) -> bool:
        """Tell whether a different tool manages the file through a link.

        A symbolic link at the home directory itself does not count.

        Args:
            path: File path relative to the home directory.

        Returns:
            True when the file, or a directory between it and the home
            directory, is a symbolic link.
        """
        target = self.home / path
        return any(
            item.is_symlink()
            for item in [target, *target.parents]
            if item != self.home and item.is_relative_to(self.home)
        )
