"""The font of the time label that ``ffmpeg`` writes on a frame.

On Linux and macOS, the ``drawtext`` filter finds a font through fontconfig.
The Windows builds of ``ffmpeg`` have no fontconfig configuration, and the
filter stops the program when it looks for a font by name. There, the filter
gets the path of a font file of Windows.
"""

import os
import sys
from pathlib import PureWindowsPath

WINDOWS_FONT = "Fonts/arial.ttf"


def label_font(platform: str = sys.platform) -> str:
    """Give the ``fontfile`` option of the ``drawtext`` filter.

    Args:
        platform: The platform name, as in ``sys.platform``.

    Returns:
        ``fontfile='<path>':`` with the ``:`` of the drive escaped on
        Windows, or an empty text on the other platforms.
    """
    if platform != "win32":
        return ""
    root = PureWindowsPath(os.environ.get("WINDIR", r"C:\Windows"))
    path = (root / WINDOWS_FONT).as_posix().replace(":", r"\:")
    return f"fontfile='{path}':"
