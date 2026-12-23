# Commands

This document specifies the contract of `youtube-axi`.
All commands in the command list operate.
`scripts/check fast` fails when a command of the tool is absent from the command list, or when a `commands[<n>]` example does not list the commands of the tool.
Change this document before you change the behavior.

## Conventions

- `<video>` is a YouTube URL or an 11-character video ID. These URL forms are valid:
  - `https://www.youtube.com/watch?v=<id>`, also with other parameters, for example `&t=42s` or `&list=...`
  - `https://youtu.be/<id>`, also with parameters
  - `https://www.youtube.com/shorts/<id>`, `/embed/<id>` and `/live/<id>`
  - The hosts `youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com` and `youtube-nocookie.com`, with or without `https://`
- A video ID can start with `-`, for example `-Synthet001`. The command reads it as `<video>`, not as a flag.
- A playlist URL without a video, or an invalid ID, is a usage error with exit code 2.
  The hint of a playlist URL says that the tool reads one video. A channel URL or a handle as a `<video>` gives the `channel` hint. See [Usage hints](#usage-hints).
- A URL with a time keeps the time: `&t=90s`, `?t=90`, `t=1m30s`, `#t=90` or `?start=90`. The command operates on the video. `video` gives the hints for that time first. See [Time of a URL](#time-of-a-url).
- `<time>` is seconds (`272`) or a clock value (`4:32`, `1:04:32`).
- Output is [TOON](https://toonformat.dev/) on stdout. Errors also go to stdout.
- The output obeys the encoder rules of TOON specification 4.4.
- A list of hints, flags or examples is an inline TOON array on one line, for example `help[2]: Run ...,"Run ..., ..."`. A hint that contains a comma is in quotes.
- An empty list is `<key>: []`, for example `videos: []`.
- A control character in a text is a TOON escape: `\n`, `\r`, `\t`, or `\u` with 4 lowercase hexadecimal digits, for example `\u001b`.
- Progress and diagnostics go to stderr.
- Each command accepts `--help` and `-h`. An unknown flag is an error with exit code 2.
- `--` ends the flags. Each argument after `--` is a positional argument, also when it starts with `-`.
  For example, `youtube-axi find <video> -- --full` finds the text `--full`, and `youtube-axi video -- -Synthet001` shows the video `-Synthet001`.
- Give each flag a maximum of one time. A flag that occurs two times is a usage error with exit code 2: `--max can occur only once`.
  `--at` of `frames` is the only flag that can occur more than once.
- `<query>...` of `search` is one or more words. The command puts one space between the words.
- No command asks a question.
- The values in the examples show the format. They are not measured output.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success. An empty result is a success. |
| 1 | The command cannot complete, for example the video is private or the network fails. |
| 2 | Incorrect usage: an unknown flag, an absent argument, or an invalid value. |

## Command list

| Command | Purpose | Step |
|---|---|---|
| `youtube-axi` | Show the tool path, the description, and the videos in the cache | |
| `youtube-axi search <query>...` | Find videos for a query, when the user has a topic but no video | Search |
| `youtube-axi video <video>` | Show metadata, chapters and the signal list | Orient |
| `youtube-axi transcript <video>` | Show the transcript by chapter or time range. `--local` makes a transcript on this machine from the audio. | Read |
| `youtube-axi find <video> <term>...` | Find terms in the transcript and the description | Zoom |
| `youtube-axi comments <video>` | Show the top comments and the timestamps that they cite | Zoom |
| `youtube-axi frames <video>` | Write contact sheets of storyboard frames and print their paths | Look |
| `youtube-axi channel <channel>` | Show the creator description, links and recent videos | Orient |
| `youtube-axi doctor` | Report the state of the external programs, the model of the local transcriber and the network. `--offline` makes no request. | |
| `youtube-axi cache` | Show the cache size | |
| `youtube-axi cache clear` | Remove the cache | |
| `youtube-axi setup hooks` | Install, repair or remove the session hook for Claude Code, Codex and OpenCode | |
| `youtube-axi --help` | Show the flags, the commands and examples | |
| `youtube-axi --version` | Print the version. `-v` and `-V` are the same. | |

## Home view

`youtube-axi` without arguments shows the tool path, with the home directory as `~`, and the description.
The home view, `cache`, `doctor` and `setup hooks` show a path below the home directory with `~`, because the agent only reads these paths.
The `files` table of `frames` gives absolute paths, because the agent opens these files. See [`frames`](#frames).
It also shows the 10 newest videos in the cache. `cached` gives the total number of videos in the cache.
The hints name only commands that operate. The view always has exit code 0.

- `cached` counts each video directory, also a directory with data that is not valid. Thus it is the same number as `videos` of `cache`.
- The `videos` table does not show an entry with metadata that the view cannot read. The next command for that video gets its data again.
- When the table shows fewer videos than `cached`, `shown` gives `<shown> of <cached>`, and the first hint is `cache --list`, which lists all cached videos.

```
bin: ~/.local/bin/youtube-axi
description: Let an agent read a YouTube video in small steps
cached: 1
videos[1]{id,title}:
  Chapters001,How We Rest the Dough Between Folds
help[3]: Run `youtube-axi video <video>` to see the metadata and the signals of a video,Run `youtube-axi search <query>...` to find videos for a topic,Run `youtube-axi --help` to see the flags and the examples
```

An empty cache gives `cached: 0` and `videos: []`.

A cache of 12 videos gives:

```
bin: ~/.local/bin/youtube-axi
description: Let an agent read a YouTube video in small steps
cached: 12
shown: 10 of 12
videos[10]{id,title}:
  Chapters001,How We Rest the Dough Between Folds
  ...
help[4]: Run `youtube-axi cache --list` to see all 12 cached videos,Run `youtube-axi video <video>` to see the metadata and the signals of a video,Run `youtube-axi search <query>...` to find videos for a topic,Run `youtube-axi --help` to see the flags and the examples
```

### Compact view

`youtube-axi --compact` is the output of the session hook. Each session loads it, thus it is small.
It shows the tool path, the description, `cached` and one hint. It shows no video titles, and it does not read the metadata of the videos.
The compact output is a maximum of 400 bytes when the tool path has 100 characters or fewer. A test pins this limit.
It always has exit code 0. A cache that cannot be read gives no `cached` line.

```
bin: ~/.local/bin/youtube-axi
description: Let an agent read a YouTube video in small steps
cached: 12
help[1]: Run `youtube-axi video <video>` to see the metadata and the signals of a video
```

This example has 191 bytes.

## Help

`--help` shows the reference of one command: the description, the usage, the flags and 2 or 3 examples.
`youtube-axi --help` also lists the commands that operate.
`youtube-axi <command> --help` shows only that command.

```
description: Let an agent read a YouTube video in small steps
usage: "youtube-axi [--compact] [--help] [--version]"
flags[3]{flag,detail}:
  "--compact","the session hook output: the path, the description, the cache count and one hint"
  "--version",print only the version (also -v and -V)
  "--help",show this reference (also -h)
commands[11]: search,video,cache,cache clear,doctor,setup hooks,channel,comments,transcript,find,frames
examples[3]: youtube-axi,youtube-axi --compact,youtube-axi --version
```

## Version

`-v`, `-V` and `--version` print only the version on one line, with exit code 0.
The version check occurs before the commands load. The version is a constant, and the check imports nothing.
Thus the median time of `youtube-axi --version` is less than 2 times the median start time of the interpreter. A test measures both in the same run.
A version flag with other arguments is a usage error.

```
0.1.0
```

## Unknown flags and commands

An unknown flag is an error with exit code 2. The error lists the valid flags of the command.

```
error: unknown flag --bogus for `youtube-axi`
usage: "youtube-axi [--compact] [--help] [--version]"
flags[3]: "--compact","--version","--help"
help[1]: Run `youtube-axi --help` for the examples
```

An unknown command is an error with exit code 2. The error lists the commands that operate.
The first word of a two-word command, for example `youtube-axi setup` or `youtube-axi setup --help`, gives the hint for the whole command:

```
error: unknown command 'setup'
commands[11]: search,video,cache,cache clear,doctor,setup hooks,channel,comments,transcript,find,frames
help[1]: "Run `youtube-axi setup hooks` to install the session hook, or `youtube-axi setup hooks --uninstall` to remove it"
```

## `setup hooks`

Installs a session hook for Claude Code, Codex and OpenCode. Only this command installs a hook.
The hook runs `youtube-axi --compact`, the [compact view](#compact-view). Each new session of the harness shows the tool path, the description, the number of cached videos and one hint.
`setup hooks --uninstall` removes the hook. See [Removal](#removal).

| Harness | Configuration directory | File |
|---|---|---|
| Claude Code | `~/.claude` | `~/.claude/settings.json`, a `SessionStart` hook |
| Codex | `~/.codex` | `~/.codex/hooks.json`, a `SessionStart` hook |
| OpenCode | `~/.config/opencode` | `~/.config/opencode/plugins/axi-youtube-axi.js`, a plugin that adds the compact view to the system context |

The hook command is `youtube-axi --compact` when the name `youtube-axi` on `PATH` is the binary that runs the setup.
In other conditions, the hook command is the absolute path of the binary and `--compact`.

The managed hook is the hook whose command is exactly the binary and `--compact`, or exactly the binary alone.
The binary is `youtube-axi`, or a path that ends in `/youtube-axi`.
The setup also recognizes an absolute Windows path to `youtube-axi.exe`.
The command of the binary alone is the hook of earlier versions. The setup replaces it with the new command, and the status is `repaired`.
A different command is a hook of the user, also when it contains the text `youtube-axi`, for example `echo youtube-axi` or `youtube-axi video x`.
The setup does not change a hook of the user.

- The setup writes a file only when the configuration directory of the harness exists. It does not make the configuration directory.
  For a harness without its directory, the status is `not installed`. This is not an error.
- A repeated setup with the same path changes no file. The status is `unchanged`.
- When the binary moves, the setup writes the new path into the hook. The status is `repaired`.
- The OpenCode plugin of an earlier version runs the binary alone. The setup writes the new plugin. The status is `repaired`.
- The setup keeps all other settings and hooks.
- A file that the setup writes again keeps its mode. For example, a file with mode 600 keeps mode 600.
  A new file gets mode 600.
- The setup does not write through a symbolic link. A link shows that a different tool, for example a dotfiles repository, manages the file.
  The status is `symlink`. The link and the file that it points to do not change. `manual` gives the text to add by hand.
- A file that is not valid JSON has the status `invalid`. A plugin file that `youtube-axi` did not write has the status `foreign`. The setup does not change these files.
- When a file has the status `symlink`, `invalid` or `foreign`, the exit code is 1. The other files are written.

Codex enables hooks by default. The setup does not change `~/.codex/config.toml`.

```
command: youtube-axi --compact
hooks[3]{harness,path,status}:
  claude,~/.claude/settings.json,installed
  codex,~/.codex/hooks.json,installed
  opencode,~/.config/opencode/plugins/axi-youtube-axi.js,not installed
note: a new session of each harness shows the output of the hook
help[1]: Run `youtube-axi --compact` to see the output of the hook
```

A symbolic link gives this output with exit code 1:

```
error: 1 of 3 files were not written
command: youtube-axi --compact
hooks[3]{harness,path,status}:
  claude,~/.claude/settings.json,symlink
  codex,~/.codex/hooks.json,unchanged
  opencode,~/.config/opencode/plugins/axi-youtube-axi.js,unchanged
manual[1]{path,add}:
  ~/.claude/settings.json,"{\"hooks\": {\"SessionStart\": [{\"matcher\": \"\", \"hooks\": [{\"type\": \"command\", \"command\": \"youtube-axi --compact\", \"timeout\": 10}]}]}}"
help[1]: "Add the manual text or correct the file, then run `youtube-axi setup hooks` again"
```

### Removal

`setup hooks --uninstall` removes the managed hook from each harness. It does not change a hook of the user or a different setting.
The removal is a flag of `setup hooks`, because it acts on the same files and the same hook.

- In a settings file, the removal deletes each managed hook, in the new form and in the form of earlier versions.
  It also deletes a `SessionStart` group, the `SessionStart` list and the `hooks` object when the removal makes them empty.
  Thus, when the setup was the only change, the settings are the same as before the setup.
  The file has the JSON format of the setup: an indent of 2 spaces.
- A settings file that has no other content after the removal is deleted, because the setup made it.
- The removal deletes the plugin file that `youtube-axi` wrote. It does not delete the `plugins` directory.
- A file without the managed hook has the status `absent`, and does not change. The status of a removed hook is `removed`.
- For a harness without its configuration directory, the status is `not installed`.
- The removal does not write through a symbolic link. The status is `symlink` only when the file has the managed hook.
  `manual` gives the text to remove by hand. For the plugin, `manual` is `the whole file`.
- `invalid` and `foreign` have the same meaning as for the setup. These files do not change.
- When a file has the status `symlink`, `invalid` or `foreign`, the exit code is 1. The other files change.

```
hooks[3]{harness,path,status}:
  claude,~/.claude/settings.json,removed
  codex,~/.codex/hooks.json,removed
  opencode,~/.config/opencode/plugins/axi-youtube-axi.js,not installed
help[1]: Run `youtube-axi setup hooks` to install the hook again
```

A symbolic link gives this output with exit code 1:

```
error: 1 of 3 files were not changed
hooks[3]{harness,path,status}:
  claude,~/.claude/settings.json,symlink
  codex,~/.codex/hooks.json,removed
  opencode,~/.config/opencode/plugins/axi-youtube-axi.js,absent
manual[1]{path,remove}:
  ~/.claude/settings.json,"[{\"type\": \"command\", \"command\": \"youtube-axi --compact\", \"timeout\": 10}]"
help[1]: "Remove the manual text or correct the file, then run `youtube-axi setup hooks --uninstall` again"
```

## `doctor`

Reports the external programs, the model of the local transcriber, one request to YouTube, the state of the caption requests and the cache directory.
This is the one command that names external programs. The errors of other commands refer to `doctor` when it is the action.
`doctor` does not install or update a program, and it does not move the cache.

| Flag | Default | Meaning |
|---|---|---|
| `--offline` | off | Do not make the request to YouTube. Examine only the programs, the frame cutter and the cache. |

YouTube limits the requests of some hosts. Thus an error that is not about the network refers to `doctor --offline`.
An error about the network or about the answer of YouTube refers to `doctor`. An error that `doctor` cannot correct, for example a private video or a request limit, does not refer to `doctor`. See [Errors](#errors).

The command examines each program and compares its version with the minimum version in the table below.

| Program | Purpose | Minimum version | Source of the version |
|---|---|---|---|
| `yt-dlp` | downloader | 2026.10.26 | `yt-dlp --version` |
| `yt-dlp-ejs` | JavaScript component | 0.8.0 | The line `Optional libraries` of `yt-dlp --ignore-config -v` |
| `deno` | JavaScript runtime | 2.3.0 | `deno --version` |
| `ffmpeg` | frame cutter | 9.0.2 | `ffmpeg -version` |
| `whisper-ctranslate2` | local transcriber (optional) | 0.5.9 | `whisper-ctranslate2 --version` |

The `programs` table has the fields `program`, `purpose`, `version` and `state`. It does not show the minimum version.
The action for each program problem gives the minimum version, for example `Update yt-dlp to 2026.10.26 or newer: ...`.

The state of a program is one of these values:

| State | Meaning |
|---|---|
| `correct` | The program is present, and its version is the minimum version or newer. |
| `absent` | The program is not on `PATH`, or it cannot start. |
| `too old` | The version is older than the minimum version. |
| `unknown version` | The program is present, but its output gives no version. |
| `not enabled` | Only for `node`. See the paragraph below. |

The downloader enables only `deno` by default, and `youtube-axi` gives no runtime option.
When `deno` is absent and `node` is present, the runtime row shows `node`. Its minimum version is 22.0.0.
Its state is `not enabled` or `too old`. Both states are problems, and the action is to install `deno`.

The reachability check is one metadata request for the public video `YE7VzlLtp-4`.
It uses one metadata request for the video. The value of `reachability` is one of these values:

| Value | Meaning |
|---|---|
| `correct` | The downloader got the metadata of the video. |
| `network failure` | The request failed, or it did not complete in 60 s. |
| `bot check` | YouTube demands sign-in, or YouTube limits the requests of this host. YouTube gives no end time. |
| `not checked` | The downloader is absent, and the absent downloader is the problem. Or `--offline` is set. |

The action for a network failure also tells that a sandbox without network access is a possible cause.

The reachability check requests the metadata, not a caption track. YouTube can limit the caption requests of a host while it gives the metadata. Thus `reachability: correct` tells nothing about the caption requests.

The caption check reads the record of caption requests, `caption-requests.json` in the cache directory. See [Caption requests](#caption-requests).
`doctor` sends no caption request, also with `--offline`. The value of `captions` is one of these values:

| Value | Meaning | Problem |
|---|---|---|
| `no refusal in the record (doctor sends no caption request)` | The record has no refusal. `doctor` did not test a caption request, so the value does not tell that caption requests operate. | No |
| `limited (<cause>)` | A refusal is in its wait. The cause gives the time of the refusal and of the next caption request, for example `YouTube refused a caption request from this host at 2026-11-13 08:00 UTC; the next caption request is at 2026-11-13 14:00 UTC`. | Yes |
| `wait ended (YouTube refused a caption request from this host at <time>; the next transcript or find sends one caption request)` | The wait of the last refusal passed, and no caption request occurred after it. | No |
| `not checked (cannot read the record of caption requests)` | The command cannot read the record file. | No |

Decisions:

- Without a refusal, the value says that `doctor` sent no caption request. A test request would add a caption request to the limit of the host, and one request does not show that the next request operates.
- A refusal in its wait is a problem. Its action gives the time of the next caption request, the commands that operate, and `--retry` only after a change of the network.
- A refusal after its wait is not a problem. No action helps: the next `transcript` or `find` is the test, and a new refusal gives a longer wait.

A refusal in its wait gives this output with `--offline` and exit code 0:

```
programs[5]{program,purpose,version,state}:
  yt-dlp,downloader,2026.10.26,correct
  yt-dlp-ejs,JavaScript component,0.8.0,correct
  deno,JavaScript runtime,2.9.8,correct
  ffmpeg,frame cutter,9.0.2,correct
  whisper-ctranslate2,local transcriber (optional),0.5.9,correct
reachability: not checked
captions: "limited (YouTube refused a caption request from this host at 2026-11-13 08:00 UTC; the next caption request is at 2026-11-13 14:00 UTC)"
frame_labels: correct
stream_frames: correct
local_model: correct
cache:
  directory: ~/.cache/youtube-axi
  state: writable
actions[1]: "Wait until 2026-11-13 14:00 UTC for the next caption request. `video`, `comments`, `frames`, `channel` and `search` send no caption request and operate now. Use `youtube-axi transcript <video> --retry` only after a change of the network."
help[1]: Run `youtube-axi doctor --offline` again after each action
problems: 1
```

The label check writes one time label on a small image with the frame cutter.
It examines the text filter `drawtext` and a font of the host. The value of `frame_labels` is one of these values:

| Value | Meaning |
|---|---|
| `correct` | The frame cutter wrote the label. |
| `absent` | The frame cutter has no text filter or no font. `frames` then writes images without labels. |
| `not checked` | The frame cutter is absent. The absent frame cutter is the problem. |

An absent label is a problem. Its action tells the user to install an `ffmpeg` with the `drawtext` filter and a font.

The stream check lists the input protocols and the decoders of the frame cutter, for [full-size frames](#full-size-frames).
`ffmpeg -hide_banner -protocols` must list `https` below `Input:`, and `ffmpeg -hide_banner -decoders` must list the video decoder `vp9`. The value of `stream_frames` is one of these values:

| Value | Meaning |
|---|---|
| `correct` | The frame cutter reads HTTPS input and decodes VP9. |
| `absent` | The `https` input or the `vp9` decoder is absent. `frames --full-size` then fails. |
| `not checked` | The frame cutter is absent. The absent frame cutter is the problem. |

An absent stream check is a problem. Its action tells the user to install an `ffmpeg` with HTTPS input and the VP9 decoder.

The local transcriber and its model are optional. Only [`transcript --local`](#local-transcript) uses them.
The model check looks for the files of the model `large-v3-turbo` (`mobiuslabsgmbh/faster-whisper-large-v3-turbo`) in the Hugging Face cache of the host. It reads only the file system and downloads nothing.
The Hugging Face cache is `$HF_HUB_CACHE`, else `$HF_HOME/hub`, else `$XDG_CACHE_HOME/huggingface/hub`, else `~/.cache/huggingface/hub`. The value of `local_model` is one of these values:

| Value | Meaning |
|---|---|
| `correct` | The model files are in the Hugging Face cache. |
| `absent` | The model files are not in the Hugging Face cache. |

An absent, old or unknown local transcriber and an absent model are not problems, because the other commands do not use them. They do not count in `problems`.
For each of them, the `optional` list gives one action with the command that installs the program or gets the model:

```
optional[2]: "For `transcript --local`, install whisper-ctranslate2 0.5.9 or newer: `uv tool install whisper-ctranslate2`. Without uv, use `pipx install whisper-ctranslate2`.","For `transcript --local`, get the model large-v3-turbo (approximately 1.6 GB) one time: `uvx --from huggingface_hub hf download mobiuslabsgmbh/faster-whisper-large-v3-turbo`."
```

The cache check makes the cache directory if it does not exist, writes one test file in it and removes the file.
`cache.directory` is the cache directory. See [Cache](#cache). The value of `cache.state` is one of these values:

| Value | Meaning |
|---|---|
| `writable` | The command wrote and removed the test file. |
| `not writable` | The command cannot make the directory or write the file, for example in a read-only file system. |

A cache that is not writable is a problem. Its action tells the user to permit writes to the directory, or to set `XDG_CACHE_HOME` to a writable directory.

Each problem has one action. An action gives the Homebrew command and an alternative for a host without Homebrew.
Each action occurs one time. An absent `yt-dlp` also makes `yt-dlp-ejs` absent, and both have the same install command. Thus only the `yt-dlp` action shows.
After an action, the help line tells the agent to run the same form of `doctor` again.
`problems` is the number of actions, and it is the last line.
Each result has exit code 0, because the examination completed. Progress goes to stderr.

```
programs[5]{program,purpose,version,state}:
  yt-dlp,downloader,2026.10.26,correct
  yt-dlp-ejs,JavaScript component,0.8.0,correct
  deno,JavaScript runtime,2.9.8,correct
  ffmpeg,frame cutter,9.0.2,correct
  whisper-ctranslate2,local transcriber (optional),0.5.9,correct
reachability: correct
captions: no refusal in the record (doctor sends no caption request)
frame_labels: correct
stream_frames: correct
local_model: correct
cache:
  directory: ~/.cache/youtube-axi
  state: writable
help[2]: Run `youtube-axi video <video>` to see the metadata and the signals of a video,Run `youtube-axi --help` to see the commands
problems: 0
```

An absent frame cutter and a bot check give this output with exit code 0:

```
programs[5]{program,purpose,version,state}:
  yt-dlp,downloader,2026.10.26,correct
  yt-dlp-ejs,JavaScript component,0.8.0,correct
  deno,JavaScript runtime,2.9.8,correct
  ffmpeg,frame cutter,none,absent
  whisper-ctranslate2,local transcriber (optional),0.5.9,correct
reachability: bot check
captions: no refusal in the record (doctor sends no caption request)
frame_labels: not checked
stream_frames: not checked
local_model: correct
cache:
  directory: ~/.cache/youtube-axi
  state: writable
actions[2]: "Install ffmpeg 9.0.2 or newer: `brew install ffmpeg`. Without Homebrew, use the package manager of the operating system.","YouTube demands sign-in from this host, or limits its requests, and gives no end time. Wait, or use a different network."
help[1]: Run `youtube-axi doctor` again after each action
problems: 2
```

A sandbox without network access and with a read-only file system gives this output with exit code 0:

```
programs[5]{program,purpose,version,state}:
  yt-dlp,downloader,2026.10.26,correct
  yt-dlp-ejs,JavaScript component,0.8.0,correct
  deno,JavaScript runtime,2.9.8,correct
  ffmpeg,frame cutter,9.0.2,correct
  whisper-ctranslate2,local transcriber (optional),0.5.9,correct
reachability: network failure
captions: no refusal in the record (doctor sends no caption request)
frame_labels: correct
stream_frames: correct
local_model: correct
cache:
  directory: ~/.cache/youtube-axi
  state: not writable
actions[2]: Examine the network connection of this host. A sandbox without network access is a possible cause. Permit network access for youtube-axi.,"Permit writes to the cache directory, or set `XDG_CACHE_HOME=<writable directory>` for each command."
help[1]: Run `youtube-axi doctor` again after each action
problems: 2
```

`doctor --offline` on a correct host gives this output with exit code 0. The progress line is `doctor: examining the programs and the cache`.

```
programs[5]{program,purpose,version,state}:
  yt-dlp,downloader,2026.10.26,correct
  yt-dlp-ejs,JavaScript component,0.8.0,correct
  deno,JavaScript runtime,2.9.8,correct
  ffmpeg,frame cutter,9.0.2,correct
  whisper-ctranslate2,local transcriber (optional),0.5.9,correct
reachability: not checked
captions: no refusal in the record (doctor sends no caption request)
frame_labels: correct
stream_frames: correct
local_model: correct
cache:
  directory: ~/.cache/youtube-axi
  state: writable
help[2]: Run `youtube-axi video <video>` to see the metadata and the signals of a video,Run `youtube-axi doctor` to also examine the network
problems: 0
```

## `search`

Finds videos for a query. Use it when the user has a topic but no video.
The command makes one search request and gets no metadata of each result. It does not keep the results in the cache, because a search result changes with time.
To search for a word that starts with `-`, put `--` before it: `youtube-axi search -- -ish words`.

| Flag | Default | Meaning |
|---|---|---|
| `--limit <n>` | 5 | Show a maximum of `n` results, from 1 to 20 |

```
query: dough rest between folds
results[5]{id,title,channel,duration,views}:
  Chapters001,How We Rest the Dough Between Folds,Nia Brooks,"11:22",1213517
  aBcDeFgHi01,Mara Fenn on Preferment Jars,Lunar Bench Notes,"2:15",3965
  kLmNoPqRs02,How a Loose Speck of Flour Almost Stopped the Bake From Landing,North Orbit Hobby,"11:45",99
  uVwXyZ12303,Bake Day - Kitchen We Have Another Problem,Lunar Bench Notes,"1:12",1569
  z9y8x7w6v04,The Bench Had to Hack Its Own Timer to Save the Loaf,Signal Shelf Media,"13:08",268
help[3]: Run `youtube-axi video Chapters001` to see the metadata and the signals of the first result,Run `youtube-axi channel UC0000KitchenBenchmark01` to see the creator of the first result,Run `youtube-axi search dough rest between folds --limit 20` to see up to 20 results
```

- `query` is the words of the command line, with one space between them.
- The results are in the order of YouTube, the most relevant first. YouTube gives only videos, not channels or playlists.
- `channel` is the channel name. `duration` is `m:ss` or `h:mm:ss`. `views` is the view count.
- A field that the source does not give is `unknown`, for example the duration of a live stream.
- The video hint and the channel hint name the first result. The channel hint uses the channel ID of the result, so `channel` does not request the video metadata first.
  A result without a channel ID gives the channel hint with the video ID.

### Fields of a result

The default row is `{id,title,channel,duration,views}`. The command does not offer `--fields` or a second table.

- `channel` is necessary, because the results come from different creators. The agent judges a source by its creator.
- `views` is in the row. One request gives it, and it helps the agent to select a video.
  In the recorded search, the views of 5 results were 99, 268, 1569, 3965 and 1213517. The titles of the first and the last result are almost the same.
- The age of a video is not in the row. The search response gives no upload date (`timestamp` and `upload_date` are `null`).
  Only the metadata of each result gives the date, and the command makes one request for each search. `video <id>` shows the date of one result.

### Limit

- The command shows a maximum of 5 results. `--limit <n>` changes the maximum, from 1 to 20. Another value is a usage error with exit code 2.
- YouTube gives no total for a search. Thus the output says `results[<n>]` and not `<n> of <total>`.
- When the command shows `n` results and `n` is less than 20, a hint gives `--limit 20`. Fewer results than the limit means that YouTube has no more results.

### Empty results

A query without a result is a success with exit code 0.

```
query: qzxvwkjplm zzxqvbnmlk
results: []
found: 0 (YouTube has no video for this query)
help[1]: Run `youtube-axi search <other words>` with fewer or different words
```

### Usage errors

| Case | Message |
|---|---|
| No query | `<query>... is required` |
| Only spaces in a word | `a <query> cannot be empty` |
| `--limit` below 1 or above 20 | `--limit needs a whole number from 1 to 20` |

### Errors

A downloader failure uses the table in [Downloader failures](#downloader-failures), with this change for a search:

| Case | Message |
|---|---|
| A row whose message is about a video | `cannot get the search results`, with the `doctor` hint |
| The response is not valid | `YouTube gave search results that are not valid`, with the hints of [Data that is not valid](#data-that-is-not-valid) |

The other rows keep their hints, for example the wait of a request limit.

### Decisions

- **No search for the newest videos.** The command has no `--newest` flag.
  In January 2026, YouTube removed the sort by upload date from its search filters. Only a filter for a period (today, this week, this month, this year) remains.
  `yt-dlp` 2026.10.26 has no `ytsearchdate` prefix: its YouTube search extractors are `youtube:search` and `youtube:search_url` only.
  The YouTube Data API `search.list` has `order=date`, but it needs an API key. The newest videos of one creator are in `channel`.
  If a need appears, the form is `search <query>... --within <period>`, with the upload-date filter (`sp=`) of a `youtube.com/results?search_query=...` URL.
- **No search inside one channel.** The command has no `--channel` flag.
  No current task needs it: `channel` shows the 10 most recent videos of a creator, and `search <creator> <topic>` puts the creator in the query.
  Comparable tools put a scope in a separate flag: `gh search` has `--owner` and `--repo`, and `search.list` has `channelId`.
  If a need appears, the form is `search <query>... --channel <channel>`, with one flat request on `https://www.youtube.com/<channel>/search?query=<query>`.

## `video`

Shows the metadata, the signal list and the chapters of one video.

| Flag | Default | Meaning |
|---|---|---|
| `--full` | off | Show the complete description |

Without `--full`, the command shows a maximum of 500 characters of the description.
`description_size` gives the total size.
`video` sends no caption request. The caption track and its kind come from the metadata. The caption size comes from a track in the cache, after `transcript` or `find` read it. See [Caption requests](#caption-requests).

```
video:
  id: Chapters001
  title: How We Rest the Dough Between Folds
  channel: Nia Brooks
  duration: "11:22"
  uploaded: 2017-08-31
  views: 1213516
  description: The dough almost never reaches the oven without a careful rest ...
  description_size: 497 chars
signals:
  captions: en (automatic) size not read
  chapters: 9
  heatmap: 100 points
  comments: about 1600 total (YouTube can round it) and timestamps not read
  storyboard: 160x90 and 1 frame per 4.9 s
  stream: available
chapters[9]{n,start,title}:
  1,"0:00",The sticky starter jar
  ...
help[5]: Run `youtube-axi transcript Chapters001` to read the transcript,Run `youtube-axi find Chapters001 <term>` to find the times of a word in the transcript and the description,"Run `youtube-axi channel Chapters001` to see the creator description, links and recent videos",Run `youtube-axi comments Chapters001` to see the top comments and the timestamps that they cite,"If you can read images, run `youtube-axi frames Chapters001 --by auto` to see 12 frames of 160x90 from the heatmap on 1 contact sheet, about 57000 bytes"
```

The image hint is the last hint. It names `--by auto` and the method that `auto` uses for the video. It has the frame count, the frame size, the file count and an estimated byte size. See [Image cost](#image-cost).
A video without a [usable storyboard](signals.md#usable-storyboard) gets the full-size image hint when the stream is usable. It names the full-size frames of `auto` with the default `--max` of `--full-size`, and their cost:

```
"If you can read images, run `youtube-axi frames SmallVid001 --full-size` to see 4 full-size frames of 1280x720 at equal intervals, cut from the video stream, about 2000000 bytes"
```

A video without a usable storyboard and without a usable stream has no image hint.

A video with captions has the `transcript` hint first. A video without captions does not have it.
The `find` hint comes next, also for a video without captions, because `find` also examines the description.

After `comments` for the video, the signal gives the number of comments with timestamps, and the hint names `--timestamps`:

```
  comments: "about 1600 total, 7 with timestamps in the top 100"
...
help[4]: Run `youtube-axi transcript Chapters001` to read the transcript,Run `youtube-axi find Chapters001 <term>` to find the times of a word in the transcript and the description,"Run `youtube-axi channel Chapters001` to see the creator description, links and recent videos",Run `youtube-axi comments Chapters001 --timestamps` to see the 7 comments that cite a timestamp
```

A cut description adds `500 shown` and one more hint before the `channel` hint:

```
  description_size: 1604 chars and 500 shown
...
help[5]: Run `youtube-axi transcript ManualCap01` to read the transcript,Run `youtube-axi find ManualCap01 <term>` to find the times of a word in the transcript and the description,Run `youtube-axi video ManualCap01 --full` to see the complete description,"Run `youtube-axi channel ManualCap01` to see the creator description, links and recent videos",Run `youtube-axi comments ManualCap01` to see the top comments and the timestamps that they cite
```

The other examples in this section do not show the image hint.
When the comments of the video are off, `video` gives no `comments` hint.

### Time of a URL

A `<video>` URL with a time, for example `https://www.youtube.com/watch?v=Chapters001&t=90s`, gives two hints first:

```
help[7]: "Run `youtube-axi transcript Chapters001 --from 1:30` to read the transcript from 1:30, the time of the URL","If you can read images, run `youtube-axi frames Chapters001 --at 1:30` to see 5 frames of 160x90 near 1:30 on 1 contact sheet, about 25000 bytes",Run `youtube-axi transcript Chapters001` to read the transcript,...
```

The `transcript` hint is only for a video with captions. The `frames` hint is only for a usable storyboard, with "If you can read images".
A time at or after the end of the video gives neither hint. The other commands operate on the video and do not use the time.

### Live streams

The `live_status` field of the metadata gives the state of a live stream or a premiere.
For the states `is_live`, `is_upcoming` and `post_live`, `video` shows the metadata with a `live` field after `channel`. The exit code is 0.
Each signal is `not read (<cause>)`, and the view has no chapters table. The command does not read the stream, the captions, the storyboard or the comments.

```
video:
  id: LiveNow0001
  title: Proofing chat around the clock (a fixture of a live stream)
  channel: Nia Brooks
  live: now
  duration: unknown
  uploaded: 2026-11-13
  views: 1520
  description: "Music and talk about dough, live all day. This fixture is made by hand from Chapters001."
  description_size: 88 chars
signals:
  captions: not read (the video is live now)
  chapters: not read (the video is live now)
  heatmap: not read (the video is live now)
  comments: not read (the video is live now)
  storyboard: not read (the video is live now)
  stream: not read (the video is live now)
help[2]: "No command of youtube-axi reads the captions, the frames or the comments of a video while it is live","Run `youtube-axi channel LiveNow0001` to see the creator description, links and recent videos"
```

`LiveNow0001` is a fixture made by hand, with `live_status` `is_live` and `duration` null.

| `live_status` | `live` field | Cause in the signals | First hint |
|---|---|---|---|
| `is_live` | `now` | `the video is live now` | `No command of youtube-axi reads the captions, the frames or the comments of a video while it is live` |
| `is_upcoming`, with `release_timestamp` | `not started; it starts at <YYYY-MM-DD HH:MM> UTC` | `the video has not started` | `Run the same command again after the stream ends` |
| `is_upcoming`, without `release_timestamp` | `not started; the start time is not known` | `the video has not started` | `Run the same command again after the stream ends` |
| `post_live` | `ended a short time ago; YouTube has not processed the stream` | `the live stream ended a short time ago and YouTube has not processed it` | `Run the same command again later, after YouTube processes the stream` |

The `--full` hint follows when the description is cut. The `channel` hint is last.
A video with a different `live_status`, for example `not_live` or `was_live`, has no `live` field.

The command does not keep the metadata of a live video in the cache. The state changes when the stream starts or ends, and the cache has no expiry. Thus each command requests the metadata again.

`transcript`, `find`, `frames` and `comments` stop with exit code 1 and an error that names the state. See [Live states](#live-states). `channel` operates, because it needs only the channel of the video.

Decision: `video` shows the metadata of a live video, not an error.

- The downloader gives complete metadata for a live stream: the title, the channel and the description, with `live_status` `is_live`.
- An agent that has a link from a user needs the title and the channel, and a clear statement of what the tool cannot do now.
- Comparable tools report the state as a field of the metadata. The YouTube Data API gives `snippet.liveBroadcastContent` (`live`, `upcoming` or `none`) and `liveStreamingDetails.scheduledStartTime`. The downloader gives `live_status` and `release_timestamp` for a live stream.
  For a stream that has not started, the downloader gives the metadata only with `--wait-for-video` or `--ignore-no-formats-error`. The downloader call of this tool has neither flag. Thus the downloader refuses that metadata, and `video` gives the error of [Live states](#live-states).
- The transcript, the heatmap, the chapters and the frames do not exist while a video is live. Thus each signal says `not read` with the state, and the other commands give the state as an error.

Decision: `video` does not show the age restriction as a field.

- The age-restricted fixture `AgeRestrict` (`age_limit` 18, `availability` `needs_auth`) gives all its data without sign-in.
- Each signal already gives its own state and cause. When YouTube withholds data because of the age, the downloader message gives the error `this video is restricted by age and needs sign-in`.
- A field that cannot tell which data, if any, YouTube withholds tells the agent nothing that it can act on. No task needs it now.

### Signals

Each signal has a value. An absent signal has an explicit zero and a cause.

| Signal | Present | Absent |
|---|---|---|
| `captions` | `<language> (<kind>) <n> chars`, or `<language> (<kind>) size not read` before a command reads the track, with ` and <m> other manual tracks` when the video has more manual tracks, or `; the video language is not known, other manual tracks: <codes>` (see [Track selection](#track-selection)) | `0 tracks (the video has no captions)`, `<language> (<kind>), not available now (<cause>)`, or `<language> (automatic) 0 chars of speech (the captions contain only sound markers)` |
| `chapters` | `<n>` | `0 (the creator added no chapters)` |
| `heatmap` | `<n> points` | `0 points (YouTube has no replay data for this video)` |
| `comments`, before `comments` runs | `about <n> total (YouTube can round it) and timestamps not read` | `no total in the metadata and timestamps not read` |
| `comments`, after `comments` runs | `about <n> total, <k> with timestamps in the top <m>` | `0 (comments are off for this video)` or `0 (YouTube gave no comment for this video)` |
| `storyboard` | `<width>x<height> and 1 frame per <seconds> s` | `none (YouTube made no seek-bar images for this video)` |
| `stream` | `available` | `none (the video has DRM)` or `none (YouTube gave no video format)` |

- `<kind>` is `manual`, `automatic` or `translation`. A translation is a machine translation of an automatic track by YouTube.
- `<language>` is the language code of the track without its ID suffix. Some manual tracks have a key with an ID suffix of 11 characters, for example `en-RelVidEn001`. The language of that key is `en`.
- The caption track is the track of the video language. See [Track selection](#track-selection).
- The caption size is the number of characters of the caption text, after `transcript` removes the rolling duplicates and the sound markers. It is equal to the `size` of `transcript` and to the text of `transcript --full`.
- `size not read` tells that the video has the track, but no command read it yet. `video` sends no caption request. `transcript` and `find` read the track, and then `video` gives its size. See [Caption requests](#caption-requests).
- While a refusal of a caption request is new, a track that is not in the cache is `not available now` with the cause of the refusal record, for example `en (automatic), not available now (YouTube refused a caption request from this host at 2026-11-13 08:00 UTC; the next caption request is at 2026-11-13 14:00 UTC)`.
- `0 chars of speech` tells that the automatic captions have text, but each text is a sound marker. See [Sound markers](#sound-markers).
- `not available now` tells that the video has the track, but the command cannot get the track now. The other signals and commands operate.
  The cause is `YouTube returned no data` for an empty response, `YouTube returned caption data that is not valid`, or a message of [Downloader failures](#downloader-failures).
  For example: `captions: en (automatic), not available now (YouTube returned no data)`.
  For a translation that YouTube refuses, the cause is `YouTube refused the machine translation`. See [Languages](#languages).
- The storyboard values come from the largest storyboard format of this video.
- `video` reads the comments only from the cache. It makes no comment request. `<m>` is the number of comments in the cache.
- Without a total in the metadata, the signal starts with `no total in the metadata`, for example `no total in the metadata, 0 with timestamps in the top 3`.

### Cache

The command gets the metadata once. `transcript` and `find` get the caption track once.
The commands keep them in `$XDG_CACHE_HOME/youtube-axi/<video id>/`. Without `XDG_CACHE_HOME`, the cache is `~/.cache/youtube-axi/`.
A second call for the same video makes no request.

| File | Content |
|---|---|
| `info.json` | The metadata |
| `captions.<language>.json3` | The caption track |
| `comments.json` | The top comments and their timestamps, from `comments`. See [Comment cache](#comment-cache). |

- The cache has no expiry. Run `youtube-axi cache clear` to get new data.
- Caption and stream URLs in the metadata expire after some hours. A command that needs a URL from old metadata gets new metadata first.
- When the caption track of a cached video is absent, `video` sends no request. `transcript` and `find` request the track with the URL of the cached metadata, or get new metadata first when that URL expired.
- The command does not keep a caption response that is empty or not valid. The next `transcript` or `find` for the video requests the track again.
- The record of caption requests, `caption-requests.json`, is in the cache directory. See [Caption requests](#caption-requests).
- The command treats a cached file that is not valid as absent. This includes a file that is not JSON, and a field with the wrong type, for example `"chapters": "x"`.
  The command then gets the data again one time. When the new data is also not valid, the command stops with the error of [Data that is not valid](#data-that-is-not-valid).

## `cache`

`youtube-axi cache` shows the cache directory, the number of videos, the number of channels and the size in bytes.
A channel directory has the channel ID as its name, for example `UC0000KitchenBenchmark01`. It is not a video.
Each other directory is a video, also a directory with data that is not valid. `cache clear` removes it, and its bytes are in `bytes`.
A video directory also contains the local transcript, `transcript.local.json`, when `transcript --local` made one. Its bytes are in `bytes`, and `cache clear` removes it. The audio of a local transcript is never in the cache.
The home view gives the same number in `cached`.

| Flag | Default | Meaning |
|---|---|---|
| `--list` | off | Also list each cached video, newest first |

```
cache: ~/.cache/youtube-axi
videos: 1
channels: 1
bytes: 915318
help[2]: Run `youtube-axi cache --list` to see the id and the title of each cached video,Run `youtube-axi cache clear` to remove the cache
```

`cache` gives the `cache --list` hint when the cache has a video.
`cache --list` adds the `list` table, with one row for each video in `videos`, newest first. The table is not cut. `cache clear` does not accept `--list`.
A video with metadata that is not valid has the title `unknown (the cached metadata is not valid)`.
`--list` is a flag, not a command such as `cache list`, because it adds a table to the same view.

```
cache: ~/.cache/youtube-axi
videos: 2
channels: 1
bytes: 915318
list[2]{id,title}:
  Chapters001,How We Rest the Dough Between Folds
  ManualCap01,Mara Quill - Soft Rain on the Copper Roof (Official Video)
help[1]: Run `youtube-axi cache clear` to remove the cache
```

`youtube-axi cache clear` removes the cache directory. It reports what it removed.
It keeps the record of caption requests, `caption-requests.json`, because the record is about the limit of the host, not about the data of a video. See [Caption requests](#caption-requests).

```
cleared: ~/.cache/youtube-axi
videos: 1
channels: 1
bytes: 915318
```

An empty or absent cache is a success with exit code 0, for example a second `cache clear`. The `note` line tells that the command changed nothing:

```
cleared: ~/.cache/youtube-axi
videos: 0
channels: 0
bytes: 0
note: the cache was already empty (no-op)
```

The output keeps the same fields, so that an agent reads both results in the same way. The tool acknowledges a state that already exists.

## `transcript`

| Flag | Default | Meaning |
|---|---|---|
| `--chapter <n>` | none | Show one chapter |
| `--from <time>`, `--to <time>` | none | Show one time range |
| `--full` | off | Show the complete transcript |
| `--lang <code>` | the language of the video | Select the caption language |
| `--timestamps` | off | Put a timestamp before each paragraph |
| `--retry` | off | Send the caption request now, also in the wait after a refusal. Use it only after a change of the network. See [Caption requests](#caption-requests). |
| `--local` | off | Make a transcript on this machine from the audio of the video, or read the local transcript from the cache. It sends no caption request. See [Local transcript](#local-transcript). |

Shows the transcript of one video from the caption track. Only `--local` transcribes audio.
`transcript` gives the language and the kind of the track. `size` gives the total size and the size that the command shows.
`shown` gives the part, when the command does not show the complete transcript.

```
transcript: en-US (manual)
size: 20513 chars and 4998 shown
shown: "chapters 1-7, 0:00-5:31"
text[14]: "welcome to the quiet desk series where we mend a bent brass lamp arm with hand tools ...",...
chapters[12]{n,start,title,chars}:
  8,"5:31",Why a warm cord matters,1506
  9,"7:04",Mixed torque checks,955
  ...
help[2]: Run `youtube-axi transcript Chapters003 --chapter 8` to read the next chapter,Run `youtube-axi transcript Chapters003 --full` to read all 20513 chars (about 5100 tokens)
```

`--timestamps` puts the start time of the paragraph before its text, for example `"0:36 this quiet bake is the kindest morning ritual for tired cooks ..."`.

With `--timestamps`, the last hint is the frame hint for the start of the first paragraph that the command shows.
It has the same rules as the [frame hint of `find`](#frame-hint).

```
"If you can read images, run `youtube-axi frames Chapters001 --at 0:36` to see 5 frames of 160x90 near 0:36 on 1 contact sheet, about 25000 bytes"
```

### Parts

- Without a range flag, the command shows the complete transcript when it has a maximum of 6000 characters.
- For a longer transcript with chapters, it shows whole chapters from the start while the total stays at or below 6000 characters. It always shows a minimum of one chapter, also when the first chapter has more than 6000 characters. It does not cut a chapter.
  `shown` gives the range, for example `chapters 1-7, 0:00-5:31`. For one chapter, `shown` gives its title, for example `chapter 1, 0:00-0:36, The sticky starter jar`.
  `chapters` gives the start, the title and the size of each chapter after the range. The hint gives the next chapter.
- When a longer transcript has no chapters, the command shows the first paragraphs, to a maximum of 6000 characters.
  The hint gives `--from` and `--to` for the next part, of approximately the same size.
- `--full` shows the complete transcript.
- `--chapter <n>` shows chapter `n`. The first chapter is 1. The hint gives the next chapter. The command shows the complete chapter, also when it has more than 6000 characters.
- `--from <time>` and `--to <time>` show the captions that start in this range. `--from` without `--to` continues to the end. `--to` without `--from` starts at `0:00`.
  The hint gives the next part, of the same duration.
  The range has the same limit of 6000 characters. See [Range limit](#range-limit).
- `shown` gives the chapter or the range that you asked for, with the times that you gave. The text can start and end some seconds outside it. See [Whole sentences](#whole-sentences).
- Each hint keeps `--lang` and `--timestamps`.
- The `--full` hint gives the size in characters and the approximate number of tokens, for example `to read all 20513 chars (about 5100 tokens)`.
  The number of tokens is the number of characters divided by 4, rounded to the nearest 100 (minimum 100).
  4 characters for each token is the rule of thumb for English text that OpenAI gives in [What are tokens and how to count them](https://help.openai.com/en/articles/4936856-what-are-tokens-and-how-to-count-them). A tokenizer of a different model can give a different number. Thus the hint says `about`.
- After the last chapter, the command gives no `--full` hint, because you read the transcript to its end.

### Whole sentences

`--chapter` and `--from`/`--to` show whole sentences at the two edges of the part.

- When the part starts in the middle of a sentence, the first paragraph also has the caption text from the start of that sentence. Its start time is the start of the caption piece where the sentence starts.
- When the part ends in the middle of a sentence, the last paragraph also has the caption text to the end of that sentence.
- The end of a sentence is `.`, `!`, `?` or `…`, also with a closing quotation mark or bracket after it, before a space or at the end of a caption piece. The start and the end of the caption track are also edges of a sentence.
- The text extends a maximum of 30 seconds of captions before the start and after the end. When no sentence edge is in these 30 seconds, the part starts or ends with the first or the last caption that starts in the range, as without this rule. Thus a track with one period in ten minutes does not add ten minutes of text.
- When the captions have no `.`, `!`, `?` or `…`, for example most automatic captions, the command does not extend the text.
- Two adjacent chapters or ranges can thus show the same sentence: the end of one and the start of the next. This is intended. Each part can be read alone.
- `size` counts the text that the command shows, with the added text. `shown` gives the range that you asked for.
- The command does not change the chapter times of `video`. The parts of the default view and the sizes in the `chapters` table do not have the added text.

### Range limit

A range of `--from`/`--to` shows a maximum of 6000 characters, as the default view.

- When the text of the range has more than 6000 characters, the command shows whole paragraphs from the start of the range, to 6000 characters and a minimum of one paragraph.
  `shown` gives the shown part and the range that you asked for, for example `0:00-6:10 of 0:00-22:00 (the limit is 6000 chars)`.
- The hint gives the next part: `--from <the start of the next paragraph> --to <the end that you asked for>`. Without `--to`, the hint has only `--from`.
- `--full` shows the complete transcript.

Decision: the limit applies to an explicit range, because an agent that gives a range does not know its size before the call.
`gh issue list --search` also keeps its default `--limit` of 30, and only `--limit` changes it.
Tools without a default limit, such as `kubectl logs --since`, `journalctl --since` and `git log --since`, send their output to a person, a pager or a file, not to the context of an agent.
The AXI standard says to truncate by default and to tell the agent how to get the full version.
A chapter has no such limit: its size is in the `chapters` table of the default view, and the default view also shows a long first chapter completely.

### Empty range

A chapter or a range that has no caption text is a definite state with exit code 0:

```
transcript: en (automatic)
size: 3775 chars and 0 shown
shown: "11:20-11:22"
text: "0 caption lines in this range; the nearest caption is at 3:48"
help[2]: "Run `youtube-axi transcript Chapters001 --from 3:48 --to 4:48` to read the captions nearest to this range",Run `youtube-axi transcript Chapters001 --full` to read all 3775 chars (about 900 tokens)
```

- The nearest caption is the caption piece with the start time nearest to the range, before or after it.
- The hint reads from that time, for the duration of the range and a minimum of one minute. When that passes the end of the video, the hint has only `--from`.
- The hint for the next chapter or part follows, when there is one. After the last chapter, there is no `--full` hint.

### Paragraphs

- The command removes the rolling duplicates of automatic captions. A line that shows again in the next caption event shows one time.
- The command removes the sound markers of automatic captions. See [Sound markers](#sound-markers).
- A new paragraph starts after a pause of 2 seconds, and before a paragraph has more than 500 characters.
- A new paragraph also starts at the start of each chapter, and at `--from` and `--to`.
- Each paragraph has a start time. The size of a part is the number of characters of its paragraphs, with one space between two paragraphs.

### Sound markers

Automatic captions contain sound markers. The command removes them from automatic captions when it makes the paragraphs. Thus `transcript`, `find`, the `moments` of `frames` and the caption size of `video` contain speech only.

- A sound marker is text in square brackets that contains only words of letters, with spaces, hyphens or apostrophes between the words. Examples: `[music]`, `[Music]`, `[applause]`, `[laughter]`, `[snorts]`, `[music playing]`.
- The speaker-change marker `>>` is also a sound marker when it is a separate word.
- Bracket text with a character that is not a letter stays, for example `[ __ ]` for a removed word.
- Manual captions keep all markers, because a person wrote them.
- An event that contains only markers is not part of a paragraph.

Automatic captions that contain only sound markers give this output with exit code 0:

```
transcript: en (automatic)
size: 0 chars of speech (the captions contain only sound markers)
help[1]: Run `youtube-axi video <video>` to see the description and the chapters
```

### Usage errors

Each of these is a usage error with exit code 2:

- `--chapter` together with `--from` or `--to`
- `--full` together with `--chapter`, `--from` or `--to`
- A `<time>` that is not seconds, `m:ss` or `h:mm:ss`, or a chapter number that is not a positive integer
- `--from` that is not before `--to`
- A `--from` at or after the end of the video, or a `--to` after the end of the video
- A chapter number that the video does not have

The last two errors have a hint with the valid range and a command that operates. The other errors have the `transcript --help` hint.

| Case | Hint |
|---|---|
| A chapter that the video does not have | `This video has chapters 1 to 9; run youtube-axi transcript Chapters001 --chapter 9 to read the last chapter` |
| A chapter of a video without chapters | `This video has no chapters; run youtube-axi transcript ManualCap01 to read it from the start` |
| A `--from` at or after the end | `The video ends at 11:22; give --from a time before the end, for example youtube-axi transcript Chapters001 --from 11:21` |
| A `--to` after the end | `The video ends at 11:22; run youtube-axi transcript Chapters001 --from 1:00 --to 11:22`, with the `--from` of the command line |

### Track selection

A video has three types of caption tracks:

- Manual tracks, in `subtitles` of the metadata.
- The original automatic track: the automatic track of the speech of the video. It is the `-orig` key in the video language, for example `en-orig`. Without that key, it is the first `-orig` key, then the first automatic key that is not a translation.
- Translations: the other automatic keys in other languages. Most are machine translations by YouTube. Some are the automatic tracks of audio that YouTube dubbed.

A key can have more than one `json3` URL. A URL with the `tlang` parameter asks YouTube for a machine translation. The command uses a URL without `tlang` before a URL with `tlang`. A key with only `tlang` URLs is a translation, and its kind is `translation`.

Without `--lang`, the command selects the track that is most likely in the language of the video. It uses the evidence of the metadata in this order:

1. The `language` field. The language match compares the primary subtag, for example `en` for `en-US`. The command selects the first track in this order:
   1. A track in the video language that is not an `-orig` key, a manual track before an automatic track
   2. An `-orig` track in the video language
   3. A manual track
   4. The original automatic track
2. When `language` is null: the language of the original automatic track, because YouTube makes that track from the audio. The command selects a manual track in that language. When no manual track has that language, it selects the original automatic track.
3. When `language` is null and the video has no original automatic track: the first manual track.

The command does not select a translation without `--lang`.

A local transcript in the cache changes the selection. See [Local transcript](#local-transcript).
In each step, a key without an ID suffix comes before a key with an ID suffix, for example `es` before `es-ES-RelVidEs001`. Then the order of the metadata applies. The output shows a key with an ID suffix without the suffix.

For example, `ManualCap02` has the manual keys `en-RelVidEn001`, `en-RelVidEn002`, `en-US-RelVidUs001`, `ja`, `es` and `es-ES-RelVidEs001`, and `language` is null.
Its automatic keys have no `json3` track, so the video has no original automatic track. Thus step 3 applies, and the command selects `ja`, the first key without an ID suffix.
The metadata has no other evidence of the language of the audio.

In step 3, the language of the selected track can be wrong. Thus the `captions` signal and the `transcript` line say that the video language is not known, in place of the count of other manual tracks.
They list the language codes of the other manual tracks without ID suffixes, each code one time, in the order of the metadata. They show a maximum of 8 codes, then `and <n> more`.
`transcript` without `--lang` also gives a hint with `--lang` and the first other code. In steps 1 and 2, the signal gives the count, for example `and 5 other manual tracks`.

```
  captions: "ja (manual) 20 chars; the video language is not known, other manual tracks: en, en-US, es, es-ES"
```

```
transcript: "ja (manual); the video language is not known, other manual tracks: en, en-US, es, es-ES"
...
help[1]: Run `youtube-axi transcript ManualCap02 --lang en` to read the captions in another language
```

### Languages

- Without `--lang`, the command uses the caption track of `video`.
- `--lang` compares the primary language subtag. Thus `en-US` agrees with `en`.
  An exact key comes first. Then a key whose code without the ID suffix is the requested code. Then a track that is not a translation comes before a translation, and an `-orig` key comes last. Then a manual track comes before an automatic track, and a key without an ID suffix before a key with one.
  Thus `--lang es` selects the key `es` before `es-ES-RelVidEs001`, and `--lang es-ES` and `--lang en` select `es-ES-RelVidEs001` and `en-RelVidEn001`, because the video has no plain key `es-ES` or `en`.
- The command does not translate. A translation comes from YouTube.
- The command gets a different track one time and keeps it in the cache as `captions.<language>.json3`. A second call makes no request.
- When the caption URL in the cached metadata is past its `expire` time, the command gets new metadata first.

A language that the video does not have gives this output with exit code 0.
`languages` lists only the manual tracks and the original automatic track. `translations` gives the number of translations. A video without translations has no `translations` field.

```
transcript: 0 caption tracks in zz for this video
languages[2]: en-US,en-orig
translations: 175 (machine translations and dubbed audio by YouTube; --lang <code> selects one)
help[1]: Run `youtube-axi transcript Chapters003 --lang en-US` to read the captions in en-US
```

A video without captions gives this output with exit code 0:

```
transcript: 0 caption tracks for this video
help[2]: Run `youtube-axi video <video>` to see the description and the chapters,"Run `youtube-axi transcript <video> --local` to make a transcript on this machine from the audio, with no caption request; it takes approximately 1 to 2 min on the CPU"
```

The `--local` hint shows when the host has the local transcriber and its model. Without one of them, a hint to `doctor --offline` shows in its place. The metadata must have an audio format. See [Local transcript](#local-transcript).

A track that the command cannot get now gives the state of the `captions` signal, with exit code 0.
The command does not keep the response. The next call requests the track again. The hint keeps `--lang`.
In the wait after a refusal, the hints are different. See [Caption requests](#caption-requests).

```
transcript: "en (automatic), not available now (YouTube returned no data)"
help[1]: Run `youtube-axi transcript <video>` again later to request the captions again
```

YouTube can refuse a machine translation while it gives the original tracks. When YouTube refuses a translation, the cause is `YouTube refused the machine translation`.
The command does not tell that YouTube limits the host, and the refusal does not go into the record of caption requests. `--lang` requests only the selected track; it does not request the track of the video language first.
A network failure keeps its cause. The first hint gives the track of the video language.

```
transcript: "af (translation), not available now (YouTube refused the machine translation)"
help[2]: Run `youtube-axi transcript Chapters003` to read the captions in en-US (manual),Run `youtube-axi transcript Chapters003 --lang af` again later to request the captions again
```

### Local transcript

`transcript <video> --local` makes a transcript on this machine from the audio of the video. It sends no caption request.
Use it when YouTube refuses the caption requests of the host, or when the video has no captions.

```
transcript: "en (local transcript, model large-v3-turbo)"
made: "2026-11-13 08:00 UTC on this machine from the audio format 251-4 (8575890 bytes, downloaded in 6.7 s), transcribed in 125.0 s"
size: 1772 chars and 460 shown
shown: "1:00-2:00"
text[1]: "Steam can abort the crust plan if the lid stays closed too long. Keep a short memory of fold times on the kitchen card near the scale. ..."
help[2]: "Run `youtube-axi transcript Chapters001 --from 2:00 --to 3:00 --local` to read the next part",Run `youtube-axi transcript Chapters001 --full --local` to read all 1772 chars (about 400 tokens)
```

This is `transcript Chapters001 --local --from 1:00 --to 2:00`.

- Only `--local` starts a local transcript. No other command and no other flag starts it, also in the wait after a refusal.
- `--local` sends no caption request. It does not read or write the record of caption requests, and it does not wait for the spacing. Thus it operates in the wait after a refusal.
- The `transcript` line names the source: `local transcript, model large-v3-turbo`. The text is machine text that this host made. It can contain errors, and names can have an incorrect spelling.
- `made` gives the time, the audio format, the downloaded bytes, the download time and the transcription time.
- `--chapter`, `--from`/`--to`, `--full` and `--timestamps` show the parts of the local transcript. Their hints keep `--local`.
- The segments of the program are the units of a part. A chapter start and `--from` move to the start of the segment that contains them, so the text starts at that segment and never before it. A segment that starts before `--to` is part of the range. The rule of [Whole sentences](#whole-sentences) does not apply: the model can write no sentence punctuation, and then one sentence is the complete transcript. A segment is shorter than 30 s, so a part extends a maximum of one segment at each edge.
- Two adjacent ranges can show the same segment: the segment that contains the end of the first range starts the second range.
- The 6000-character limit takes whole paragraphs, and a paragraph starts at a segment.
- A moment of `frames` gets the text from the start of the segment that contains it.
- `--local` together with `--lang` or `--retry` is a usage error with exit code 2.
- A second `transcript --local` reads the local transcript from the cache. It sends no request.

The steps of the first `transcript --local`:

1. The command gets the metadata from the cache, or with one metadata request. The metadata request is not a caption request.
2. It selects the audio format: the smallest audio format whose `format_note` contains `original`. Without such a format, it selects the smallest audio format. The size is `filesize`, else `filesize_approx`, else the bitrate multiplied by the duration. Thus a dubbed track never replaces the original speech when YouTube marks the original track.
3. It writes a progress line on stderr, for example `youtube-axi: downloading the audio format 251-4 for a local transcript`.
4. The downloader gets the audio format into a temporary directory, with one new metadata request in the same run. Thus the stream URL is new, and no renewal of a refused URL is necessary.
5. A progress line gives the expected time and the time limit, for example `youtube-axi: making a local transcript of 11:22 of audio with the model large-v3-turbo; this takes approximately 2 to 4 min on the CPU (time limit 12 min)`. The frame cutter changes the audio to a mono 16 kHz WAV file.
6. The local transcriber reads the WAV file on the CPU: `whisper-ctranslate2 <wav> --model large-v3-turbo --device cpu --compute_type int8 --vad_filter True --output_format json --output_dir <directory> --local_files_only True`.
7. The command deletes the temporary directory with the audio and the WAV file, also after a failure.
8. The cache keeps only the segments, in `transcript.local.json` in the video directory: `model`, `language`, `made_at`, `audio_format`, `audio_bytes`, `download_seconds`, `transcribe_seconds` and `segments`, a list of `{start, end, text}`.

The cost is approximately 11 to 22 s of CPU time for each minute of audio on an 8-core desktop CPU. A video of 15 minutes takes approximately 3 to 6 minutes.
The time limit of the local transcriber is 120 s plus 2.5 times the slow estimate (22 s for each minute). The estimate and the hint use the duration of the metadata.

The tool never downloads the model. `--local_files_only True` stops the program before a download, and the command examines the model files first.

#### Which track the commands read

| Cache | `transcript`, `find`, the `text` of `frames`, the `captions` signal of `video` | `transcript --local` |
|---|---|---|
| A YouTube caption track and a local transcript | The YouTube caption track | The local transcript |
| Only a local transcript | The local transcript, with no request, also in the wait after a refusal | The local transcript |
| Only a YouTube caption track | The YouTube caption track | Makes a local transcript |
| No track | The YouTube caption track, with one caption request | Makes a local transcript |

`--lang` and `--retry` always select a YouTube caption track.

Decision: a YouTube caption track in the cache comes before a local transcript.

- A manual track comes from a person, and an automatic track comes from YouTube. A local transcript does not replace a text that an agent already read, so that two reads of the same command give the same text.
- A local transcript is made only when an agent asks for it with `--local`. Thus the YouTube track is in the cache only when a command read it before or after the local transcript. `--local` reads the local transcript at any time.
- When only the local transcript is in the cache, the commands read it with no request. A caption request for the same speech would add to the limit of the host.

#### Hints

In the wait after a refusal, and for a video without captions, `transcript` and `find` give the `--local` hint with its cost:

```
"Run `youtube-axi transcript Chapters001 --local` to make a transcript on this machine from the audio, with no caption request; it takes approximately 2 to 4 min on the CPU"
```

- The cost is a range: the duration multiplied by 11 s and by 22 s for each minute, and the hint says `approximately`, for example `approximately 3 to 6 min on the CPU`. A cost below 90 s is in seconds, rounded to 10 s, with a minimum of 10 s. A longer cost is in whole minutes. When the two ends are the same, the hint gives one value. Without a duration in the metadata, the estimate uses 60 minutes.
- The hint shows only when the local transcriber is on `PATH`, the model is in the Hugging Face cache, and the metadata has an audio format. Thus the command of the hint operates.
- Without the local transcriber or the model, `transcript --local` does not operate. Then `transcript` and `find` give a hint to `doctor --offline` in the same position, because `doctor` gives the install commands in its `optional` list. The hint has no cost. Without the local transcriber:

  ```
  "Run `youtube-axi doctor --offline` to see the command that installs the local transcriber; then `transcript --local` makes a transcript on this machine from the audio, with no caption request"
  ```

  With the local transcriber and without the model:

  ```
  "Run `youtube-axi doctor --offline` to see the command that gets the model (approximately 1.6 GB); then `transcript --local` makes a transcript on this machine from the audio, with no caption request"
  ```

- A video without an audio format gets none of these hints.

#### Errors

Each of these errors has exit code 1:

| Cause | Error | Hint |
|---|---|---|
| The local transcriber is not on `PATH` | `the local transcriber is absent` | `Run youtube-axi doctor --offline to see the command that installs the local transcriber` |
| The model is not in the Hugging Face cache | `the model large-v3-turbo of the local transcriber is not on this host, and the tool does not download it` | `Run youtube-axi doctor --offline to see the command that gets the model (approximately 1.6 GB)` |
| The metadata has no audio format | `this video has no audio format for a local transcript` | `Run youtube-axi video <video> to see the description and the chapters` |
| The local transcriber or the frame cutter fails, or the time limit ends | `cannot make the local transcript: <cause>`, for example `the local transcriber did not finish in the time limit of 746 s` or `the local transcriber stopped with exit code 1` | `Run youtube-axi doctor --offline to examine the local transcriber` |
| The program wrote no transcript that the tool can read | `cannot make the local transcript: the local transcriber wrote no transcript that the tool can read` | `Run youtube-axi doctor --offline to examine the local transcriber` |

A failure of the download is an error of the [downloader table](#downloader-failures). The command examines the program and the model before the download, so an absent part costs no download.
The errors do not name the program. `doctor` names it.

## Caption requests

YouTube limits the caption requests of each host (HTTP 429). A refused request can make the limit longer. All commands, agents and sessions on the host share one record of caption requests: `caption-requests.json` in the cache directory.

Only `transcript` and `find` send a caption request, one time for each track that is not in the cache. `search`, `video`, `comments`, `channel` and `frames` send no caption request. A track in the cache operates with no request, also in the wait after a refusal.

| Rule | Value |
|---|---|
| Spacing: the minimum time between two caption requests of the host, for the same video or for different videos | 60 s. No measurement gives a better value. |
| Order | One command at a time holds the record, from its first read to its last write, also across processes and sessions |
| Wait after the first refusal | 6 hours |
| Wait after each refusal that follows | 2 times the wait before, to a maximum of 48 hours: 12 hours, 24 hours, 48 hours |
| End of the wait | A caption request that YouTube does not refuse. Then the next refusal waits 6 hours again. |

### Spacing

When the last caption request of the host was less than 60 s ago, the command waits until 60 s passed, then sends the request. This applies also to the same video, for example a second `--lang`.
A command that needs a caption request holds the record of caption requests from its first read, through the spacing and the request, to its last write. Another command that needs a caption request at the same time, also in another session, waits until the first command ends. Thus parallel commands send their requests one at a time, 60 s apart, and after a refusal in one command the others send none.
The wait for another command and the spacing are one wait. A command that must wait for another command writes `youtube-axi: waiting for another youtube-axi command that sends a caption request` on stderr. A spacing longer than 2 s gives a progress line on stderr before the wait. A total wait longer than 2 s gives the `wait` field in the output:

```
wait: 45 s before the caption request, because the caption requests of this host go one at a time and 60 s apart
transcript: en (manual)
```

The command waits; it does not refuse.

### Wait after a refusal

A refused caption request goes into the record with its time. Until the end of the wait, no command sends a caption request for any video. Each command reports the state from the record, with exit code 0:

```
transcript: "en (automatic), not available now (YouTube refused a caption request from this host at 2026-11-13 08:00 UTC; the next caption request is at 2026-11-13 14:00 UTC)"
help[4]: Run `youtube-axi transcript Chapters001` after 2026-11-13 14:00 UTC to request the captions,"Run `youtube-axi transcript Chapters001 --local` to make a transcript on this machine from the audio, with no caption request; it takes approximately 2 to 4 min on the CPU",Run `youtube-axi transcript Chapters001 --retry` only after a change of the network; it sends one caption request now,"Run `youtube-axi comments Chapters001` or `youtube-axi channel Chapters001`; `video`, `comments`, `frames`, `channel` and `search` send no caption request and operate now"
```

- The times are in UTC. The state gives the time of the refusal and the time of the next caption request from the record. It gives no duration of the limit, because YouTube gives none.
- YouTube limits only the caption requests. The metadata, the comments, the storyboards, the search and the stream operate. Thus the last hint gives the commands that send no caption request.
- The second hint gives `transcript --local` with its cost, when the host has the local transcriber and its model. Without one of them, the hint gives `doctor --offline` in its place. A local transcript reads the speech from the audio stream, which operates in the wait. See [Local transcript](#local-transcript).
- A local transcript in the cache operates with no request in the wait. Then `transcript`, `find` and `frames` read it, and give no state of the refusal.
- `video` gives the same state in the `captions` signal, from the record, with no request. Its `transcript` hint and its `find` hint give the time of the next caption request, for example `Run youtube-axi transcript Chapters001 after 2026-11-13 14:00 UTC to read the transcript`. The `transcript --from` hint of a URL time also gives it.
- `find` gives the state in the `captions` field. Its first hint gives the time of the next caption request, for example `Run youtube-axi find Chapters001 abort after 2026-11-13 14:00 UTC to also examine the transcript`. The second hint gives `transcript --local`, when the host has the local transcriber and its model, and the next hint gives the commands that operate. Without one of them, the hint gives `doctor --offline` in its place. The `transcript` hint of a chapter line hit also gives the time.
- `frames`, `frames --at` and `frames --full-size` give the state in the `captions` line, and no `transcript` hint. See [Moments without captions](#moments-without-captions).
- `doctor` gives the state in its `captions` line, and the wait is a problem. See [`doctor`](#doctor).
- A hint never says "again later" in the wait, because the record gives the time.
- After the wait, the next command sends one request. When YouTube refuses it again, the next wait is 2 times longer.
- A refused machine translation does not go into the record. See [Languages](#languages). A second request for it waits for the spacing, so repeated commands send it at most one time in 60 s.
- `cache clear` keeps the record and its lock file, `caption-requests.lock`.

### `--retry`

`transcript <video> --retry` sends one caption request now, also in the wait. It is for a user who changed the network, for example to another connection. It waits for the spacing.

- When YouTube gives the track, the record has no refusal, and the next commands send requests again.
- When YouTube refuses it, the refusal goes into the record, and the next wait is 2 times longer.
- A track in the cache needs no request; `--retry` then sends none.

## `find`

Finds each term in the transcript and in the description. The search ignores case.
A term agrees with a part of a word, for example `abort` agrees with `aborted`.
Put a term of more than one word in quotes, for example `"guidance computer"`.
To find a term that starts with `-`, put `--` before it: `youtube-axi find <video> -- --full`.

| Flag | Default | Meaning |
|---|---|---|
| `--limit <n>` | 10 | Show a maximum of `n` lines for each term, from 1 to 1000 |

```
matches: 3 in the transcript and 0 in the description for 'mockup'
hits[3]{time,chapter,text}:
  "4:32",3,"For a page, that target is a mockup, which is basically a quick version of your app"
  "4:51",3,Having your agent make mock-ups helps a lot because you can try lots of design changes
  "5:20",3,"So to make your mock-ups, you just need to ask your agent to build three different designs"
help[2]: Run `youtube-axi transcript <video> --from 4:20 --to 5:40` to read the part of the first hits,"If you can read images, run `youtube-axi frames <video> --at 4:32` to see 5 frames of 160x90 near 4:32 on 1 contact sheet, about 25000 bytes"
```

- Each line with a match is one row. A row is the context text of a match in one caption event, or in the description.
  Two matches in the same context text of the same caption event are one row.
- `matches` gives the true number of rows of each term in each source: `<n> in the transcript and <m> in the description for '<term>'`.
  Thus a row of the description never counts as a row of the transcript.
  When a term occurs more often than it has rows, `matches` also gives the number of occurrences: `3 in the transcript and 0 in the description for 'step' (6 occurrences)`.
- The `hits` table has the rows of the transcript, in time order.
  `time` is the start of the caption event that contains the match.
  `chapter` is the number of the chapter at `time`. A video without chapters has the chapter `-`.
- The `description_hits` table has the rows of the description that have no time, with only the column `text`.
  A term without such a row has no `description_hits` table.
- The `chapter_hits` table has the rows of the chapter lines of the description, with the columns of `hits`.
  A chapter line is a line of the description that starts with the start time of a chapter of the video, for example `17:03 - ReLU vs Sigmoid`.
  `time` is that start, and `chapter` is the number of that chapter. A term without a match in a chapter line has no `chapter_hits` table.
  A row of `chapter_hits` counts in the description.
- The tables of a term come in this order: `description_hits`, `chapter_hits`, `hits`.
- The command removes a repeated term before the search. The comparison ignores case, and the first form stays.
  Thus `find <video> abort ABORT abort` is the same as `find <video> abort`.

```
matches: 3 in the transcript and 0 in the description for 'step' (6 occurrences)
hits[3]{time,chapter,text}:
  "1:28","-","Step by step we build the show ♪"
  "2:53","-","Step by step we build the show ♪"
  "4:10","-","Step by step we build the show ♪"
help[1]: "Run `youtube-axi transcript ManualCap02 --from 1:10 --to 3:10` to read the part of the first hits"
```

### Limit

- The command shows a maximum of 10 rows for each term. `--limit <n>` changes the maximum, from 1 to 1000. Another value is a usage error with exit code 2.
- The limit includes the rows of the description. They come first, so the rows of the transcript cannot push them out.
- A cut term adds `<shown> of <total> shown` in the parentheses after its counts in the `matches` line: `(10 of 38 shown)`, or `(12 occurrences, 10 of 11 shown)`.
  `<total>` is the sum of the two counts.
- A cut term adds a hint with `--limit <n>`. `n` is the largest total of a cut term, to a maximum of 1000.

```
matches: 36 in the transcript and 2 in the description for 'abort' (10 of 38 shown)
description_hits[2]{text}:
  to a sticky starter which caused a short pause at the abort timer.
  ...
hits[8]{time,chapter,text}:
  ...
help[2]: Run `youtube-axi transcript Chapters001 --from 0:40 --to 3:20` to read the part of the first hits,Run `youtube-axi find Chapters001 abort --limit 38` to see up to 38 hits for each term
```
- The command uses the caption track of `video`. A local transcript in the cache is that track when no YouTube caption track is in the cache. See [Which track the commands read](#which-track-the-commands-read).

### Context text

`text` is the sentence of the match, to a maximum of 60 characters before the match and 60 characters after it.
Thus a row has the match and a maximum of 120 more characters, for example a maximum of 125 characters for `abort`.

- A sentence ends at `.`, `!` or `?` before a space or the end of the text, and at `♪` or a line break.
  Thus a dot in a URL or a number, for example `www.example.com` or `4.9`, does not end the sentence.
- Automatic captions have no sentence ends. Thus the text of an automatic caption is the 60 characters before and after the match.
- A cut occurs between two words. The text keeps the complete match.

### Several terms

Each term has its counts in the `matches` line, and its own tables. A `;` separates the counts of two terms.
With more than one term, the tables of term `n` are `description_hits_<n>`, `chapter_hits_<n>` and `hits_<n>`, in the order of the terms.

```
matches: 4 in the transcript and 0 in the description for 'abort'; 2 in the transcript and 0 in the description for 'memory'
hits_1[4]{time,chapter,text}:
  ...
hits_2[2]{time,chapter,text}:
  ...
help[1]: Run `youtube-axi transcript Chapters001 --from 2:50 --to 4:10` to read the part of the first hits
```

### Hints

- The `transcript` hint gives the time range of the first hits. It also uses the rows that a cut table does not show.
  The first hits are the rows with a time of the first term that has such rows, that start in 120 seconds after its first row.
  A row with a time is a row of `hits` or of `chapter_hits`.
- `--from` is 10 seconds before the first hit, and `--to` is 20 seconds after the last of the first hits. Both are rounded out to 10 seconds.
- When `--to` is at or after the end of the video, the hint has no `--to`.

### Frame hint

The frame hint is the last hint. It gives the `frames --at` command for the time of the first hit with a time: a row of `hits` or of `chapter_hits`.
`find` gives the start of the caption event that contains the word, or the start of the chapter. Thus the time is exact.

- The hint starts with the condition "If you can read images".
- The number of frames follows the interval of the storyboard of the video. See [Frames near one time](#frames-near-one-time).
  A storyboard with 1 frame each 4.9 s gives 5 frames, and a storyboard with 1 frame each 2 s gives 11 frames.
- The hint gives the file count and the byte size. The byte size is the estimate of [Image cost](#image-cost) and starts with `about`.
- `find` gives the frame hint only when a term has a hit with a time, and only for a [usable storyboard](signals.md#usable-storyboard).
  A video without a usable storyboard, a hit only in the `description_hits` table and an empty result give no frame hint.

### Empty results

An empty result is definite. It gives the places that the command examined.

```
matches: 0 in the transcript and 0 in the description for 'Vercel'
hits: []
note: "the captions are automatic, and names can have an incorrect spelling"
help[1]: "Run `youtube-axi find Chapters001 Versal` to find 'Versal', the caption word with the nearest spelling to 'Vercel'"
```

- The counts of the `matches` line give the places that the command examined.
- A video without a caption track gives only the count in the description: the `matches` line is `<n> for '<term>' in the description`, also when a term has a match.
  With more than one term: `0 for 'abort' and 1 for 'memory' in the description`.
- The `note` says if the captions are automatic or manual: `the captions are manual`.
- A video without a caption track always gives `note: 0 caption tracks, description only`, also when a term has a match. Its first hint gives `transcript --local` with its cost, when the host has the local transcriber and its model. Without one of them, the hint gives `doctor --offline` in its place. See [Local transcript](#local-transcript).
- A local transcript gives `note: the transcript is a local machine transcript, and names can have an incorrect spelling` after a term without a match. It also gets the nearest spelling.
- After a term without a match, the command gives the `video --full` hint only when `video` cuts the description, at 500 characters.
  When the description has 500 characters or fewer, `video` shows all of it, and the `find` result already includes it.

When the command cannot get the caption track now, it examines only the description. The exit code is 0.
`captions` gives the state of the `captions` signal.
The `matches` line gives only the count in the description, and always ends with `in the description (the captions are not available now)`, also when a term has a match.
The first hint tells the agent to search again later. In the wait after a refusal, the `captions` field gives the time of the refusal and of the next caption request, the first hint gives the time of the next caption request, the second hint gives `transcript --local` when the host has the local transcriber and its model, or `doctor --offline` without one of them, and the last hint gives the commands that operate. See [Wait after a refusal](#wait-after-a-refusal).
`find` waits for the spacing of caption requests as `transcript` does, and gives the `wait` field.
This state is different from a video without a caption track: it gives the `captions` field and no `note`.
`note: 0 caption tracks, description only` comes only from a video that has no caption track.

```
matches: 0 for 'abort' in the description (the captions are not available now)
hits: []
captions: "en (automatic), not available now (YouTube returned no data)"
help[2]: Run `youtube-axi find <video> abort` again later to also examine the transcript,Run `youtube-axi video <video> --full` to read the complete description
```

The `video --full` hint in this example shows only because `video` cuts the description of this video.

A match in a chapter line has a time also in this state. Thus the `transcript` hint and the frame hint use it:

```
matches: 1 for 'sigmoid' and 1 for 'relu' in the description (the captions are not available now)
chapter_hits_1[1]{time,chapter,text}:
  "17:03",16,"17:03 - ReLU vs Sigmoid"
hits_1: []
chapter_hits_2[1]{time,chapter,text}:
  "17:03",16,"17:03 - ReLU vs Sigmoid"
hits_2: []
captions: "en-US (manual), not available now (YouTube returned no data)"
help[3]: Run `youtube-axi find <video> sigmoid relu` again later to also examine the transcript,"Run `youtube-axi transcript <video> --from 16:50 --to 17:30` to read the part of the first hits","If you can read images, run `youtube-axi frames <video> --at 17:03` to see 3 frames of 320x180 near 17:03 on 1 contact sheet, about 34000 bytes"
```

### Nearest spelling

For each term without a match in automatic captions or in a local transcript, the command looks for the word of the transcript with the nearest spelling.
Automatic captions and a local transcript write a name by its sound, for example `Versal` for `Vercel`. Manual captions get no suggestion, because a person wrote them.

- The command compares the term with each word of the transcript, in lowercase.
  The measure is the ratio of `difflib.SequenceMatcher` from the Python standard library: 1.0 for the same word, 0.0 for no common letter.
- It suggests the word with the highest ratio.
- When two words have the same ratio, a word with the same American Soundex key as the term comes first.
  Then the more frequent word comes first. Then the first word in the transcript comes first.
- The minimum ratio is 0.65 for a term of 6 letters or more, and 0.8 for a term of 5 letters or fewer.
  When the highest ratio is less than the minimum, the command gives no suggestion.
- A term that is not one word of letters gets no suggestion.
- The suggestion does not change the search. The search finds only the exact term.

A short word has few letters, so one common letter gives a large ratio. The higher minimum for short terms rejects unrelated pairs that share a few letters.

### Usage errors

- An absent `<term>` is a usage error with exit code 2.
- An empty term, or a term of only spaces, is a usage error with exit code 2: `a <term> cannot be empty`.
- `--limit` two times is a usage error with exit code 2: `--limit can occur only once`.

## `comments`

Shows the top 20 top-level comments. Each row has the author, the likes, and a maximum of 200 characters of text.
The command collapses each sequence of white space in the text into one space.
A text that is longer than 200 characters is cut at a space and ends with ` ...`, the same mark as the text of `frames`.

| Flag | Default | Meaning |
|---|---|---|
| `--timestamps` | off | Show only comments that contain a timestamp, with the timestamps |
| `--limit <n>` | 20 | Set the number of comments to show, from 1 to 1000 |
| `--full` | off | Show the complete text of each comment |

```
comments: 20 top-level comments of about 1600 total with replies (YouTube can round it)
top[20]{author,likes,text}:
  @viewer-example-001,2900,"The bench talking through a sticky starter while everything goes wrong is still the most dramatic bake call I have ever heard."
  ...
  @viewer-example-005,873,"This talk is a clear walkthrough of why a stalled preferment chain matters for anyone who bakes systems. It covers noisy jars, heat limits, confused timers, forced restarts, and the need for ..."
  ...
help[2]: Run `youtube-axi comments Chapters001 --limit 40` to see more comments,Run `youtube-axi comments Chapters001 --full` to see the complete text of each comment
```

`--timestamps` gives a `times` column. A comment that cites more than one time has the times in order, separated by one space:

```
comments: 7 of 7 with timestamps in the top 100
top[7]{times,author,likes,text}:
  "1:40",@viewer-example-011,263,"The person at 1:40 looks like they just woke up for an emergency shift."
  "7:37",@viewer-example-016,155,"7:37 looks like the demo machine locked up. End task?"
  ...
```

- A cut list gives the total and the `--limit` hint. The total includes the replies.
- The `--full` hint shows when the command cuts one or more texts. When the command cuts no text, the output gives no `--full` hint.
- When the cache has all top-level comments of the video, the list is not cut. The first line is `<n> of <m> top-level comments` and gives the number of replies that the command does not show. The number of replies is the total minus `<m>`.
  For example, `SmallVid001` gives `3 of 3 top-level comments, about 12 replies not shown (about 15 total, YouTube can round it)` and no hint.
  When the total is not more than `<m>`, the first line gives no number of replies.
- When the cache does not have all top-level comments, the number of replies is not known. The first line is `<n> top-level comments of about <total> total with replies (YouTube can round it)`.
- Without a total in the metadata, the first line is `<n> of <m> top-level comments, no total in the metadata`. `<m>` is the number of comments in the cache. The number of replies is not known.
- Without a total in the metadata, more comments can exist when the request got as many comments as it asked for.
  Then the first line ends with `, more comments can exist`, and the output gives the `--limit` hint.
  For example, `--limit 100` on a video with 100 cached comments gives `100 of 100 top-level comments, no total in the metadata, more comments can exist` and the `--limit 200` hint.
  When the request got fewer comments than it asked for, the cache has all top comments, and the output gives no `--limit` hint.
- With `--timestamps`, `--limit` sets the number of comments with timestamps to show. The total is the number of comments with timestamps in the cache.
- The command gets the top-level comments of the video, without replies. It does not get all comments. No flag shows the replies.

### Timestamps

A timestamp is a value `m:ss` or `h:mm:ss` in the text of a comment, for example `4:32` or `1:04:32`.

- A value that is larger than the duration of the video is not a timestamp. For example, `12:30` is not a timestamp in a video of 11:22.
- A value that is part of a longer number with colons, for example `1:2:3:45`, is not a timestamp.
- Without a duration in the metadata, each value is a timestamp.

### Empty states

Comments that are off give this output with exit code 0:

```
comments: 0 (comments are off for this video)
```

When the metadata has a total, but YouTube gives no comment, the value is `0 (YouTube gave no comment for this video)`.
No comment with a timestamp gives `comments: 0 with timestamps in the top 100` and the hint to run `comments` without `--timestamps`.

### Comment cache

The command gets the metadata first, the same as `video`. Then it gets a maximum of 100 comments, or `--limit` comments when `--limit` is larger.
It keeps them in `comments.json` in the directory of the video. It does not change `info.json`.

- The total comes from the metadata of `video`. The comment request gives only the number of comments that it got.
- A second call makes no request. When `--limit` is larger than the number of comments that the cached request asked for, the command gets the comments again.
- A `comments.json` that is not valid is absent: `video` shows the comment signal before `comments` runs, and `comments` gets the comments again.
- `comments.json` has the number of comments that the request asked for, and for each comment the author, the likes, the text and the timestamps in seconds:

```json
{"requested": 100, "comments": [{"author": "@viewer-example-011", "likes": 263, "text": "The person at 1:40 ...", "timestamps": [100]}]}
```

## `frames`

Writes contact sheets of storyboard frames to the cache and prints one row for each file.
Each row has the absolute path, the time range and the byte size.
Each moment has the time, the chapter and the transcript text near that time.
Without `--full-size`, the command does not download the video stream. The command does not describe the images.

| Flag | Default | Meaning |
|---|---|---|
| `--by <method>` | `auto` | Select moments. Values: `auto`, `heatmap`, `comments`, `chapters`, `scenes`, `interval`. |
| `--max <n>` | 12, or 4 with `--full-size` and `--by` | Set the maximum number of frames, from 1 to 100. With `--at`, the maximum for each strip. |
| `--sheet` / `--no-sheet` | `--sheet` | Put the frames on contact sheets, or write one file for each frame |
| `--at <time>` | none | Write a strip of frames near this time, instead of the moments of a method. The flag can occur more than once. |
| `--window <seconds>` | 10 | Set the seconds before and after each `--at` time, from 1 to 60 |
| `--full-size` | off | Cut each frame from the video stream at 1280x720 or smaller (720x1280 for a vertical video), at the exact time, one file for each frame. See [Full-size frames](#full-size-frames). |

Without `--by`, the method is `auto`: the first method of the [selection order](signals.md#frame-selection-order) that has data. See [Automatic selection](#automatic-selection).
The `frames` line names the method and the reason.

| Method | Moments |
|---|---|
| `auto` | The moments of the first method in the order `heatmap`, `comments`, `chapters`, `scenes`, `interval` that has data |
| `heatmap` | The highest peaks of the heatmap, a minimum of the duration / (2 × `--max`) apart, and not less than 10 seconds. See [signals.md](signals.md#heatmap). |
| `comments` | The timestamps that the most comments cite. Timestamps less than 10 seconds apart are one moment. See [signals.md](signals.md#comments). |
| `chapters` | The start of each chapter plus 5 seconds. In a chapter of less than 10 seconds, the middle of the chapter. With more chapters than `--max`, the command takes chapters at equal steps, the first and the last included, and the reason is `the video has 19 chapters, 6 at equal steps`. |
| `interval` | The middle of `--max` equal parts of the duration. The number of moments is not more than the number of storyboard frames. The reason gives the length of one part, for example `1 frame per 56.8 s`, with the precision of the `source` line. |
| `scenes` | The storyboard frames where the picture changes, then the middle of the longest gaps. See [Scenes](#scenes). |

```
frames: "12 from heatmap (auto: the heatmap has 100 points)"
source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
files[1]{path,covers,bytes}:
  /home/user/.cache/youtube-axi/Chapters001/sheet-heatmap-max12-sb0-6d6b64cc-1.jpg,"0:03-11:18",48118
moments[12]{time,chapter,text}:
  "0:03",1,mark the dough length on the slate before the next fold jar of starter smells mild so we feed it with flour and cool ...
  "1:04",2,sour note welcome friends to the quiet kitchen bench where we bake a round loaf today the jar of ...
  "2:06",3,an abort note on the slate warns about a cool stone extra abort drill keeps the peel ready beside the oven ...
  ...
help[4]: Run `youtube-axi frames Chapters001 --by chapters` to see one frame for each chapter,"Run `youtube-axi transcript Chapters001 --from 0:03 --to 11:18` to read the text between the first and the last frame","If you can read images, run `youtube-axi frames Chapters001 --at 0:03` to see 3 frames of 160x90 near 0:03 on 1 contact sheet, about 16000 bytes","If you must read text on the screen, run `youtube-axi frames Chapters001 --at 0:03 --full-size` to cut 1 frame of 1280x720 at 0:03 from the video stream, about 500000 bytes"
```

- `source` gives the frame size and the interval of the storyboard of this video. The command uses the storyboard format with the largest frames. See [Usable storyboard](signals.md#usable-storyboard).
  When the output shows frames, `source` ends with `; each frame shows a moment in the 4.9 s after its label`, with the interval of the storyboard.
  The label of a frame is the start of its interval, but the picture is from a later moment in the interval. The exact moment is not known. See [Label and picture](signals.md#label-and-picture).
- A contact sheet has a maximum of 20 frames, in rows of a maximum of 4 frames, in time order. A line of 2 pixels separates the frames. Each frame has its time in the lower-left corner.
  The vertical frames of a Short use the same rows: a sheet of 20 frames of 101x180 is 4 frames wide and 5 rows high, 410 pixels wide. A frame of odd width keeps its full width, for example 101 pixels.
- `covers` is the time of the first and the last frame on the file.
- `text` is the transcript text from that time: the paragraphs break at each moment. The text is cut to a maximum of 120 characters.
  `text` is `-` only for a moment without speech in a caption track that the command read. When the command did not read a caption track, the `moments` table has no `text` column. See [Moments without captions](#moments-without-captions).
- `frames` sends no caption request. The text comes from the caption track in the cache, after `transcript` or `find` read it. Before that, the track is not read: see [Moments without captions](#moments-without-captions). `--at` and `--full-size` use the same rule. See [Caption requests](#caption-requests).
- `chapter` is the chapter number at that time, or `-` for a video without chapters.
- The paths are absolute, also below the home directory, because a harness opens the file with its own image reader. An image reader does not expand `~`. Thus `frames` gives `/home/user/.cache/...` where `cache` gives `~/.cache/youtube-axi`. This difference is intended.
- After the hints of the method, the output gives the `--at` hint for the time of the first moment. It has the same rules as the [frame hint of `find`](#frame-hint).
  Then it gives the [full-size hint](#full-size-hint). Only the `doctor` hint of [Labels](#labels) comes after them.

### Moments without captions

When the command did not read a caption track, `captions` gives the state one time, before the `moments` table. The `moments` table then has no `text` column.
`captions` has the value of the [`captions` signal](#signals) of `video`: `<language> (<kind>), not available now (<cause>)`, or `0 tracks (the video has no captions)`.
A track that is not in the cache is not read, because `frames` sends no caption request: `<language> (<kind>), not read (frames sends no caption request; run the `transcript` hint to read the track)`.
In the wait after a refusal of a caption request, a track that is not in the cache has the state of the record, the same as the `captions` signal of `video`. Then the output has no `transcript` hint, because `transcript` sends no caption request until the end of the wait. See [Wait after a refusal](#wait-after-a-refusal).

```
frames: "3 from chapters (the video has 9 chapters, 3 at equal steps)"
source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
files[1]{path,covers,bytes}:
  /home/user/.cache/youtube-axi/Chapters001/sheet-chapters-max3-sb0-04a31538-1.jpg,"0:05-10:42",15521
captions: "en (automatic), not available now (YouTube returned no data)"
moments[3]{time,chapter}:
  "0:05",1
  "5:10",5
  "10:42",9
help[3]: Run `youtube-axi frames Chapters001 --by interval --max 20` to see 20 frames at equal intervals,"If you can read images, run `youtube-axi frames Chapters001 --at 0:05` to see 4 frames of 160x90 near 0:05 on 1 contact sheet, about 20000 bytes","If you must read text on the screen, run `youtube-axi frames Chapters001 --at 0:05 --full-size` to cut 1 frame of 1280x720 at 0:05 from the video stream, about 500000 bytes"
```

- Thus `-` in the `text` column always means that the caption track has no speech at that moment. It never means that the command did not read the captions.
- The output has no `transcript` hint when the track is not available now or the video has no track.
- A track that is not read keeps the `transcript` hints of the moments. `transcript` requests the track, and then `frames` shows the `text` column:

```
captions: "en (automatic), not read (frames sends no caption request; run the `transcript` hint to read the track)"
moments[3]{time,chapter}:
  "0:05",1
  "5:10",5
  "10:42",9
help[4]: Run `youtube-axi frames Chapters001 --by interval --max 20` to see 20 frames at equal intervals,Run `youtube-axi transcript Chapters001 --chapter 1` to read the text of a chapter,...
```
- `frames --at` and `frames --full-size` give the same `captions` line and the same `moments` table.
- A video with a caption track that the command read has no `captions` line.
- A local transcript in the cache gives the `text` column when no YouTube caption track is in the cache, also in the wait after a refusal. The text of a moment starts at the segment that contains the moment. See [Which track the commands read](#which-track-the-commands-read).

### Automatic selection

`--by auto` is the default. It tests the methods in the [selection order](signals.md#frame-selection-order), and uses the first method that has data:

| Order | Method | Condition |
|---|---|---|
| 1 | `heatmap` | The heatmap has points |
| 2 | `comments` | `comments.json` is in the cache, a minimum of 3 comments contain a timestamp, and a minimum of 2 comments cite the same moment |
| 3 | `chapters` | The video has a minimum of 2 chapters |
| 4 | `scenes` | The video has a [usable storyboard](signals.md#usable-storyboard) |
| 5 | `interval` | Always |

- The `frames` line starts the reason with `auto:`, for example `12 from heatmap (auto: the heatmap has 100 points, the 12 highest of 14 peaks)`.
- The `skipped` table comes after the `frames` line. It has one row for each earlier method of the order, with the reason that `auto` did not use it. When `auto` uses `heatmap`, the output has no `skipped` table.
- `auto` makes no comment request. When the cache has no comments, the `comments` row has the reason `the cache has no comments`, and the first hint is `Run youtube-axi frames <id> --by comments to get the top 100 comments and see the moments that they cite`.
- With `--full-size`, `auto` uses the same order. `scenes` needs a usable storyboard. The other methods need no storyboard.

```
frames: "12 from scenes (auto: the 8 largest of 31 changes above 0.3 and 4 to fill gaps)"
skipped[3]{method,reason}:
  heatmap,YouTube has no replay data for this video
  comments,the cache has no comments
  chapters,the creator added no chapters
source: storyboard 320x180 and 1 frame per 2 s; each frame shows a moment in the 2 s after its label
...
```

| Reason in `skipped` | Meaning |
|---|---|
| `YouTube has no replay data for this video` | The metadata has no heatmap. |
| `the cache has no comments` | `comments.json` is not in the cache. Run `comments` or `frames --by comments`. |
| `2 comments cite a timestamp, fewer than 3` | The cached comments have fewer than 3 comments with a timestamp. |
| `4 comments cite 4 moments, and no 2 comments cite the same moment` | The cached comments with a timestamp do not agree: each moment has only 1 comment. Timestamps less than 10 seconds apart are one moment. See [signals.md](signals.md#comments). |
| `the creator added no chapters`, `the video has 1 chapter, fewer than 2` | The video has fewer than 2 chapters. |
| `YouTube made no seek-bar images for this video`, `the storyboard frames are 48x27, too small to compare` | Only with `--full-size`: the video has no usable storyboard. |

### Heatmap and comments

`--by heatmap` selects the moments that viewers watch again. `--by comments` selects the moments that the comments cite.
[signals.md](signals.md#heatmap) gives the rules. The sheet builder snaps each moment to its storyboard frame, as for `chapters`.

```
frames: 5 from comments (7 comments cite 5 moments)
source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
files[1]{path,covers,bytes}:
  /home/user/.cache/youtube-axi/Chapters001/sheet-comments-max12-sb0-f01ec53c-1.jpg,"1:40-7:37",31729
moments[5]{time,chapter,text}:
  "1:40",2,steam can abort the crust plan if the lid stays closed too long keep a short memory of fold times on the kitchen ...
  ...
```

- The `frames` line of `heatmap` gives the number of points, and `the 12 highest of 14 peaks` when the video has more peaks than `--max`.
- The `frames` line of `comments` gives the number of comments with a timestamp and the number of moments, and `the 12 most cited` when there are more moments than `--max`.
- `--by comments` gets the top 100 comments one time when the cache has no comments, with the use case of [`comments`](#comments). A second call makes no request.
- `--by comments` uses each comment with a timestamp. The minimum of 3 comments and the minimum of 2 comments on one moment are only for `auto`.
- With `--full-size`, the frame cutter cuts each moment from the stream at the exact time.

### Scenes

`--by scenes` selects the moments where the picture changes, for example a slide, a diagram, a photo or a screen recording between the shots of a presenter.
Use it for a video without chapters, a talk with inserts, slides, or a screen recording.
The source is the storyboard. The command does not download the video stream for the selection.

```
frames: 12 from scenes (the 8 largest of 41 changes above 0.3 and 4 to fill gaps)
source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
files[1]{path,covers,bytes}:
  /home/user/.cache/youtube-axi/Chapters001/sheet-scenes-max12-sb0-7dec896a-1.jpg,"0:05-10:58",48587
moments[12]{time,chapter,text}:
  "0:05",1,mark the dough length on the slate before the next fold jar of starter smells mild so we feed it with flour and cool ...
  "0:40",2,this quiet bake is the kindest morning ritual for tired cooks it with flour and cool water then we wait beside ...
  ...
help[4]: Run `youtube-axi frames Chapters001 --by chapters` to see one frame for each chapter,"Run `youtube-axi transcript Chapters001 --from 0:05 --to 10:58` to read the text between the first and the last frame",...
```

The command gets all fragments of the storyboard, for example 6 fragments and 292400 bytes for an 11-minute video at 160x90. A second call makes no request.
The frame cutter makes a grey copy of each fragment, with a thumbnail of 32 pixels in width for each frame. The command compares the thumbnails with four rules:

1. **Changes.** The score of a frame is the mean absolute difference of its pixels from the frame before it, divided by 100, a maximum of 1. This is the scale of the scene score of the frame cutter, without its motion term. Each frame with a score of 0.3 or more is a change. The largest score comes first. At the same score, the earlier frame comes first.
2. **Equality.** A change that has a score below 0.1 against a change that the command already kept is almost equal to it. The command removes it. Thus a return to the same presenter shot counts one time.
3. **Cover.** The command keeps a maximum of `--max` less `--max` // 3 changes, for example 8 changes for `--max 12` and 14 for `--max 20`. The other places are for the gaps, so that a long part of the video without a large change also gets frames.
4. **Gaps.** While the command has fewer than `--max` moments, it takes the gap with the most frames without a moment, and adds the frame at the middle of the gap. A gap is between two moments, or between a moment and the start or the end of the video. At the same length, the earlier gap comes first.

- Each moment is the start of its storyboard frame, rounded up to a whole second.
- The `frames` line gives the number of changes and the number of frames that fill gaps, for example `12 from scenes (7 changes above 0.3 and 5 to fill gaps)`. When the cover rule leaves out changes, it gives `the 8 largest of 41 changes above 0.3 and 4 to fill gaps`. The second number counts the changes before the equality rule.
- When a part of the video longer than 2 × duration / `--max` has no frame, the line ends with the longest such part, for example `8 from scenes (the 6 largest of 42 changes above 0.3 and 2 to fill gaps; no frame from 13:41 to 23:14)`. A part is between two moments, or between a moment and the start or the end of the video. Run the command again with a larger `--max` to see that part.
- A storyboard frame shows 1 frame each 2 to 10 seconds. A change that starts and ends between two storyboard frames is not visible.
- With `--full-size`, the moments are the same. The frame cutter cuts each moment from the stream.
- A video without a [usable storyboard](signals.md#usable-storyboard) gives an [empty state](#empty-states).
- [signals.md](signals.md#scenes) gives the comparison with the scene filter on the stream.
- The output of `--by interval` gives the hint `Run youtube-axi frames <id> --by scenes to see the moments where the picture changes` before its other hints.

### Frames near one time

`--at <time>` writes a strip: the frames near one time, on one contact sheet. `<time>` has the forms of the `transcript` range flags.
Each `--at` time gives its own strip and its own file. `--at` does not use a method.

```
frames: "5 at 0:57 (10 s before and after each time)"
source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
files[1]{path,covers,bytes}:
  /home/user/.cache/youtube-axi/Chapters001/sheet-at57-window10-max12-sb0-52571570-1.jpg,"0:45-1:05",27386
moments[5]{time,chapter,text}:
  "0:45",2,rise through the thick paste we
  ...
  "0:55",2,the baker checks the abort timer on the oven before the next fold steam can abort the
  ...
help[2]: "Run `youtube-axi transcript Chapters001 --from 0:45 --to 1:10` to read the text of the strip","If you must read text on the screen, run `youtube-axi frames Chapters001 --at 0:57 --full-size` to cut 1 frame of 1280x720 at 0:57 from the video stream, about 500000 bytes"
```

- The strip has the storyboard frame that shows `<time>`. It also has each frame that starts a maximum of `window` seconds before or after the start of that frame.
  Thus the number of frames follows the interval of the storyboard: 1 + 2 × (`window` / interval, rounded down).
  For a storyboard with 1 frame each 9.9 s, the strip has 3 frames. For 1 frame each 4.9 s, it has 5 frames. For 1 frame each 2.0 s, it has 11 frames.
- A window that starts before `0:00` or ends after the last frame has only the frames in the video. Thus `--at 0:03` gives a shorter strip.
  The `frames` line then gives the real range of the strip after the window, from the label of the first frame to the label of the last frame:
  `3 at 0:03 (10 s before and after each time; the start of the video cuts 0:03 to 0:00-0:10)`, or `4 at 11:15 (10 s before and after each time; the end of the video cuts 11:15 to 11:03-11:18)`.
  When the window passes both the start and the end, the text is `the start and the end of the video cut <time> to <range>`.
- `time` and the label of each frame are the start of the frame, rounded up to a whole second. The picture is from a later moment in the interval of the frame. See [Label and picture](signals.md#label-and-picture).
- `--max <n>` limits the frames of each strip. When the window has more frames than `--max`, the strip keeps the frame that shows `<time>` and then the frames with the start nearest to `<time>`. At the same distance, the earlier frame comes first.
  The `frames` line then gives the two numbers, for example `12 of 21 at 1:00`.
  For example, `--at 1:00 --max 2` on a storyboard with 1 frame each 9.9 s keeps the frames that start at 0:59.4 and 1:09.3 (labels 1:00 and 1:10), and not the frame that starts at 0:49.5 (label 0:50).
- `--window` without `--at` is a usage error. `--sheet` and `--no-sheet` have the same meaning as without `--at`.
- With more than one time, the `frames` line gives each time, for example `5 at 2:34 and 3 at 0:03 (10 s before and after each time; the start of the video cuts 0:03 to 0:00-0:10)`.
  The `files` table has the files in the order of the `--at` flags, and the `moments` table has the frames of each strip in the same order. The same time two times gives one strip.
- The hint gives the `transcript` range of the first strip: from the start of the first frame to the end of the last frame, rounded up.
  When that end is at or after the end of the video, the hint has no `--to`. A video without captions has no `transcript` hint.
- A video without a usable storyboard gives the same empty states as without `--at`.
- After the `transcript` hint, the output gives the [full-size hint](#full-size-hint) for the first `--at` time.

### Full-size frames

`--full-size` cuts each frame from the video stream, for text on the screen that the storyboard cannot show.
Each moment gives one JPEG file of the frame at that exact second. The frames have no time labels, because a label can cover text. The `covers` value of each file is its time.

| Selection | Moments with `--full-size` |
|---|---|
| `--at <time>` | Exactly `<time>`: one frame for each `--at`. To see more frames, give more `--at` times. |
| `--by chapters` | The chapter times of the method: the start of each chapter plus 5 seconds |
| `--by interval` | The middle of `--max` equal parts of the duration |
| `--by scenes` | The moments of [Scenes](#scenes). The selection needs a usable storyboard. |
| `--by heatmap`, `--by comments` | The moments of [Heatmap and comments](#heatmap-and-comments) at the exact time |
| `--by auto` | The moments of the method that `auto` selects. See [Automatic selection](#automatic-selection). |

The moments are the times of the selection, not the start of a storyboard frame. Thus `--full-size` needs no storyboard, and it operates for a video without a usable storyboard.

The default `--max` is 4 with `--by`, because each frame costs a download of approximately 500000 bytes.
The full-size hint gives this cost before the cut. `--max` can be from 1 to 100. With `--at`, `--max` has no effect.

```
frames: "2 at 8:50 and 3:54 (one frame at each time)"
source: video stream 1280x720 (vp9)
files[2]{path,covers,bytes}:
  /home/user/.cache/youtube-axi/Chapters001/full-at-247-530s.jpg,"8:50",101582
  /home/user/.cache/youtube-axi/Chapters001/full-at-247-234s.jpg,"3:54",61237
downloaded: 622592
moments[2]{time,chapter,text}:
  "8:50",8,set so that be a verb 25 and Gnome seven memory location was one zero one and the bit was two zero zero that's the ...
  "3:54",4,this happen now they couldn't just send this up from Mission Control that the astronauts had to actually type it in ...
help[1]: "Run `youtube-axi transcript Chapters001 --from 8:50 --to 9:00` to read the text after the first time"
```

- The frames line gives each `--at` time, or the summary of the method.
- `source` gives the frame size and the codec of the selected format.
- `downloaded` is the number of bytes that the frame cutter read from the video stream in this call. The frame cutter counts them. A file from the cache costs 0 bytes.
- With `--at`, the hint gives the `transcript` range of 10 seconds from the first time, for a video with captions. When the end of the range is at or after the end of the video, the hint has no `--to`.
- With `--by`, the hints are the hints of the method without `--full-size`, for a video with a usable storyboard.
- `--full-size` with `--sheet` or with `--window` is a usage error. `--no-sheet` has no effect.

The command selects one format:

1. A format with a video track, no audio track and a direct HTTPS URL. A format of HLS fragments does not count.
2. The format of 720 lines. If no format has 720 lines, the format with the most lines below 720.
   The lines are the shorter side of the frame. Thus a vertical video (a Short) of 720x1280 has 720 lines, and the command selects 720x1280, not 360x640.
3. At the same number of lines, the codecs in this order: VP9, AV1, H.264. Each `ffmpeg` build decodes VP9 without an external library, and a VP9 frame costs approximately half the bytes of an H.264 frame.

The command keeps no stream data. It keeps only the cut frames in the cache.
The command cuts a maximum of 4 frames at the same time, one frame cutter process for each frame. Thus 4 frames take approximately the time of the slowest cut, not the sum of the cuts.
4 is the default `--max` of `--full-size`. More processes at the same time make more parallel requests from one host to YouTube, which limits the rate of a host.
The `files` table keeps the order of the moments, and `downloaded` is the sum of the bytes of all cuts.
When the stream refuses two cuts at the same time, the command requests the metadata one time, and both cuts use the new URL.
Each stream URL in the metadata has an expiry time. When the URL of the selected format expires in less than 10 minutes, the command requests the metadata again and replaces `info.json`. The caption and comment files stay.
YouTube refuses a stream URL until the time in `available_at` of the format. The command waits until that time before the first cut.
YouTube sometimes gives a set of URLs that it refuses also after `available_at`. When the stream refuses a cut, the command requests the metadata again, replaces `info.json`, waits for `available_at` and cuts again. It does this a maximum of one time for each command. A second refusal is an [error](#errors).
The output and the errors never contain a stream URL, because a stream URL contains the IP address of the host.
When all files are in the cache, the command makes no request and does not wait.

#### Full-size hint

The outputs of `frames` and of `frames --at` give a full-size hint when the metadata has a format of the list above.
The hint names one frame, so that the cost is small. After contact sheets, it names the time of the first moment or the first `--at` time:

```
"If you must read text on the screen, run `youtube-axi frames Chapters001 --at 0:05 --full-size` to cut 1 frame of 1280x720 at 0:05 from the video stream, about 500000 bytes"
```

The two storyboard empty states (no storyboard, and a storyboard that is not usable) also give a full-size hint. With `--at`, it is the hint above for the first `--at` time.
Without `--at`, it is the full-size image hint of `video`: `--full-size` with its default `--max` of 4, the frame count of the method that `auto` uses, and the cost of these frames:

```
frames: "0 (the storyboard frames are 48x27, too small to show a layout)"
source: storyboard 48x27 and 1 frame per 0.05 s
help[2]: Run `youtube-axi video SmallVid001` to see the metadata and the signals of the video,"If you can read images, run `youtube-axi frames SmallVid001 --full-size` to see 4 full-size frames of 1280x720 at equal intervals, cut from the video stream, about 2000000 bytes"
```

The cost of one frame is about 500000 bytes of download for one frame of 720 lines. See [Stream frame cost](#stream-frame-cost).

#### Full-size empty state

A video without a format of the list above gives this empty state with exit code 0. It writes no file.

```
frames: 0 full-size (YouTube gave no video format of 720 lines or fewer)
help[1]: Run `youtube-axi frames ManualCap01 --by heatmap --max 4` to see the storyboard frames of the same moments
```

A video with DRM has the reason `the video has DRM`. The hint gives the same command without `--full-size`, with the same `--max`, or `--at` with the first time. Without `--by`, the hint names the method that `auto` used.
When the video also has no usable storyboard, the hint is the `video` hint.
`--by chapters` for a video without chapters gives the empty state of the method.
`--by scenes` without a usable storyboard gives the empty state of the method. Its hint is the first method with data, with `--full-size`:

```
frames: "0 from scenes (the storyboard frames are 48x27, too small to compare)"
source: storyboard 48x27 and 1 frame per 0.05 s
help[1]: Run `youtube-axi frames SmallVid001 --by interval --full-size` to cut full-size frames at equal intervals
```

#### Stream frame cost

One full-size VP9 frame of 720 lines costs about 500000 bytes of download. The full-size hint uses that rounded upper value.

### Image files

The command gets only the storyboard fragments that the moments need.
It keeps each fragment in the cache as `storyboard.<format>.<n>.webp`. A second call makes no request.

- A fragment is a complete WebP or JPEG file: a WebP file has all the bytes of its RIFF size, and a JPEG file has its start marker and its end marker.
- The command does not keep a fragment response that is not complete, for example an empty response. It stops with the error of [Data that is not valid](#data-that-is-not-valid). The next command requests the fragment again.
- A cached fragment that is not complete is absent. The command gets it again with one request. When the new response is also not complete, the command stops with the same error and does not request it again.

Each file name contains the kind, the method, the parameters and the storyboard format:

| Kind | Name |
|---|---|
| Contact sheet | `sheet-<method>-max<n>-<format>-<moments>-<sheet number>.jpg`, for example `sheet-scenes-max12-sb0-7dec896a-1.jpg` |
| One frame, with `--no-sheet` | `frame-<method>-max<n>-<format>-<seconds>s.jpg` |
| Strip, with `--at` | `sheet-at<seconds>-window<seconds>-max<n>-<format>-<moments>-<sheet number>.jpg` |
| One frame of a strip, with `--at` and `--no-sheet` | `frame-at<seconds>-window<seconds>-max<n>-<format>-<seconds>s.jpg` |
| One full-size frame, with `--by` and `--full-size` | `full-<method>-max<n>-<stream format>-<seconds>s.jpg` |
| One full-size frame, with `--at` and `--full-size` | `full-at-<stream format>-<seconds>s.jpg` |

`<moments>` is the first 8 hexadecimal characters of the SHA-256 digest of the selected times in seconds, in time order, joined with commas. Thus a contact sheet of a method or of a strip has a new name when the moments change, for example after a change of a selection rule, a new heatmap or new comments. A sheet of other moments under the old name is not used again. A file of one frame names its time, so its name has no digest. A full-size frame names its stream format and its time.

The name of a strip contains the time and the window. Thus two different requests do not write to the same file.

- When a file with the same name exists, the command uses it again. It does not make the file again, and it never writes different content to an existing file.
- A cached sheet or frame of 0 bytes is absent, and the command makes it again. The frame cutter never gives an empty file: an empty output is a failure of the frame cutter.
- The files are JPEG images. The frame cutter makes them from the WebP fragments.
- `youtube-axi cache clear` removes the files.

### Labels

When the frame cutter cannot write text on this host, the command writes the files without labels.
The name of such a file ends in `-plain.jpg`. A `note` line and the `doctor` hint tell the agent:

```
note: the frames have no time labels; the moments table gives their times in order
help[3]: ...,...,Run `youtube-axi doctor --offline` to examine the frame cutter
```

### Empty states

Each empty state has exit code 0 and writes no file.

| State | `frames` line |
|---|---|
| No storyboard | `0 (YouTube made no seek-bar images for this video)` |
| A storyboard that is not [usable](signals.md#usable-storyboard): frames of fewer than 10000 pixels | `0 (the storyboard frames are 48x27, too small to show a layout)` |
| `--by heatmap` for a video without a heatmap | `0 from heatmap (YouTube has no replay data for this video)` |
| `--by comments` when no top comment cites a timestamp | `0 from comments (0 of the top 100 comments cite a timestamp)` |
| `--by comments` when YouTube gives no comment | `0 from comments (YouTube gave no comment for this video)` |
| `--by chapters` for a video without chapters | `0 from chapters (the creator added no chapters)` |

```
frames: "0 (the storyboard frames are 48x27, too small to show a layout)"
source: storyboard 48x27 and 1 frame per 0.05 s
help[2]: Run `youtube-axi video SmallVid001` to see the metadata and the signals of the video,"If you can read images, run `youtube-axi frames SmallVid001 --full-size` to see 4 full-size frames of 1280x720 at equal intervals, cut from the video stream, about 2000000 bytes"
```

The second hint is the [full-size hint](#full-size-hint). A video without a usable stream does not have it.

The empty state of a method has a hint for the first method of the [selection order](signals.md#methods-without-data) that has data, after the method that was asked for. For example:

```
frames: 0 from heatmap (YouTube has no replay data for this video)
source: storyboard 320x180 and 1 frame per 2 s
help[1]: Run `youtube-axi frames ManualCap01 --by scenes` to see frames where the picture changes
```

| Method of the hint | Hint text after the command |
|---|---|
| `heatmap` | `to see frames at the moments that viewers watch again` |
| `comments` | `to see frames at the moments that the comments cite` |
| `chapters` | `to see frames at the start of each chapter` |
| `scenes` | `to see frames where the picture changes` |
| `interval` | `to see frames at equal intervals` |

With `--full-size`, the hint command has `--full-size`, and the text starts with `to cut full-size frames` in place of `to see frames`.
`--by scenes` without a usable storyboard gives the storyboard empty states above, with their hints. With `--full-size`, see [Full-size empty state](#full-size-empty-state).

### Usage errors

| Problem | Message |
|---|---|
| An unknown method | `--by needs one of: auto, heatmap, comments, chapters, scenes, interval` |
| An invalid `--max` | `--max needs a whole number from 1 to 100` |
| `--sheet` with `--no-sheet` | `use --sheet or --no-sheet, not both` |
| `--at` with `--by` | `use --at or --by, not both` |
| An invalid `--at` | `invalid --at '4.5': use seconds, m:ss or h:mm:ss` |
| `--window` without `--at` | `--window needs --at` |
| An invalid `--window` | `--window needs a whole number from 1 to 60` |
| An `--at` at or after the end of the video | `--at 11:30 is not before the end of the video (11:22)` |
| `--full-size` with `--sheet` | `--full-size writes one file for each frame; do not use --sheet` |
| `--full-size` with `--window` | `--full-size cuts one frame at each --at time; to see more, give more --at times` |

An `--at` at or after the end of the video has a hint with the end and the last valid second: `The video ends at 11:22; give --at a time before the end, for example youtube-axi frames Chapters001 --at 11:21`. With `--full-size`, the hint command has `--full-size`.
The other usage errors have the `frames --help` hint.

### Errors

The frame cutter is an external program. When it is absent or fails, the error is `cannot make the image files` with exit code 1.
The hint is `Run youtube-axi doctor --offline to examine the frame cutter`.
A fragment request that fails uses the table of [Downloader failures](#downloader-failures).
A fragment response that is not a complete image gives the error of [Data that is not valid](#data-that-is-not-valid). See [Image files](#image-files).
With `--by scenes`, a frame cutter that is absent or fails during the comparison gives the error `cannot compare the storyboard frames` with exit code 1 and the same hint.

With `--full-size`, a cut that fails is the error `cannot cut a frame from the video stream: <cause>` with exit code 1 and the same hint.
The cause is one of these values. It never contains the stream URL.

| Cause | Meaning |
|---|---|
| `the frame cutter is absent` | The program is not on `PATH`. |
| `the frame cutter did not make the image` | Another failure, or no frame at that time. |

When the stream refuses a cut two times, with a new metadata request between them, the error is `cannot cut a frame from the video stream: the stream refused the request two times; try again later` with exit code 1.
Its hint gives the storyboard frames of the same moments, for example `Run youtube-axi frames Chapters001 --at 8:50 to see the storyboard frames near 8:50`. Without a usable storyboard, the hint is the `video` hint.

### Image cost

The `video` command gives the image hint without a download.
It calculates the cost from the storyboard formats in the metadata:

- The frame count is the count of the method that `auto` uses, with `--max 12`. The comment timestamps count only when `comments.json` is in the cache. For `scenes` and `interval`, the count is 12, or the number of storyboard frames when it is smaller.
- The hint names the method: `from the heatmap`, `from the comments`, `from the chapters`, `where the picture changes` or `at equal intervals`.
- The file count is the frame count divided by 20, rounded up.
- The byte size is 2000 bytes for each sheet, plus 2600 bytes and 0.14 bytes for each pixel for each frame. The byte size has two significant digits and starts with `about`.
  A sheet of 160x90 frames costs about 2000 + 4600 bytes for each frame. A sheet of 320x180 frames costs about 2000 + 10700 bytes for each frame. A sheet of 101x180 frames costs about 2000 + 5100 bytes for each frame.
- The `--at` hints of `frames`, `find` and `transcript` use the same estimate.

```
"If you can read images, run `youtube-axi frames Chapters001 --by auto` to see 12 frames of 160x90 from the heatmap on 1 contact sheet, about 57000 bytes"
```

The hint is the last hint of `video`. A video without a [usable storyboard](signals.md#usable-storyboard) gets the [full-size hint](#full-size-hint) in its place, and a video without a usable stream also has no full-size hint.

**Tolerance.** The real size of a sheet is from 0.4 to 1.25 times the estimate, thus from -60 % to +25 %. The estimate is near the upper end, because a hint that is too low costs the agent more than a hint that is too high.
A sheet of few frames has a fixed cost, so the estimate includes 2000 bytes for each sheet. The content of the frames decides most of the size, so a sheet can fall outside the tolerance and the hint says `about`.
A test cuts sheets of 1, 4, 12 and 20 frames from the recorded fragment of each fixture with a storyboard (`Chapters001`, `ManualCap01`, `Chapters003`, `ManualCap02` and `VertShort01`) and fails when a sheet is outside the tolerance. The test does not run without `ffmpeg`.

## `channel`

Shows the channel name, the handle, the subscriber count, a maximum of 500 characters of the description, the links, and the 10 most recent videos.
`--limit` sets the number of recent videos.

`<channel>` is one of these values:

- A `<video>` in each form of the conventions. The command uses the channel of the video.
- A handle that starts with `@`, for example `@nia-brooks-kitchen`. A handle has 3 to 30 letters, digits, `_`, `-` or `.`.
- A channel URL: `https://www.youtube.com/@<handle>` or `https://www.youtube.com/channel/<channel id>`, also with a tab, for example `/videos`, and with parameters.
  The hosts are `youtube.com`, `www.youtube.com` and `m.youtube.com`, with or without `https://`.
- A channel ID: `UC` and 22 more characters.

A different value is a usage error with exit code 2.

| Flag | Default | Meaning |
|---|---|---|
| `--full` | off | Show the complete description |
| `--limit <n>` | 10 | Show the n most recent videos, 1 to 1000 |

```
channel:
  id: UC0000KitchenBenchmark01
  name: Nia Brooks
  handle: @nia-brooks-kitchen
  subscribers: about 1870000 (YouTube can round it)
  description: Nia Brooks is someone who fell into YouTube because ...
  description_size: 632 chars and 500 shown
links: none (the description has no URLs and YouTube gives no link list)
videos[10]{id,title,duration,views}:
  ChanEntry01,Talking Bake Plans With a Visiting Miller at MAX POWER,"33:58",153000
  ...
recent: "the first 10, YouTube gives no total"
help[3]: Run `youtube-axi channel UC0000KitchenBenchmark01 --full` to see the complete description,Run `youtube-axi video ChanEntry01` to see the metadata and the signals of a recent video,Run `youtube-axi channel UC0000KitchenBenchmark01 --limit 20` to see more recent videos
```

- `name` is the channel name. With the `/videos` URL, the title of the source is `<name> - Videos`. Thus the command does not use the title.
- `links` are the URLs in the description, in their order, without duplicates. A URL starts with `http://`, `https://` or `www.`.
  YouTube gives no list of links. With URLs, `links` is a list, for example `links[2]: "https://patreon.com/example-nia-brooks","https://www.example.com/nia-brooks"`.
- `videos` are the 10 most recent videos, or `--limit` videos, newest first. The source gives no upload date. Thus each row has the ID, the title, the duration and the views.
  YouTube rounds the views of a recent video, for example 153000 for "153K".
- A field that the source does not give has an explicit absence and a cause:

| Field | Absent |
|---|---|
| `name` | `unknown` |
| `handle` | `none (the channel has no handle)` |
| `subscribers` | `unknown (YouTube hides the count for this channel)` |
| `links` | `none (the description has no URLs and YouTube gives no link list)` |
| `videos` | `videos: []` and `recent: 0 (the channel has no public videos)` |
| `duration`, `views` of a video | `unknown` |

The video hint names the newest video. A cut description adds the `--full` hint.

`recent` tells whether the list is cut:

| Case | `recent` |
|---|---|
| The total is known, and the list shows fewer videos | `10 of <total>` |
| The total is not known | `the first 10, YouTube gives no total`. More videos can exist. |
| The list shows all videos of the channel | no `recent` line |

The total is known when the data gives it, or when the request got fewer videos than it asked for. In the second case, the cache has all videos of the channel.

A cut list adds the `--limit` hint, with twice the limit, to a maximum of 1000.
The flat channel list of YouTube usually gives no total.

### Cache

The command gets the channel data with one metadata-only request, and keeps it in `<cache>/<channel id>/channel.json`.
The request asks for 10 videos, or for `--limit` videos when it is larger. The cache records the number that the request asked for.
A second call for the same channel makes no request, in each form of `<channel>`, unless `--limit` is larger than the number that the cached request asked for.
A cached channel without that number counts as a request for 10 videos.

- For a video, the command uses the `video` cache first. Then it uses the channel ID in the video metadata.
- For a handle, the command looks for a cached channel with that handle. The comparison ignores case.
- The home view and the `video` count do not include a channel. `cache` counts the channels separately.
- A cached `channel.json` that is not valid is absent. The command gets the channel data again one time.

### Errors

A downloader failure uses the table in [Downloader failures](#downloader-failures), with these changes for a channel:

| Case | Message | Hint |
|---|---|---|
| No channel has the handle or the ID (HTTP 404 or 400) | `this channel does not exist` | `Correct the handle or the channel ID, or run youtube-axi channel <video> with a video of the channel` |
| A row whose message is about a video | `cannot get the data of this channel` | The `doctor` hint |
| The video metadata has no channel ID | `the data of this video names no channel` | The `doctor` hint |
| The channel data is not valid | `the data of this channel is not valid` | The hints of [Data that is not valid](#data-that-is-not-valid) |

## Errors

```
error: this video is private
help[1]: No command of youtube-axi can get this video; use another video
```

An error message gives the cause in terms of the video or the command.
It does not show the output of an external program, and it does not name an external program. The one exception is the relative start time of a video that has not started, for example `3 hours`. See [Live states](#live-states).

Each error has the hint of the specific action (AXI principle 9). A hint names only a command that operates:

| Error | Hint |
|---|---|
| A video that no command can get: private, removed, blocked by a copyright claim, restricted by age, restricted to channel members, restricted by region, unavailable | `No command of youtube-axi can get this video; use another video` |
| A request limit that is not a refused caption request, for example for the metadata or the search | `Run the same command again later; YouTube gives no end time for the limit` |
| A refused caption request (a state, not an error) | The time of the next caption request, `--retry`, and the commands that operate. See [Wait after a refusal](#wait-after-a-refusal). |
| A live stream or a premiere that has not ended | The hints of [Live states](#live-states) |
| A network failure | The sandbox hint, then the `doctor` hint |
| A bot check, `cannot get the data of this video`, `the data of this video names no channel`, `cannot get the data of this channel`, `cannot get the search results` | The `doctor` hint: `Run youtube-axi doctor to examine the programs and the request to YouTube` |
| `cannot start the video downloader` | `Run youtube-axi doctor --offline to see which program to install or update` |
| `this channel does not exist` | `Correct the handle or the channel ID, or run youtube-axi channel <video> with a video of the channel` |
| [Cache failures](#cache-failures), [Data that is not valid](#data-that-is-not-valid), [Unexpected errors](#unexpected-errors) | Their own first hint, then `Run youtube-axi doctor --offline if you think that this result is incorrect` |
| The frame cutter errors of [`frames`](#frames) | `Run youtube-axi doctor --offline to examine the frame cutter` |
| The stream of `frames --full-size` refuses two times | The `frames --at` hint of the same moments |

An error about the network or about the answer of YouTube has the `doctor` hint. `doctor --offline` makes no request to YouTube.

```
error: cannot reach YouTube
help[2]: "If this session is in a sandbox, permit network access for `youtube-axi`; a sandbox without network access is a possible cause",Run `youtube-axi doctor` to examine the programs and the request to YouTube
```

### Live states

`transcript`, `find`, `frames` and `comments` do not read a video whose `live_status` is `is_live`, `is_upcoming` or `post_live`.
The error names the state, and the exit code is 1. `video` shows the metadata of the video with a `live` field. See [Live streams](#live-streams).

| State | Message | Hints |
|---|---|---|
| Live now (`is_live`) | `this video is live now` | `No command of youtube-axi reads the captions, the frames or the comments of a video while it is live`, then the `video` hint |
| Not started, with `release_timestamp` | `this video has not started; it starts at <YYYY-MM-DD HH:MM> UTC` | `Run the same command again after the stream ends`, then the `video` hint |
| Not started, without `release_timestamp` | `this video has not started, and the start time is not known` | `Run the same command again after the stream ends`, then the `video` hint |
| Ended a short time ago and not processed (`post_live`) | `this live stream ended a short time ago, and YouTube has not processed it` | `Run the same command again later, after YouTube processes the stream`, then the `video` hint |
| The downloader says that the stream or the premiere has not started, and the message has a relative time | `this video has not started; when the command ran, YouTube said that it starts in <time>` | `Run the same command again after the stream ends` |
| The downloader says that the stream or the premiere has not started, and the message has no relative time | `this video has not started` | `Run the same command again after the stream ends` |

The `video` hint is `Run youtube-axi video <video> to see the title, the channel and the description`.
A live stream can have no end, for example a radio stream of 24 hours. Thus the hint of a live video says that no command reads it, and does not tell the agent to wait.

```
error: this video is live now
help[2]: "No command of youtube-axi reads the captions, the frames or the comments of a video while it is live","Run `youtube-axi video LiveNow0001` to see the title, the channel and the description"
```

The downloader refuses the metadata of a stream that has not started, with a message from YouTube such as `This live event will begin in 3 hours` or `Premieres in 2 days`. Then also `video` gives the error, without a `video` hint.
The error gives the relative time of the YouTube message, for example `3 hours`, `2 days`, `an hour` or `a few moments`. The time is correct only when the command runs, so the error says so. The command does not change the time into a clock time, because YouTube rounds it. The error shows no other words of the message.

```
error: "this video has not started; when the command ran, YouTube said that it starts in 3 hours"
help[1]: Run the same command again after the stream ends
```

`Upcoming003` and `Upcoming004` are downloader messages made by hand.

### Usage hints

A usage error gives the usage and the valid flags. Its hint is `Run youtube-axi <command> --help for the examples`, except for these cases:

| Usage error | Hint |
|---|---|
| `youtube-axi setup` or `youtube-axi setup --help` | `Run youtube-axi setup hooks to install the session hook, or youtube-axi setup hooks --uninstall to remove it` |
| A channel URL, a channel ID or a handle as a `<video>`: `it names a channel, not a video` | `Run youtube-axi channel @nia-brooks-kitchen to see the channel` |
| A playlist URL without a video | `youtube-axi reads one video, not a playlist; give the URL or the 11-character ID of one video of the playlist` |
| A chapter or a time that the video does not have | The valid range and a command that operates. See the usage errors of [`transcript`](#transcript) and [`frames`](#frames). |
| An unknown command | `Run youtube-axi --help to see the flags and the examples` |

```
error: "invalid <video> 'https://www.youtube.com/@mara-quill-music': it names a channel, not a video"
usage: "youtube-axi video <video> [--full] [--help]"
flags[2]: "--full","--help"
help[1]: Run `youtube-axi channel @mara-quill-music` to see the channel
```

### Cache failures

When a command cannot write the cache, the error names the cache directory and the cause. The command does not write the cache to a different directory.
The first hint tells the agent to set `XDG_CACHE_HOME` to a writable directory. The exit code is 1.

```
error: "cannot write the cache directory ~/.cache/youtube-axi: read-only file system"
help[2]: "Run the command again with `XDG_CACHE_HOME=<writable directory>`, or permit writes to the cache directory",Run `youtube-axi doctor --offline` if you think that this result is incorrect
```

When `cache` cannot read or remove the cache, the error is `cannot read the cache: <cause>` or `cannot remove the cache: <cause>`, with the offline `doctor` hint.

### Data that is not valid

The command treats cached data that is not valid as absent, and gets it again one time.
When the data that YouTube gives is also not valid, the command does not keep it. The exit code is 1.

```
error: YouTube gave data for this video that is not valid
help[2]: Run the same command again later; it requests the data again,Run `youtube-axi doctor --offline` if you think that this result is incorrect
```

### Unexpected errors

An error that the command does not expect also gives a TOON error on stdout, with exit code 1.
The message gives the type of the error. No traceback goes to stdout or stderr.

```
error: an unexpected error stopped the command (KeyError)
help[2]: "Run `youtube-axi cache clear` to remove the cached data, then run the same command again",Run `youtube-axi doctor --offline` if you think that this result is incorrect
```

### Downloader failures

All commands use one table to translate a downloader failure. Each failure has exit code 1 and the hints of its row. See [Errors](#errors).
The command uses the first row that agrees with the downloader message.

| Case | Message | Hint |
|---|---|---|
| Private | `this video is private` | No command can get the video |
| Removed | `this video was removed by YouTube` | No command can get the video |
| Blocked by a copyright claim | `this video is blocked by a copyright claim` | No command can get the video |
| Restricted by age | `this video is restricted by age and needs sign-in` | No command can get the video |
| Restricted to channel members | `this video is only for channel members` | No command can get the video |
| Restricted by region | `this video is not available in this region` | No command can get the video |
| A stream or a premiere that has not started: `live event` or `premiere` | `this video has not started`, with `; when the command ran, YouTube said that it starts in <time>` when the message has a relative time | Run the same command again after the stream ends |
| Bot check | `YouTube asks for a sign-in to confirm that this is not a bot` | `doctor` |
| Rate limit: `rate-limited`, `HTTP Error 429`, `Too Many Requests` or `try again later` | `YouTube refused a request from this host because of too many requests, and gave no end time` | Run the same command again later; YouTube gives no end time for the limit |
| Network failure | `cannot reach YouTube` | The sandbox hint, then `doctor` |
| Unavailable, or a nonexistent ID | `this video is unavailable` | No command can get the video |
| The downloader cannot start | `cannot start the video downloader` | `doctor --offline` |
| Other | `cannot get the data of this video` | `doctor` |

The rate limit row applies to each request that is not a caption request, for example the metadata, the comments, the channel and the search.
The downloader says `rate-limited by YouTube for up to an hour`, but YouTube gives no end time. A caption request limit can stay active for many hours. Thus the message and the hint give no duration.
A refused caption request does not use this row. It is a state with the times of the record. See [Wait after a refusal](#wait-after-a-refusal).

Metadata with `live_status` `is_live`, `is_upcoming` or `post_live` gives the errors of [Live states](#live-states).
