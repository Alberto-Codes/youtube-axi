# Documentation

This directory follows [Diátaxis](https://diataxis.fr/).
Each document has one of four purposes. Put a new document in the directory that agrees with its purpose.

| Directory | Purpose | The reader wants to |
|---|---|---|
| `tutorials/` | Learning | Do a first task with help |
| `how-to/` | Tasks | Complete a known task |
| `reference/` | Facts | Find an exact fact |
| `explanation/` | Understanding | Know why |

## Documents

Tutorial:

- [tutorials/first-video.md](tutorials/first-video.md): a guided first run with one video.

How-to:

- [how-to/summarize-a-video.md](how-to/summarize-a-video.md): get the text that a summary needs.
- [how-to/find-a-moment.md](how-to/find-a-moment.md): find the time at which a video speaks about a topic.
- [how-to/look-at-a-video.md](how-to/look-at-a-video.md): get contact sheets of frames and open them.

Explanation:

- [explanation/design.md](explanation/design.md): the steps, the division of work, and the reasons.
- [explanation/development.md](explanation/development.md): the toolchain, the gates, the architecture and the rules for each command change.

Reference:

- [reference/commands.md](reference/commands.md): commands, output, errors, exit codes.
- [reference/signals.md](reference/signals.md): signals and the frame selection order.

## Constructed examples

The ids in output examples are constructed and do not exist on YouTube. To try
a command, use your own video or `YE7VzlLtp-4`. The examples also use constructed
titles, creator names and quoted text.

## Writing rules

The documents use the rules of ASD-STE100 Simplified Technical English.

- Write short sentences. Use a maximum of 20 words for an instruction and 25 words for a description.
- Use the active voice and the simple present tense.
- Give one instruction in each sentence.
- Use one word for one thing. The terms below have one meaning in all documents.
- Do not write a tutorial or a guide for a command that does not operate.

## Terms

| Term | Meaning |
|---|---|
| Agent | The model that runs commands for a user |
| Harness | The program that hosts the agent, for example Claude Code, Codex or OpenCode |
| Signal | A type of data that a video has or does not have, for example chapters |
| Frame | One image from the video |
| Storyboard | A grid of small frames that YouTube makes for the seek bar |
| Contact sheet | One image file that contains many frames, each with its timestamp |
| Hint | A command that the output suggests as a possible next step |
