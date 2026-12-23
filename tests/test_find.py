"""`find` and its domain rules, on the fixtures in tests/fixtures/."""

import json

import pytest
from fake_downloader import FIXTURES
from fake_transcriber import SETUP_HINT
from test_frames import FakeCutter
from toon_decoder import decode

from youtube_axi import cli, domain
from youtube_axi.domain.caption_record import SPACING
from youtube_axi.domain.find import chapter_line
from youtube_axi.domain.frames import moments_digest

LESSON = "Chapters001"  # automatic captions of the first 3 chapters, 9 chapters
SONG = "ManualCap01"  # manual captions, no chapters
SILENT = "SmallVid001"  # no captions
MANY_KEYS = "ManualCap02"  # manual captions (made by hand), URLs in the description
USAGE = "youtube-axi find <video> <term>... [--limit <n>] [--help]"
FULL_HINT = "Run `youtube-axi video {} --full` to read the complete description"
AUTOMATIC = "the captions are automatic, and names can have an incorrect spelling"
NO_TRACK = "0 caption tracks, description only"


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def captions(video_id):
    return json.loads((FIXTURES / video_id / "captions.en.json3").read_text())


def transcript_text(video_id, automatic):
    return " ".join(p.text for p in domain.paragraphs(captions(video_id), automatic))


def with_versal():
    """The automatic captions of LESSON, with "Versal" said at 3:52.

    The nearest fixture word to "Vercel" is "several", with a ratio below
    the minimum. This variant adds one event after the last event of the
    fixture.
    """
    track = captions(LESSON)
    track["events"].append(
        {"tStartMs": 232_000, "dDurationMs": 2000, "segs": [{"utf8": "Versal"}]}
    )
    return json.dumps(track).encode()


def limit_hint(args, n):
    command = f"youtube-axi find {LESSON} {args} --limit {n}"
    return f"Run `{command}` to see up to {n} hits for each term"


RANGE_HINT = (
    f"Run `youtube-axi transcript {LESSON} --from 0:40 --to 2:30` "
    "to read the part of the first hits"
)


def frame_hint(time, count=5, size=25000):
    return (
        f"If you can read images, run `youtube-axi frames {LESSON} --at {time}` "
        f"to see {count} frames of 160x90 near {time} on 1 contact sheet, "
        f"about {size} bytes"
    )


FRAME_HINT = frame_hint("0:57")


def test_a_term_with_several_hits_shows_all_with_a_large_limit(capsys, fake):
    code, out = run(capsys, "find", LESSON, "ABORT", "--limit", "50")
    assert code == 0
    assert out["matches"] == "12 in the transcript and 2 in the description for 'ABORT'"
    described, hits = out["description_hits"], out["hits"]
    assert len(described) == 2
    assert len(hits) == 12
    assert described[0] == {
        "text": "to a sticky starter which caused a short pause at the abort timer."
    }
    assert hits[0] == {
        "time": "0:57",
        "chapter": 2,
        "text": "notes help track each preferment jar the baker checks the abort "
        "timer on the oven before the next fold steam can abort the",
    }
    assert [hit["chapter"] for hit in hits] == [2, 2, 2] + [3] * 9
    for hit in described + hits:
        assert "abort" in hit["text"]
        assert len(hit["text"]) <= 2 * domain.CONTEXT_LIMIT + len("abort")
    assert out["help"] == [RANGE_HINT, FRAME_HINT], "no --limit hint: nothing is cut"
    assert "note" not in out
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"]


def test_a_cut_table_says_so_and_hints_the_limit(capsys):
    code, out = run(capsys, "find", LESSON, "abort")
    assert code == 0
    assert out["matches"] == (
        "12 in the transcript and 2 in the description for 'abort' (10 of 14 shown)"
    )
    assert len(out["description_hits"]) == 2
    assert len(out["hits"]) == 8
    assert out["hits"][-1]["time"] == "1:55"
    assert out["help"] == [RANGE_HINT, limit_hint("abort", 14), FRAME_HINT]


def test_the_range_hint_also_uses_the_hits_that_are_not_shown(capsys):
    _, out = run(capsys, "find", LESSON, "abort", "--limit", "1")
    assert out["matches"] == (
        "12 in the transcript and 2 in the description for 'abort' (1 of 14 shown)"
    )
    assert len(out["description_hits"]) == 1
    assert out["hits"] == []
    assert out["help"] == [RANGE_HINT, limit_hint("abort", 14), FRAME_HINT]


def test_the_limit_hint_quotes_a_term_with_spaces(capsys):
    _, out = run(capsys, "find", LESSON, "the abort", "memory", "--limit=2")
    assert out["matches"] == (
        "3 in the transcript and 2 in the description for 'the abort' "
        "(2 of 5 shown); 7 in the transcript and 1 in the description for "
        "'memory' (2 of 8 shown)"
    )
    assert out["help"][-2] == limit_hint("'the abort' memory", 8)


def test_the_largest_limit_gives_no_limit_hint(capsys, monkeypatch):
    monkeypatch.setattr(cli, "LIMIT_MAX", 100)  # the fixture has 252 rows of "a"
    _, out = run(capsys, "find", LESSON, "a", "--limit", "100")
    assert len(out["description_hits"]) + len(out["hits"]) == 100
    assert out["matches"] == (
        "221 in the transcript and 31 in the description for 'a' "
        "(258 occurrences, 100 of 252 shown)"
    )
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 0:00 --to 2:20` "
            "to read the part of the first hits"
        ),
        frame_hint("0:00", 3, 16000),
    ]


@pytest.mark.parametrize("value", ["0", "1001", "ten", "-1", ""])
def test_an_invalid_limit_is_a_usage_error(capsys, fake, value):
    code, out = run(capsys, "find", LESSON, "abort", f"--limit={value}")
    assert (code, out["error"]) == (2, "--limit needs a whole number from 1 to 1000")
    assert fake.calls == []


def test_the_time_of_a_hit_is_the_start_of_its_caption_event(capsys):
    # "length" starts the event at 6.69 s, in the first paragraph at 0:00.
    _, out = run(capsys, "find", LESSON, "length")
    assert out["hits"][0]["time"] == "0:06"
    assert out["hits"][0]["chapter"] == 1


def test_two_terms(capsys):
    code, out = run(capsys, "find", LESSON, "abort", "memory")
    assert code == 0
    assert out["matches"] == (
        "12 in the transcript and 2 in the description for 'abort' (10 of 14 "
        "shown); 7 in the transcript and 1 in the description for 'memory'"
    )
    assert "hits" not in out
    assert len(out["description_hits_1"]) + len(out["hits_1"]) == 10
    assert len(out["hits_2"]) == 7
    assert all("memory" in hit["text"] for hit in out["hits_2"])
    assert len(out["description_hits_2"]) == 1
    assert out["help"] == [RANGE_HINT, limit_hint("abort memory", 14), FRAME_HINT]


def test_the_range_hint_uses_the_first_term_with_hits_in_the_transcript(capsys):
    _, out = run(capsys, "find", LESSON, "erroneous", "memory")
    assert out["matches"] == (
        "0 in the transcript and 1 in the description for 'erroneous'; "
        "7 in the transcript and 1 in the description for 'memory'"
    )
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 1:50 --to 2:40` "
            "to read the part of the first hits"
        ),
        frame_hint("2:08"),
    ]


def test_a_term_only_in_the_description(capsys):
    assert "erroneous" not in transcript_text(LESSON, True).lower()
    code, out = run(capsys, "find", LESSON, "erroneous")
    assert code == 0
    assert out == {
        "matches": "0 in the transcript and 1 in the description for 'erroneous'",
        "description_hits": [
            {
                "text": "of time to figure out how to make the loaf ignore the "
                "erroneous draft while still performing the bake."
            }
        ],
        "hits": [],
    }


def test_zero_hits_on_automatic_captions_suggest_the_nearest_spelling(capsys, fake):
    fake.captions[LESSON] = with_versal()
    code, out = run(capsys, "find", LESSON, "Vercel")
    assert code == 0
    assert out == {
        "matches": "0 in the transcript and 0 in the description for 'Vercel'",
        "hits": [],
        "note": AUTOMATIC,
        "help": [
            (
                f"Run `youtube-axi find {LESSON} Versal` to find 'Versal', "
                "the caption word with the nearest spelling to 'Vercel'"
            ),
        ],
    }
    _, found = run(capsys, "find", LESSON, "Versal")
    assert found["hits"] == [{"time": "3:52", "chapter": 4, "text": "Versal"}]


def test_a_misspelling_gets_the_nearest_word_not_a_frequent_word_of_its_sound(
    capsys,
):
    _, out = run(capsys, "find", LESSON, "comuter")
    assert out["matches"] == (
        "0 in the transcript and 0 in the description for 'comuter'"
    )
    assert out["help"][0] == (
        f"Run `youtube-axi find {LESSON} computer` to find 'computer', "
        "the caption word with the nearest spelling to 'comuter'"
    )


@pytest.mark.parametrize("term", ["Vercel", "kubernetes", "zzz"])
def test_zero_hits_without_a_near_word_give_no_suggestion(capsys, term):
    code, out = run(capsys, "find", LESSON, term)
    assert code == 0
    assert out["note"] == AUTOMATIC
    assert "help" not in out, "a description of 497 characters is not cut"


def test_zero_hits_on_manual_captions(capsys):
    code, out = run(capsys, "find", SONG, "Vercel")
    assert code == 0
    assert out == {
        "matches": "0 in the transcript and 0 in the description for 'Vercel'",
        "hits": [],
        "note": "the captions are manual",
        "help": [FULL_HINT.format(SONG)],
    }


def test_a_misspelling_on_manual_captions_gets_no_suggestion(capsys):
    assert "desert" in transcript_text(SONG, False)
    _, out = run(capsys, "find", SONG, "desirt")
    assert out["help"] == [FULL_HINT.format(SONG)]


def test_a_video_without_chapters_has_the_chapter_dash(capsys):
    code, out = run(capsys, "find", SONG, "always", "--limit", "100")
    assert code == 0
    assert out["matches"] == (
        "25 in the transcript and 0 in the description for 'always'"
    )
    assert "description_hits" not in out
    timed = out["hits"]
    assert {hit["chapter"] for hit in timed} == {"-"}
    assert timed[0] == {
        "time": "0:43",
        "chapter": "-",
        "text": "Always keep the canopy close ♪",
    }


def test_one_term_with_hits_and_one_without(capsys):
    _, out = run(capsys, "find", LESSON, "abort", "Vercel")
    assert out["matches"] == (
        "12 in the transcript and 2 in the description for 'abort' (10 of 14 "
        "shown); 0 in the transcript and 0 in the description for 'Vercel'"
    )
    assert out["hits_2"] == []
    assert "description_hits_2" not in out
    assert out["note"] == AUTOMATIC
    assert out["help"] == [RANGE_HINT, limit_hint("abort Vercel", 14), FRAME_HINT]


def test_a_video_without_captions_searches_the_description(capsys):
    code, out = run(capsys, "find", SILENT, "zzz")
    assert code == 0
    assert out == {
        "matches": "0 for 'zzz' in the description",
        "hits": [],
        "note": NO_TRACK,
        "help": [SETUP_HINT],
    }


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ([LESSON], "<term>... is required"),
        ([], "<video> is required"),
        ([LESSON, ""], "a <term> cannot be empty"),
        ([LESSON, "abort", "  "], "a <term> cannot be empty"),
        ([LESSON, "abort", "--full"], "unknown flag --full for `youtube-axi find`"),
    ],
)
def test_each_invalid_argument_is_a_usage_error_before_any_request(
    capsys, fake, args, message
):
    code, out = run(capsys, "find", *args)
    assert (code, out["error"], out["usage"]) == (2, message, USAGE)
    assert out["flags"] == ["--limit", "--help"]
    assert fake.calls == []


def test_a_video_id_that_starts_with_a_dash():
    invocation = cli._parse(["find", "-Synthet001", "abort", "Vercel"])
    assert invocation.arguments == ("-Synthet001", "abort", "Vercel")


def test_a_cache_that_cannot_be_written_is_an_error(capsys, monkeypatch):
    def refuse(self, video_id, name, data):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(cli.FileCache, "write", refuse)
    code, out = run(capsys, "find", LESSON, "abort")
    assert (code, out["error"]) == (1, "cannot write the cache: permission denied")


def test_find_help(capsys):
    code, out = run(capsys, "find", "--help")
    assert code == 0
    assert out["usage"] == USAGE
    assert [row["flag"] for row in out["flags"]] == ["--limit <n>", "--help"]
    assert len(out["examples"]) == 2


@pytest.mark.parametrize(
    ("word", "key"),
    [
        ("Vercel", "V624"),
        ("Versal", "V624"),
        ("Robert", "R163"),
        ("Rupert", "R163"),
        ("Ashcraft", "A261"),
        ("Tymczak", "T522"),
        ("Pfister", "P236"),
        ("Lee", "L000"),
        ("it's", "I320"),
    ],
)
def test_soundex(word, key):
    assert domain.soundex(word) == key


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("Versal Versal Versal versel", "versel"),  # the ratio comes first
        ("vessel Versal", "Versal"),  # same ratio, then the Soundex key
        ("versel Vercil Vercil", "Vercil"),  # same key, then the frequency
        ("versel Vercil", "versel"),  # then the first word
    ],
)
def test_the_order_of_the_nearest_spelling(text, word):
    track = {"events": [{"tStartMs": 0, "segs": [{"utf8": text}]}]}
    assert domain.nearest_spelling(track, True, "Vercel") == word


def test_a_ratio_below_the_minimum_gives_no_suggestion():
    track = {"events": [{"tStartMs": 0, "segs": [{"utf8": "several"}]}]}
    assert domain.nearest_spelling(track, True, "Vercel") is None


@pytest.mark.parametrize("term", ["guidance computer", "16-bit", "x86"])
def test_a_term_that_is_not_one_word_of_letters_gets_no_suggestion(term):
    assert domain.nearest_spelling(captions(LESSON), True, term) is None


def test_the_context_is_the_sentence_of_the_match():
    text = "First sentence. The abort switch failed! Last one."
    low = text.index("abort")
    assert domain.context(text, low, low + 5) == "The abort switch failed!"


def test_a_long_sentence_is_cut_between_two_words():
    words = " ".join(f"w{n:02}" for n in range(40))
    text = f"{words} abort {words}"
    low = text.index("abort")
    result = domain.context(text, low, low + 5)
    before, _, after = result.partition("abort")
    assert len(before) <= domain.CONTEXT_LIMIT
    assert len(after) <= domain.CONTEXT_LIMIT
    assert all(part in words.split() for part in result.split() if part != "abort")


def test_a_cut_without_a_space_keeps_the_match():
    text = "x" * 70 + "abort" + "y" * 70
    assert domain.context(text, 70, 75) == "abort"


def test_a_hit_before_the_first_chapter_is_in_chapter_1():
    info = {"chapters": [{"start_time": 10}, {"start_time": 20}]}
    track = {"events": [{"tStartMs": 2000, "segs": [{"utf8": "early abort"}]}]}
    assert domain.find_hits(info, track, False, "abort") == [
        domain.Hit(2.0, 1, "early abort")
    ]


@pytest.mark.parametrize(
    ("starts", "duration", "flags"),
    [
        ([272, 291, 320], 600, "--from 4:20 --to 5:40"),
        ([272, 291, 320, 400], 600, "--from 4:20 --to 5:40"),
        ([3.5], 600, "--from 0:00 --to 0:30"),
        ([590.2], 600, "--from 9:40"),
        ([100], None, "--from 1:30 --to 2:00"),
    ],
)
def test_the_range_of_the_first_hits(starts, duration, flags):
    assert domain.first_hits_range(starts, duration) == flags


def test_the_frame_hint_runs_as_written(capsys, monkeypatch, cache_home):
    monkeypatch.setattr(cli, "make_cutter", FakeCutter)
    _, out = run(capsys, "find", LESSON, "quiet")
    assert out["hits"][0]["time"] == "0:31"
    hint = out["help"][-1]
    assert hint == frame_hint("0:31")
    command = hint.split("`")[1].split()
    assert command[:2] == ["youtube-axi", "frames"]
    code, strip = run(capsys, *command[1:])
    assert code == 0
    assert strip["frames"] == "5 at 0:31 (10 s before and after each time)"
    digest = moments_digest((20, 25, 30, 35, 40))
    path = cache_home / LESSON / f"sheet-at31-window10-max12-sb0-{digest}-1.jpg"
    assert strip["files"][0]["path"] == str(path)


def test_no_frame_hint_without_a_usable_storyboard(capsys, fake):
    variant = json.loads((FIXTURES / LESSON / "info.json").read_text())
    variant["formats"] = [f for f in variant["formats"] if f.get("ext") != "mhtml"]
    fake.infos[LESSON] = variant
    _, out = run(capsys, "find", LESSON, "quiet")
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {LESSON} --from 0:20 --to 2:00` "
            "to read the part of the first hits"
        )
    ]


def test_no_frame_hint_for_a_small_storyboard(capsys, fake):
    variant = json.loads((FIXTURES / LESSON / "info.json").read_text())
    for item in variant["formats"]:
        if item.get("ext") == "mhtml":
            item["width"] = 80
    fake.infos[LESSON] = variant
    _, out = run(capsys, "find", LESSON, "quiet")
    assert len(out["help"]) == 1
    assert out["help"][0].startswith("Run `youtube-axi transcript")


def spanish(fake):
    """Serve the hand-built Spanish lines of MANY_KEYS as its caption track.

    The metadata gives no language and no original automatic track, so the
    default track is ``ja``. The Spanish lines are in captions.en.json3, the
    file of the ``en-RelVidEn001`` URL.
    """
    fake.captions[MANY_KEYS] = (FIXTURES / MANY_KEYS / "captions.en.json3").read_bytes()


def test_a_line_with_two_matches_is_one_row(capsys, fake):
    spanish(fake)
    code, out = run(capsys, "find", MANY_KEYS, "step")
    assert code == 0
    assert out["matches"] == (
        "3 in the transcript and 0 in the description for 'step' (6 occurrences)"
    )
    assert "description_hits" not in out
    assert [hit["time"] for hit in out["hits"]] == ["1:28", "2:53", "4:10"]
    assert {hit["text"] for hit in out["hits"]} == {"Step by step we build the show ♪"}
    assert "--limit" not in " ".join(out["help"]), "the 3 rows fit the limit"


def test_the_limit_counts_rows_not_occurrences(capsys, fake):
    spanish(fake)
    _, out = run(capsys, "find", MANY_KEYS, "step", "--limit", "2")
    assert out["matches"] == (
        "3 in the transcript and 0 in the description for 'step' "
        "(6 occurrences, 2 of 3 shown)"
    )
    assert len(out["hits"]) == 2


def test_the_same_term_without_case_is_searched_one_time(capsys):
    _, once = run(capsys, "find", LESSON, "abort")
    code, out = run(capsys, "find", LESSON, "abort", "ABORT", "abort")
    assert code == 0
    assert out == once
    assert out["matches"] == (
        "12 in the transcript and 2 in the description for 'abort' (10 of 14 shown)"
    )
    assert "hits_1" not in out


def test_distinct_terms_keep_the_first_form():
    terms = ("Abort", "memory", "ABORT", "Memory", "abort")
    assert domain.distinct_terms(terms) == ("Abort", "memory")


def test_a_dot_in_a_url_does_not_end_the_sentence(capsys):
    _, out = run(capsys, "find", MANY_KEYS, "example.riovale")
    assert out["description_hits"][:2] == [
        {"text": "Facebook: https://www.facebook.com/example.riovale/"},
        {"text": "Instagram: https://www.instagram.com/example.riovale"},
    ]


@pytest.mark.parametrize(
    ("text", "term", "sentence"),
    [
        ("Old. The version 2.5 is out. Next.", "version", "The version 2.5 is out."),
        ("See www.example.com for it. Next.", "example", "See www.example.com for it."),
        ("Is it? Yes it is! Now.", "Yes", "Yes it is!"),
        ("It ends with abort.", "abort", "It ends with abort."),
    ],
)
def test_a_sentence_ends_before_a_space_or_the_end(text, term, sentence):
    low = text.index(term)
    assert domain.context(text, low, low + len(term)) == sentence


def test_the_full_hint_only_when_video_cuts_the_description(capsys, test_clock):
    _, cut = run(capsys, "find", MANY_KEYS, "zzz")  # 848 characters
    assert cut["help"] == [FULL_HINT.format(MANY_KEYS)]
    test_clock.advance(SPACING)
    _, whole = run(capsys, "find", LESSON, "zzz")  # 497 characters
    assert "help" not in whole


def test_a_video_without_captions_says_so_also_with_a_hit(capsys, fake):
    info = json.loads((FIXTURES / SILENT / "info.json").read_text())
    fake.infos[SILENT] = info | {"description": "A short clip of a cat."}
    code, out = run(capsys, "find", SILENT, "cat")
    assert code == 0
    assert out == {
        "matches": "1 for 'cat' in the description",
        "description_hits": [{"text": "A short clip of a cat."}],
        "hits": [],
        "note": NO_TRACK,
        "help": [SETUP_HINT],
    }


def short_words(automatic):
    """A track that says "prem" and "what", the nearest words to the terms."""
    text = "the prem model is what we use" if automatic else "The prem. What?"
    return json.dumps({"events": [{"tStartMs": 0, "segs": [{"utf8": text}]}]}).encode()


@pytest.mark.parametrize("video_id", [SONG, LESSON])
def test_price_and_watt_give_no_spelling_hint(capsys, fake, video_id):
    fake.captions[video_id] = short_words(automatic=video_id == LESSON)
    _, out = run(capsys, "find", video_id, "price", "watt")
    assert out["matches"] == (
        "0 in the transcript and 0 in the description for 'price'; "
        "0 in the transcript and 0 in the description for 'watt'"
    )
    assert not any("nearest spelling" in hint for hint in out.get("help", []))


@pytest.mark.parametrize(
    ("words", "term", "word"),
    [
        ("Versal", "Vercel", "Versal"),
        ("Dribble", "Dribbble", "Dribble"),
        ("computer", "comuter", "computer"),
        ("prem", "price", None),
        ("what", "watt", None),
        ("wat", "watt", "wat"),  # 0.86: a 4-letter term with one letter less
        ("prise", "price", "prise"),  # 0.8: a 5-letter term, one changed letter
    ],
)
def test_a_short_term_needs_a_higher_ratio(words, term, word):
    track = {"events": [{"tStartMs": 0, "segs": [{"utf8": words}]}]}
    assert domain.nearest_spelling(track, True, term) == word
    assert domain.nearest_spelling(track, False, term) is None


def test_a_term_after_the_end_of_the_flags_can_start_with_a_dash(capsys, fake):
    code, out = run(capsys, "find", LESSON, "--", "--full", "-h")
    assert code == 0
    assert out["matches"] == (
        "0 in the transcript and 0 in the description for '--full'; "
        "0 in the transcript and 0 in the description for '-h'"
    )
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"]


def test_a_flag_after_the_end_of_the_flags_is_a_term():
    invocation = cli._parse(["find", LESSON, "--limit", "3", "--", "--limit=4"])
    assert invocation.arguments == (LESSON, "--limit=4")
    assert invocation.option("--limit") == "3"


@pytest.mark.parametrize(
    "args",
    [
        ["--limit", "5", "--limit", "6"],
        ["--limit=5", "--limit=5"],
    ],
)
def test_limit_two_times_is_a_usage_error(capsys, fake, args):
    code, out = run(capsys, "find", LESSON, "abort", *args)
    assert (code, out["error"]) == (2, "--limit can occur only once")
    assert fake.calls == []


def test_a_track_not_available_now_is_not_a_video_without_captions(capsys, fake):
    fake.captions[MANY_KEYS] = b""
    _, later = run(capsys, "find", MANY_KEYS, "riovale", "zzz")
    assert later["matches"] == (
        "4 for 'riovale' and 0 for 'zzz' "
        "in the description (the captions are not available now)"
    )
    assert len(later["description_hits_1"]) == 4
    assert later["captions"] == (
        "ja (manual), not available now (YouTube returned no data)"
    )
    assert "note" not in later
    assert later["help"] == [
        (
            f"Run `youtube-axi find {MANY_KEYS} riovale zzz` again later "
            "to also examine the transcript"
        ),
        FULL_HINT.format(MANY_KEYS),
    ]
    _, none = run(capsys, "find", SILENT, "zzz")
    assert none["note"] == NO_TRACK
    assert "captions" not in none


# 106: the count of each source, the state of captions that the search did
# not read, and the time of a chapter line of the description.

GUIDE = "Chapters003"  # manual en-US captions, 19 chapters, sb0 320x180
NOT_READ = "in the description (the captions are not available now)"


def with_chapter_lines():
    """GUIDE with a chapter line, "17:03 - ReLU vs Sigmoid".

    The variant adds the chapter at 17:03 as chapter 16, and the chapter
    lines of the first chapter and of chapter 16 to the description.
    """
    variant = json.loads((FIXTURES / GUIDE / "info.json").read_text())
    variant["chapters"].insert(
        15, {"start_time": 1023.0, "end_time": 1075.0, "title": "ReLU vs Sigmoid"}
    )
    variant["description"] += "\n\n0:00 Intro\n17:03 - ReLU vs Sigmoid\n"
    return variant


def test_refused_captions_name_the_state_for_one_term(capsys, fake):
    fake.captions[LESSON] = b""
    _, out = run(capsys, "find", LESSON, "abort")
    assert out["matches"] == f"2 for 'abort' {NOT_READ}"
    assert len(out["description_hits"]) == 2


def test_refused_captions_name_the_state_for_two_terms(capsys, fake):
    fake.captions[LESSON] = b""
    _, out = run(capsys, "find", LESSON, "abort", "memory")
    assert out["matches"] == f"2 for 'abort' and 1 for 'memory' {NOT_READ}"


def test_read_captions_give_the_count_of_each_source(capsys):
    _, out = run(capsys, "find", LESSON, "abort", "erroneous")
    assert out["matches"] == (
        "12 in the transcript and 2 in the description for 'abort' (10 of 14 "
        "shown); 0 in the transcript and 1 in the description for 'erroneous'"
    )


def test_a_chapter_line_hit_has_the_time_of_its_chapter(capsys, fake):
    fake.infos[GUIDE] = with_chapter_lines()
    fake.captions[GUIDE] = b""
    code, out = run(capsys, "find", GUIDE, "sigmoid", "relu")
    assert code == 0
    row = {"time": "17:03", "chapter": 16, "text": "17:03 - ReLU vs Sigmoid"}
    assert out["matches"] == f"1 for 'sigmoid' and 1 for 'relu' {NOT_READ}"
    assert out["chapter_hits_1"] == out["chapter_hits_2"] == [row]
    assert "description_hits_1" not in out
    assert out["hits_1"] == out["hits_2"] == []
    assert out["help"] == [
        (
            f"Run `youtube-axi find {GUIDE} sigmoid relu` again later to also "
            "examine the transcript"
        ),
        (
            f"Run `youtube-axi transcript {GUIDE} --from 16:50 --to 17:30` to "
            "read the part of the first hits"
        ),
        (
            f"If you can read images, run `youtube-axi frames {GUIDE} --at 17:03` "
            "to see 3 frames of 320x180 near 17:03 on 1 contact sheet, "
            "about 34000 bytes"
        ),
    ]


def test_a_chapter_line_at_the_start_has_the_time_0_00(capsys, fake):
    fake.infos[GUIDE] = with_chapter_lines()
    fake.captions[GUIDE] = b""
    _, out = run(capsys, "find", GUIDE, "intro")
    assert out["chapter_hits"] == [{"time": "0:00", "chapter": 1, "text": "0:00 Intro"}]


def test_a_line_with_a_time_that_starts_no_chapter_has_no_time(capsys, fake):
    variant = with_chapter_lines()
    variant["description"] += "17:05 - the ReLU graph\n"
    fake.infos[GUIDE] = variant
    fake.captions[GUIDE] = b""
    _, out = run(capsys, "find", GUIDE, "relu")
    assert out["matches"] == f"2 for 'relu' {NOT_READ}"
    assert out["description_hits"] == [{"text": "17:05 - the ReLU graph"}]
    assert [row["time"] for row in out["chapter_hits"]] == ["17:03"]


@pytest.mark.parametrize(
    ("line", "start"),
    [
        ("17:03 - ReLU vs Sigmoid", 1023.0),
        ("(17:03) ReLU vs Sigmoid", 1023.0),
        ("0:17:03 ReLU vs Sigmoid", 1023.0),
        ("17:035 ReLU", None),
        ("17:65 ReLU", None),
        ("ReLU at 17:03", None),
    ],
)
def test_the_chapter_line_rule(line, start):
    starts = (0.0, 1023.0)
    text = f"Intro text\n{line}\nEnd"
    found = chapter_line(text, text.index(line) + 3, starts)
    assert found == ((start, 2) if start is not None else (None, "-"))
