"""The declared interface and the help reference of each command.

Each command adds an entry to ``COMMANDS``. The entry gives the usage, the
description, the flags and 2 or 3 examples. ``skill`` reads this module.
``transcript`` declares ``--retry``, the one way to send a caption request
in the wait after a refusal, and ``--local``, the one way to make a
transcript on this machine from the audio; its row gives the cost range.
A flag whose row has a placeholder, for example ``--limit <n>``, takes a
value. A flag can occur only once, except a flag in ``repeating``: ``--at``
of ``frames``. ``frames`` declares its two switches ``--sheet`` and
``--no-sheet``; its view rejects both together, and rejects
``--at`` together with ``--by``. Its switch ``--full-size`` cuts the frames
from the video stream. Its first example has no ``--by``: the default
method ``auto`` picks the signal. ``setup hooks`` declares ``--uninstall``,
which removes the managed hook. ``doctor`` declares ``--offline``, which
makes no request to YouTube. The home view declares ``--compact``, the
output of the session hook. ``cache`` declares ``--list``, and ``channel``
declares ``--limit <n>``. ``search`` takes the words of its query with
``<query>...``, and its ``--limit`` has the range 1 to 20. The video examples
use the public probe video ``YE7VzlLtp-4``.
"""

import dataclasses

DESCRIPTION = "Let an agent read a YouTube video in small steps"
TERMS = "<term>..."
QUERY = "<query>..."
VIDEO = "<video>"
CHANNEL = "<channel>"


@dataclasses.dataclass(frozen=True)
class Command:
    """The declared interface and the help reference of one command.

    Attributes:
        usage (str): Synopsis with value placeholders.
        description (str): What the command does, in one sentence.
        flags (tuple[tuple[str, str], ...]): (flag, meaning and default) rows
            for the switches of this command, ``--help`` excluded.
        examples (tuple[str, ...]): Two or three runnable commands.
        arguments (tuple[str, ...]): Placeholders of the required positional
            arguments, for example ``<video>``.
        repeating (tuple[str, ...]): The flags that can occur more than once.
    """

    usage: str
    description: str
    flags: tuple[tuple[str, str], ...]
    examples: tuple[str, ...]
    arguments: tuple[str, ...] = ()
    repeating: tuple[str, ...] = ()

    @property
    def flag_names(self) -> list[str]:
        """Every flag that this command accepts, ``--help`` included.

        Returns:
            Flag names, without value placeholders.
        """
        return [row[0].split(" ")[0] for row in self.flags] + ["--help"]


# Keyed by command name; "" is the home view. Each command adds its entry.
COMMANDS: dict[str, Command] = {
    "": Command(
        "youtube-axi [--compact] [--help] [--version]",
        DESCRIPTION,
        (
            (
                "--compact",
                (
                    "the session hook output: the path, the description, the cache"
                    " count and one hint"
                ),
            ),
            ("--version", "print only the version (also -v and -V)"),
        ),
        ("youtube-axi", "youtube-axi --compact", "youtube-axi --version"),
    ),
    "search": Command(
        "youtube-axi search <query>... [--limit <n>] [--help]",
        "Find videos for a query, when the user has a topic but no video",
        (("--limit <n>", "set the number of results, 1 to 20 (default: 5)"),),
        (
            "youtube-axi search big buck bunny",
            'youtube-axi search "blender foundation" --limit 10',
        ),
        (QUERY,),
    ),
    "video": Command(
        "youtube-axi video <video> [--full] [--help]",
        "Show the metadata, the signal list and the chapters of one video",
        (("--full", "show the complete description (default: 500 characters)"),),
        (
            "youtube-axi video YE7VzlLtp-4",
            "youtube-axi video https://youtu.be/YE7VzlLtp-4 --full",
        ),
        ("<video>",),
    ),
    "cache": Command(
        "youtube-axi cache [--list] [--help]",
        "Show the cache directory, the number of videos and the size",
        (("--list", "also list each cached video, newest first"),),
        ("youtube-axi cache", "youtube-axi cache --list", "youtube-axi cache clear"),
    ),
    "cache clear": Command(
        "youtube-axi cache clear [--help]",
        "Remove the cache; the next command gets new data",
        (),
        ("youtube-axi cache clear", "youtube-axi cache"),
    ),
    "doctor": Command(
        "youtube-axi doctor [--offline] [--help]",
        "Report the state of the external programs and the network",
        (
            (
                "--offline",
                "make no request to YouTube; examine the programs and the cache",
            ),
        ),
        ("youtube-axi doctor", "youtube-axi doctor --offline"),
    ),
    "setup hooks": Command(
        "youtube-axi setup hooks [--uninstall] [--help]",
        "Install, repair or remove the session hook for Claude Code, Codex and"
        " OpenCode",
        (("--uninstall", "remove only the managed hook from each harness"),),
        (
            "youtube-axi setup hooks",
            "youtube-axi setup hooks --uninstall",
            "youtube-axi --compact",
        ),
    ),
    "channel": Command(
        "youtube-axi channel <channel> [--limit <n>] [--full] [--help]",
        "Show the creator description, the links and the most recent videos",
        (
            ("--limit <n>", "set the number of recent videos, 1 to 1000 (default: 10)"),
            ("--full", "show the complete description (default: 500 characters)"),
        ),
        (
            "youtube-axi channel YE7VzlLtp-4",
            "youtube-axi channel YE7VzlLtp-4 --full --limit 30",
        ),
        ("<channel>",),
    ),
    "comments": Command(
        "youtube-axi comments <video> [--limit <n>] [--timestamps] [--full] [--help]",
        "Show the top comments of one video and the timestamps that they cite",
        (
            ("--limit <n>", "set the number of comments, 1 to 1000 (default: 20)"),
            ("--timestamps", "show only comments that cite a timestamp"),
            ("--full", "show the complete text (default: 200 characters)"),
        ),
        (
            "youtube-axi comments YE7VzlLtp-4",
            "youtube-axi comments YE7VzlLtp-4 --timestamps --limit 5",
        ),
        ("<video>",),
    ),
    "transcript": Command(
        "youtube-axi transcript <video> [--chapter <n> | --from <time> --to <time>]"
        " [--full] [--lang <code>] [--timestamps] [--retry] [--local] [--help]",
        "Show the transcript of one video by chapter or time range",
        (
            ("--chapter <n>", "show chapter n, from 1"),
            ("--from <time>", "show the captions from this time (default: 0:00)"),
            ("--to <time>", "show the captions before this time (default: the end)"),
            ("--full", "show the complete transcript (default: 6000 characters)"),
            ("--lang <code>", "select the caption language (default: the video)"),
            ("--timestamps", "put the start time before each paragraph"),
            (
                "--retry",
                (
                    "send the caption request now, also in the wait after a"
                    " refusal (only after a change of the network)"
                ),
            ),
            (
                "--local",
                (
                    "make a transcript on this machine from the audio, with no"
                    " caption request (about 11 to 22 s on the CPU for each minute;"
                    " needs the local transcriber, see doctor)"
                ),
            ),
        ),
        (
            "youtube-axi transcript YE7VzlLtp-4",
            "youtube-axi transcript YE7VzlLtp-4 --from 1:00 --to 2:00 --timestamps",
            "youtube-axi transcript YE7VzlLtp-4 --from 3:00 --to 4:00 --lang en",
        ),
        ("<video>",),
    ),
    "find": Command(
        "youtube-axi find <video> <term>... [--limit <n>] [--help]",
        "Find terms in the transcript and the description, with their times",
        (("--limit <n>", "set the hits for each term, 1 to 1000 (default: 10)"),),
        (
            "youtube-axi find YE7VzlLtp-4 bunny --limit 40",
            "youtube-axi find YE7VzlLtp-4 bunny forest",
        ),
        ("<video>", TERMS),
    ),
    "frames": Command(
        "youtube-axi frames <video> [--by <method> | --at <time>...]"
        " [--window <seconds>] [--max <n>] [--sheet | --no-sheet] [--full-size]"
        " [--help]",
        "Write contact sheets of storyboard frames and print their paths",
        (
            (
                "--by <method>",
                (
                    "select moments: auto (default: the first of heatmap,"
                    " comments, chapters, scenes, interval that has data),"
                    " heatmap (moments that viewers watch again), comments"
                    " (timestamps that comments cite), chapters, scenes (where"
                    " the picture changes) or interval"
                ),
            ),
            (
                "--max <n>",
                (
                    "set the maximum frames, for each strip with --at; 1 to 100"
                    " (default: 12, 4 with --full-size)"
                ),
            ),
            ("--sheet", "put up to 20 frames on each contact sheet (default)"),
            ("--no-sheet", "write one file for each frame"),
            (
                "--at <time>",
                "write a strip of the frames near this time; can occur more than once",
            ),
            (
                "--window <seconds>",
                "seconds before and after each --at time, 1 to 60 (default: 10)",
            ),
            (
                "--full-size",
                (
                    "cut each frame from the video stream at up to 1280x720, one"
                    " file for each frame; about 500000 bytes of download each"
                ),
            ),
        ),
        (
            "youtube-axi frames YE7VzlLtp-4",
            "youtube-axi frames YE7VzlLtp-4 --by scenes --max 12",
            "youtube-axi frames YE7VzlLtp-4 --at 2:34 --at 5:10",
            "youtube-axi frames YE7VzlLtp-4 --at 8:50 --full-size",
        ),
        ("<video>",),
        ("--at",),
    ),
}
NAMES = tuple(name for name in COMMANDS if name)
VIDEO_HINT = (
    "Run `youtube-axi video <video>` to see the metadata and the signals of a video"
)
SEARCH_HINT = "Run `youtube-axi search <query>...` to find videos for a topic"
HOME_HELP = (
    VIDEO_HINT,
    SEARCH_HINT,
    "Run `youtube-axi --help` to see the flags and the examples",
)
