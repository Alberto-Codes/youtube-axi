# youtube-axi

`youtube-axi` is an [AXI](https://github.com/kunchenguid/axi) command-line tool.
It lets an agent read a YouTube video: the text, the metadata, and the images.
AXI is a standard for command-line tools that agents use.
The output is [TOON](https://toonformat.dev/), a compact text format.

**Status: version 0.1.0, the first public release.**

| Command | What it gives |
|---|---|
| `search` | 5 candidate videos for a topic, with the channel, the duration and the views, in one request |
| `video` | The metadata, the chapters and the signal list of a video |
| `transcript` | The captions by chapter or time range |
| `transcript --local` | A transcript on this machine from the audio, with no caption request, when YouTube refuses the caption requests of the host |
| `find` | The times of words in the transcript and the description |
| `comments` | The top comments and the timestamps that they cite |
| `channel` | The creator description, the links and the recent videos |
| `frames` | Contact sheets of storyboard frames; without `--by`, uses and names the best signal (heatmap, comment timestamps, chapters, scene changes, or equal intervals) |
| `frames --at` | A strip of frames near one time |
| `frames --at <time> --full-size` | One frame of up to 1280x720 at exactly that time from the video stream, to read text on the screen |
| `cache` | The cache directory, the number of videos and channels, and the size. `cache clear` removes the cache |
| `doctor` | The state of the external programs, of the caption requests and of the cache, with one request to YouTube |
| `setup hooks` | A session hook for Claude Code, Codex and OpenCode |

Example (constructed; your output is different):

```bash
youtube-axi video Chapters001
```

```
video:
  id: Chapters001
  title: How We Rest the Dough Between Folds
  channel: Nia Brooks
  duration: "11:22"
  uploaded: 2017-08-31
  views: 1213516
  description: "The dough almost never reaches the oven without a careful rest, thanks to a sticky starter ..."
```

**Start with [the first tutorial](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/tutorials/first-video.md).**

## The idea

One command cannot show a video to an agent.
A person does not see a video in one step either.
A person reads the title, skims the chapters, and then looks at the parts that matter.

`youtube-axi` gives an agent the same sequence of small steps:

1. **Orient.** Get the description, the chapters, and a list of the signals that this video has.
2. **Read.** Get the transcript for one chapter or one time range.
3. **Zoom.** Find words in the transcript and get their timestamps.
4. **Look.** Get image files for the moments near a timestamp.
5. **Stop.** Stop when the question of the user has an answer.

Each output shows the cost of the next steps and suggests commands.
The agent selects the steps. The tool does not reason.

## Tell the agent about the tool

Use one of two paths. You need only one.

1. **Skill (recommended).** Download [SKILL.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/skills/youtube-axi/SKILL.md) into a directory named `youtube-axi`, or use the copy in this repository. Link or copy the `youtube-axi` skill directory into the skills directory of the harness, for example `~/.claude/skills/youtube-axi` or `~/.agents/skills/youtube-axi`. The agent loads the skill only when you give it a video. Thus the skill costs no tokens in other sessions.
2. **Session hook.** Run `youtube-axi setup hooks` once. Each new session of Claude Code, Codex and OpenCode then runs `youtube-axi --compact`. It shows the tool path, the description, the number of cached videos and one hint, in a maximum of 400 bytes.

`setup hooks` writes `~/.claude/settings.json`, `~/.codex/hooks.json` and `~/.config/opencode/plugins/axi-youtube-axi.js`.
It writes only for a harness whose configuration directory exists. The other harnesses have the status `not installed`.
A repeated setup changes nothing. After the binary moves, run the setup again to repair the path.
The setup also replaces the hook of an earlier version, which ran `youtube-axi` without `--compact`.
The setup keeps the mode of each file and the hooks of the user.
The setup does not write through a symbolic link. It gives the text to add by hand.
Run `youtube-axi setup hooks --uninstall` to remove the hook.
See [the command reference](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/reference/commands.md#setup-hooks).

The skill and the hook both need `youtube-axi` on `PATH`. See [Install](#install).
`scripts/generate-skill` writes the skill from the guidance that the CLI prints. Do not edit `SKILL.md` by hand.

## Documentation

The documentation follows [Diátaxis](https://diataxis.fr/) and is written in the style of ASD-STE100 Simplified Technical English.
Start at [docs/README.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/README.md).

| Document | Content |
|---|---|
| [docs/tutorials/first-video.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/tutorials/first-video.md) | A guided first run with one video |
| [docs/how-to/summarize-a-video.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/how-to/summarize-a-video.md) | Get the text that a summary needs |
| [docs/how-to/find-a-moment.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/how-to/find-a-moment.md) | Find the time of a topic in a video |
| [docs/how-to/look-at-a-video.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/how-to/look-at-a-video.md) | Get contact sheets of frames and open them |
| [docs/explanation/design.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/explanation/design.md) | Why the tool has this shape |
| [docs/explanation/development.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/explanation/development.md) | The toolchain, the local gates and the rules for each command change |
| [docs/reference/commands.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/reference/commands.md) | The commands, output and exit codes |
| [docs/reference/signals.md](https://github.com/Alberto-Codes/youtube-axi/blob/main/docs/reference/signals.md) | The signals and the frame selection order |

## Install

The tool does not install other programs. Install them first.

### 1. Install the external programs

| Program | Minimum version | Purpose |
|---|---|---|
| `yt-dlp` | 2026.10.26 | Gets the metadata, captions, comments, storyboards and streams |
| `yt-dlp-ejs` | 0.8.0 | Solves the JavaScript challenges of YouTube for `yt-dlp` |
| `deno` | 2.3.0 | Runs the JavaScript of `yt-dlp-ejs` |
| `ffmpeg` | 9.0.2 | Cuts frames, makes contact sheets and grey copies of the storyboard for `--by scenes`. It must decode WebP, encode JPEG, and have the `drawtext` filter with a font. For `frames --full-size`, it must read HTTPS input and decode VP9. |

With Homebrew, use one command. The `yt-dlp` formula contains `yt-dlp-ejs` and `deno`.

```bash
brew install yt-dlp ffmpeg
```

Without Homebrew, install each part:

```bash
uv tool install "yt-dlp[default]"            # yt-dlp and yt-dlp-ejs
curl -fsSL https://deno.land/install.sh | sh  # deno
```

Put `~/.local/bin` and `~/.deno/bin` on `PATH`.
Then install `ffmpeg` 9.0.2 or later with the package manager of the operating system. Install one font also, for the time labels.
`youtube-axi doctor --offline` examines the labels in its `frame_labels` line.
`yt-dlp` enables only `deno` by default. Thus `node` does not replace `deno`.
The table above gives each minimum version.

#### Optional: the local transcriber

`youtube-axi transcript <video> --local` makes a transcript on this machine from the audio, with no caption request. Use it when YouTube refuses the caption requests of the host, or when a video has no captions. The other commands do not need it.

| Part | Minimum version | Purpose |
|---|---|---|
| `whisper-ctranslate2` | 0.5.9 | Transcribes the audio on the CPU |
| The model `large-v3-turbo` (`mobiuslabsgmbh/faster-whisper-large-v3-turbo`) | | The speech model, approximately 1.6 GB in the Hugging Face cache |

```bash
uv tool install whisper-ctranslate2   # or: pipx install whisper-ctranslate2
uvx --from huggingface_hub hf download mobiuslabsgmbh/faster-whisper-large-v3-turbo
```

The tool never downloads the model. The second command gets it one time, into `$HF_HUB_CACHE`, `$HF_HOME/hub` or `~/.cache/huggingface/hub`.
A local transcript takes approximately 11 to 22 s of CPU time for each minute of video on an 8-core desktop CPU. `doctor` reports the program in its `programs` table and the model in its `local_model` line, and gives the install commands in its `optional` list.

### 2. Install the tool

The tool needs Python 3.12 or later.

```bash
uv tool install youtube-axi
```

Without `uv`, use `pipx`:

```bash
pipx install youtube-axi
```

Put the tool directory of `uv` or `pipx` on `PATH` (often `~/.local/bin`).

- `uv tool upgrade youtube-axi` or `pipx upgrade youtube-axi` updates the tool.
- `uv tool uninstall youtube-axi` or `pipx uninstall youtube-axi` removes the tool.

#### From a checkout

The installer needs `git` and [`uv`](https://docs.astral.sh/uv/). `uv` supplies Python 3.14.

```bash
git clone https://github.com/Alberto-Codes/youtube-axi.git
cd youtube-axi
scripts/install
```

`scripts/install` builds a wheel and installs it in its own `uv` tool environment.
It writes the launcher `~/.local/bin/youtube-axi`. Put `~/.local/bin` on `PATH`.
It does not change your configuration.

- A second run of the same revision does nothing. It reports `already installed (no-op)`.
- After `git pull`, run `scripts/install` again to update.
- `scripts/install --uninstall` removes the tool.
- `scripts/install --prefix <absolute path>` installs below a different directory.

### 3. Examine the installation

```bash
youtube-axi doctor
```

`doctor` reports each program, its version and its state. It also makes one request to YouTube. `youtube-axi doctor --offline` does not make the request.
Its `captions` line gives the state of the caption requests from the cache. `doctor` sends no caption request.
The last line must be `problems: 0`. The optional local transcriber and its model do not count as problems. For each problem, `doctor` gives one install or update command, with the minimum version. A refused caption request in its wait is also a problem, and its action gives the time of the next caption request.

## In a sandbox

The tool needs network access to YouTube and a writable cache directory. The cache is `$XDG_CACHE_HOME/youtube-axi`, or `~/.cache/youtube-axi` without `XDG_CACHE_HOME`.
A sandbox of an agent can block both. Then a command gives `cannot reach YouTube` or `cannot write the cache directory <directory>`, and `youtube-axi doctor` reports `reachability: network failure` or `state: not writable` in its `cache` section.
The tool does not write the cache to a different directory. Permit network access, and permit writes to the cache directory or set `XDG_CACHE_HOME` to a writable directory.

The default sandbox of Codex has a read-only file system and no network access. These options operate with Codex:

```bash
XDG_CACHE_HOME="$PWD/.cache" codex exec -s workspace-write \
  -c sandbox_workspace_write.network_access=true "<prompt>"
```

`-s workspace-write` permits writes in the work directory, and `sandbox_workspace_write.network_access=true` permits network access.

## What the tool contacts

`youtube-axi` is not affiliated with YouTube or Google, and they do not endorse it.

- **Data.** The tool reads public data of YouTube: the metadata of a video, the captions, the top comments, the storyboard images, the data of a channel and the results of a search. `frames --full-size` reads one frame from the video stream. `transcript --local` downloads the smallest audio format of one video, makes the text on this machine, and deletes the audio. The tool keeps no video file and no audio file.
- **Requests.** All requests go to YouTube and its media servers. `yt-dlp` gets the metadata, the comments, the search results and the audio. The tool gets the caption track and the storyboard images with direct requests to URLs from that metadata. `ffmpeg` reads the stream for `--full-size`. The tool contacts no other server and sends no data to the author.
- **No sign-in.** The tool uses no account, no cookies and no PO token. It has no option for them.
- **Proxy.** The tool has no proxy setting, and the request paths do not obey the same proxy variables of the environment. With `HTTPS_PROXY`, `yt-dlp` and the direct requests use the proxy, but `ffmpeg` connects directly for `frames --full-size`. `ffmpeg` reads only `http_proxy` in lowercase, with an `http://` proxy URL. Do not rely on a proxy to hide the address of the host.
- **Cache.** The tool keeps the data in `~/.cache/youtube-axi/`, or below `XDG_CACHE_HOME`. A command that can use the cache sends no request. `youtube-axi cache` shows the cache, and `youtube-axi cache clear` removes it.
- **Pacing.** Two caption requests of the host are a minimum of 60 seconds apart. After YouTube refuses a caption request (HTTP 429), the tool sends no caption request for 6 hours. Each refusal that follows doubles the wait, to a maximum of 48 hours. The tool does not try a different route around the limit. `transcript --local` is the only alternative, and only you or the agent can start it.
- **Limits.** YouTube can change and stop a command until `yt-dlp` has a new release. The tool cannot read a private video, a video that needs a sign-in, or a video that is not available in your country. `doctor` reports the state of the programs and of the caption requests.
- **Your responsibility.** You are responsible for your use of the tool and of the content. Obey the [YouTube Terms of Service](https://www.youtube.com/t/terms) and the copyright law that applies to you.

## Licence

MIT. Refer to [`LICENSE`](https://github.com/Alberto-Codes/youtube-axi/blob/main/LICENSE).
