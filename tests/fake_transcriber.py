"""Test-only programs for the local transcriber: a fake frame cutter and program.

``FakeLocalPrograms`` is the ``Programs`` port for the real
``LocalTranscriber`` adapter. The frame cutter writes a WAV file, and the
local transcriber writes the recorded shape of its JSON output into
``--output_dir``. The output of ``whisper-ctranslate2`` 0.5.9 on a tone of
4 s, recorded on 2026-11-13 with no network, was
``{"text": "", "segments": [], "language": "en"}``; each segment of
``tests/fixtures/<video id>/local-transcript.json`` has the fields of a
``faster-whisper`` segment. No test runs a program or downloads a model.
"""

from pathlib import Path

from fake_downloader import AUDIO, FIXTURES

from youtube_axi.adapters.transcriber import LocalTranscriber
from youtube_axi.domain.local import MODEL_REPOSITORY
from youtube_axi.ports import ProgramRun

WAV = b"RIFF fake mono 16 kHz WAV"
EMPTY = b'{"text": "", "segments": [], "language": "en"}'


class FakeLocalPrograms:
    """The ``Programs`` port for the frame cutter and the local transcriber.

    Attributes:
        calls (list[tuple[str, ...]]): Each command line.
        timeouts (list[float]): The time limit of each run.
        output (bytes | None): The JSON that the program writes; None reads
            the fixture of the video in ``video_id``.
        video_id (str): The fixture of the output.
        failure (ProgramRun | None): The result of the local transcriber
            instead of a run that operates.
        folders (list[Path]): The temporary directory of each run.
    """

    def __init__(self, video_id: str = "Chapters001") -> None:
        """Start with no calls, and the recorded output of the video."""
        self.calls: list[tuple[str, ...]] = []
        self.timeouts: list[float] = []
        self.output: bytes | None = None
        self.video_id = video_id
        self.failure: ProgramRun | None = None
        self.folders: list[Path] = []

    def run(self, argv, timeout):
        self.calls.append(tuple(argv))
        self.timeouts.append(timeout)
        if argv[0] == "ffmpeg":
            source = Path(argv[argv.index("-i") + 1])
            assert source.read_bytes() == AUDIO
            Path(argv[-1]).write_bytes(WAV)
            return ProgramRun(0)
        assert argv[0] == "whisper-ctranslate2", argv
        assert Path(argv[1]).read_bytes() == WAV
        folder = Path(argv[argv.index("--output_dir") + 1])
        self.folders.append(folder)
        if self.failure is not None:
            return self.failure
        recorded = FIXTURES / self.video_id / "local-transcript.json"
        data = self.output if self.output is not None else recorded.read_bytes()
        (folder / f"{Path(argv[1]).stem}.json").write_bytes(data)
        return ProgramRun(0, "Transcription results written\n")


def model_files(hub: Path) -> Path:
    """Put the model files of ``MODEL_REPOSITORY`` into a Hugging Face cache."""
    name = f"models--{MODEL_REPOSITORY.replace('/', '--')}"
    snapshot = hub / name / "snapshots" / "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
    snapshot.mkdir(parents=True)
    (snapshot / "model.bin").write_bytes(b"weights")
    return hub


def transcriber(
    hub: Path, programs: FakeLocalPrograms, program: bool = True
) -> LocalTranscriber:
    """Give the real adapter on the fake programs, the program on PATH or not."""
    found = {"whisper-ctranslate2": "/usr/bin/whisper-ctranslate2"} if program else {}
    return LocalTranscriber(programs, hub, found.get)


THEN = (
    "; then `transcript --local` makes a transcript on this machine from the "
    "audio, with no caption request"
)
# The hint of `transcript` and `find` when the host has no local transcriber,
# which is the default of the tests, and when it has no model.
SETUP_HINT = (
    "Run `youtube-axi doctor --offline` to see the command that installs the "
    "local transcriber" + THEN
)
MODEL_SETUP_HINT = (
    "Run `youtube-axi doctor --offline` to see the command that gets the model "
    "(approximately 1.6 GB)" + THEN
)
