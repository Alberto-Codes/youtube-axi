# Look at a video

The ids and the output in this document are constructed examples. They do not exist on YouTube. To follow the steps, use your own video or `YE7VzlLtp-4`. Your output is different.

Use this guide to see what is on the screen of a video. The storyboard needs no video download. Full-size frames download a small part of the video stream.
The guide is for an agent that can read images. The examples use the video `Chapters001`.

## Decide if you need images

1. Answer from the text first. Use `video`, `transcript` and `find`.
2. Use images only when the question is about the screen, for example a slide, a diagram, a person or a place.
3. Read the image hint of `video`. It gives the cost before you run `frames`.

   ```
   "If you can read images, run `youtube-axi frames Chapters001 --by auto` to see 12 frames of 160x90 from the heatmap on 1 contact sheet, about 57000 bytes"
   ```

   The hint names the method that `auto` uses. The byte size is an estimate.
   A video without a usable storyboard gets the full-size hint of `frames --full-size` in its place, when the video has a usable stream. A video without both hints has no images that the tool can get.

## Get a contact sheet

1. Run `frames`.

   ```bash
   youtube-axi frames Chapters001
   ```

   ```
   frames: "12 from heatmap (auto: the heatmap has 100 points)"
   source: storyboard 160x90 and 1 frame per 4.9 s; each frame shows a moment in the 4.9 s after its label
   files[1]{path,covers,bytes}:
     /home/user/.cache/youtube-axi/Chapters001/sheet-heatmap-max12-sb0-6d6b64cc-1.jpg,"0:03-11:18",48118
   moments[12]{time,chapter,text}:
     "0:03",1,mark the dough length on the slate before the next fold jar of starter smells mild so we feed it with flour and cool ...
     ...
   ```

   The `frames` line names the method that the command used, and why.

2. Open each `path` with the image reader of the harness. In Claude Code, use the file read tool. The path is absolute, because an image reader does not expand `~`.
3. Find the time in the lower-left corner of each frame. The `moments` table gives the same times in the same order, with the chapter and the text.

## Look at one moment

1. Find the time in the text first. `find` gives the time of a word. `transcript --timestamps` gives the time of each paragraph.
2. Run the frame hint of `find` or `transcript --timestamps`.

   ```bash
   youtube-axi frames Chapters001 --at 2:34
   ```

3. Open the `path` of the strip. The strip has the frames from 10 seconds before to 10 seconds after the time.

- Use `--window <seconds>` to see more or less time, from 1 to 60 seconds. `--max` limits the frames of each strip, and keeps the frames nearest to the time.
- Use `--at` more than one time to get one strip for each time.
- `--at` and `--by` cannot be used together.

## Know what a frame shows

- A frame of 160x90 shows the layout, people, photos and very large text. It does not show the text of a slide or of code.
- A frame of 320x180 shows faces, places, diagrams and the titles of slides. It does not show small text.
- Do not guess small text. Read the transcript at the time of the frame, or get a full-size frame.

## Read text on the screen

Use this procedure only when the answer is in text on the screen, for example code, a table or a label.

1. Find the time with the storyboard first, with `frames --at <time>`. Find the frame that shows the text, and use its time.
2. Run `frames --at <time> --full-size`. The full-size hint of the storyboard output gives the command and the cost of one frame before you run it.

   ```
   "If you must read text on the screen, run `youtube-axi frames Chapters001 --at 3:54 --full-size` to cut 1 frame of 1280x720 at 3:54 from the video stream, about 500000 bytes"
   ```

3. Open the `path`. The frame is 1280x720 or smaller, and it has no time label. `covers` gives its time.

- Each `--at` gives one frame at exactly that time. To see more frames, give more `--at` times. `--window` is not available with `--full-size`.
- With `--by`, `--full-size` cuts the times of the method. The default `--max` is 4, because each frame costs approximately 500000 bytes of download.
- `--full-size` needs no storyboard. For a video without a usable storyboard, the empty state of `frames` gives the full-size hint.
- `downloaded` gives the bytes that the command read from the video stream. A frame from the cache costs 0 bytes.
- The first cut can wait some seconds, because YouTube can refuse a new stream URL for some seconds. When the stream refuses a cut, the command gets new URLs one time.
- `0 full-size (...)` means that the video has no stream format to cut from. Use the storyboard frames of the hint.
- `the stream refused the request two times; try again later`: use the storyboard frames of the hint now, and try the full-size frame again later.

## Select other moments

- Without `--by`, the command uses `auto`: the first method that has data, in this order: `heatmap`, `comments`, `chapters`, `scenes`, `interval`.
  The `skipped` table gives the reason that `auto` did not use each earlier method. Give `--by` only when you want one method.
- Use `--by heatmap` to see the moments that viewers watch again.
- Use `--by comments` to see the moments that the comments cite. The first call gets the top 100 comments. `auto` uses the comments only when they are in the cache, for example after `comments`.
- Use `--by interval --max 20` for 20 frames at equal intervals on one sheet.
- Use `--by scenes` to see the moments where the picture changes. It is the correct method for a video without chapters, a talk with inserts, slides, or a screen recording.
  The command compares the storyboard frames and does not download the video stream. The `frames` line gives the number of changes, for example `12 from scenes (the 8 largest of 41 changes above 0.3 and 4 to fill gaps)`.
  A third of `--max` fills the longest gaps, so that the sheet covers the complete video. When a long part still has no frame, the line ends with `no frame from <start> to <end>`. Give a larger `--max` to see that part.
  A return to the same shot, for example to the presenter, counts one time. The first call gets all storyboard fragments, approximately 300000 to 450000 bytes for a video of 11 to 19 minutes.
- Use `--max <n>` with a value from 1 to 100. Each sheet has a maximum of 20 frames.
- Use `--no-sheet` to get one file for each frame.

A second call with the same flags uses the files in the cache again. It makes no request.

## Handle an empty result

- `0 (YouTube made no seek-bar images for this video)`: the video has no storyboard. Use the text.
- `0 (the storyboard frames are 48x27, too small to show a layout)`: the frames are too small. Use the text, or run the `--full-size` hint to cut full-size frames from the video stream.
- `0 from scenes (...)` with `--full-size`: the storyboard cannot show the changes. Run the hint. It names a method that has data.
- `0 from heatmap (...)`, `0 from comments (...)` or `0 from chapters (...)`: the video has no data for this method. Run the hint. It names a method that has data.
- `note: the frames have no time labels`: run `youtube-axi doctor --offline`. The `moments` table gives the times in order.
