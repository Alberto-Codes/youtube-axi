r"""TOON rendering for the CLI's fixed scalar, object, array and flat-table schemas.

The forms follow the encoder rules of TOON specification 4.4. An object of
scalar fields prints as one indented block (``section``). Primitive arrays
print inline (``values``), and an empty array prints as ``key: []``. A quoted
string escapes ``\\ \" \n \r \t`` and writes each other control character as
``\u00xx`` with lowercase hex; booleans print as ``true``/``false``.
"""

import re
from collections.abc import Sequence

ESCAPES = {"\\": r"\\", '"': r"\"", "\n": r"\n", "\r": r"\r", "\t": r"\t"}
FIRST_PRINTABLE = 0x20
SURROGATES = range(0xD800, 0xDFFF + 1)
EMPTY = "[]"


def _control(char: str) -> bool:
    return ord(char) < FIRST_PRINTABLE


def _escape(char: str) -> str:
    if char in ESCAPES:
        return ESCAPES[char]
    return f"\\u{ord(char):04x}" if _control(char) else char


def scalar(value: str | int) -> str:
    r"""Encode one string, integer or boolean according to TOON quoting rules.

    A string with a character in ``SURROGATES`` is not valid output. A quoted
    string writes a control character as its TOON escape, for example
    ``\u001b``.

    Args:
        value: Output scalar; numeric-looking strings retain their string type.

    Returns:
        A single safely escaped TOON cell.

    Raises:
        ValueError: A string contains a Unicode surrogate.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if any(ord(c) in SURROGATES for c in value):
        raise ValueError("output contains invalid Unicode")
    quoted = (
        not value
        or value.strip(" \t") != value
        or value in {"true", "false", "null"}
        or re.fullmatch(
            r"[+-]?[0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?", value, re.IGNORECASE
        )
        or any(c in ':"\\[]{},' or _control(c) for c in value)
        or value.startswith(("-", "#"))
    )
    if quoted:
        return '"' + "".join(map(_escape, value)) + '"'
    return value


def field(key: str, value: str | int) -> None:
    """Print one field using a fixed application-owned key.

    Args:
        key: Static TOON identifier.
        value: Scalar field value.
    """
    print(f"{key}: {scalar(value)}")


def section(key: str, pairs: Sequence[tuple[str, str | int]]) -> None:
    """Print one object of scalar fields, each field on an indented line.

    Args:
        key: Static object identifier.
        pairs: (static field key, scalar value) pairs, in output order.
    """
    print(f"{key}:")
    for name, value in pairs:
        print(f"  {name}: {scalar(value)}")


def table(
    key: str, columns: tuple[str, ...], rows: Sequence[Sequence[str | int]]
) -> None:
    """Print a fixed uniform table, or ``key: []`` when it has no row.

    Args:
        key: Static array identifier.
        columns: Static schema column names.
        rows: Uniform string or integer cells matching the schema.
    """
    if not rows:
        print(f"{key}: {EMPTY}")
        return
    print(f"{key}[{len(rows)}]{{{','.join(columns)}}}:")
    for row in rows:
        print("  " + ",".join(scalar(cell) for cell in row))


def values(key: str, items: Sequence[str]) -> None:
    """Print a primitive string array inline, or ``key: []`` when it is empty.

    Hints, flags, examples and transcript paragraphs all use this form,
    because TOON selects the form from the shape of the value.

    Args:
        key: Static array identifier.
        items: String values.
    """
    if not items:
        print(f"{key}: {EMPTY}")
        return
    print(f"{key}[{len(items)}]: " + ",".join(map(scalar, items)))
