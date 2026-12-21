# Read your first video

The ids and the output in this document are constructed examples. They do not exist on YouTube. To follow the steps, use your own video or `YE7VzlLtp-4`. Your output is different.

In this tutorial you read one YouTube video in small steps.
You use the video "How We Rest the Dough Between Folds" by Nia Brooks. Its ID is `Chapters001`.
The tool must be installed. See the Install section of the [README](../../README.md#install).

The output of each command is [TOON](https://toonformat.dev/). A line that shows `...` is shortened here. Your output is complete.

## 1. Check the installation

Run this command:

```bash
youtube-axi doctor
```

The command writes the progress line `doctor: examining the programs, the network and the cache` on stderr. The output on stdout is:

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

Each program has the state `correct`, and the last line is `problems: 0`.
`reachability` tells that the request to YouTube operated. `captions` gives the state of the caption requests from the record in the cache; `doctor` sends no caption request. `frame_labels` and `stream_frames` tell that the frame cutter can write time labels and cut frames from the video stream. The local transcriber and `local_model` are optional: only `transcript --local` uses them, and their absence is not a problem. `cache` gives the cache directory and tells that the tool can write it.
When `problems` is not 0, `doctor` gives one command for each problem. Run the commands and run `doctor` again.

## 2. Orient

Run this command:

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
  2,"0:36",Feeding the culture
  3,"1:45",Reading the bubbles
  4,"3:49",The first long rest
  5,"5:05",Risks of overproofing
  6,"6:02",A new fold schedule
  7,"7:31",Shaping the tight ball
  8,"8:45",Scoring the leaf pattern
  9,"10:37",Conclusion and cooling
help[5]: Run `youtube-axi transcript Chapters001` to read the transcript,Run `youtube-axi find Chapters001 <term>` to find the times of a word in the transcript and the description,"Run `youtube-axi channel Chapters001` to see the creator description, links and recent videos",Run `youtube-axi comments Chapters001` to see the top comments and the timestamps that they cite,"If you can read images, run `youtube-axi frames Chapters001 --by auto` to see 12 frames of 160x90 from the heatmap on 1 contact sheet, about 57000 bytes"
```

The video is 11 minutes and 22 seconds long. The `signals` list shows that the video has automatic captions and 9 chapters.
`video` sends no caption request, so the caption size is `size not read`. `transcript` gives the size in the next step.
Chapter 3, "Reading the bubbles", is the chapter that you read next.
The `help` list shows the commands that you can run next. The last hint is only for an agent that can read images. It gives the cost of the images before you get them.

## 3. Read one chapter

Run this command:

```bash
youtube-axi transcript Chapters001 --chapter 3
```

```
transcript: en (automatic)
size: 3775 chars and 2054 shown
shown: "chapter 3, 1:45-3:49, Reading the bubbles"
text[5]: an abort note on the slate warns about a cool stone extra abort drill keeps the peel ready beside the oven ...,keep a short memory and a longer memory of fold times on the card hydration memory helps when the flour feels ...,crust turns deep brown and the crumb stays open with a gentle sour note welcome friends to the quiet kitchen ...,a gentle sour note welcome friends to the quiet kitchen bench where we bake a round loaf today the jar of ...,welcome friends to the quiet kitchen bench where we bake a round loaf today the jar of starter smells mild so
help[2]: Run `youtube-axi transcript Chapters001 --chapter 4` to read the next chapter,Run `youtube-axi transcript Chapters001 --full` to read all 3775 chars (about 900 tokens)
```

The output shows 2054 of the 3775 characters of the transcript. These characters are the paragraphs of chapter 3.
The text has no punctuation, because the captions are automatic.

## 4. Find a topic

The chapter talks about abort drills in the kitchen. Find where the video says "abort".

Run this command:

```bash
youtube-axi find Chapters001 abort
```

```
matches: 12 in the transcript and 2 in the description for 'abort' (10 of 14 shown)
hits[1]{time,chapter,text}:
  "0:57",2,notes help track each preferment jar the baker checks the abort timer on the oven before the next fold steam can abort the
help[3]: "Run `youtube-axi transcript Chapters001 --from 0:40 --to 2:30` to read the part of the first hits",Run `youtube-axi find Chapters001 abort --limit 14` to see up to 14 hits for each term,"If you can read images, run `youtube-axi frames Chapters001 --at 0:57` to see 5 frames of 160x90 near 0:57 on 1 contact sheet, about 25000 bytes"
```

The word occurs 12 times in the transcript. The first hit is at 0:57 in chapter 2. The first `help` hint gives the command that reads the captions around the first hits. The last hint gives the frames near this time.

## 5. Continue

You completed four steps: check, orient, read and find.
Use these guides for the next tasks:

- [Summarize a video](../how-to/summarize-a-video.md)
- [Find a moment in a video](../how-to/find-a-moment.md)
- [Look at a video](../how-to/look-at-a-video.md)

For the exact output and the flags of each command, see the [command reference](../reference/commands.md).
For the reasons for the steps, see the [design](../explanation/design.md).
