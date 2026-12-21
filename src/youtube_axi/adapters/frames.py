"""The ``FrameCutter`` port with ``ffmpeg``, run through the ``Programs`` port.

The fragment images go to a temporary directory. One run crops each tile,
writes its time on it and puts the tiles in a grid in one JPEG file. When the
run with labels fails, for example without the ``drawtext`` filter or a font,
one run without labels follows. An empty output file is a failure
(``_made``), so that no empty image goes into the cache. On Windows, the
label filter gets a font file (``label_font``).

For ``--by scenes``, one run scales each fragment to a small grey copy and
writes it as raw pixels, one byte for each pixel.

A full-size frame is one run with an input seek on the stream URL. The run
reads only the part of the stream that the frame needs. Its verbose log
gives the bytes read on the ``Statistics`` line of the input, and an HTTP
error becomes ``StreamRefused``. The URL and the log never go into an
error, because the URL contains the IP address of the host.
"""

import re
import tempfile
from collections.abc import Sequence
from pathlib import Path

from youtube_axi.application.label_font import label_font
from youtube_axi.domain.frames import Tile
from youtube_axi.ports import (
    CutError,
    CutFrame,
    CutImage,
    ProgramRun,
    Programs,
    StreamRefused,
)

PROGRAM = "ffmpeg"
TIMEOUT = 60
QUALITY = "3"  # The JPEG scale of the encoder: 2 is best, 31 is worst.
PADDING = 2
LABEL = (
    "drawtext=" + label_font() + "text='{text}':fontsize={size}:fontcolor=white:"
    "box=1:boxcolor=black@0.6:boxborderw=2:x=3:y=h-th-3"
)
STREAM_TIMEOUT = 90
BYTES_READ = re.compile(r"Statistics: (\d+) bytes read")
REFUSED = re.compile(r"HTTP error \d{3}|Server returned \d{3}|\b4\d\d Forbidden")


def _graph(tiles: Sequence[Tile], columns: int, labels: bool) -> str:
    """Write the filter graph: crop and label each tile, then tile the grid.

    The crop is exact, so that a frame of odd width, for example 101
    pixels, keeps its full width.

    Args:
        tiles: The frames in order; input ``n`` is the image of tile ``n``.
        columns: The frames in one row of the grid.
        labels: Whether to write the time on each frame.

    Returns:
        The ``-filter_complex`` value, with the output ``[out]``.
    """
    parts = []
    for n, tile in enumerate(tiles):
        crop = f"crop={tile.width}:{tile.height}:{tile.x}:{tile.y}:exact=1"
        chain = f"[{n}:v]{crop}"
        if labels:
            text = tile.label.replace(":", r"\:")
            chain += "," + LABEL.format(
                text=text, size=min(max(tile.height // 6, 10), 20)
            )
        parts.append(f"{chain}[t{n}]")
    rows = -(-len(tiles) // columns)
    inputs = "".join(f"[t{n}]" for n in range(len(tiles)))
    parts.append(
        f"{inputs}concat=n={len(tiles)}:v=1:a=0,"
        f"tile={columns}x{rows}:padding={PADDING}[out]"
    )
    return ";".join(parts)


def _made(run: ProgramRun, target: Path) -> bool:
    """Tell whether a run made its image file, with one byte or more.

    Args:
        run: The completed run.
        target: The output file.

    Returns:
        True when the run succeeded and the file is not empty.
    """
    return (
        run.code == 0
        and not run.timed_out
        and target.exists()
        and target.stat().st_size > 0
    )


class FfmpegCutter:
    """The ``FrameCutter`` port on this host: sheets, grey copies, full frames.

    Attributes:
        programs (Programs): The port that runs the program.
    """

    def __init__(self, programs: Programs) -> None:
        """Keep the port that runs the program.

        Args:
            programs: The external programs.
        """
        self.programs = programs

    def sheet(
        self, images: Sequence[bytes], tiles: Sequence[Tile], columns: int
    ) -> CutImage:
        """Cut each tile, write its label on it, and put the tiles in a grid.

        Args:
            images: The fragment images, for example WebP files.
            tiles: The frames in order; ``Tile.image`` is an index of
                ``images``.
            columns: The frames in one row of the grid.

        Returns:
            The JPEG image, with labels when the run with labels succeeds.

        Raises:
            CutError: The program is absent, or no run made an image that is
                not empty.
        """
        with tempfile.TemporaryDirectory(prefix="youtube-axi-") as folder:
            paths = []
            for n, image in enumerate(images):
                path = Path(folder) / f"fragment-{n}.webp"
                path.write_bytes(image)
                paths.append(str(path))
            target = Path(folder) / "sheet.jpg"
            argv = [PROGRAM, "-nostdin", "-hide_banner", "-v", "error"]
            for tile in tiles:
                argv += ["-i", paths[tile.image]]
            for labels in (True, False):
                target.unlink(missing_ok=True)
                graph = _graph(tiles, columns, labels)
                run = self.programs.run(
                    [
                        *argv,
                        "-filter_complex",
                        graph,
                        "-map",
                        "[out]",
                        "-frames:v",
                        "1",
                        "-q:v",
                        QUALITY,
                        "-y",
                        str(target),
                    ],
                    TIMEOUT,
                )
                if run is None:
                    raise CutError("the frame cutter is absent")
                if _made(run, target):
                    return CutImage(target.read_bytes(), labels)
        raise CutError("the frame cutter did not make the image")

    def grey(
        self, images: Sequence[bytes], sizes: Sequence[tuple[int, int]]
    ) -> list[bytes]:
        """Scale each image to its size in grey, in one run with one output each.

        Args:
            images: The fragment images, for example WebP files.
            sizes: (width, height) of the copy of each image.

        Returns:
            One copy for each image: one byte for each pixel, row after row.

        Raises:
            CutError: The program is absent, or the run did not make each
                copy with its size.
        """
        with tempfile.TemporaryDirectory(prefix="youtube-axi-") as folder:
            argv = [PROGRAM, "-nostdin", "-hide_banner", "-v", "error"]
            graph, outputs = [], []
            for n, (image, (width, height)) in enumerate(
                zip(images, sizes, strict=True)
            ):
                path = Path(folder) / f"fragment-{n}.webp"
                path.write_bytes(image)
                argv += ["-i", str(path)]
                graph.append(
                    f"[{n}:v]scale={width}:{height}:flags=area,format=gray[g{n}]"
                )
                target = Path(folder) / f"grey-{n}.raw"
                outputs += [
                    *("-map", f"[g{n}]", "-frames:v", "1"),
                    *("-f", "rawvideo", "-y", str(target)),
                ]
            run = self.programs.run(
                [*argv, "-filter_complex", ";".join(graph), *outputs], TIMEOUT
            )
            if run is None:
                raise CutError("the frame cutter is absent")
            copies = []
            for n, (width, height) in enumerate(sizes):
                target = Path(folder) / f"grey-{n}.raw"
                data = target.read_bytes() if target.exists() else b""
                if run.code != 0 or run.timed_out or len(data) != width * height:
                    raise CutError("the frame cutter did not make the image")
                copies.append(data)
            return copies

    def frame(self, url: str, seconds: int) -> CutFrame:
        """Cut the frame at one exact time with an input seek on the stream.

        Args:
            url: The stream URL. It never goes into an error.
            seconds: The video time.

        Returns:
            The JPEG frame and the sum of the ``bytes read`` statistics.

        Raises:
            StreamRefused: The stream gave an HTTP error.
            CutError: The program is absent, or the run did not make an
                image that is not empty.
        """
        with tempfile.TemporaryDirectory(prefix="youtube-axi-") as folder:
            target = Path(folder) / "frame.jpg"
            run = self.programs.run(
                [
                    *(PROGRAM, "-nostdin", "-hide_banner", "-v", "verbose"),
                    *("-ss", str(seconds), "-i", url),
                    *("-frames:v", "1", "-q:v", QUALITY, "-update", "1"),
                    *("-y", str(target)),
                ],
                STREAM_TIMEOUT,
            )
            if run is None:
                raise CutError("the frame cutter is absent")
            if _made(run, target):
                read = sum(int(n) for n in BYTES_READ.findall(run.stderr))
                return CutFrame(target.read_bytes(), read)
            if REFUSED.search(run.stderr):
                raise StreamRefused("the stream refused the request")
        raise CutError("the frame cutter did not make the image")
