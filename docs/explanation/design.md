# Design

This document explains why `youtube-axi` has its shape.

## The problem

A user asks an agent to "see" a video.
The word "see" has many meanings. The user can want a summary, one fact, or the look of one screen.
Most questions need text only. Some questions need a small number of images.

A tool that returns all text and many frames in one call wastes tokens.
It also fails for a model that cannot read images.

## The decision: small steps, not one answer

The tool gives the agent a sequence of small steps.
Each step returns a small quantity of content, the cost of the next steps, and hints.

| Step | The agent gets | Typical question that stops here |
|---|---|---|
| Orient | Title, description, chapters, signal list | "Is this video about X?" |
| Read | Transcript by chapter or time range | "Summarize this video." |
| Zoom | Timestamps of words in the transcript | "Where does he talk about mockups?" |
| Look | Image files near a timestamp | "What did the mockup page look like?" |

The agent can start at any step and can skip steps.
The hints show possible steps. They do not set a fixed order.

## The tool does not reason

The tool gets data, cuts it into small parts, and reports facts.
The agent does all reasoning:

- The agent writes the summary.
- The agent records the people, the products and the claims that it finds, with timestamps.
- The agent selects the words to find, from its notes or from the next question of the user.
- The agent decides when the answer is sufficient.

The tool does not keep the notes of the agent.
It keeps only the data that it downloads, so that a second call is fast and does not contact YouTube again.

## Each video has different signals

Some videos have a "most replayed" graph, chapters, and comments that contain timestamps. Other videos have none of these.
The first call reports each signal, and reports an absent signal as absent.
The hints then use the best signal that the video has.

Example: a new video has chapters but no "most replayed" data.
The hint suggests one frame for each chapter and gives the reason.
See [../reference/signals.md](../reference/signals.md) for the order.

## Images are files

A command-line tool prints text. It cannot show an image to a model.
The tool writes image files and prints their paths, with the timestamp and the transcript line for each.
The harness opens the files with its own image reader.

The tool cannot know if the model reads images.
Thus each image hint starts with the condition "If you can read images".
Each image hint also gives the number of files and their size.
A model without vision ignores the hint and continues with text.

## Two image costs

The tool has a low-cost source and a high-cost source.

- **Storyboard.** YouTube makes grids of small frames for the seek bar. A frame is 160x90 or 320x180, one for each 2 to 10 seconds. The tool gets them without a video download. They show the layout of a screen, people and large text, but not small text.
- **Stream.** The tool cuts a full-size frame at an exact time from the video stream. It gets only the necessary part of the stream.

The low-cost source comes first. The agent asks for a full-size frame only when it must read the screen.

## A frame is a short strip, not one image

The speaker and the screen do not change at the same moment.
Thus `frames --at` returns a short strip of frames before and after the timestamp.

## Captions contain errors

Automatic captions write names incorrectly, for example "Versal" for "Vercel".
A search for the correct name then finds nothing.
The empty result says that the captions are automatic and suggests the caption word with the nearest spelling.
It also suggests the complete description, where names are usually correct, when `video` cuts it.

## The creator is context

The channel description, the channel links and the other videos of the channel help the agent to judge a video.
The `channel` command returns this data on request. The first call shows only the channel name and the `channel` hint.

## A topic without a video

An agent can have a topic but no video. `search` gives a short list of candidate videos with one request.
The list has the data that the agent needs to select a video: the title, the channel, the duration and the views.
A web search of the harness for YouTube videos often returned results that were not videos and that had no duration or channel.

The tool decided against two search scopes, because no current task needs them:

- A sort by the newest videos. YouTube removed the sort by upload date from its search filters in January 2026. `channel` gives the newest videos of one creator.
- A search inside one channel. The query can contain the creator name.

[commands.md](../reference/commands.md#decisions) gives the evidence and the form that each one would have.

## What the tool does not do

- It does not describe images. A model without vision gets text only.
- It does not transcribe audio by itself. A video without captions reports that fact. `transcript --local` makes a transcript on the machine only when the agent asks for it.
- It does not download complete videos to keep.
- It does not write to YouTube.
- It does not give recommendations, related videos or playlists. `search` gives only the results of a query.
