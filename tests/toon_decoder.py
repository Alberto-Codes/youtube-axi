r"""Test-only strict decoder for the TOON subset that the CLI writes.

It reads top-level fields, objects of scalar fields, inline primitive arrays,
the empty array ``key: []`` and flat tables. It refuses what a TOON 4.4 encoder
must not write: an array whose length differs from its header, the legacy
empty form ``key[0]:``, a primitive array in list form, an unknown escape, a
``\u`` escape that is not 4 lowercase hex digits or names a surrogate, a
literal control character in a string, and any line it does not understand.
"""

import re

HEADER = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\[(\d+)\](?:\{([^}]*)\})?)?:(.*)$")
UNESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t"}
HEX = re.compile(r"[0-9a-f]{4}")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


def _escape(body: str, i: int, text: str) -> tuple[str, int]:
    code = body[i + 1 : i + 2]
    if code in UNESCAPES:
        return UNESCAPES[code], i + 2
    digits = body[i + 2 : i + 6]
    if code == "u" and HEX.fullmatch(digits):
        char = chr(int(digits, 16))
        if not 0xD800 <= ord(char) <= 0xDFFF:
            return char, i + 6
    raise ValueError(f"invalid escape in {text!r}")


def _quoted(text: str) -> str:
    if len(text) < 2 or not text.endswith('"'):
        raise ValueError(f"unterminated string: {text!r}")
    out, i, body = [], 0, text[1:-1]
    while i < len(body):
        char = body[i]
        if char == "\\":
            char, i = _escape(body, i, text)
            out.append(char)
            continue
        if char == '"' or ord(char) < 0x20:
            raise ValueError(f"unescaped character in {text!r}")
        out.append(char)
        i += 1
    return "".join(out)


def _scalar(text: str):
    if text.startswith('"'):
        return _quoted(text)
    if text in {"true", "false"}:
        return text == "true"
    if text == "null":
        return None
    if NUMBER.fullmatch(text):
        return float(text) if any(c in text for c in ".eE") else int(text)
    return text


def _cells(text: str) -> list:
    cells, current, quoted, escaped = [], "", False, False
    for char in text:
        if escaped:
            current += char
            escaped = False
        elif char == "\\" and quoted:
            current += char
            escaped = True
        elif char == '"':
            current += char
            quoted = not quoted
        elif char == "," and not quoted:
            cells.append(current)
            current = ""
        else:
            current += char
    if quoted:
        raise ValueError(f"unterminated string in {text!r}")
    cells.append(current)
    return [_scalar(cell) for cell in cells]


def _object(rows: list[str], i: int, key: str) -> tuple[dict, int]:
    fields: dict = {}
    while i < len(rows) and rows[i].startswith("  "):
        inner = HEADER.match(rows[i][2:])
        if not inner or inner.group(2) is not None:
            raise ValueError(f"unexpected line in {key!r}: {rows[i]!r}")
        name, value = inner.group(1), inner.group(4)
        if name in fields or not value.startswith(" "):
            raise ValueError(f"bad field {name!r} in {key!r}")
        fields[name] = _scalar(value[1:])
        i += 1
    if not fields:
        raise ValueError(f"field without a value: {key!r}")
    return fields, i


def _rows(block: list[str], key: str, columns: str) -> list:
    names = columns.split(",")
    items = []
    for r in block:
        cells = _cells(r[2:])
        if len(cells) != len(names):
            raise ValueError(f"{key!r} row width differs: {r!r}")
        items.append(dict(zip(names, cells, strict=True)))
    return items


def _array(
    rows: list[str], i: int, key: str, header: tuple[str, str | None, str]
) -> tuple[list, int]:
    count, columns, rest = header
    length = int(count)
    if length == 0:
        raise ValueError(f"{key!r} uses the legacy empty form; write '{key}: []'")
    if columns is None:
        if not rest.startswith(" "):
            raise ValueError(f"{key!r} is a primitive array that is not inline")
        items = _cells(rest[1:])
    else:
        block = rows[i : i + length]
        if rest or len(block) != length or not all(r.startswith("  ") for r in block):
            raise ValueError(f"{key!r} has fewer rows than {length}")
        i += length
        items = _rows(block, key, columns)
    if len(items) != length:
        raise ValueError(f"{key!r} has {len(items)} items, header says {length}")
    if i < len(rows) and rows[i].startswith("  "):
        raise ValueError(f"{key!r} has more rows than {length}")
    return items, i


def decode(text: str) -> dict:
    """Decode the CLI's TOON output into a dict.

    Args:
        text: Complete stdout of one command.

    Returns:
        Field and array names mapped to scalars, lists or lists of dicts.

    Raises:
        ValueError: The text is not in the TOON subset, or an array length
            differs from its header.
    """
    rows = text.split("\n")
    if rows[-1] != "":
        raise ValueError("output does not end with a newline")
    rows.pop()
    result: dict = {}
    i = 0
    while i < len(rows):
        match = HEADER.match(rows[i])
        if not match:
            raise ValueError(f"unexpected line {rows[i]!r}")
        key, count, columns, rest = match.groups()
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        i += 1
        if count is None and rest == "":
            result[key], i = _object(rows, i, key)
        elif count is None:
            if not rest.startswith(" "):
                raise ValueError(f"field without a value: {key!r}")
            result[key] = [] if rest == " []" else _scalar(rest[1:])
        else:
            result[key], i = _array(rows, i, key, (count, columns, rest))
    return result
