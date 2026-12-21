# Summarize a video

The ids and the output in this document are constructed examples. They do not exist on YouTube. To follow the steps, use your own video or `YE7VzlLtp-4`. Your output is different.

Use this guide to get the text that you need to summarize a video.
The examples use the video `Chapters001`.

## 1. Orient

```bash
youtube-axi video Chapters001
```

Read the `description`, the `chapters` and the `signals`.
When `captions` is `0 tracks`, the video has no transcript. Summarize from the description and the chapters.

## 2. Decide the size

Run `transcript` without a range flag.

```bash
youtube-axi transcript Chapters001
```

```
transcript: en (automatic)
size: 3775 chars
text[14]: greetings this is Nia Brooks speaking from the kitchen bench mark the dough length on the slate before the next fold ...,welcome friends to the quiet kitchen bench where we bake a round loaf today the jar of starter smells mild so we feed it,...
```

The fixture captions of this video fit under 6000 characters, so the default view shows them completely. For a longer video the same command shows whole chapters from the start and adds a `chapters` table plus hints:

```
size: 13034 chars and 5777 shown
shown: "chapters 1-3, 0:00-3:49"
chapters[6]{n,start,title,chars}:
  4,"3:49",...,...
help[2]: Run `youtube-axi transcript Chapters001 --chapter 4` to read the next chapter,Run `youtube-axi transcript Chapters001 --full` to read all 13034 chars (about 3300 tokens)
```

`size` gives the total number of characters. `chars` gives the size of each chapter after the shown range.
A transcript of a maximum of 6000 characters shows complete, and you can skip to step 3.
For a longer transcript, the command shows whole chapters from the start, to a maximum of 6000 characters and a minimum of one chapter. `shown` gives the range. Use the sizes to select the way to read.

| Condition | Way to read |
|---|---|
| The total fits your budget | Read all with `--full` |
| The total does not fit, and the video has chapters | Read the chapters one by one with `--chapter <n>` |
| The total does not fit, and the video has no chapters | Read the parts that the `help` line gives, with `--from` and `--to` |

## 3. Read

For the complete transcript:

```bash
youtube-axi transcript Chapters001 --full
```

For one chapter at a time, start with the chapter that the `help` line of step 2 gives. When the default view already showed the early chapters, continue from the first chapter in that `chapters` table.

```bash
youtube-axi transcript Chapters001 --chapter 4
```

Write the notes of one chapter before you read the next chapter. The `help` line gives the next chapter.
Skip a chapter that the question does not need.

## 4. Add context (optional)

The comments show how the viewers understood the video.

```bash
youtube-axi comments Chapters001
```

```
comments: 20 top-level comments of about 1600 total with replies (YouTube can round it)
top[20]{author,likes,text}:
  @viewer-example-001,2900,"The bench talking through a sticky starter while everything goes wrong is still the most dramatic bake call I have ever heard."
  ...
  @viewer-example-005,873,"This talk is a clear walkthrough of why a stalled preferment chain matters for anyone who bakes systems. It covers noisy jars, heat limits, confused timers, forced restarts, and the need for ..."
  ...
help[2]: Run `youtube-axi comments Chapters001 --limit 40` to see more comments,Run `youtube-axi comments Chapters001 --full` to see the complete text of each comment
```

The channel gives context about the creator.

```bash
youtube-axi channel Chapters001
```

```
channel:
  id: UC0000KitchenBenchmark01
  name: Nia Brooks
  handle: @nia-brooks-kitchen
  subscribers: about 1870000 (YouTube can round it)
  description: "Nia Brooks is someone who fell into YouTube because he felt a deep compelling need ..."
  description_size: 632 chars and 500 shown
links: none (the description has no URLs and YouTube gives no link list)
videos[10]{id,title,duration,views}:
  ChanEntry01,Talking Bake Plans With a Visiting Miller at MAX POWER,"33:58",155000
  ...
recent: "the first 10, YouTube gives no total"
help[3]: Run `youtube-axi channel UC0000KitchenBenchmark01 --full` to see the complete description,Run `youtube-axi video ChanEntry01` to see the metadata and the signals of a recent video,Run `youtube-axi channel UC0000KitchenBenchmark01 --limit 20` to see more recent videos
```

You write the summary. The tool gives the text only.
