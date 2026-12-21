# Find a moment in a video

The ids and the output in this document are constructed examples. They do not exist on YouTube. To follow the steps, use your own video or `YE7VzlLtp-4`. Your output is different.

Use this guide to find the time at which a video speaks about a topic, and to see the screen at that time.
The examples use the video `Chapters001`.

## Find the times of a word

1. Run `find` with the word.

   ```bash
   youtube-axi find Chapters001 abort
   ```

   ```
   matches: 12 in the transcript and 2 in the description for 'abort' (10 of 14 shown)
   hits[1]{time,chapter,text}:
     "0:57",2,notes help track each preferment jar the baker checks the abort timer on the oven before the next fold steam can abort the
   help[3]: "Run `youtube-axi transcript Chapters001 --from 0:40 --to 2:30` to read the part of the first hits",Run `youtube-axi find Chapters001 abort --limit 14` to see up to 14 hits for each term,"If you can read images, run `youtube-axi frames Chapters001 --at 0:57` to see 5 frames of 160x90 near 0:57 on 1 contact sheet, about 25000 bytes"
   ```

   Each row gives the `time`, the chapter and the text around the word. `matches` gives the true number of rows in the transcript and in the description.
   The rows of the description are in their own table, `description_hits`, without a time.
   A match in a chapter line of the description, for example `17:03 - ReLU vs Sigmoid`, is in the `chapter_hits` table, with the time and the number of the chapter.
   A line with the word two times is one row, and `matches` then also gives the occurrences, for example `3 in the transcript and 0 in the description for 'step' (6 occurrences)`.

2. Read the captions around the first hit. Copy the command from the `help` line, and add `--timestamps`.

   ```bash
   youtube-axi transcript Chapters001 --from 0:40 --to 2:30 --timestamps
   ```

   ```
   transcript: en (automatic)
   size: 3775 chars and 1998 shown
   shown: "0:40-2:30"
   text[3]: "0:40 it with flour and cool water then mark16 we wait beside the window until bubbles rise ...","1:10 loaf today the jar of starter smells mild so we feed it with flour and cool water the ...","1:40 bake a round loaf today the jar of starter smells mild so we feed it with flour and c ..."
   help[3]: "Run `youtube-axi transcript Chapters001 --from 2:30 --to 4:20 --timestamps` to read the next part",Run `youtube-axi transcript Chapters001 --full --timestamps` to read all 3775 chars (about 900 tokens),"If you can read images, run `youtube-axi frames Chapters001 --at 0:40` to see 5 frames of 160x90 near 0:40 on 1 contact sheet, about 25000 bytes"
   ```

   Each paragraph starts with its time. The first `help` line gives the next part of the same duration.
   The last `help` line is the frame hint for the time of the first paragraph.

3. Look at the screen at the time of the hit. Do this step only when the question is about the screen and you can read images.
   Copy the frame hint of `find`. The time is the start of the caption event that contains the word.

   ```bash
   youtube-axi frames Chapters001 --at 0:57
   ```

   ```
   frames: "5 at 0:57 (10 s before and after each time)"
   source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
   files[1]{path,covers,bytes}:
     /home/user/.cache/youtube-axi/Chapters001/sheet-at57-window10-max12-sb0-52571570-1.jpg,"0:45-1:05",27386
   moments[5]{time,chapter,text}:
     "0:55",2,the baker checks the abort timer on the oven before the next fold steam can abort the
     ...
   help[2]: "Run `youtube-axi transcript Chapters001 --from 0:45 --to 1:10` to read the text of the strip","If you must read text on the screen, run `youtube-axi frames Chapters001 --at 0:57 --full-size` to cut 1 frame of 1280x720 at 0:57 from the video stream, about 500000 bytes"
   ```

   Open the `path` with the image reader of the harness. In Claude Code, use the file read tool.
   The strip has the frames from 10 seconds before to 10 seconds after the time, because the screen and the speech do not change at the same moment.
   The number of frames follows the interval of the storyboard.
   The path is absolute, because the image reader of the harness does not expand `~`.
   The second `help` hint cuts one full-size frame from the video stream. Use it only to read text on the screen. See [Look at a video](look-at-a-video.md#read-text-on-the-screen).

## Find several words

Put more than one word after the video. Each word has its own counts and its own tables. A `;` separates the counts of two words.

```bash
youtube-axi find Chapters001 abort memory --limit 2
```

```
matches: 12 in the transcript and 2 in the description for 'abort' (2 of 14 shown); 7 in the transcript and 1 in the description for 'memory' (2 of 8 shown)
description_hits_1[2]{text}:
  to a sticky starter which caused a short pause at the abort timer.
  With the baker seeing the abort timer flashing the bench team back in the kitchen had a
hits_1: []
description_hits_2[1]{text}:
  "This required tweaking preferment state in memory while the dough was resting, a delicate operation with"
hits_2[1]{time,chapter,text}:
  "2:08",3,keep a short memory and a longer memory of fold times on the card hydration
help[3]: "Run `youtube-axi transcript Chapters001 --from 0:40 --to 2:30` to read the part of the first hits",Run `youtube-axi find Chapters001 abort memory --limit 14` to see up to 14 hits for each term,"If you can read images, run `youtube-axi frames Chapters001 --at 0:57` to see 5 frames of 160x90 near 0:57 on 1 contact sheet, about 25000 bytes"
```

Put a term of more than one word in quotes, for example `"abort timer"`.
A repeated term is searched one time, also when its case is different.
To find a term that starts with `-`, put `--` before it: `youtube-axi find Chapters001 -- -bit`.

## Show more hits

`find` shows a maximum of 10 rows for each term. A cut term adds `(<shown> of <total> shown)`.
Run the `--limit` command of `help` to see all rows, or use `--limit <n>` with a value from 1 to 1000.
The rows of the description come first. The rows of the transcript follow in time order.

## Handle zero hits

Automatic captions write some words incorrectly. A search for the correct word then finds nothing.
The next example uses a misspelled word.

```bash
youtube-axi find Chapters001 guidence
```

```
matches: 0 in the transcript and 0 in the description for 'guidence'
hits: []
note: "the captions are automatic, and names can have an incorrect spelling"
help[1]: "Run `youtube-axi find Chapters001 guidance` to find 'guidance', the caption word with the nearest spelling to 'guidence'"
```

1. Run the first `help` command. It finds the caption word with the nearest spelling.
   Only automatic captions get this hint. A term of 5 letters or fewer gets it only for a very near word.
2. When the `help` gives no word, try a different spelling or a shorter part of the word.
3. When `help` gives `youtube-axi video <video> --full`, run it. The description often has the correct spelling.
   Without this hint, the description has 500 characters or fewer, and `find` already searched all of it.
