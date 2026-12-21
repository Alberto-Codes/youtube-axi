"""The parts of `transcript --local`: the audio format, the cost and the adapters.

The audio formats of `MeasAudio01` are from a live probe: the smallest
format `233-0` is a German dub, and `233-8` has `original` in its note.
No test runs a program or contacts the network.
"""

import json
from pathlib import Path

import pytest
from fake_downloader import FIXTURES
from fake_transcriber import FakeLocalPrograms, model_files, transcriber

from youtube_axi.adapters import downloader
from youtube_axi.adapters.transcriber import model_cache, model_present
from youtube_axi.domain.local import (
    AudioFormat,
    LocalRecord,
    Segment,
    approximately,
    audio_format,
    local_fields,
    local_from,
    spoken_language,
    time_limit,
)
from youtube_axi.ports import DownloadError, ProgramRun, TranscribeError


def audio(format_id, note, size=None, **extra):
    return {
        "format_id": format_id,
        "format_note": note,
        "vcodec": "none",
        "acodec": "mp4a.40.2",
        "filesize": size,
        **extra,
    }


FORMATS = [
    audio("233-0", "German (dubbed), low", tbr=48.1),
    audio("233-8", "English original (default), low", tbr=49.3),
    audio("234-8", "English original (default), high", tbr=129.0),
    {"format_id": "sb0", "vcodec": "none", "acodec": "none"},
    {"format_id": "160", "vcodec": "avc1", "acodec": "none", "filesize": 10},
]
DUBBED = {"duration": 935, "formats": FORMATS}


def test_the_original_audio_comes_before_a_smaller_dub():
    assert audio_format(DUBBED) == AudioFormat("233-8", True)


def test_the_recorded_video_selects_its_smallest_original_format():
    info = json.loads((FIXTURES / "Chapters001" / "info.json").read_text())
    assert audio_format(info) == AudioFormat("251-4", True)


def test_without_an_original_note_the_smallest_audio_format_is_selected():
    info = {
        "formats": [audio("140", "medium", 3000), audio("249", "low", 1000)],
    }
    assert audio_format(info) == AudioFormat("249", False)
    assert audio_format({"formats": [audio("x", "low"), audio("y", "low", 9)]}) == (
        AudioFormat("y", False)
    )


def test_a_video_without_an_audio_format_has_none():
    assert audio_format({"formats": FORMATS[3:]}) is None
    assert audio_format({}) is None


@pytest.mark.parametrize(
    ("duration", "cost", "limit"),
    [
        (935, "approximately 3 to 6 min on the CPU", 978),
        (682, "approximately 2 to 4 min on the CPU", 746),
        (300, "approximately 60 s to 2 min on the CPU", 395),
        (5, "approximately 10 s on the CPU", 125),
        (None, "approximately 11 to 22 min on the CPU", 3420),
    ],
)
def test_the_cost_and_the_time_limit_follow_the_duration(duration, cost, limit):
    assert approximately(duration) == cost
    assert time_limit(duration) == limit


def test_the_language_comes_from_the_program_then_the_video():
    assert spoken_language({"language": "de"}, {"language": "en-US"}) == "de"
    assert spoken_language({}, {"language": "en-US"}) == "en"
    assert spoken_language({"language": " "}, {}) == "und"


def test_the_cache_record_reads_back_and_rejects_a_damaged_file():
    record = LocalRecord(
        "large-v3-turbo", "en", 1.0, "251-4", 9, 0.5, 2.0, (Segment(0, 1, "Hi."),)
    )
    fields = local_fields(record)
    assert local_from(fields) == record
    assert local_from({**fields, "model": ""}) is None
    assert local_from({**fields, "made_at": "today"}) is None
    assert local_from({**fields, "segments": None}) is None
    kept = local_from({**fields, "segments": [{"start": 0, "end": 1, "text": " "}]})
    assert kept is not None
    assert kept.segments == ()


# The adapters: the Hugging Face cache, the model files and the audio download.


@pytest.mark.parametrize(
    ("environ", "found"),
    [
        ({"HF_HUB_CACHE": "/models/hub"}, "/models/hub"),
        ({"HF_HOME": "/hf", "HF_HUB_CACHE": ""}, "/hf/hub"),
        ({"XDG_CACHE_HOME": "/xdg"}, "/xdg/huggingface/hub"),
        ({"XDG_CACHE_HOME": "relative"}, "/home/u/.cache/huggingface/hub"),
        ({}, "/home/u/.cache/huggingface/hub"),
    ],
)
def test_the_model_cache_follows_the_hugging_face_variables(environ, found):
    assert model_cache(environ, Path("/home/u")) == Path(found)


def test_the_model_is_present_only_with_its_model_file(tmp_path):
    assert not model_present(tmp_path / "absent")
    hub = model_files(tmp_path / "hub")
    assert model_present(hub)
    next(hub.rglob("model.bin")).unlink()
    assert not model_present(hub)


def test_the_transcriber_names_the_absent_part(tmp_path):
    programs = FakeLocalPrograms()
    assert transcriber(tmp_path, programs, program=False).absent() == "program"
    assert transcriber(tmp_path, programs).absent() == "model"
    assert transcriber(model_files(tmp_path / "hub"), programs).absent() is None


class NoCutter(FakeLocalPrograms):
    """The frame cutter is absent; the local transcriber never runs."""

    def run(self, argv, timeout):
        self.calls.append(tuple(argv))


def test_an_absent_frame_cutter_stops_the_run(tmp_path):
    programs = NoCutter()
    local = transcriber(model_files(tmp_path / "hub"), programs)
    with local.workspace() as folder, pytest.raises(TranscribeError) as caught:
        local.transcribe(str(Path(folder) / "audio.webm"), folder, 60)
    assert caught.value.text == "the frame cutter is absent"
    assert len(programs.calls) == 1


class Programs:
    """A ``Programs`` port with one result; a run can write the audio file."""

    def __init__(self, result, write=True):
        """Keep the result, and whether the run writes the file it prints."""
        self.result = result
        self.write = write
        self.calls = []

    def run(self, argv, timeout):
        self.calls.append((list(argv), timeout))
        if self.write and self.result.code == 0:
            Path(self.result.stdout.strip()).write_bytes(b"12345")
        return self.result


def test_the_audio_download_is_one_run_of_the_downloader(tmp_path):
    path = tmp_path / "audio.webm"
    programs = Programs(ProgramRun(0, f"{path}\n"))
    found = downloader.YtDlp(programs).audio("Chapters001", "251-4", str(tmp_path))
    assert found == (str(path), 5)
    ((argv, timeout),) = programs.calls
    assert argv == [
        "yt-dlp",
        *("--ignore-config", "--no-progress", "--no-playlist", "--no-part"),
        *("--no-simulate", "--print", "after_move:filepath"),
        *("-f", "251-4", "-o", f"{tmp_path}/audio.%(ext)s", "--", "Chapters001"),
    ]
    assert timeout == downloader.AUDIO_TIMEOUT


@pytest.mark.parametrize(
    ("result", "text"),
    [
        (None, "downloader not found"),
        (ProgramRun(-1, timed_out=True), "network failure: the downloader timed out"),
        (
            ProgramRun(1, "", "ERROR: [youtube] x: Private video\n"),
            "ERROR: [youtube] x: Private video",
        ),
        (ProgramRun(0, ""), downloader.NO_AUDIO_FILE),
    ],
)
def test_a_failed_audio_download_gives_the_cause(tmp_path, result, text):
    programs = Programs(result, write=False) if result else None

    class Absent:
        def run(self, argv, timeout):
            return None

    with pytest.raises(DownloadError) as caught:
        downloader.YtDlp(programs or Absent()).audio("x", "251", str(tmp_path))
    assert caught.value.text == text
