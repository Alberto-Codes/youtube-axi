"""`transcript --local`: a transcript made on this machine from the audio.

The fake downloader counts the caption requests and the audio downloads.
The real ``LocalTranscriber`` adapter runs on fake programs for the frame
cutter and the local transcriber, and a Hugging Face cache in a temporary
directory has the model files. No test runs a program, downloads a model or
contacts the network.
"""

import json
from pathlib import Path

import pytest
from fake_downloader import FIXTURES
from fake_transcriber import (
    EMPTY,
    MODEL_SETUP_HINT,
    SETUP_HINT,
    model_files,
    transcriber,
)
from test_doctor import FakePrograms, host
from test_full import FakeCutter
from toon_decoder import decode

from youtube_axi import cli
from youtube_axi.adapters.cache import LOCK_FILE
from youtube_axi.domain.caption_record import RECORD_FILE
from youtube_axi.domain.captions import LOCAL_FILE
from youtube_axi.domain.failures import DOCTOR_HINT, NETWORK_MESSAGE, SANDBOX_HINT
from youtube_axi.ports import DownloadError, ProgramRun

LESSON = "Chapters001"  # 11:22, automatic captions in en, original and dubs
SILENT = "SmallVid001"  # 5 s, no captions
REFUSED_AT = 1794556800 - 60  # one minute before the start of the test clock
LABEL = "en (local transcript, model large-v3-turbo)"
MADE = (
    "2026-11-13 08:00 UTC on this machine from the audio format 251-4 "
    "(33 bytes, downloaded in 0.0 s), transcribed in 0.0 s"
)
LOCAL_HINT = (
    f"Run `youtube-axi transcript {LESSON} --local` to make a transcript on this "
    "machine from the audio, with no caption request; it takes approximately "
    "2 to 4 min on the CPU"
)


@pytest.fixture
def ready(monkeypatch, tmp_path, local_programs):
    """Put the local transcriber on PATH and its model in the model cache."""
    found = transcriber(model_files(tmp_path / "hub"), local_programs)
    monkeypatch.setattr(cli, "make_transcriber", lambda: found)
    return local_programs


@pytest.fixture(autouse=True)
def cutter(monkeypatch):
    fake = FakeCutter()
    monkeypatch.setattr(cli, "make_cutter", lambda: fake)
    return fake


def refusal(root):
    root.mkdir(parents=True, exist_ok=True)
    record = {"requested_at": REFUSED_AT, "refused_at": REFUSED_AT, "refusals": 1}
    (root / RECORD_FILE).write_text(json.dumps(record))
    return (root / RECORD_FILE).read_bytes()


def run(capsys, *args):
    code = cli.run(list(args))
    captured = capsys.readouterr()
    return code, decode(captured.out), captured.err


def test_a_refusal_in_the_record_sends_no_caption_request_and_one_download(
    ready, fake, cache_home, test_clock, capsys
):
    record = refusal(cache_home)
    code, out, err = run(capsys, "transcript", LESSON, "--local", "--timestamps")
    assert code == 0
    assert (fake.caption_requests, fake.audio_downloads) == (0, 1)
    assert ("audio", f"{LESSON} 251-4") in fake.calls
    assert out["transcript"] == LABEL
    assert out["made"] == MADE
    assert out["text"][0].startswith(
        "0:00 Greetings, this is Nia Brooks speaking from the kitchen bench."
    )
    assert all(text[0].isdigit() and ":" in text.split()[0] for text in out["text"])
    assert (cache_home / RECORD_FILE).read_bytes() == record
    assert not (cache_home / LOCK_FILE).exists()
    assert test_clock.sleeps == []
    assert "downloading the audio format 251-4" in err
    assert (
        "making a local transcript of 11:22 of audio with the model large-v3-turbo; "
        "this takes approximately 2 to 4 min on the CPU (time limit 12 min)"
    ) in err


def test_the_cache_keeps_only_the_segments_and_the_audio_is_deleted(
    ready, fake, cache_home, capsys
):
    code, _, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 0
    kept = json.loads((cache_home / LESSON / LOCAL_FILE).read_text())
    assert set(kept) == {
        "model",
        "language",
        "made_at",
        "audio_format",
        "audio_bytes",
        "download_seconds",
        "transcribe_seconds",
        "segments",
    }
    assert (kept["model"], kept["language"], kept["audio_format"]) == (
        "large-v3-turbo",
        "en",
        "251-4",
    )
    assert kept["segments"][0] == {
        "start": 0.0,
        "end": 6.4,
        "text": "Greetings, this is Nia Brooks speaking from the kitchen bench.",
    }
    assert len(kept["segments"]) == 12
    assert sorted(path.name for path in (cache_home / LESSON).iterdir()) == [
        "info.json",
        LOCAL_FILE,
    ]
    assert ready.folders and not ready.folders[0].exists()


def test_the_programs_run_with_the_measured_options_and_a_time_limit(ready, capsys):
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    wav, program = ready.calls
    assert wav[0] == "ffmpeg"
    assert wav[wav.index("-ac") + 1 : wav.index("-ac") + 4] == ("1", "-ar", "16000")
    assert program[0] == "whisper-ctranslate2"
    assert program[2:] == (
        *("--model", "large-v3-turbo", "--device", "cpu"),
        *("--compute_type", "int8", "--vad_filter", "True"),
        *("--output_format", "json", "--output_dir", str(ready.folders[0])),
        *("--local_files_only", "True"),
    )
    # 682 s of audio: 125 s expected, the limit 120 s + 5 times that.
    assert ready.timeouts[1] == 746


def test_find_and_a_range_read_the_cached_local_transcript_with_no_request(
    ready, fake, cache_home, capsys
):
    refusal(cache_home)
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    before = fake.requests
    code, out, _ = run(capsys, "find", LESSON, "abort")
    assert code == 0
    assert out["matches"] == (
        "2 in the transcript and 2 in the description for 'abort'"
    )
    assert out["hits"][0]["time"] == "1:30"
    assert "captions" not in out
    code, out, _ = run(capsys, "transcript", LESSON, "--from", "1:00", "--to", "2:00")
    assert code == 0
    assert out["transcript"] == LABEL
    assert out["made"] == MADE
    assert out["text"][0].startswith(
        "Brunch service feels high stakes when guests arrive before noon."
    )
    assert fake.requests == before
    assert fake.caption_requests == 0


def test_frames_and_video_read_the_cached_local_transcript(
    ready, fake, cache_home, capsys
):
    refusal(cache_home)
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    before = fake.caption_requests
    code, out, _ = run(capsys, "frames", LESSON, "--at", "0:42", "--full-size")
    assert code == 0
    assert "captions" not in out
    assert out["moments"][0]["text"].startswith(
        "Sticky preferment moments arrive when the jar looks sleepy and flat"
    )
    code, out, _ = run(capsys, "video", LESSON)
    assert code == 0
    signals = dict(out["signals"])
    assert signals["captions"].startswith(f"{LABEL} ")
    assert fake.caption_requests == before == 0


def test_a_second_local_run_reads_the_cache(ready, fake, capsys):
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    code, out, err = run(capsys, "transcript", LESSON, "--local", "--chapter", "2")
    assert code == 0
    assert out["transcript"] == LABEL
    assert fake.audio_downloads == 1
    assert len(ready.calls) == 2
    assert err == ""
    assert all("--local" in hint for hint in out["help"] if "transcript" in hint)


def test_a_youtube_track_in_the_cache_comes_before_a_local_transcript(
    ready, fake, capsys
):
    code, out, _ = run(capsys, "transcript", LESSON)
    assert (code, out["transcript"]) == (0, "en (automatic)")
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    requests = fake.requests
    assert run(capsys, "transcript", LESSON)[1]["transcript"] == "en (automatic)"
    assert run(capsys, "transcript", LESSON, "--local")[1]["transcript"] == LABEL
    found = run(capsys, "find", LESSON, "zzzz")[1]
    assert found["note"] == (
        "the captions are automatic, and names can have an incorrect spelling"
    )
    assert fake.requests == requests


def test_retry_requests_the_youtube_track_in_place_of_a_local_transcript(
    ready, fake, cache_home, capsys
):
    refusal(cache_home)
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    code, out, _ = run(capsys, "transcript", LESSON, "--retry")
    assert (code, out["transcript"]) == (0, "en (automatic)")
    assert fake.caption_requests == 1


def test_a_local_transcript_gets_its_note_and_the_nearest_spelling(ready, capsys):
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    code, out, _ = run(capsys, "find", LESSON, "prefermint")
    assert code == 0
    assert out["note"] == (
        "the transcript is a local machine transcript, and names can have an "
        "incorrect spelling"
    )
    assert any("find Chapters001 preferment" in hint for hint in out["help"])


@pytest.mark.parametrize("flag", ["--lang", "--retry"])
def test_local_with_lang_or_retry_is_a_usage_error(flag, fake, capsys):
    args = [flag, "en"] if flag == "--lang" else [flag]
    code, out, _ = run(capsys, "transcript", LESSON, "--local", *args)
    assert code == 2
    assert out["error"] == "--local cannot be used together with --lang or --retry"
    assert fake.requests == 0


# The absent parts: the error and doctor name them, and nothing downloads.


def test_without_the_program_the_error_names_the_local_transcriber(
    fake, local_programs, capsys
):
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert out["error"] == "the local transcriber is absent"
    assert out["help"] == [
        (
            "Run `youtube-axi doctor --offline` to see the command that installs the "
            "local transcriber"
        )
    ]
    assert fake.audio_downloads == 0
    assert local_programs.calls == []


def test_without_the_model_the_error_names_the_model(
    monkeypatch, tmp_path, fake, local_programs, capsys
):
    empty = transcriber(tmp_path / "no-model", local_programs)
    monkeypatch.setattr(cli, "make_transcriber", lambda: empty)
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert out["error"] == (
        "the model large-v3-turbo of the local transcriber is not on this host, "
        "and the tool does not download it"
    )
    assert out["help"] == [
        (
            "Run `youtube-axi doctor --offline` to see the command that gets the model "
            "(approximately 1.6 GB)"
        )
    ]
    assert fake.audio_downloads == 0
    assert local_programs.calls == []


def test_doctor_names_the_absent_program_and_the_absent_model(monkeypatch, capsys):
    runs = host()
    del runs["whisper-ctranslate2 --version"]
    programs = FakePrograms(runs)
    monkeypatch.setattr(programs, "run", _absent_whisper(programs.run))
    monkeypatch.setattr(cli, "LocalPrograms", lambda: programs)
    code, out, _ = run(capsys, "doctor", "--offline")
    assert code == 0
    row = out["programs"][-1]
    assert (row["program"], row["purpose"], row["state"]) == (
        "whisper-ctranslate2",
        "local transcriber (optional)",
        "absent",
    )
    assert out["local_model"] == "absent"
    assert out["optional"] == [
        (
            "For `transcript --local`, install whisper-ctranslate2 0.5.9 or newer: "
            "`uv tool install whisper-ctranslate2`. Without uv, use "
            "`pipx install whisper-ctranslate2`."
        ),
        (
            "For `transcript --local`, get the model large-v3-turbo (approximately "
            "1.6 GB) one time: `uvx --from huggingface_hub hf download "
            "mobiuslabsgmbh/faster-whisper-large-v3-turbo`."
        ),
    ]
    assert out["problems"] == 0
    assert "actions" not in out


def test_doctor_gives_the_update_of_an_old_local_transcriber(
    monkeypatch, ready, capsys
):
    runs = host()
    runs["whisper-ctranslate2 --version"] = ProgramRun(0, "whisper-ctranslate2 0.4.1\n")
    monkeypatch.setattr(cli, "LocalPrograms", lambda: FakePrograms(runs))
    code, out, _ = run(capsys, "doctor", "--offline")
    assert code == 0
    assert out["programs"][-1]["state"] == "too old"
    assert out["local_model"] == "correct"
    assert out["optional"] == [
        (
            "For `transcript --local`, update whisper-ctranslate2 to 0.5.9 or newer: "
            "`uv tool upgrade whisper-ctranslate2`. Without uv, use "
            "`pipx upgrade whisper-ctranslate2`."
        )
    ]
    assert out["problems"] == 0


def _absent_whisper(original):
    def run(argv, timeout):
        if argv[0] == "whisper-ctranslate2":
            return None
        return original(argv, timeout)

    return run


# Failures: the temporary directory is deleted, and nothing goes into the cache.


@pytest.mark.parametrize(
    ("failure", "cause"),
    [
        (
            ProgramRun(1, "", "Traceback\nRuntimeError: no memory\n"),
            "the local transcriber stopped with exit code 1",
        ),
        (
            ProgramRun(-1, timed_out=True),
            "the local transcriber did not finish in the time limit of 746 s",
        ),
    ],
)
def test_a_failed_run_deletes_the_audio_and_keeps_nothing(
    failure, cause, ready, cache_home, capsys
):
    ready.failure = failure
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert out["error"] == f"cannot make the local transcript: {cause}"
    assert out["help"] == [
        "Run `youtube-axi doctor --offline` to examine the local transcriber"
    ]
    assert not ready.folders[0].exists()
    assert not (cache_home / LESSON / LOCAL_FILE).exists()


@pytest.mark.parametrize(
    "output", [b'{"text": "", "segments": "none"}', b"[]", b"not json"]
)
def test_an_output_that_is_not_valid_keeps_nothing(output, ready, cache_home, capsys):
    ready.output = output
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert out["error"] == (
        "cannot make the local transcript: the local transcriber wrote no "
        "transcript that the tool can read"
    )
    assert not (cache_home / LESSON / LOCAL_FILE).exists()


def test_a_run_without_an_output_file_keeps_nothing(ready, cache_home, capsys):
    ready.failure = ProgramRun(0, "no file written")
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert out["error"] == (
        "cannot make the local transcript: the local transcriber wrote no transcript"
    )
    assert not ready.folders[0].exists()
    assert not (cache_home / LESSON / LOCAL_FILE).exists()


def test_a_failed_download_deletes_the_directory(
    monkeypatch, ready, fake, cache_home, capsys
):
    folders = []

    def fail(video_id, format_id, folder):
        folders.append(Path(folder))
        (Path(folder) / "audio.webm.part").write_bytes(b"half")
        raise DownloadError("network failure: the downloader timed out")

    monkeypatch.setattr(fake, "audio", fail)
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert (out["error"], out["help"]) == (NETWORK_MESSAGE, [SANDBOX_HINT, DOCTOR_HINT])
    assert folders and not folders[0].exists()
    assert ready.calls == []
    assert not (cache_home / LESSON / LOCAL_FILE).exists()


def test_a_video_without_an_audio_format_is_an_error(ready, fake, capsys):
    info = json.loads((FIXTURES / LESSON / "info.json").read_text())
    info["formats"] = [f for f in info["formats"] if f.get("acodec") in (None, "none")]
    fake.infos[LESSON] = info
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 1
    assert out["error"] == "this video has no audio format for a local transcript"
    assert out["help"] == [
        f"Run `youtube-axi video {LESSON}` to see the description and the chapters"
    ]
    assert fake.audio_downloads == 0


def test_a_transcript_without_speech_is_a_definite_state(ready, capsys):
    ready.output = EMPTY
    code, out, _ = run(capsys, "transcript", LESSON, "--local")
    assert code == 0
    assert out["transcript"] == LABEL
    assert out["size"] == "0 chars of speech (the local transcript has no speech)"
    assert out["help"] == [
        f"Run `youtube-axi video {LESSON}` to see the description and the chapters"
    ]


# The hints: the local hint with its cost when the host can make it, and the
# hint to `doctor --offline` when the program or the model is absent.


def test_the_refusal_hints_of_transcript_and_find_name_the_local_flag(
    ready, fake, cache_home, capsys
):
    refusal(cache_home)
    code, out, _ = run(capsys, "transcript", LESSON)
    assert code == 0
    assert out["help"][1] == LOCAL_HINT
    code, out, _ = run(capsys, "find", LESSON, "abort")
    assert code == 0
    assert out["help"][1] == LOCAL_HINT
    assert out["help"][-1].startswith(f"Run `youtube-axi comments {LESSON}`")
    assert fake.caption_requests == 0


def test_a_video_without_captions_gets_the_local_hint(ready, capsys):
    code, out, _ = run(capsys, "transcript", SILENT)
    assert code == 0
    assert out["help"][-1] == (
        f"Run `youtube-axi transcript {SILENT} --local` to make a transcript on "
        "this machine from the audio, with no caption request; it takes "
        "approximately 10 s on the CPU"
    )
    code, out, _ = run(capsys, "find", SILENT, "cat")
    assert out["help"][0].startswith(f"Run `youtube-axi transcript {SILENT} --local`")


def test_without_the_local_transcriber_the_hint_names_doctor(cache_home, capsys):
    refusal(cache_home)
    for args in (("transcript", LESSON), ("find", LESSON, "abort")):
        out = run(capsys, *args)[1]
        assert out["help"][1] == SETUP_HINT
    assert run(capsys, "transcript", SILENT)[1]["help"][-1] == SETUP_HINT
    assert run(capsys, "find", SILENT, "cat")[1]["help"] == [SETUP_HINT]


def test_without_the_model_the_hint_names_doctor_and_the_model(
    monkeypatch, tmp_path, local_programs, capsys
):
    found = transcriber(tmp_path / "empty-hub", local_programs)
    monkeypatch.setattr(cli, "make_transcriber", lambda: found)
    assert run(capsys, "transcript", SILENT)[1]["help"][-1] == MODEL_SETUP_HINT


def test_a_video_without_an_audio_format_gets_no_local_hint(fake, capsys):
    info = json.loads((FIXTURES / SILENT / "info.json").read_text())
    fake.infos[SILENT] = info | {"formats": []}
    out = run(capsys, "transcript", SILENT)[1]
    assert not any("local" in hint for hint in out["help"])


def test_the_cache_counts_and_clears_the_local_transcript(ready, cache_home, capsys):
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    size = sum(path.stat().st_size for path in (cache_home / LESSON).iterdir())
    assert run(capsys, "cache")[1]["bytes"] == size
    assert run(capsys, "cache", "clear")[1]["bytes"] == size
    assert not (cache_home / LESSON).exists()


# A local transcript without sentence punctuation, in the shape of the live
# run of 2026-11-13 (segments of 4 to 5 s): the ranges, the chapters, the
# hits and the moments start at the segment that contains their time.


@pytest.fixture
def plain(ready, capsys):
    ready.output = (FIXTURES / LESSON / "local-transcript-plain.json").read_bytes()
    assert run(capsys, "transcript", LESSON, "--local")[0] == 0
    return ready


def test_a_range_starts_at_the_segment_that_contains_from(plain, capsys):
    args = ("--from", "0:20", "--to", "0:50", "--timestamps")
    code, out, _ = run(capsys, "transcript", LESSON, "--local", *args)
    assert code == 0
    assert out["shown"] == "0:20-0:50"
    assert out["text"][0].startswith(
        "0:18 sticky preferment moments arrive when the jar looks sleepy and flat"
    )
    assert not any("nia brooks" in text for text in out["text"])
    assert out["text"][-1].split()[0] == "0:36"
    assert "0:50" in out["help"][0]


def test_the_chapters_start_at_the_segment_that_contains_their_start(plain, capsys):
    code, out, _ = run(capsys, "transcript", LESSON, "--chapter", "2", "--timestamps")
    assert code == 0
    assert out["shown"] == "chapter 2, 0:36-1:45, Feeding the culture"
    assert out["text"][0].startswith(
        "0:36 the jar of starter smells mild so we feed it with flour and cool water"
    )
    code, out, _ = run(capsys, "transcript", LESSON, "--chapter", "1")
    assert any("high stakes" in text for text in out["text"])


def test_a_hit_has_the_time_of_its_segment_and_a_short_text(plain, capsys):
    code, out, _ = run(capsys, "find", LESSON, "decades")
    assert code == 0
    (hit,) = out["hits"]
    assert (hit["time"], hit["chapter"]) == ("0:14", 1)
    assert "decades" in hit["text"]
    assert len(hit["text"]) <= len("decades") + 120


def test_a_moment_has_the_text_of_the_segment_that_contains_it(plain, capsys):
    code, out, _ = run(capsys, "frames", LESSON, "--at", "0:20", "--full-size")
    assert code == 0
    assert out["moments"][0]["text"].startswith(
        "sticky preferment moments arrive when the jar looks sleepy and flat"
    )
