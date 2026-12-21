"""The use case of ``doctor``: examine the programs, the reachability and the cache.

It also gives the caption state from the record of caption requests, and
sends no caption request. Nothing is installed or updated. Each problem gets
one action, and programs with the same install command share one action.
``offline`` omits the request to YouTube. The reachability probe uses the
public video ``YE7VzlLtp-4``. The frame cutter also writes one time label,
to test its text filter and its font (on Windows, the font file of
``label_font``), and lists its protocols and decoders,
to test HTTPS input and the VP9 decoder of ``frames --full-size``. The local
transcriber and its model are optional: their row and ``model`` show, and an
absent part gets an ``optional`` action that does not count as a problem.
The model check reads only the file system. The minimum version of the local
transcriber is the oldest version that was tested.
"""

import dataclasses
import json
import re

from youtube_axi.application.captions import caption_record
from youtube_axi.application.label_font import label_font
from youtube_axi.domain.caption_record import doctor_state
from youtube_axi.domain.doctor import ProgramCheck, check_program
from youtube_axi.domain.local import MODEL, MODEL_REPOSITORY, MODEL_SIZE
from youtube_axi.ports import Cache, ProgramRun, Programs, RequestRecord, Transcriber

PROBE_VIDEO = "YE7VzlLtp-4"
METADATA = ("yt-dlp", "--ignore-config", "--no-progress", "-J", "--skip-download")
VERSION_TIMEOUT = 20
DENO_MINIMUM = "2.3.0"
PROBE_TIMEOUT = 60
REFUSALS = ("sign in", "rate-limited", "try again later")
WITHOUT_BREW = "Without Homebrew"
INSTALL = {
    "yt-dlp": (
        "brew install yt-dlp",
        f'{WITHOUT_BREW}: `uv tool install --upgrade "yt-dlp[default]"`.',
    ),
    "yt-dlp-ejs": (
        "brew install yt-dlp",
        f'{WITHOUT_BREW}: `uv tool install --upgrade "yt-dlp[default]"`.',
    ),
    "deno": (
        "brew install deno",
        f"{WITHOUT_BREW}: `curl -fsSL https://deno.land/install.sh | sh`.",
    ),
    "ffmpeg": (
        "brew install ffmpeg",
        f"{WITHOUT_BREW}, use the package manager of the operating system.",
    ),
}
NETWORK_ACTIONS = {
    "network failure": (
        "Examine the network connection of this host. A sandbox without "
        "network access is a possible cause. Permit network access for "
        "youtube-axi."
    ),
    "bot check": (
        "YouTube demands sign-in from this host, or limits its requests, and "
        "gives no end time. Wait, or use a different network."
    ),
}
LABEL_PROBE = (
    "ffmpeg",
    "-nostdin",
    "-hide_banner",
    "-v",
    "error",
    "-f",
    "lavfi",
    "-i",
    "color=c=black:s=64x32:d=1",
    "-vf",
    "drawtext=" + label_font() + "text='0\\:05':fontsize=12",
    "-frames:v",
    "1",
    "-f",
    "null",
    "-",
)
LABEL_ACTION = (
    "Install an ffmpeg with the drawtext filter and a font: `brew install "
    "ffmpeg`. Without Homebrew, install a font and an ffmpeg build with "
    "libfreetype and fontconfig."
)
STREAM_PROBES = (
    ("ffmpeg", "-hide_banner", "-protocols"),
    ("ffmpeg", "-hide_banner", "-decoders"),
)
VP9_DECODER = re.compile(r"^\s*V\S*\s+vp9\s", re.MULTILINE)
STREAM_ACTION = (
    "Install an ffmpeg with HTTPS input and the VP9 decoder: `brew install "
    "ffmpeg`. Without Homebrew, install an ffmpeg build with TLS support."
)
UNREAD_RECORD = "not checked (cannot read the record of caption requests)"
# whisper-ctranslate2 0.5.9 made the measured local transcript.
LOCAL_MINIMUM = "0.5.9"
LOCAL_FOR = "For `transcript --local`"
LOCAL_INSTALL = (
    f"{LOCAL_FOR}, install whisper-ctranslate2 {LOCAL_MINIMUM} or newer: "
    "`uv tool install whisper-ctranslate2`. Without uv, use "
    "`pipx install whisper-ctranslate2`."
)
LOCAL_UPDATE = (
    f"{LOCAL_FOR}, update whisper-ctranslate2 to {LOCAL_MINIMUM} or newer: "
    "`uv tool upgrade whisper-ctranslate2`. Without uv, use "
    "`pipx upgrade whisper-ctranslate2`."
)
MODEL_ACTION = (
    f"{LOCAL_FOR}, get the model {MODEL} ({MODEL_SIZE}) one time: "
    f"`uvx --from huggingface_hub hf download {MODEL_REPOSITORY}`."
)
CACHE_ACTION = (
    "Permit writes to the cache directory, or set "
    "`XDG_CACHE_HOME=<writable directory>` for each command."
)


@dataclasses.dataclass(frozen=True)
class Diagnosis:
    """The result of ``doctor``.

    Attributes:
        programs (tuple[ProgramCheck, ...]): One row for each program, in a
            fixed order: downloader, component, runtime, frame cutter.
        reachability (str): ``correct``, ``network failure``, ``bot check`` or
            ``not checked`` (also for ``offline``).
        captions (str): The caption state of the record of caption
            requests, from ``doctor_state``; no caption request occurs.
        labels (str): ``correct``, ``absent`` or ``not checked``: whether
            the frame cutter can write a time label with a font.
        stream (str): ``correct``, ``absent`` or ``not checked``: whether
            the frame cutter reads HTTPS input and decodes VP9.
        cache (str): The cache directory.
        cache_writable (bool): Whether the cache directory accepts a new file.
        actions (tuple[str, ...]): One action for each problem.
        model (str): ``correct`` or ``absent``: whether the model of the
            local transcriber is in the model cache.
        optional (tuple[str, ...]): One action for each absent part of the
            local transcriber; not a problem.
    """

    programs: tuple[ProgramCheck, ...]
    reachability: str
    captions: str
    labels: str
    stream: str
    cache: str
    cache_writable: bool
    actions: tuple[str, ...]
    model: str = "correct"
    optional: tuple[str, ...] = ()

    @property
    def problems(self) -> int:
        """The number of problems.

        Returns:
            The number of actions.
        """
        return len(self.actions)


def _output(run: ProgramRun | None) -> str | None:
    # The text that carries the version, or None for an absent program.
    if run is None:
        return None
    return "" if run.timed_out or run.code != 0 else run.stdout


def _component(programs: Programs, downloader: ProgramRun | None) -> str | None:
    # yt-dlp -v lists yt_dlp_ejs-<version> on its "Optional libraries" line.
    if downloader is None:
        return None
    run = programs.run(("yt-dlp", "--ignore-config", "-v"), VERSION_TIMEOUT)
    text = "" if run is None else run.stdout + run.stderr
    for line in text.splitlines():
        if "Optional libraries" in line:
            for item in line.split(","):
                name, _, version = item.strip().rpartition("-")
                if name.endswith("yt_dlp_ejs"):
                    return version
    return None


def _runtime(programs: Programs) -> ProgramCheck:
    # The downloader enables only deno by default; node is reported, not used.
    purpose = "JavaScript runtime"
    deno = programs.run(("deno", "--version"), VERSION_TIMEOUT)
    if deno is not None:
        return check_program("deno", purpose, DENO_MINIMUM, _output(deno))
    node = programs.run(("node", "--version"), VERSION_TIMEOUT)
    if node is None:
        return check_program("deno", purpose, DENO_MINIMUM, None)
    check = check_program("node", purpose, "22.0.0", _output(node))
    if check.state == "correct":
        return dataclasses.replace(check, state="not enabled")
    return check


def _reachability(programs: Programs, downloader: ProgramRun | None) -> str:
    """Request the metadata of one fixed public video.

    Args:
        programs: The external programs.
        downloader: The result of the version run of the downloader.

    Returns:
        ``correct``, ``network failure``, ``bot check`` or ``not checked``.
    """
    if downloader is None:
        return "not checked"
    run = programs.run((*METADATA, "--", PROBE_VIDEO), PROBE_TIMEOUT)
    if run is None:
        return "not checked"
    if run.timed_out:
        return "network failure"
    if run.code == 0:
        try:
            metadata = json.loads(run.stdout)
        except ValueError:
            metadata = None
        if isinstance(metadata, dict) and metadata.get("id") == PROBE_VIDEO:
            return "correct"
    if any(text in run.stderr.lower() for text in REFUSALS):
        return "bot check"
    return "network failure"


def _action(check: ProgramCheck) -> tuple[str, str]:
    """Give the install command and the action for one program problem.

    The action gives the minimum version, because the table does not.

    Args:
        check: The examination of a program with a problem.

    Returns:
        The Homebrew command, and the action text. The remedy for ``node``
        is ``deno``, because the downloader enables only ``deno``.
    """
    if check.program == "node":
        program, minimum = "deno", DENO_MINIMUM
        target = f"Install deno {minimum}"
    else:
        program, minimum = check.program, check.minimum
        target = (
            f"Update {program} to {minimum}"
            if check.state == "too old"
            else f"Install {program} {minimum}"
        )
    brew, alternative = INSTALL[program]
    return brew, f"{target} or newer: `{brew}`. {alternative}"


def _program_actions(checks: tuple[ProgramCheck, ...]) -> list[str]:
    """Give one action for each install command that a problem needs.

    An absent ``yt-dlp`` also makes ``yt-dlp-ejs`` absent; both need
    ``brew install yt-dlp``, so only the first action shows.

    Args:
        checks: The examination of each program, in the fixed order.

    Returns:
        The actions, in the order of the programs.
    """
    actions: dict[str, str] = {}
    for check in checks:
        if check.problem:
            brew, text = _action(check)
            actions.setdefault(brew, text)
    return list(actions.values())


def _ffmpeg(programs: Programs) -> str | None:
    # ffmpeg -version starts with "ffmpeg version 9.0.2 Copyright ...".
    output = _output(programs.run(("ffmpeg", "-version"), VERSION_TIMEOUT))
    return None if output is None else output.partition("Copyright")[0]


def _labels(programs: Programs, cutter: ProgramCheck) -> str:
    """Write one time label on a small image with the frame cutter.

    Args:
        programs: The external programs.
        cutter: The examination of the frame cutter.

    Returns:
        ``correct``, ``absent`` without the text filter or a font, or ``not
        checked`` when the frame cutter is absent.
    """
    if cutter.state == "absent":
        return "not checked"
    run = programs.run(LABEL_PROBE, VERSION_TIMEOUT)
    if run is not None and run.code == 0 and not run.timed_out:
        return "correct"
    return "absent"


def _stream(programs: Programs, cutter: ProgramCheck) -> str:
    """List the protocols and the decoders of the frame cutter.

    Args:
        programs: The external programs.
        cutter: The examination of the frame cutter.

    Returns:
        ``correct`` with the ``https`` input protocol and the ``vp9``
        decoder, ``absent`` without one of them, or ``not checked`` when the
        frame cutter is absent.
    """
    if cutter.state == "absent":
        return "not checked"
    protocols, decoders = (
        _output(programs.run(probe, VERSION_TIMEOUT)) or "" for probe in STREAM_PROBES
    )
    inputs = protocols.partition("Input:")[2].partition("Output:")[0].split()
    if "https" in inputs and VP9_DECODER.search(decoders):
        return "correct"
    return "absent"


def _local(
    programs: Programs, transcriber: Transcriber
) -> tuple[ProgramCheck, str, tuple[str, ...]]:
    """Examine the optional local transcriber and its model. Nothing downloads.

    Args:
        programs: The external programs.
        transcriber: The transcriber port, for the model files.

    Returns:
        The program row, ``correct`` or ``absent`` for the model, and one
        optional action for each part with a problem.
    """
    run = programs.run(("whisper-ctranslate2", "--version"), VERSION_TIMEOUT)
    check = check_program(
        "whisper-ctranslate2",
        "local transcriber (optional)",
        LOCAL_MINIMUM,
        _output(run),
    )
    model = "correct" if transcriber.has_model() else "absent"
    actions = []
    if check.problem:
        actions.append(LOCAL_UPDATE if check.state == "too old" else LOCAL_INSTALL)
    if model == "absent":
        actions.append(MODEL_ACTION)
    return check, model, tuple(actions)


def _captions(record: RequestRecord, now: float) -> tuple[str, str | None]:
    """Read the caption state from the record. No caption request occurs.

    Args:
        record: The file of the record of caption requests.
        now: The current Unix time.

    Returns:
        The state of ``doctor_state`` and its action, or ``UNREAD_RECORD``
        without an action when the file cannot be read.
    """
    try:
        found = caption_record(record)
    except OSError:
        return UNREAD_RECORD, None
    return doctor_state(found, now)


def diagnose(
    programs: Programs,
    cache: Cache,
    record: tuple[RequestRecord, float],
    transcriber: Transcriber,
    offline: bool = False,
) -> Diagnosis:
    """Examine the external programs, make one request to YouTube, test the cache.

    The frame cutter also writes one time label, to test its text filter and
    its font, and lists its protocols and decoders for the stream frames.
    The caption state comes from the record of caption requests, also with
    ``offline``; no caption request occurs. A refusal in its wait is a
    problem. Nothing is installed or updated, and the cache does not move.
    The minimum versions are in this one function, ``DENO_MINIMUM`` and
    ``LOCAL_MINIMUM``. With
    ``offline``, no request goes to YouTube, and the reachability is ``not
    checked``. The optional local transcriber is the last row; its model is
    looked for in the model cache, and an absent part gets an optional
    action, not a problem.

    Args:
        programs: The external programs.
        cache: The cache port.
        record: The file of the record of caption requests, and the current
            Unix time.
        transcriber: The transcriber port, for the model files.
        offline: Omit the request to YouTube.

    Returns:
        The programs, the reachability, the caption state, the labels, the
        stream check, the cache, one action for each problem, the model
        state and the optional actions.
    """
    downloader = programs.run(("yt-dlp", "--version"), VERSION_TIMEOUT)
    checks = (
        check_program("yt-dlp", "downloader", "2026.10.26", _output(downloader)),
        check_program(
            "yt-dlp-ejs",
            "JavaScript component",
            "0.8.0",
            _component(programs, downloader),
        ),
        _runtime(programs),
        check_program("ffmpeg", "frame cutter", "9.0.2", _ffmpeg(programs)),
    )
    reachability = "not checked" if offline else _reachability(programs, downloader)
    labels = _labels(programs, checks[-1])
    stream = _stream(programs, checks[-1])
    actions = _program_actions(checks)
    local, model, optional = _local(programs, transcriber)
    if labels == "absent":
        actions.append(LABEL_ACTION)
    if stream == "absent":
        actions.append(STREAM_ACTION)
    if reachability in NETWORK_ACTIONS:
        actions.append(NETWORK_ACTIONS[reachability])
    captions, wait = _captions(*record)
    if wait:
        actions.append(wait)
    writable = cache.writable()
    if not writable:
        actions.append(CACHE_ACTION)
    return Diagnosis(
        (*checks, local),
        reachability,
        captions,
        labels,
        stream,
        cache.root,
        writable,
        tuple(actions),
        model,
        optional,
    )
