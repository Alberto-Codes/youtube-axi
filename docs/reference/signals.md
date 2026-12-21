# Signals

This document lists the signals that `youtube-axi` reports and the order in which it uses them to select frames.
The `video` command reports the signal list. After `comments`, the comment signal gives the number of comments with timestamps. `frames` operates with the methods `auto`, `heatmap`, `comments`, `chapters`, `scenes` and `interval`. `auto` is the default. `frames --full-size` uses the stream signal.

## Signal list

The `video` command reports each signal. An absent signal has an explicit zero and a cause.
The exact values are in [commands.md](commands.md#signals). The description and the channel are fields of the `video` view, not signal rows.

| Signal | Source | Use | Typical absence |
|---|---|---|---|
| Description | Video metadata | Correct spelling of names, links, a summary by the creator | Rare |
| Chapters | Video metadata | Section limits for the transcript and for frames | The creator did not add timestamps |
| Captions | Caption tracks, manual or automatic | Transcript and search | Music videos, some languages. A track can also be not available now, for example when YouTube returns no data. |
| Heatmap | The "most replayed" graph | The moments that viewers watch again | New videos, videos with few views, Shorts |
| Comments | Top comments | Opinions, corrections, timestamps that viewers cite | Comments are off |
| Storyboard | Seek-bar thumbnails | Low-cost frames of 160x90 or 320x180 (101x180 for a Short), 1 for each 1 to 10 seconds | Rare. Some short videos have only frames of 48x27. |
| Stream | Video formats | Full-size frames at an exact time | Private or restricted videos |
| Channel | Channel metadata | The creator description and links | Rare |

The captions signal has one of these states:

| State | Value |
|---|---|
| Present | `<language> (<kind>) <n> chars`, for example `en (automatic) 3775 chars` or `es (manual) 76 chars and 5 other manual tracks`; when the video language is not known, `ja (manual) 29 chars; the video language is not known, other manual tracks: en, en-US, es, es-ES` |
| Present, local transcript | `<language> (local transcript, model large-v3-turbo) <n> chars`, when `transcript --local` made the track and no YouTube caption track is in the cache |
| Present, size not read | `<language> (<kind>) size not read`, for example `en (automatic) size not read` or `es (manual) size not read and 5 other manual tracks` |
| Only sound markers | `<language> (automatic) 0 chars of speech (the captions contain only sound markers)` |
| Not available now | `<language> (<kind>), not available now (<cause>)`, for example `en (automatic), not available now (YouTube returned no data)`, or with the cause of a new refusal in the record of caption requests: `YouTube refused a caption request from this host at <time> UTC; the next caption request is at <time> UTC` |
| Absent | `0 tracks (the video has no captions)` |

`<kind>` is `manual`, `automatic` or `translation` for a YouTube caption track, and `local transcript, model large-v3-turbo` for a local transcript. `<language>` is the language code without an ID suffix, for example `en` for the key `en-RelVidEn001`.
The size counts speech only: the command removes the sound markers of automatic captions, for example `[music]` and `>>`. See [commands.md](commands.md#sound-markers).
The track selection order is in [commands.md](commands.md#track-selection).
A local transcript is text that the host made from the audio stream with `transcript --local`. It sends no caption request. A YouTube caption track in the cache comes before it. See [commands.md](commands.md#local-transcript).

A caption track that the command cannot get now is a state of the captions signal, not an error.
A machine translation that YouTube refuses has the cause `YouTube refused the machine translation`. It does not tell that YouTube limits the host.
The command does not keep the response, and the next `transcript` or `find` requests the track again.
`video`, `comments`, `channel`, `search` and `frames` operate. `transcript` and `find` report the state. `find` says it in its `matches` line, also when a term has a match.
`frames` gives the state one time in its `captions` line, and its `moments` table has no `text` column. See [Moments without captions](commands.md#moments-without-captions).

### Caption size without a caption request

Decision: `video` sends no caption request.

- The track and its kind come from the metadata: `subtitles` and `automatic_captions` give the track of the video language, and its key gives `manual`, `automatic` or `translation`. The number of other manual tracks also comes from the metadata.
- The size needs the caption text, thus a caption request. `video` gives the size only for a track in the cache. Before `transcript` or `find` reads the track, the value is `size not read`.
- The state `0 chars of speech` also needs the text. Before a read, the value is `size not read`.
- While a refusal of a caption request is new, `video` gives the state `not available now` with the cause of the record, with no request. After a failure that is not a refusal, for example an empty response, `video` gives `size not read`, because it does not keep that state.
- The refusal state gives the time of the refusal and the time of the next caption request. It gives no duration of the limit, because YouTube gives none. In the wait, the `transcript` and `find` hints of `video` give the time of the next caption request.
- YouTube limits only the caption requests of the host. In the wait, the other signals and the commands `video`, `comments`, `frames`, `channel` and `search` operate. `doctor` gives the state of the record in its `captions` line. See [commands.md](commands.md#wait-after-a-refusal).

Reasons:

- YouTube limits caption requests for each host, and a refused request can make the limit longer.
- `video` is the step that selects a video. An agent runs it for each candidate of `search` or `channel`. When `video` requests the captions, each candidate costs one caption request, also when the agent then reads no transcript.
- The `transcript` hint of `video` occurs for each video with a caption track. `transcript` gives the size on its `size` line before the text.
- The image hint and the other hints of `video` do not use the caption size.


### Live video

`video` does not read the signals of a video whose `live_status` is `is_live`, `is_upcoming` or `post_live`. The transcript, the heatmap, the chapters and the frames do not exist while a video is live.
Each signal has the value `not read (<cause>)`, and the `live` field of the view names the state. See [commands.md](commands.md#live-streams).

| `live_status` | Value of each signal |
|---|---|
| `is_live` | `not read (the video is live now)` |
| `is_upcoming` | `not read (the video has not started)` |
| `post_live` | `not read (the live stream ended a short time ago and YouTube has not processed it)` |

The command makes no request for the captions, the storyboard, the comments or the stream of a live video. `frames` does not select frames for it: it stops with the error of [Live states](commands.md#live-states).
The downloader call of this tool refuses the metadata of a video that has not started, because the call has no `--wait-for-video` or `--ignore-no-formats-error`. Then `video` shows no signals. It gives the error of [Live states](commands.md#live-states), with the relative start time of the YouTube message, for example `when the command ran, YouTube said that it starts in 3 hours`.

### Usable storyboard

The command uses the storyboard format with the largest frames. A storyboard is usable when one frame has a minimum of 10000 pixels (`MIN_PIXELS`).
The rule is on the area, not on the width, so that a frame of 159x90 (14310 pixels) and the vertical frame of a Short, 101x180 (18180 pixels), are usable.
Frames of 48x27 (1296 pixels), 80x45 (3600 pixels) and 50x90 (4500 pixels) are too small to show a layout.
A storyboard that is not usable gives the empty states of `frames`, and the `--full-size` hint when the stream is usable.

## Frame selection order

`frames` without `--by`, and `frames --by auto`, use the first method in this order that has data.
Do not change the order without a change to this table in the same change.

| Order | Method | Condition for `auto` | Moments |
|---|---|---|---|
| 1 | `heatmap` | The heatmap has points | The highest peaks, with a minimum distance between them. See [Heatmap](#heatmap). |
| 2 | `comments` | `comments.json` is in the cache, a minimum of 3 comments contain a timestamp, and a minimum of 2 comments cite the same moment | The timestamps that the most comments cite. See [Comments](#comments). |
| 3 | `chapters` | The video has a minimum of 2 chapters | The start of each chapter plus 5 seconds, or the middle of a chapter of less than 10 seconds |
| 4 | `scenes` | The video has a [usable storyboard](#usable-storyboard) | The largest visual changes in the storyboard frames, then the middle of the longest gaps |
| 5 | `interval` | Always | Equal intervals through the duration |

The `frames` line names the method and the reason, for example `12 from heatmap (auto: the heatmap has 100 points)`.
The `skipped` table gives the reason that `auto` did not use each earlier method. See [commands.md](commands.md#automatic-selection).
The agent can select a different method with `--by`.

### Requests of `auto`

- `auto` makes no comment request. It uses the comment timestamps only when `comments.json` is in the cache.
  When the cache has no comments, the reason is `the cache has no comments`, and a hint gives `--by comments`.
- `--by comments` gets the top 100 comments one time when the cache has no comments, with the use case of `comments`. A second call makes no request.
- `auto` makes no stream request for the selection. `scenes` gets the storyboard fragments.
- The heatmap and the chapters are in the metadata. They need no request after `info.json`.

### Methods without data

A method without data, asked for by name with `--by`, is a definite empty state with exit code 0.
Its hint gives the first method of the order, after the method that was asked for, that has data. The conditions are the conditions of `auto`.
`--by comments` has data when one or more comments contain a timestamp. `--by chapters` has data when the video has one or more chapters.

## Heatmap

`frames --by heatmap` selects the moments that viewers watch again. The source is the `heatmap` list in `info.json`: points of `{start_time, end_time, value}`. A video has 100 points or none.

| Rule | Constant | Effect |
|---|---|---|
| Peak | none | A point is a peak when its value is equal to or larger than the value of each adjacent point. |
| Distance | `PEAK_DISTANCE` = 10 s | The minimum distance between two moments is the duration divided by 2 × `--max`, and not less than 10 seconds. |
| Order | none | The highest peak comes first. At the same value, the earlier peak comes first. A peak nearer than the distance to a peak that is already kept is removed. A maximum of `--max` peaks stay. |

- The moment of a peak is the middle of its point, rounded down to a whole second.
- For an 11:22 video and `--max 12`, the distance is 682 / 24 = 28.4 seconds. For a 2-minute video and `--max 12`, the distance is 10 seconds.
- A video with fewer peaks than `--max` gives fewer moments.

## Comments

`frames --by comments` selects the timestamps that the most comments cite. The source is the `timestamps` list of each comment in `comments.json`.

| Rule | Constant | Effect |
|---|---|---|
| Group | `COMMENT_GROUP` = 10 s | The timestamps go in time order. A group starts at its first timestamp, and contains each timestamp less than 10 seconds after that start. Thus `1:40` and `1:42` count as one moment. |
| Count | none | The count of a group is the number of comments that cite a timestamp of the group. A comment counts one time for each group. |
| Moment | none | The moment of a group is its timestamp that the most comments cite. At the same number, the earlier timestamp. |
| Order | none | The group with the largest count comes first. At the same count, the earlier moment comes first. A maximum of `--max` groups stay. |
| Condition of `auto` | `MIN_CITING` = 3, `MIN_AGREEING` = 2 | `auto` uses comments only when a minimum of 3 comments contain a timestamp, and a group has a count of 2 or more: viewers agree on a moment. `--by comments` uses each comment with a timestamp. |

The constants of the heatmap, the comments and the order are in `src/youtube_axi/domain/moments.py` and `src/youtube_axi/domain/auto.py`.

`auto` needs agreement on a moment, not only likes or density of timestamps. Likes measure the opinion of a comment. A density rule would pass one comment on a short video.

## Scenes

`frames --by scenes` selects the moments where the picture changes. The source is the storyboard. See [commands.md](commands.md#scenes) for the output.

### Rules

The frame cutter makes a grey copy of each storyboard fragment, with a thumbnail of 32 pixels in width for each frame (32x18 for a frame of 16:9).
The score of two thumbnails is the mean absolute difference of their pixels, divided by 100, with a maximum of 1. This is the scale of the scene score of `ffmpeg`, without its motion term.
The motion term compares each difference with the difference before it. Storyboard frames are 2 to 10 seconds apart, so the term removed real changes: an insert directly after an insert, and the return to the presenter after an insert.

| Rule | Constant | Effect |
|---|---|---|
| Change | `SCENE_SCORE` = 0.3 | Each frame with a score of 0.3 or more against the frame before it is a change. The largest score comes first, the earlier frame at the same score. |
| Equality | `EQUAL_SCORE` = 0.1 | A change with a score below 0.1 against a change that is already kept is almost equal to it, and the command removes it. |
| Cover | `COVER_SHARE` = 3 | The changes get a maximum of `--max` less `--max` // 3 places, for example 8 of 12 and 14 of 20. The other places are for the gaps, so that a part of the video without a large change also gets frames. |
| Gap | none | While there are fewer than `--max` moments, the gap with the most frames without a moment gets the frame at its middle. The earlier gap comes first at the same length. |
| Long part | `GAP_FACTOR` = 2 | When a part of the video longer than 2 × duration / `--max` has no frame, the `frames` line ends with `; no frame from <start> to <end>` for the longest such part. A part is between two moments, or between a moment and the start or the end of the video. |

The constants are in `src/youtube_axi/domain/scenes.py`. The rules have no input or output. `--by auto` calls `select_scenes` with the thumbnails.
Adjacent frames of the same scene often have a score below 0.1. An equality score of 0.1 removes near-duplicate changes and keeps distinct inserts.

Without places for the gaps, the largest changes can all fall in one band of the video, and a long quiet part gets no frame. The cover rule keeps inserts that are near each other, and still fills the longest gaps.

The storyboard is the source for `--by scenes`. The stream often misses cross-fades and short inserts, because a change that is spread over many frames stays below the score of 0.3. The storyboard also costs far fewer bytes, and the cache keeps it for the other methods.

## Frames for one moment

`frames --at <time>` does not use the selection order.
It returns a strip of frames from `<time> - window` to `<time> + window`. See [commands.md](commands.md#frames-near-one-time).
The storyboard is the source. With `--full-size`, the video stream is the source of the same frames. See [commands.md](commands.md#full-size-frames).
When the stream signal is `none`, `frames --full-size` gives an empty state with a hint to the storyboard frames.

### Label and picture

A storyboard frame is the picture of an interval, for example 4.9 s, not of the second on its label.
The label is the start of the interval, rounded up to a whole second. The picture is from a later moment in the interval.
The offset is not a fixed value for every video. Thus the command does not move the label. The `source` line of an output with frames states the uncertainty: `each frame shows a moment in the 4.9 s after its label`.
A storyboard frame and a full-size frame with the same label can show different pictures. To read text that a storyboard frame shows, cut full-size frames at its label and some seconds after it.

## Limits

- The storyboard shows layout and color. It does not show small text. A full-size frame of the stream shows small text, and costs approximately 500000 bytes of download.
- The heatmap shows viewer interest. It does not show where the screen changes.
- Automatic captions contain errors in names and in technical terms.
