"""Generate the distributable skill from the guidance that the CLI prints.

The ``LIMIT`` section gives the cost range of ``transcript --local``.
The generated part comes from ``cli``: the description and the hints of the
home view, and the usage, the flags and the examples that ``--help`` prints
for each command. Thus the skill cannot drift from the CLI. The judgment that
the hints cannot carry is hand-written in ``JUDGMENT``: one section for each
concern, so that a later command replaces or adds one section, for example
``SANDBOX`` for a sandbox without network or cache, or ``IMAGES`` for
``frames``, its ``auto`` order, the ``moments`` table without captions,
the agreement of the comments, ``--by
scenes`` and its cover of the complete video, its ``--at`` step with the
real range near the start or the end, the moment in the interval that a
storyboard frame shows, and its ``--full-size`` step at exact times, also
for a video without a usable storyboard. ``TEXT_FIRST`` starts with the
``search`` step, for a user who has a topic but no video.
``START`` gives the PyPI install command when the tool is not on ``PATH``.
``START`` and ``OUTPUT`` also name ``doctor --offline``; ``OUTPUT`` tells
the agent to follow the specific hint of an error. ``TEXT_FIRST`` and
``OUTPUT`` call the inline ``help`` array the hints, not lines.
The ``CAPTIONS`` section names the nearest-spelling hint of ``find``, for
automatic captions, the counts of each source and the ``chapter_hits``
table of ``find``, ``--`` before a term that starts with ``-``, the
removed sound markers and the translations of ``--lang``. The
``COST`` section names the top-level comments of ``comments`` and the mark
of a cut comment, the 6000-character limit of a ``transcript`` range and the
tokens of the ``--full`` hint. The ``LIMIT`` section tells the agent that
YouTube limits caption requests for the host, that all agents and sessions
on the machine share that limit, that the requests go one at a time and
60 s apart, how to keep the caption requests few, which commands
operate in the wait after a refusal, and when to make a local transcript
with ``transcript --local``, its cost and the hint to its setup;
``TEXT_FIRST`` selects with ``search`` and ``video`` before ``transcript``.
The ``STOP`` section tells the agent what
the ``live`` field of ``video`` means: no command reads the transcript, the
frames or the comments of that video. The skill has no state of the host,
for example the cached videos.
``scripts/generate-skill`` writes ``skills/youtube-axi/SKILL.md``, and its
``--check`` mode fails when the committed file is stale.
"""

from youtube_axi import cli

TRIGGER = (
    "Find YouTube videos for a topic, and read a YouTube video in small text "
    "steps (metadata, chapters, transcript, word search, comments, channel), and "
    "look at contact sheets of frames, with the youtube-axi CLI. Use it when the "
    "user gives a YouTube URL or video ID, or asks about a YouTube video, for "
    "example to summarize it, find a moment, say what the comments say, or say "
    "who made it, or wants a YouTube video about a topic."
)
INSTALL = "uv tool install youtube-axi"
START = f"""## Before you start

This skill uses `youtube-axi` on `PATH`. If the command is not found, do not
download or install anything yourself. Give the user this install command
from the README (or `pipx install youtube-axi`):

```bash
{INSTALL}
```

Then `youtube-axi doctor` reports each external program it needs and one
install command for each problem. Its last line must be `problems: 0`.
`youtube-axi doctor --offline` makes no request to YouTube.
"""
TEXT_FIRST = """## Text first

Work in small steps. Each step is cheap; start at the step that fits the
question, and skip the others.

1. Search, only when the user has a topic but no video:
   `youtube-axi search <query>...` gives 5 videos with the channel, the
   duration and the views, in one request. Select a video from the titles,
   the creators and the views, then orient on it. Run the `channel` hint to
   judge an unknown creator. Do not search when the user gives a video.
2. Orient: `youtube-axi video <video>`. It gives the title, the duration, the
   description, the chapters and the signal list (caption track and kind,
   chapter count, comment total). It sends no caption request, so the
   caption size is `size not read` until `transcript` or `find` reads the
   track. "Is this video about X?" stops here.
3. Read: `youtube-axi transcript <video>`. A long transcript comes as whole
   chapters from the start, to 6000 characters. `shown` gives the range, and
   the `chapters` table gives the size of each later chapter.
   Read the chapters that the question needs with `--chapter <n>`, or one time
   range with `--from <time> --to <time>`. For a summary, read chapter by
   chapter and keep your own notes with times.
4. Zoom: `youtube-axi find <video> <term>...` gives the time and the chapter
   of each match in the transcript and the description. Read the part around
   a match with the `transcript --from --to` hint that `find` prints. Use it
   for "where does he talk about X?".
5. Context: `youtube-axi comments <video>` shows what viewers say;
   `--timestamps` shows only the comments that cite a moment.
   `youtube-axi channel <video>` shows who made the video: the creator
   description, the links and the recent videos.

Pass the URL or the ID that the user gives as `<video>`. The hints in `help` of
each output are possible next commands with the ID filled in. They are
options, not a fixed order.
"""
STOP = """## Stop when the answer is sufficient

- You do the reasoning. The tool only reports facts: you write the summary,
  record the people, products and claims with their times, and pick the words
  to find.
- Stop at the first output that answers the question. Do not read the whole
  transcript for a narrow question, and do not run every hint.
- Give times (for example `4:32`) for the claims in your answer, so that the
  user can check them.
- A `live` field in `video` tells that the video is live now, has not
  started, or ended a short time ago. Then no command reads its transcript,
  frames or comments. Tell the user the title, the channel and the state.
"""
CAPTIONS = """## Automatic captions misspell names

- `captions` in `video` and the `transcript` line say `automatic`, `manual`
  or `translation`. Automatic captions write names incorrectly, for example
  "Versal" for "Vercel". The tool removes their sound markers, such as
  `[music]` and `>>`.
- A `translation` is a machine translation by YouTube. When `--lang` gives
  `0 caption tracks`, `languages` lists the real tracks, and `translations`
  counts the others.
- When `find` gives 0 matches for a name, run the nearest-spelling hint that
  it prints (only automatic captions get one), try how the name sounds, or
  run the `video <video> --full` hint when `find` gives it. Names are
  usually correct in the description.
- `matches` of `find` counts the transcript and the description apart. A
  match in a chapter line of the description is in `chapter_hits`, with
  the time of the chapter.
- To find a term that starts with `-`, put `--` before it:
  `youtube-axi find <video> -- --full`.
- In your answer, use the spelling of the title or the description, not the
  caption spelling.
"""
COST = """## Know the cost before you ask for more

- Each output gives its size first: `description_size`, `size: <n> chars and
  <m> shown`, the `chars` of each other chapter,
  `comments: 20 top-level comments of about <n>`, and `(10 of <n> shown)` for
  `find`. A cut comment ends with ` ...`; the replies are not in the list.
- The defaults are limits: a 500-character description, a transcript or a
  `--from --to` range of 6000 characters (a long range continues with the
  next-part hint), one whole chapter, 20 comments of 200 characters, and 10
  hits for each term.
- `--full` and a larger `--limit` remove a limit. Use them only when the
  question needs everything; approximately 4 characters are one token, and
  the `--full` hint of `transcript` gives the tokens.
- The first call for a video contacts YouTube. Later calls for the same video
  use the cache and make no request.
"""
LIMIT = """## YouTube limits caption requests

- YouTube limits the caption requests of each host. All agents and sessions
  on this machine share that limit, and a limit can stay for a day or more.
  Each repeated request can make it longer.
- Only `transcript` and `find` request captions, one time for each new
  video. `search`, `video`, `comments`, `channel` and `frames` send no
  caption request. A cached video costs no request.
- Open a small number of new videos. Select with `search` and `video` before
  you run `transcript`. Do not give the same list of new videos to parallel
  sub agents.
- Caption requests of this machine go one at a time, at least 60 s apart,
  also from parallel commands. The command waits, and its `wait` field
  gives the time.
- After a refusal, the caption signal and the `transcript` line give the
  time of the refusal and of the next caption request. Until that time, no
  command sends a caption request. Do not repeat a refused command, and do
  not use `--retry` unless the user changed the network. Tell the user, and
  answer from the description, the chapters and the comments.
- YouTube limits only the caption requests. `video`, `comments`, `frames`,
  `channel` and `search` continue to operate in the wait. The `captions`
  line of `youtube-axi doctor` gives the state; it sends no caption request.

### Local transcript

- `youtube-axi transcript <video> --local` makes a transcript on this machine
  from the original audio. It sends no caption request, so it operates in
  the wait after a refusal. Nothing else starts it.
- Use it only when the speech is necessary and a refusal is in the record,
  or the video has no captions. The `--local` hint shows in these states
  when the host has the local transcriber and its model. Without one of
  them, a hint to `youtube-axi doctor --offline` shows in its place.
- It costs approximately 11 to 22 s on the CPU for each minute of the
  video (more when the host is busy), for example 3 to 6 minutes for a
  video of 15 minutes, and a download of the audio.
  The hint gives the estimate. Make one local transcript at a time, and
  tell the user before a long video.
- The text is machine text: names can have an incorrect spelling. The
  `transcript` line says `local transcript, model large-v3-turbo`.
- The cache keeps it. Then `transcript`, `find` and `frames` read it with no
  request, when no YouTube caption track is in the cache.
- If the local transcriber or its model is absent, the hint and the error
  say so, and `youtube-axi doctor --offline` gives the install commands.
  Tell the user; do not install it yourself.
"""
IMAGES = """## Images

- Answer from the text first. Most questions need no image. Use
  `youtube-axi frames <video>` only when the question is about what is on the
  screen: a slide, a diagram, a setting, a person, or a change of scene.
- If you can read images, run the `frames` hint of `video`. It gives the frame
  count, the frame size and the byte size before you run it. If you cannot
  read images, ignore the hint and tell the user that the answer needs the
  image of the screen.
- `frames` writes contact sheets of up to 20 small storyboard frames, each
  with its time, and prints the absolute path of each file. Open each path
  with the image reader of your harness, for example the file read tool.
- The `moments` table gives the time, the chapter and the transcript text of
  each frame. Use it to connect what you see with what is said. A text of
  `-` is a moment without speech. When the tool did not read the captions,
  a `captions` line gives why, and the table has no text. `frames` sends no
  caption request: it shows the text of a track that `transcript` or `find`
  read before.
- The frames are small: often 160x90, sometimes 320x180, and 101x180 for
  a Short. They show the layout, people, and large text. They do not show small text, for example
  code or a table. Do not guess small text; read the transcript instead, or
  use `--full-size` (see below).
- Without `--by`, `auto` picks the best signal that the video has, in this
  order: the heatmap (the moments that viewers watch again), the comment
  timestamps, the chapters, the scene changes, equal intervals. The `frames`
  line names the method and why, and the `skipped` table gives why each
  earlier method was not used. Name a method with `--by` only when you want
  that one.
- `auto` uses the comment timestamps only when `comments` or
  `frames --by comments` ran before, and only when 2 comments cite the same
  moment. `--by comments` gets the top comments one time. A method without
  data gives `0 from <method>` and a hint for a method that has data.
- `--by interval --max 20` gives more frames on one sheet.
- Use `--by scenes` for a talk with inserts, slides, or a screen recording.
  It compares the storyboard frames, without a stream download, and selects
  the frames where the picture changes; a third of `--max` fills the
  longest gaps, so that the sheet covers the complete video. The `frames`
  line gives the number of changes, and ends with `no frame from <start> to
  <end>` when a long part still has no frame: run it again with a larger
  `--max`, or `--at` a time in that part. A return to the same shot counts
  one time.
- To see one moment, find its time in the text first: `find` gives the time
  of a word, and `transcript --timestamps` gives the time of each paragraph.
  Then run their `frames --at <time>` hint. It writes a strip of the frames
  from 10 seconds before to 10 seconds after the time, because the screen
  and the speech do not change at the same moment. `--window <seconds>`
  changes the 10 seconds, and `--at` can occur more than once. Near the
  start or the end of the video, the `frames` line gives the real range.
- A storyboard frame shows a moment in the seconds after its label, not
  the labelled second: `source` gives the interval. To read text that a
  frame shows, cut full-size frames at its label and some seconds later.
- Look at the storyboard frames first. Use `--full-size` only when you must
  read text on the screen, for example code, a table or a label. Find the
  time of the text in the storyboard strip, then run
  `frames <video> --at <time> --full-size`: it cuts one frame of up to
  1280x720 (720x1280 for a Short) at exactly that time. Give more `--at` times for more frames.
  Each frame costs a download of about 500000 bytes and some seconds; the
  full-size hint gives the cost first. With `--by`, the default `--max` is
  4. `--full-size` also operates when the video has no usable storyboard;
  then the image hint of `video` and of `frames` names `--full-size`.
  The `downloaded` line gives the bytes. If the stream refuses two times,
  use the storyboard frames and try again later.
"""
OUTPUT = """## Output and errors

- Output is TOON on stdout. Errors also go to stdout, with `help` hints.
- Exit code 0 is success; an empty result, for example `0 caption tracks`, is
  a definite answer. Exit code 1 means the command cannot complete: follow its
  `help`. It gives the specific action: the wait for a request limit,
  `youtube-axi doctor` when the network is the question, or `youtube-axi
  doctor --offline` when a program cannot start. A video that no command can
  get says so: tell the user, and do not try other commands for it. Exit
  code 2 is incorrect usage: the error gives the usage, the valid flags and
  the command that corrects it, for example the valid range of a chapter.
- Use these commands. Do not call `yt-dlp` or fetch YouTube pages yourself.
"""
SANDBOX = """## In a sandbox

- The tool needs network access to YouTube and a writable cache directory.
  A sandbox can block both, for example a read-only file system without
  network access.
- When a command gives `cannot reach YouTube` or `cannot write the cache
  directory <directory>`, run `youtube-axi doctor`. Then tell the user what
  to permit: network access, writes to the cache directory, or
  `XDG_CACHE_HOME=<writable directory>` for each command.
- Do not use a different method to get the video, and do not move the cache
  without a request from the user.
"""
# One section for each concern.
JUDGMENT = (
    START,
    TEXT_FIRST,
    STOP,
    CAPTIONS,
    COST,
    LIMIT,
    IMAGES,
    OUTPUT,
    SANDBOX,
)


def _reference(name: str) -> str:
    """Render what ``youtube-axi <name> --help`` prints, as Markdown.

    Args:
        name: A key of ``cli.COMMANDS``.

    Returns:
        A section with the description, the usage, the flags and the examples.
    """
    command = cli.COMMANDS[name]
    flags = "".join(f"| `{flag}` | {detail} |\n" for flag, detail in command.flags)
    table = f"| Flag | Detail |\n|---|---|\n{flags}\n" if flags else ""
    examples = "\n".join(command.examples)
    return (
        f"### `youtube-axi {name}`\n\n{command.description}.\n\n"
        f"```\n{command.usage}\n```\n\n{table}"
        f"Examples:\n\n```bash\n{examples}\n```\n"
    )


def skill() -> str:
    """Generate the complete skill from the CLI guidance and ``JUDGMENT``.

    Returns:
        Markdown with the frontmatter, the hand-written judgment, the home
        view and the reference of each command, without live state.
    """
    home = "\n".join(f"- {hint}" for hint in cli.HOME_HELP)
    commands = "\n".join(_reference(name) for name in cli.NAMES)
    return (
        f"---\nname: youtube-axi\ndescription: {TRIGGER}\n---\n\n"
        "<!-- Generated by scripts/generate-skill from youtube_axi.skill and "
        "youtube_axi.cli; edit the source, then regenerate. -->\n\n"
        f"# youtube-axi\n\n{cli.DESCRIPTION}.\n\n"
        + "\n".join(JUDGMENT)
        + "\n## Home view\n\n`youtube-axi` without arguments shows the tool path, "
        "the description and the newest videos in the cache. Its hints:\n\n"
        f"{home}\n\n## Commands\n\nEach command accepts `--help` (also `-h`).\n\n"
        f"{commands}"
    )
