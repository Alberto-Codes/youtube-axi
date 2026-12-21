"""Caption track selection, sound markers and the first part, on the fixtures.

The first part of a long transcript is whole chapters to 6000 characters.
Translations are separate from the tracks of the video, and a refused
translation is not a limit of the host. Automatic captions lose their
sound markers. A key with an ID suffix shows its language code, and a
plain key comes first.
"""

import json
import types

import pytest
from fake_downloader import FIXTURES
from toon_decoder import decode

from youtube_axi import cli, domain
from youtube_axi.domain.caption_record import SPACING
from youtube_axi.domain.captions import (
    language_code,
    only_markers,
    original_track,
    speech,
)
from youtube_axi.ports import DownloadError

GUIDE = "Chapters003"  # 19 chapters, first chapter 271 chars, manual en-US
AUTOCAP = "AutoCapt001"  # automatic captions with [music] and >>
MANY_KEYS = "ManualCap02"  # no language, 6 manual keys, 4 with an ID suffix
SONG = "ManualCap01"  # manual captions in en and 4 other languages
LESSON = "Chapters001"  # automatic captions in en
EXPIRE = 1794576681  # the `expire` value of the caption URLs of GUIDE
# The refusal of the record one spacing after the start of the test clock:
# each test that uses it sends one caption request before.
LIMITED = (
    "YouTube refused a caption request from this host at 2026-11-13 08:01 UTC; "
    "the next caption request is at 2026-11-13 14:01 UTC"
)
REFUSED = "YouTube refused the machine translation"


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Fix the time one hour before the caption URLs of GUIDE expire."""
    monkeypatch.setattr(cli, "time", types.SimpleNamespace(time=lambda: EXPIRE - 3600))


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    assert captured.err == ""
    return code, decode(captured.out)


def info(video_id):
    return json.loads((FIXTURES / video_id / "info.json").read_text())


def size(out):
    total, _, shown = out["size"].partition(" chars and ")
    return int(total.split()[0]), int(shown.split()[0]) if shown else None


def refuse(fake, monkeypatch, translations_only=False):
    """Make each caption request fail with HTTP 429, or only translations."""
    fetch = fake.fetch

    def limited(url):
        if translations_only and "tlang=" not in url:
            return fetch(url)
        fake.calls.append(("fetch", url))
        raise DownloadError("rate-limited")

    monkeypatch.setattr(fake, "fetch", limited)


# 55: whole chapters from the start, to 6000 characters.


def test_a_short_first_chapter_is_followed_by_whole_chapters(capsys):
    code, first = run(capsys, "transcript", GUIDE, "--chapter", "1")
    assert size(first)[1] == 231
    code, out = run(capsys, "transcript", GUIDE)
    assert code == 0
    total, shown = size(out)
    assert (total, shown) == (20513, 4998)
    assert shown <= domain.TRANSCRIPT_LIMIT
    assert out["shown"] == "chapters 1-7, 0:00-5:31"
    assert out["text"][0] == first["text"][0]
    rows = out["chapters"]
    assert [row["n"] for row in rows] == list(range(8, 20))
    # Chapter 8 does not fit; the part does not cut it.
    assert shown + 1 + rows[0]["chars"] > domain.TRANSCRIPT_LIMIT
    assert shown + sum(row["chars"] for row in rows) + len(rows) == total
    assert out["help"] == [
        f"Run `youtube-axi transcript {GUIDE} --chapter 8` to read the next chapter",
        f"Run `youtube-axi transcript {GUIDE} --full` to read all 20513 chars (about 5100 tokens)",
    ]


# 56: manual tracks, the original automatic track and translations.


def test_an_absent_language_lists_the_tracks_and_counts_translations(capsys):
    code, out = run(capsys, "transcript", GUIDE, "--lang", "zz")
    assert code == 0
    assert out == {
        "transcript": "0 caption tracks in zz for this video",
        "languages": ["en-US", "en-orig"],
        "translations": (
            "175 (machine translations and dubbed audio by YouTube; "
            "--lang <code> selects one)"
        ),
        "help": [
            (
                f"Run `youtube-axi transcript {GUIDE} --lang en-US` to read the "
                "captions in en-US"
            )
        ],
    }
    automatic = info(GUIDE)["automatic_captions"]
    assert len(automatic) == 177


def test_a_refused_translation_is_not_a_limit_of_the_host(
    capsys, test_clock, fake, monkeypatch
):
    run(capsys, "transcript", GUIDE)
    refuse(fake, monkeypatch, translations_only=True)
    test_clock.advance(SPACING)  # the spacing of caption requests
    code, out = run(capsys, "transcript", GUIDE, "--lang", "af")
    assert code == 0
    assert out == {
        "transcript": f"af (translation), not available now ({REFUSED})",
        "help": [
            (
                f"Run `youtube-axi transcript {GUIDE}` to read the captions in en-US "
                "(manual)"
            ),
            (
                f"Run `youtube-axi transcript {GUIDE} --lang af` again later to request "
                "the captions again"
            ),
        ],
    }
    assert "tlang=af" in fake.calls[-1][1]


def test_a_refused_original_track_keeps_the_rate_limit_message(
    capsys, test_clock, fake, monkeypatch
):
    run(capsys, "transcript", GUIDE)
    refuse(fake, monkeypatch)
    test_clock.advance(SPACING)  # the spacing of caption requests
    _, out = run(capsys, "transcript", GUIDE, "--lang", "en-orig")
    assert out["transcript"] == f"en-orig (automatic), not available now ({LIMITED})"


def test_a_refused_translation_does_not_go_into_the_record(
    capsys, test_clock, fake, monkeypatch
):
    # A cold --lang requests only the translation, and its refusal is
    # not a limit of the host, so the record keeps no refusal.
    refuse(fake, monkeypatch)
    _, out = run(capsys, "transcript", GUIDE, "--lang", "af")
    assert out["transcript"] == f"af (translation), not available now ({REFUSED})"
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch"]
    test_clock.advance(SPACING)  # the spacing of caption requests
    _, out = run(capsys, "transcript", GUIDE)
    assert out["transcript"] == f"en-US (manual), not available now ({LIMITED})"
    assert [kind for kind, _ in fake.calls] == ["metadata", "fetch", "fetch"]


def test_a_network_failure_of_a_translation_keeps_its_cause(capsys, test_clock):
    run(capsys, "transcript", GUIDE)
    test_clock.advance(SPACING)  # the spacing of caption requests
    _, out = run(capsys, "transcript", GUIDE, "--lang", "af")
    assert out["transcript"] == (
        "af (translation), not available now (cannot reach YouTube)"
    )


def test_an_original_url_comes_before_a_translation_url():
    # GUIDE has `es` as automatic captions of dubbed audio and as translations.
    track = domain.language_track(info(GUIDE), "es")
    assert track is not None
    assert (track.key, track.kind, track.translated) == ("es", "automatic", False)
    assert "tlang=" not in track.url
    translation = domain.language_track(info(GUIDE), "af")
    assert translation is not None and translation.translated
    assert translation.label == "translation"


def test_the_default_track_is_never_a_translation():
    variant = {
        "language": "de",
        "automatic_captions": {
            "de": [{"ext": "json3", "url": "https://x/?lang=en&tlang=de"}],
            "en-orig": [{"ext": "json3", "url": "https://x/?lang=en"}],
        },
    }
    track = domain.caption_track(variant)
    assert track is not None and track.key == "en-orig"


# 61: sound markers of automatic captions.


def test_automatic_captions_lose_their_sound_markers(capsys):
    code, out = run(capsys, "transcript", AUTOCAP)
    assert code == 0
    first = out["text"][0]
    assert first.startswith(
        "today we tune a city bicycle on a stand with simple hand tools"
    )
    assert "[music]" not in first and ">>" not in first
    assert not any("[music]" in text or ">>" in text for text in out["text"])
    raw = (FIXTURES / AUTOCAP / "captions.en.json3").read_text()
    assert raw.count("[music]") >= 4 and raw.count(">>") >= 2


@pytest.mark.parametrize("video_id", [AUTOCAP, LESSON, SONG, GUIDE])
def test_the_caption_size_is_the_size_of_the_full_text(capsys, video_id):
    # video gives the size of a track that transcript read.
    _, part = run(capsys, "transcript", video_id)
    _, video = run(capsys, "video", video_id)
    chars = int(video["signals"]["captions"].split(") ")[1].split()[0])
    _, full = run(capsys, "transcript", video_id, "--full")
    text = " ".join(full["text"])
    assert chars == size(part)[0] == size(full)[0] == len(text)


def test_manual_captions_keep_their_markers(capsys, fake):
    body = {"events": [{"tStartMs": 0, "segs": [{"utf8": "[Music] Hello >> there"}]}]}
    fake.captions[SONG] = json.dumps(body).encode()
    _, out = run(capsys, "transcript", SONG)
    assert out["text"] == ["[Music] Hello >> there"]


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("What if [music] -1, 0", "What if -1, 0"),
        (">> [music] >> In this video", "In this video"),
        ("[Applause] yes [snorts]", "yes"),
        ("[music playing] go", "go"),
        ("a [ __ ] word", "a [ __ ] word"),
        ("x>>y [42]", "x>>y [42]"),
    ],
)
def test_the_sound_marker_rule(text, kept):
    assert speech(text) == kept


def test_captions_with_only_markers_are_a_definite_state(capsys, fake):
    body = {
        "events": [
            {"tStartMs": 0, "segs": [{"utf8": "[music]"}]},
            {"tStartMs": 4000, "segs": [{"utf8": ">> [applause]"}]},
        ]
    }
    fake.captions[LESSON] = json.dumps(body).encode()
    state = "0 chars of speech (the captions contain only sound markers)"
    run(capsys, "transcript", LESSON)
    code, video = run(capsys, "video", LESSON)
    assert video["signals"]["captions"] == f"en (automatic) {state}"
    code, out = run(capsys, "transcript", LESSON)
    assert (code, out) == (
        0,
        {
            "transcript": "en (automatic)",
            "size": state,
            "help": [
                (
                    f"Run `youtube-axi video {LESSON}` to see the description and the "
                    "chapters"
                )
            ],
        },
    )
    assert not only_markers(body, automatic=False)
    assert not only_markers({"events": [{"segs": [{"utf8": " "}]}]}, automatic=True)


# 67: a key with an ID suffix.


def test_a_video_without_a_language_selects_a_plain_key(capsys):
    # Branch (c): the video language is not known.
    unknown = (
        "the video language is not known, other manual tracks: en, en-US, es, es-ES"
    )
    run(capsys, "transcript", MANY_KEYS)
    _, video = run(capsys, "video", MANY_KEYS)
    assert video["signals"]["captions"] == f"ja (manual) 29 chars; {unknown}"
    _, out = run(capsys, "transcript", MANY_KEYS)
    assert out["transcript"] == f"ja (manual); {unknown}"
    assert out["text"] == ["これはテスト用の作られた字幕です 二行目の作られた字幕です"]
    assert out["help"] == [
        (
            f"Run `youtube-axi transcript {MANY_KEYS} --lang en` to read the captions "
            "in another language"
        )
    ]
    _, chosen = run(capsys, "transcript", MANY_KEYS, "--lang", "ja")
    assert chosen["transcript"] == "ja (manual)"
    assert "help" not in chosen


def test_more_than_8_other_codes_are_cut(capsys, fake):
    variant = info(MANY_KEYS)
    track = variant["subtitles"]["ja"]
    codes = ["de", "fr", "it", "pt", "ru", "ko", "zh", "nl", "sv", "pl"]
    variant["subtitles"] = {"ja": track} | {code: track for code in codes}
    fake.infos[MANY_KEYS] = variant
    _, video = run(capsys, "video", MANY_KEYS)
    assert video["signals"]["captions"].endswith(
        "other manual tracks: de, fr, it, pt, ru, ko, zh, nl and 2 more"
    )


@pytest.mark.parametrize(
    ("code", "key"), [("es-ES", "es-ES-RelVidEs001"), ("en", "en-RelVidEn001")]
)
def test_lang_selects_a_key_with_an_id_suffix_without_a_plain_key(code, key):
    track = domain.language_track(info(MANY_KEYS), code)
    assert track is not None and track.key == key


def test_lang_selects_the_plain_key(capsys):
    _, out = run(capsys, "transcript", MANY_KEYS, "--lang", "es")
    assert out["transcript"] == "es (manual)"
    assert out["text"][0].startswith("Estos son subtítulos de prueba inventados")


def test_a_key_with_an_id_suffix_shows_its_language_code():
    track = domain.language_track(info(MANY_KEYS), "en")
    assert track is not None
    assert (track.key, track.language) == ("en-RelVidEn001", "en")
    assert track.file == "captions.en-RelVidEn001.json3"
    assert language_code("en-US-RelVidUs001") == "en-US"
    assert language_code("es-ES-RelVidEs001") == "es-ES"
    assert language_code("en-orig") == "en-orig"
    assert language_code("pt-BR") == "pt-BR"


def test_one_other_manual_track_is_singular(capsys, fake):
    variant = info(MANY_KEYS) | {"language": "ja"}
    variant["subtitles"] = {
        key: variant["subtitles"][key] for key in ("ja", "es-ES-RelVidEs001")
    }
    fake.infos[MANY_KEYS] = variant
    run(capsys, "transcript", MANY_KEYS)
    _, video = run(capsys, "video", MANY_KEYS)
    assert (
        video["signals"]["captions"] == "ja (manual) 29 chars and 1 other manual track"
    )


# 67: the default track when the metadata gives no language.


def many_keys(**changes):
    variant = info(MANY_KEYS)
    variant.update(changes)
    return variant


def original(key, lang):
    url = f"https://www.youtube.com/api/timedtext?v={MANY_KEYS}&lang={lang}&kind=asr"
    return {key: [{"ext": "json3", "url": url + "&fmt=json3"}]}


def test_a_the_language_field_selects_the_track(capsys, fake):
    fake.infos[MANY_KEYS] = many_keys(language="es-US")
    run(capsys, "transcript", MANY_KEYS)
    _, video = run(capsys, "video", MANY_KEYS)
    assert video["signals"]["captions"] == (
        "es (manual) 76 chars and 5 other manual tracks"
    )


def test_b_the_original_automatic_track_gives_the_language(capsys, fake):
    fake.infos[MANY_KEYS] = many_keys(automatic_captions=original("es-orig", "es"))
    run(capsys, "transcript", MANY_KEYS)
    _, video = run(capsys, "video", MANY_KEYS)
    assert video["signals"]["captions"] == (
        "es (manual) 76 chars and 5 other manual tracks"
    )
    _, out = run(capsys, "transcript", MANY_KEYS)
    assert out["transcript"] == "es (manual)"
    assert out["text"][0].startswith("Estos son subtítulos de prueba inventados")


def test_b_a_key_with_an_id_suffix_when_no_plain_key_has_the_language():
    variant = many_keys(automatic_captions=original("es-orig", "es"))
    del variant["subtitles"]["es"]
    track = domain.caption_track(variant)
    assert track is not None
    assert (track.key, track.language) == ("es-ES-RelVidEs001", "es-ES")


def test_b_the_original_track_without_a_manual_track_in_its_language():
    # An automatic key without `-orig` and without `tlang` is also original.
    variant = many_keys(automatic_captions=original("fr", "fr"))
    track = domain.caption_track(variant)
    assert track is not None
    assert (track.key, track.kind, track.translated) == ("fr", "automatic", False)


def test_c_without_an_original_track_a_plain_key_in_metadata_order():
    # The real metadata: no language, and its automatic keys have no json3
    # track, so the video has no original automatic track.
    variant = info(MANY_KEYS)
    assert variant["language"] is None
    assert original_track(variant) is None
    track = domain.caption_track(variant)
    assert track is not None and track.key == "ja"
