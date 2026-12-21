"""Version answer for the fast path; it imports nothing.

``VERSION`` is a constant, because ``importlib.metadata`` costs more than the
start of the interpreter. ``version`` in ``pyproject.toml`` must be the same
text; a test compares the two.
"""

VERSION = "0.1.0"
FLAGS = ("--version", "-v", "-V")


def answer(args: list[str]) -> bool:
    """Print the constant version when the arguments are one version flag.

    Args:
        args: CLI arguments without the executable name.

    Returns:
        True when the version was printed.
    """
    if len(args) != 1 or args[0] not in FLAGS:
        return False
    print(VERSION)
    return True
