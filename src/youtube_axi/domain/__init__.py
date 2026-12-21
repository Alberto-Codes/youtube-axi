"""IO-free rules shared by every command.

import-linter forbids input and output modules here. Each module holds the
rules of one command or concern: ``failures`` (the error with exit code 1 and
the translation of downloader failures), ``clock`` (the time values),
``video`` (the video ID, the signals and the fields), ``live`` (the live
state),
``captions`` (the caption tracks and the paragraphs), ``local`` (the audio
format, the cost and the cache record of ``transcript --local``),
``transcript`` (its parts), ``sentences`` (whole sentences at the edges of a part), ``find``
(the distinct terms, the search, the context text and the nearest spelling),
``comments`` (the top comments and their timestamps),
``channel`` (the channel forms, the links, the recent videos and whether
their list is cut), ``frames`` (the storyboard, the moments and the image
files) and ``doctor`` (the version rules). This package gives the names that
the other layers use.

Attributes:
    __all__ (list[str]): The names that the other layers and the tests use.
"""

from youtube_axi.domain.captions import (
    PARAGRAPH_LIMIT,
    CaptionTrack,
    Paragraph,
    _events,
    caption_languages,
    caption_text,
    caption_track,
    expired,
    language_track,
    paragraphs,
    text_size,
)
from youtube_axi.domain.channel import (
    CHANNEL_DATA,
    CHANNEL_ID,
    NO_LINKS,
    channel_details,
    channel_failure,
    channel_target,
    description_links,
    recent_cut,
    recent_videos,
)
from youtube_axi.domain.clock import clock, parse_time
from youtube_axi.domain.comments import (
    Comment,
    TopComments,
    comment_text,
    no_comments,
    timestamps,
    top_comments,
)
from youtube_axi.domain.doctor import ProgramCheck, check_program
from youtube_axi.domain.failures import (
    DOCTOR_HINT,
    Failure,
    downloader_failure,
)
from youtube_axi.domain.find import (
    CONTEXT_LIMIT,
    Hit,
    context,
    distinct_terms,
    find_hits,
    first_hits_range,
    nearest_spelling,
    soundex,
)
from youtube_axi.domain.sentences import SENTENCE_REACH, whole_sentences
from youtube_axi.domain.transcript import TRANSCRIPT_LIMIT, tokens, transcript_part
from youtube_axi.domain.video import (
    VIDEO_ID,
    chapters,
    details,
    signals,
    video_id,
)

__all__ = [
    "CHANNEL_DATA",
    "CHANNEL_ID",
    "CONTEXT_LIMIT",
    "DOCTOR_HINT",
    "NO_LINKS",
    "PARAGRAPH_LIMIT",
    "SENTENCE_REACH",
    "TRANSCRIPT_LIMIT",
    "VIDEO_ID",
    "CaptionTrack",
    "Comment",
    "Failure",
    "Hit",
    "Paragraph",
    "ProgramCheck",
    "TopComments",
    "_events",
    "caption_languages",
    "caption_text",
    "caption_track",
    "channel_details",
    "channel_failure",
    "channel_target",
    "chapters",
    "check_program",
    "clock",
    "comment_text",
    "context",
    "description_links",
    "details",
    "distinct_terms",
    "downloader_failure",
    "expired",
    "find_hits",
    "first_hits_range",
    "language_track",
    "nearest_spelling",
    "no_comments",
    "paragraphs",
    "parse_time",
    "recent_cut",
    "recent_videos",
    "signals",
    "soundex",
    "text_size",
    "timestamps",
    "tokens",
    "top_comments",
    "transcript_part",
    "video_id",
    "whole_sentences",
]
