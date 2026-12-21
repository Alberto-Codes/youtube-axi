"""TOON scalar quoting, escapes and arrays, read back by the test decoder."""

import json
from pathlib import Path

import pytest
from toon_decoder import decode

from youtube_axi.adapters.toon import field, scalar, section, table, values

REFERENCE = Path(__file__).resolve().parent / "fixtures" / "toon-reference.json"


@pytest.mark.parametrize(
    "value,encoded",
    [
        ("plain text", "plain text"),
        ("", '""'),
        (" lead", '" lead"'),
        ("true", '"true"'),
        ("null", '"null"'),
        ("42", '"42"'),
        ("4:32", '"4:32"'),
        ("-Synthet001", '"-Synthet001"'),
        ("a,b", '"a,b"'),
        ('say "hi"\\', r'"say \"hi\"\\"'),
        ("two\nlines\tand\r", r'"two\nlines\tand\r"'),
        ("esc\x1b[0m", r'"esc\u001b[0m"'),
        ("nul\x00 us\x1f", r'"nul\u0000 us\u001f"'),
        ("del\x7f", "del\x7f"),  # DEL is not a control of section 7.2
        (True, "true"),
        (False, "false"),
        (7, "7"),
    ],
)
def test_scalars_use_only_toon_escapes(value, encoded):
    assert scalar(value) == encoded


def test_surrogates_are_refused():
    with pytest.raises(ValueError):
        scalar("\ud800")


def test_text_arrays_are_inline_and_empty_arrays_are_brackets(capsys):
    values("help", ["youtube-axi --help", "a, b"])
    values("examples", [])
    table("hits", ("time", "text"), [])
    out = capsys.readouterr().out
    assert out == 'help[2]: youtube-axi --help,"a, b"\nexamples: []\nhits: []\n'
    assert decode(out) == {
        "help": ["youtube-axi --help", "a, b"],
        "examples": [],
        "hits": [],
    }


def test_output_equals_the_reference_encoder_plus_a_final_newline(capsys):
    """Empty arrays, inline texts and control characters as @toon-format/toon."""
    recorded = json.loads(REFERENCE.read_text())
    assert recorded["encoder"] == "@toon-format/toon 4.4.0"
    data = recorded["input"]
    for key in ("title", "del", "quote"):
        field(key, data[key])
    values("help", data["help"])
    values("examples", data["examples"])
    rows = [(row["time"], row["text"]) for row in data["rows"]]
    table("rows", ("time", "text"), rows)
    table("hits", ("time", "text"), [])
    out = capsys.readouterr().out
    # The recorded output is the TOON document, without a final LF. stdout
    # is a POSIX text stream, so the tool writes one LF after the document.
    assert out == recorded["output"] + "\n"
    assert decode(out) == data


@pytest.mark.parametrize(
    "text",
    [
        "plain",
        "",
        "4:32",
        "-x",
        'q"uote',
        "back\\slash",
        "a,b",
        "true",
        "1e5",
        "é",
        "[]",
        "bell\x07 lf\n",
    ],
)
def test_every_shape_decodes_to_its_input(capsys, text):
    field("value", text)
    field("count", 3)
    values("inline", [text, "x"])
    values("single", [text])
    values("none", [])
    table("rows", ("a", "b"), [(text, "y")])
    table("empty", ("a",), [])
    section("object", [("text", text), ("n", 7)])
    assert decode(capsys.readouterr().out) == {
        "value": text,
        "count": 3,
        "inline": [text, "x"],
        "single": [text],
        "none": [],
        "rows": [{"a": text, "b": "y"}],
        "empty": [],
        "object": {"text": text, "n": 7},
    }


@pytest.mark.parametrize(
    "text",
    [
        "help[2]:\n  - one\n",
        "help[1]:\n  - one\n",
        "help[0]:\n",
        "rows[0]{a,b}:\n",
        'help[1]: "bell\x07"\n',
        'bad: "\\u001B"\n',
        'bad: "\\u12"\n',
        'bad: "\\ud800"\n',
        "rows[1]{a,b}:\n  1\n",
        "flags[3]: a,b\n",
        'bad: "\\x"\n',
        "no newline: x",
        "nothing\n",
        "a: 1\na: 2\n",
        "obj:\n",
        "obj:\n  a: 1\n  a: 2\n",
        "obj:\n  rows[1]: x\n",
        "obj:\n  a:\n",
    ],
)
def test_decoder_refuses_malformed_output(text):
    with pytest.raises(ValueError):
        decode(text)
