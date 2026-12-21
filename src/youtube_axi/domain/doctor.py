"""The version rules of ``doctor``."""

import dataclasses
import re

VERSION = re.compile(r"\d+(?:\.\d+)+")


def parse_version(text: str) -> tuple[int, ...] | None:
    """Find the first dotted version number in a text.

    Args:
        text: Program output, for example ``deno 2.9.8 (stable)`` or ``v26.13.1``.

    Returns:
        The numbers of the version, or None when the text has no version.
    """
    match = VERSION.search(text)
    return tuple(int(part) for part in match.group().split(".")) if match else None


@dataclasses.dataclass(frozen=True)
class ProgramCheck:
    """The examination of one external program by ``doctor``.

    Attributes:
        program (str): The program name, for example ``yt-dlp``.
        purpose (str): What the tool uses the program for.
        version (str): The version found, or ``none``.
        minimum (str): The minimum version.
        state (str): ``correct``, ``absent``, ``too old``, ``unknown version``
            or ``not enabled``.
    """

    program: str
    purpose: str
    version: str
    minimum: str
    state: str

    @property
    def problem(self) -> bool:
        """Whether the program needs an action.

        Returns:
            True for each state except ``correct``.
        """
        return self.state != "correct"


def check_program(
    program: str, purpose: str, minimum: str, output: str | None
) -> ProgramCheck:
    """Compare the version in the output of a program with the minimum version.

    Args:
        program: The program name.
        purpose: What the tool uses the program for.
        minimum: The minimum version, for example ``2.3.0``.
        output: The text that gives the version, or None when the program is
            absent.

    Returns:
        The examination of the program.
    """
    if output is None:
        return ProgramCheck(program, purpose, "none", minimum, "absent")
    found = parse_version(output)
    if found is None:
        return ProgramCheck(program, purpose, "none", minimum, "unknown version")
    version = ".".join(map(str, found))
    wanted = parse_version(minimum) or ()
    state = "correct" if found >= wanted else "too old"
    return ProgramCheck(program, purpose, version, minimum, state)
