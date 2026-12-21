"""The edges of `transcript` parts, on the fixtures in tests/fixtures/.

Whole sentences, the range limit, empty ranges and the cost of `--full`.
"""

import json
import types

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli, domain
from youtube_axi.domain.caption_record import SPACING
from youtube_axi.domain.captions import select

AGENT = "Chapters002"  # manual captions with punctuation, 10 chapters
LESSON = "Chapters001"  # automatic captions without punctuation, 0:00-3:49 only
GUIDE = "Chapters003"  # manual captions of 20513 chars, 19 chapters
EXPIRE = 1794564241


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Fix the time one hour before the caption URLs of the fixtures expire."""
    now = types.SimpleNamespace(value=EXPIRE - 3600)
    monkeypatch.setattr(cli, "time", types.SimpleNamespace(time=lambda: now.value))


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def shown_size(out):
    return int(out["size"].split(" and ")[1].split()[0])


def texts_size(texts):
    return domain.text_size([domain.Paragraph(0, text) for text in texts])


def flags(hint):
    return hint.split("`")[1].split()[3:]


def test_a_chapter_starts_and_ends_with_a_whole_sentence(capsys):
    code, out = run(capsys, "transcript", AGENT, "--chapter", "3")
    assert code == 0
    # The chapter times of `video` stay; shown names the asked chapter.
    assert out["shown"] == "chapter 3, 1:15-2:49, What the quiet edge is"
    first, last = out["text"][0], out["text"][-1]
    # Before: "has taught me is called Quiet Skim. Then we rinse ..." The
    # sentence starts near 1:15, across the chapter edge.
    assert first.startswith(
        "Okay, so the new habit that PondCare has taught me is called Quiet Skim."
    )
    assert "the new habit that PondCare has taught me is called Quiet Skim." in first
    assert last.endswith(
        "We thank the heron at dawn and the turtle on the warm stone ledge. "
        "frogs like the quiet"
    )
    assert shown_size(out) == texts_size(out["text"])


def test_the_sentence_start_has_its_own_time(capsys):
    code, out = run(capsys, "transcript", AGENT, "--chapter", "3", "--timestamps")
    assert code == 0
    assert out["text"][0].startswith("1:17 Okay, so the new habit")
    assert "Later notes are written by patient gardeners" in out["text"][0]
    assert out["text"][1].startswith("2:18 we tend a small pond")


def test_two_adjacent_chapters_repeat_one_sentence(capsys):
    # Intended: each chapter can be read alone, so the sentence across the
    # chapter start at 1:15 is in chapter 2 and in chapter 3.
    sentence = (
        "Okay, so the new habit that PondCare has taught me is called Quiet Skim."
    )
    bridge = f"{sentence} It sits beside the willow and keeps the pump clear."
    _, second = run(capsys, "transcript", AGENT, "--chapter", "2")
    _, third = run(capsys, "transcript", AGENT, "--chapter", "3")
    assert second["text"][-1].endswith(bridge)
    assert sentence in third["text"][0]


def test_a_time_range_gets_whole_sentences_and_keeps_its_times(capsys):
    code, out = run(capsys, "transcript", AGENT, "--from", "1:15", "--to", "2:49")
    assert code == 0
    _, chapter = run(capsys, "transcript", AGENT, "--chapter", "3")
    assert out["shown"] == "1:15-2:49"
    assert out["text"] == chapter["text"]
    assert shown_size(out) == texts_size(out["text"])


@pytest.mark.parametrize(
    "args",
    [
        ["--chapter", "2"],
        ["--chapter", "3"],
        ["--from", "0:50", "--to", "1:20"],
        ["--from", "1:07"],
        ["--to", "2:13"],
    ],
)
def test_automatic_captions_without_punctuation_give_the_same_text(capsys, args):
    code, out = run(capsys, "transcript", LESSON, *args)
    assert code == 0
    track = json.loads((FIXTURES / LESSON / "captions.en.json3").read_text())
    chapters = json.loads((FIXTURES / LESSON / "info.json").read_text())["chapters"]
    starts = tuple(c["start_time"] for c in chapters)
    if args[0] == "--chapter":
        number = int(args[1])
        low, high = starts[number - 1], starts[number]
    else:
        given = dict(zip(args[::2], args[1::2], strict=True))
        low = domain.parse_time(given.get("--from", "0"))
        high = domain.parse_time(given["--to"]) if "--to" in given else float("inf")
        starts = (*starts, low) + ((high,) if "--to" in given else ())
    # The text of the revision before whole sentences: the paragraphs that
    # start in the range, without an added word.
    before = select(domain.paragraphs(track, True, starts), low, high)
    assert out["text"] == [item.text for item in before]


def caption_events(*events):
    return {
        "events": [
            {"tStartMs": int(start * 1000), "dDurationMs": 1900, "segs": [{"utf8": t}]}
            for start, t in events
        ]
    }


def test_the_text_extends_a_maximum_of_30_seconds():
    # One period at 0:01, then 4 minutes without punctuation.
    track = caption_events(
        (1, "The only sentence."),
        *((2 + 2 * n, f"word {n}") for n in range(120)),
    )
    events = domain._events(track, False)
    items = select(domain.paragraphs(track, False, (100, 160)), 100, 160)
    assert domain.whole_sentences(items, events, 100, 160) == items
    assert domain.SENTENCE_REACH == 30


def test_a_sentence_edge_inside_a_caption_piece():
    track = caption_events(
        (0, "One sentence ends. The next"),
        (2, "sentence starts before the range"),
        (4, "and ends after it. More text"),
        (6, "follows."),
    )
    events = domain._events(track, False)
    items = [domain.Paragraph(2, "sentence starts before the range")]
    assert domain.whole_sentences(items, events, 2, 4) == [
        domain.Paragraph(
            0, "The next sentence starts before the range and ends after it."
        )
    ]


def test_a_range_above_the_limit_shows_whole_paragraphs_and_the_next_part(capsys):
    code, out = run(capsys, "transcript", GUIDE, "--from", "0:00", "--to", "22:00")
    assert code == 0
    assert out["shown"] == "0:00-6:35 of 0:00-22:00 (the limit is 6000 chars)"
    assert shown_size(out) == texts_size(out["text"]) <= domain.TRANSCRIPT_LIMIT
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {GUIDE} --from 6:35 --to 22:00` to read"
            " the next part"
        ),
        (
            f"Run `youtube-axi transcript {GUIDE} --full` to read all 20513 chars"
            " (about 5100 tokens)"
        ),
    ]
    # The next parts continue to the asked end; the last part is not cut.
    parts = 1
    while " of " in out["shown"]:
        code, out = run(capsys, "transcript", GUIDE, *flags(out["help"][0]))
        assert code == 0
        assert shown_size(out) <= domain.TRANSCRIPT_LIMIT
        parts += 1
    assert parts == 4
    assert out["shown"].endswith("-22:00")


def test_a_range_without_an_end_above_the_limit(capsys):
    code, out = run(capsys, "transcript", GUIDE, "--from", "10:00")
    assert code == 0
    start, _, rest = out["shown"].partition(" of ")
    assert rest == "10:00-23:14 (the limit is 6000 chars)"
    end = start.split("-")[1]
    assert out["help"][0] == (
        f"Run `youtube-axi transcript {GUIDE} --from {end}` to read the next part"
    )


def test_the_full_hint_gives_the_tokens(capsys):
    _, out = run(capsys, "transcript", GUIDE)
    assert out["help"][-1] == (
        f"Run `youtube-axi transcript {GUIDE} --full` to read all 20513 chars"
        " (about 5100 tokens)"
    )
    # MeasLong001: 215364 chars, 4 chars for each token.
    assert domain.tokens(215364) == 53800
    assert domain.tokens(10) == 100


def test_an_empty_range_gives_the_nearest_caption(capsys):
    code, out = run(capsys, "transcript", LESSON, "--from", "11:20", "--to", "11:22")
    assert (code, out) == (
        0,
        {
            "transcript": "en (automatic)",
            "size": "3775 chars and 0 shown",
            "shown": "11:20-11:22",
            "text": "0 caption lines in this range; the nearest caption is at 3:48",
            "help": [
                (
                    f"Run `youtube-axi transcript {LESSON} --from 3:48 --to 4:48` to"
                    " read the captions nearest to this range"
                ),
                (
                    f"Run `youtube-axi transcript {LESSON} --full` to read all 3775"
                    " chars (about 900 tokens)"
                ),
            ],
        },
    )
    code, near = run(capsys, "transcript", LESSON, *flags(out["help"][0]))
    assert code == 0
    assert near["text"]


def test_an_empty_range_before_the_first_caption(capsys, fake):
    variant = json.loads((FIXTURES / AGENT / "captions.en-US.json3").read_text())
    for event in variant["events"]:
        event["tStartMs"] += 120_000
    fake.captions[AGENT] = json.dumps(variant).encode()
    code, out = run(capsys, "transcript", AGENT, "--from", "0:10", "--to", "0:20")
    assert code == 0
    assert out["text"] == (
        "0 caption lines in this range; the nearest caption is at 2:00"
    )
    assert out["help"][0].startswith(
        f"Run `youtube-axi transcript {AGENT} --from 2:00 --to 3:00`"
    )
    assert out["help"][1].endswith("--from 0:20 --to 0:30` to read the next part")


def test_the_last_chapter_has_no_full_hint(capsys, test_clock):
    code, out = run(capsys, "transcript", AGENT, "--chapter", "10")
    assert code == 0
    assert out["shown"].startswith("chapter 10, 17:23-17:52, ")
    assert out["text"]
    assert "help" not in out
    test_clock.advance(SPACING)
    # An empty last chapter: the nearest caption, and no --full hint.
    code, out = run(capsys, "transcript", LESSON, "--chapter=9")
    assert code == 0
    assert out["shown"] == "chapter 9, 10:37-11:22, Conclusion and cooling"
    assert out["text"] == (
        "0 caption lines in this range; the nearest caption is at 3:48"
    )
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 3:48 --to 4:48` to read"
            " the captions nearest to this range"
        )
    ]


def test_a_nearest_hint_that_passes_the_end_has_only_from(capsys, fake):
    # Variant of LESSON: the video ends at 4:00, 12 seconds after the captions.
    variant = json.loads((FIXTURES / LESSON / "info.json").read_text())
    variant.update(chapters=None, duration=240)
    fake.infos[LESSON] = variant
    code, out = run(capsys, "transcript", LESSON, "--from", "3:55", "--to", "3:59")
    assert code == 0
    assert out["help"][0] == (
        f"Run `youtube-axi transcript {LESSON} --from 3:48` to read the captions"
        " nearest to this range"
    )
