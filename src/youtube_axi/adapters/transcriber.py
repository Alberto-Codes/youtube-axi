"""The ``Transcriber`` port with ``ffmpeg`` and ``whisper-ctranslate2`` on PATH.

Both programs run through the ``Programs`` port. ``ffmpeg`` writes one mono
16 kHz WAV file from the audio. Then ``whisper-ctranslate2`` reads it on the
CPU with ``int8`` and the voice activity filter, and writes ``audio.json``.
The audio, the
WAV file and the output are in a temporary directory from ``workspace``,
which is deleted at its end, also after a failure; the caller keeps only the
segments. ``--local_files_only True`` stops the program before a model
download, and ``absent`` looks for the model files in the Hugging Face cache
(``model_cache``) without a run and without the network. An error never
names a program.
"""

import contextlib
import shutil
import tempfile
from collections.abc import Callable, Generator
from pathlib import Path

from youtube_axi.domain.local import MODEL, MODEL_REPOSITORY
from youtube_axi.ports import ProgramRun, Programs, TranscribeError

CUTTER = "ffmpeg"
PROGRAM = "whisper-ctranslate2"
WAV = "audio.wav"
WAV_TIMEOUT = 600
MODEL_FILE = "model.bin"


def model_cache(environ: dict[str, str], home: Path) -> Path:
    """Find the Hugging Face cache, where the program keeps its models.

    The order is the order of the Hugging Face library: ``HF_HUB_CACHE``,
    then ``HF_HOME/hub``, then ``$XDG_CACHE_HOME/huggingface/hub``, then
    ``~/.cache/huggingface/hub``.

    Args:
        environ: The environment variables.
        home: The home directory.

    Returns:
        The directory of the cached models.
    """
    if environ.get("HF_HUB_CACHE"):
        return Path(environ["HF_HUB_CACHE"]).expanduser()
    if environ.get("HF_HOME"):
        return Path(environ["HF_HOME"]).expanduser() / "hub"
    base = environ.get("XDG_CACHE_HOME", "")
    root = Path(base) if base and Path(base).is_absolute() else home / ".cache"
    return root / "huggingface" / "hub"


def model_present(hub: Path) -> bool:
    """Tell whether the files of ``MODEL`` are in the Hugging Face cache.

    Args:
        hub: The Hugging Face cache.

    Returns:
        True when a snapshot of ``MODEL_REPOSITORY`` has ``model.bin``.
    """
    folder = hub / f"models--{MODEL_REPOSITORY.replace('/', '--')}" / "snapshots"
    try:
        return any((snapshot / MODEL_FILE).is_file() for snapshot in folder.iterdir())
    except OSError:
        return False


def wav_argv(audio: str, target: str) -> list[str]:
    """Write the command line that changes the audio to a mono 16 kHz WAV file.

    Args:
        audio: The path of the audio file.
        target: The path of the WAV file.

    Returns:
        The argv of ``ffmpeg``.
    """
    return [
        *(CUTTER, "-nostdin", "-hide_banner", "-v", "error", "-i", audio),
        *("-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-y", target),
    ]


def program_argv(wav: str, folder: str) -> list[str]:
    """Write the command line of the local transcriber.

    Args:
        wav: The path of the WAV file.
        folder: The directory for the JSON output.

    Returns:
        The argv of ``whisper-ctranslate2``; it never downloads a model.
    """
    return [
        *(PROGRAM, wav, "--model", MODEL, "--device", "cpu"),
        *("--compute_type", "int8", "--vad_filter", "True"),
        *("--output_format", "json", "--output_dir", folder),
        *("--local_files_only", "True"),
    ]


class LocalTranscriber:
    """The ``Transcriber`` port on this host.

    Attributes:
        programs (Programs): The port that runs the programs.
        hub (Path): The Hugging Face cache.
        locate (Callable[[str], str | None]): Finds a program on ``PATH``.
    """

    def __init__(
        self,
        programs: Programs,
        hub: Path,
        locate: Callable[[str], str | None] = shutil.which,
    ) -> None:
        """Keep the program runner, the model cache and the program finder.

        Args:
            programs: The port that runs the programs.
            hub: The Hugging Face cache.
            locate: Finds a program on ``PATH``, for example ``shutil.which``.
        """
        self.programs = programs
        self.hub = hub
        self.locate = locate

    def absent(self) -> str | None:
        """Tell which part of the local transcriber is absent. No run occurs.

        Returns:
            ``program``, ``model``, or None when both are present.
        """
        if self.locate(PROGRAM) is None:
            return "program"
        return None if self.has_model() else "model"

    def has_model(self) -> bool:
        """Tell whether the model files are in the Hugging Face cache.

        Returns:
            True when a snapshot of the model has its model file.
        """
        return model_present(self.hub)

    @contextlib.contextmanager
    def workspace(self) -> Generator[str]:
        """Make a temporary directory, and delete it with its files at the end.

        Yields:
            The path of the directory.
        """
        with tempfile.TemporaryDirectory(prefix="youtube-axi-local-") as folder:
            yield folder

    def _run(self, argv: list[str], timeout: float, name: str) -> ProgramRun:
        """Run one program, and fail when it is absent, fails or times out.

        Args:
            argv: The program and its arguments.
            timeout: The time limit in seconds.
            name: The name of the program in an error.

        Returns:
            The run, with exit code 0.

        Raises:
            TranscribeError: The program is absent, timed out or failed.
        """
        run = self.programs.run(argv, timeout)
        if run is None:
            raise TranscribeError(f"the {name} is absent")
        if run.timed_out:
            raise TranscribeError(
                f"the {name} did not finish in the time limit of {timeout:g} s"
            )
        if run.code != 0:
            raise TranscribeError(f"the {name} stopped with exit code {run.code}")
        return run

    def transcribe(self, audio: str, folder: str, timeout: float) -> bytes:
        """Change the audio to a WAV file, and run the local transcriber.

        Args:
            audio: The path of the audio file.
            folder: The temporary directory for the WAV file and the output.
            timeout: The time limit of the transcription, in seconds.

        Returns:
            The JSON output of the program.

        Raises:
            TranscribeError: A program is absent, failed or timed out, or the
                program wrote no output.
        """
        wav = str(Path(folder) / WAV)
        self._run(wav_argv(audio, wav), WAV_TIMEOUT, "frame cutter")
        self._run(program_argv(wav, folder), timeout, "local transcriber")
        output = Path(folder) / f"{Path(WAV).stem}.json"
        try:
            return output.read_bytes()
        except OSError as exc:
            raise TranscribeError("the local transcriber wrote no transcript") from exc
