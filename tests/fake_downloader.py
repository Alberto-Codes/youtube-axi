"""Test-only ``Downloader`` that reads tests/fixtures/ and counts each request.

It never contacts the network and never runs the downloader. A storyboard
URL gets the recorded first fragment of its format, for each fragment
number, because the fixtures keep only the first fragment. A recorded
failure in ``downloader.json`` raises the same message that the real adapter
selects from the recorded stderr. With ``refusing`` set, each caption request
fails as the real adapter fails for HTTP 429 (``RATE_LIMITED``). An audio
download writes ``AUDIO`` into the directory of the caller, as the real
adapter writes the audio file there.
"""

import json
import re
from pathlib import Path

from youtube_axi.adapters.downloader import last_error
from youtube_axi.ports import DownloadError

FIXTURES = Path(__file__).resolve().parent / "fixtures"
# The text of YtDlp.fetch for an HTTP 429 response of a caption request: the
# refusal "HTTP Error 429: Too Many Requests".
# tests/test_downloader.py proves that the adapter gives it for HTTP 429.
RATE_LIMITED = "rate-limited"
CHANNEL_URL = re.compile(r"https://www\.youtube\.com/(?:channel/)?([^/]+)/videos")
# The last line of the recorded run of 2026-11-12 for a handle that no channel
# has; the text of the downloader for an unknown channel ID ends in HTTP 400.
# The bytes of each fake audio download; the fake frame cutter reads them.
AUDIO = b"fake audio of the original speech"
UNKNOWN_CHANNEL = (
    "ERROR: [youtube:tab] {}/videos: Unable to download API page: "
    "HTTP Error 404: Not Found (caused by <HTTPError 404: Not Found>)"
)


def _first(data: dict, count: int) -> dict:
    entries = data.get("entries")
    return data | {"entries": entries[:count]} if isinstance(entries, list) else data


def _params(url: str) -> dict[str, str]:
    query = url.partition("?")[2]
    return dict(part.partition("=")[::2] for part in query.split("&"))


class FakeDownloader:
    """Fixture data for each video ID, with optional variants made by a test.

    Attributes:
        calls (list[tuple[str, str]]): ("metadata", id), ("fetch", url),
            ("channel", url), ("comments", id),
            ("search", "ytsearch<limit>:<query>") and
            ("audio", "<id> <format>").
        audio_error (str | None): The message of a failed audio download.
        infos (dict[str, dict]): Metadata that replaces or adds a fixture.
        captions (dict[str, bytes]): Caption bodies by video ID, for a video
            whose fixture has no caption file.
        channels (dict[str, dict]): Channel data that replaces a fixture, by
            channel ID or handle.
        comment_lists (dict[str, list]): Comment lists that replace or add a
            fixture.
        limits (list[int]): The limit of each comment request.
        searches (dict[str, dict | str]): By query, a response that replaces
            a fixture, or the stderr line of a failed search.
        counts (list[int]): The video count of each channel request.
        refusing (bool): Whether each caption request fails with HTTP 429.
    """

    def __init__(self) -> None:
        """Start with no calls and no replaced fixtures."""
        self.calls: list[tuple[str, str]] = []
        self.infos: dict[str, dict] = {}
        self.captions: dict[str, bytes] = {}
        self.channels: dict[str, dict] = {}
        self.comment_lists: dict[str, list] = {}
        self.limits: list[int] = []
        self.searches: dict[str, dict | str] = {}
        self.counts: list[int] = []
        self.refusing = False
        self.audio_error: str | None = None

    def metadata(self, video_id: str) -> bytes:
        self.calls.append(("metadata", video_id))
        if video_id in self.infos:
            return json.dumps(self.infos[video_id]).encode()
        folder = FIXTURES / video_id
        record = folder / "downloader.json"
        if record.exists():
            recorded = json.loads(record.read_text())
            if recorded["exit_code"] != 0:
                raise DownloadError(last_error(recorded["stderr"]))
        info = folder / "info.json"
        if not info.exists():
            raise DownloadError(
                f"ERROR: [youtube] {video_id}: This video is unavailable"
            )
        return info.read_bytes()

    def _storyboard(self, url: str) -> bytes:
        video_id = url.split("/sb/", 1)[1].split("/", 1)[0]
        info = self.infos.get(video_id)
        if info is None:
            info = json.loads((FIXTURES / video_id / "info.json").read_text())
        for item in info["formats"]:
            urls = [fragment["url"] for fragment in item.get("fragments") or []]
            path = FIXTURES / video_id / f"storyboard.{item['format_id']}.0.webp"
            if url in urls and path.exists():
                return path.read_bytes()
        raise DownloadError("network failure: no fixture for this URL")

    def fetch(self, url: str) -> bytes:
        self.calls.append(("fetch", url))
        if "/sb/" in url:
            return self._storyboard(url)
        if self.refusing:
            raise DownloadError(RATE_LIMITED)
        params = _params(url)
        video_id, language = params.get("v", ""), params.get("lang", "")
        if video_id in self.captions:
            return self.captions[video_id]
        track = FIXTURES / video_id / f"captions.{language}.json3"
        if track.exists():
            return track.read_bytes()
        raise DownloadError("network failure: no fixture for this URL")

    def channel(self, url: str, count: int) -> bytes:
        # Like `--playlist-items 1:<count>`, the response has the first entries.
        self.calls.append(("channel", url))
        self.counts.append(count)
        match = CHANNEL_URL.fullmatch(url)
        assert match, f"not a /videos URL of a channel: {url}"
        key = match.group(1)
        if key in self.channels:
            return json.dumps(_first(self.channels[key], count)).encode()
        for path in FIXTURES.glob("*/channel.json"):
            data = json.loads(path.read_text())
            if key == data["channel_id"] or key.lower() == data["uploader_id"].lower():
                return json.dumps(_first(data, count)).encode()
        raise DownloadError(UNKNOWN_CHANNEL.format(key))

    def audio(self, video_id: str, format_id: str, folder: str) -> tuple[str, int]:
        self.calls.append(("audio", f"{video_id} {format_id}"))
        if self.audio_error is not None:
            raise DownloadError(self.audio_error)
        path = Path(folder) / "audio.webm"
        path.write_bytes(AUDIO)
        return str(path), len(AUDIO)

    @property
    def requests(self) -> int:
        return len(self.calls)

    @property
    def audio_downloads(self) -> int:
        return sum(1 for kind, _ in self.calls if kind == "audio")

    @property
    def caption_requests(self) -> int:
        return sum(
            1 for kind, url in self.calls if kind == "fetch" and "/sb/" not in url
        )

    def comments(self, video_id: str, limit: int) -> bytes:
        # Like the downloader, comment_count is the number got, not the total.
        self.calls.append(("comments", video_id))
        self.limits.append(limit)
        if video_id in self.comment_lists:
            entries = self.comment_lists[video_id]
        else:
            path = FIXTURES / video_id / "comments.json"
            if not path.exists():
                raise DownloadError("network failure: no comment fixture")
            entries = json.loads(path.read_text())["comments"]
        got = entries[:limit]
        return json.dumps(
            {"id": video_id, "comment_count": len(got), "comments": got}
        ).encode()

    def search(self, query: str, limit: int) -> bytes:
        # The recorded responses are in tests/fixtures/search/, by query.
        self.calls.append(("search", f"ytsearch{limit}:{query}"))
        replaced = self.searches.get(query)
        if isinstance(replaced, str):
            raise DownloadError(last_error(replaced))
        if replaced is not None:
            return json.dumps(replaced).encode()
        for path in (FIXTURES / "search").glob("*.json"):
            data = json.loads(path.read_text())
            if data["id"] == query:
                data["entries"] = data["entries"][:limit]
                return json.dumps(data).encode()
        raise DownloadError("network failure: no search fixture for this query")
