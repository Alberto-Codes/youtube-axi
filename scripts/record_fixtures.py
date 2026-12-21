"""Record the downloader fixtures in tests/fixtures/ again.

Run: ``uv run python scripts/record_fixtures.py``. The script contacts YouTube.
It needs ``yt-dlp`` with ``yt-dlp-ejs`` and ``deno`` on PATH. It does not
sign in and does not use cookies.

Fixture directories use constructed video ids. Before you record, fill each
``source`` field with a real YouTube video id (or channel URL for
``CHANNEL``). The script refuses to run when a ``source`` is empty, so this
file never stores a real creator's id in the repository.

The script trims each recording to the fields that the commands read, and it
replaces each stream URL with a placeholder, because a stream URL contains the
IP address of the host that made the request. After a successful download it
rewrites the recorded ``id`` and related URL fields to the constructed key.

The script does not write live comments. A public repository must not republish
real commenter handles, channel ids, channel URLs or comment text. Keep the
constructed ``comments.json`` files under ``tests/fixtures/``; edit them by
hand when a test needs a new comment shape.

Warning: a fresh recording still writes real caption speech, real
storyboard frames and signed timedtext query parameters. Before you commit,
replace caption and local-transcript speech with constructed text, generate
storyboard tiles, and strip ``signature``, ``sig``, ``ei`` and ``sparams``
(keep ``expire``, ``v``, ``lang`` and ``tlang``). Do not republish other
people's speech, lyrics or video frames.

Warning: a fresh recording still writes real titles, descriptions,
tags, chapter titles, uploader names, handles, channel ids and channel URLs.
Before you commit, replace that metadata with constructed data, keep the
constructed video id of the fixture directory, and replace search result
titles and creator fields. Do not republish real people or their videos.
"""

import datetime
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
YT_DLP = ["yt-dlp", "--ignore-config", "--no-progress"]

# Constructed fixture id -> role and empty ``source`` (fill before recording).
VIDEOS: dict[str, dict[str, Any]] = {
    "Chapters001": {
        "role": "chapters, heatmap, comments that cite timestamps, automatic captions",
        "source": "",
        "captions": ("automatic_captions", "en"),
        "caption_chapters": 3,
    },
    "ManualCap01": {
        "role": "manual captions, heatmap, no chapters",
        "source": "",
        "captions": ("subtitles", "en"),
        "caption_chapters": None,
    },
    "SmallVid001": {
        "role": "small video: no chapters, no heatmap, no captions, few comments",
        "source": "",
        "captions": None,
        "caption_chapters": None,
    },
}

# Constructed fixture id -> case and empty ``source`` (fill before recording).
FAILURES: dict[str, dict[str, str]] = {
    "PrivateVid1": {"case": "private video", "source": ""},
    "PolicyGone1": {"case": "removed for a policy violation", "source": ""},
    "TosRemoved1": {"case": "removed for a terms of service violation", "source": ""},
    "Unavailabl1": {"case": "unavailable", "source": ""},
    "CopyClaim01": {"case": "blocked by a copyright claim", "source": ""},
    "AgeNoForm01": {
        "case": "age-restricted, no format without sign-in",
        "source": "",
    },
    "AgeRestrict": {
        "case": "age-restricted, metadata and some formats without sign-in",
        "source": "",
    },
}

# Constructed channel id and empty source URL (fill before recording).
CHANNEL = {
    "id": "UC0000KitchenBenchmark01",
    "source": "",
}

# Stream formats to keep: one muxed, two video-only, two audio-only, one HLS.
KEEP_FORMATS = {"18", "136", "137", "140", "251", "232"}
IP_PARAM = re.compile(r"([?&/]ip[=/])(?!0\.0\.0\.0)[0-9a-fA-F.:%]+")


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run the downloader and return the completed process."""
    print("+", " ".join(args), file=sys.stderr)
    return subprocess.run(args, capture_output=True, text=True, check=False)


def _strip_signing(url: str) -> str:
    """Keep only URL params that tests or src read; drop signing and the rest.

    Kept: ``expire`` (src expired/stream), ``v``/``lang`` (fake downloader),
    ``tlang`` (translation detection), ``itag`` (stream placeholders).
    """
    if "?" not in url:
        return url
    base, _, query = url.partition("?")
    keep = {"expire", "v", "lang", "tlang", "itag"}
    kept: list[str] = []
    for part in query.split("&"):
        key = part.partition("=")[0].lower()
        if key in keep and part:
            kept.append(part)
    return base + ("?" + "&".join(kept) if kept else "")


def scrub(value: Any, format_id: str = "") -> Any:
    """Replace stream URLs with a placeholder and remove IP addresses.

    Also strip signing parameters from timedtext and storyboard URLs. A later
    recording still needs constructed caption speech and generated storyboard
    images before commit (see the module warning).
    """
    if isinstance(value, dict):
        fid = str(value.get("format_id", format_id))
        return {k: scrub(v, fid) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, format_id) for v in value]
    if isinstance(value, str) and "googlevideo.com" in value:
        return (
            f"https://rr1---sn-fixture.googlevideo.com/videoplayback?itag={format_id}"
        )
    if isinstance(value, str):
        text = IP_PARAM.sub(r"\g<1>0.0.0.0", value)
        if any(x in text for x in ("timedtext", "/sb/", "signature=", "sparams=")):
            text = _strip_signing(text)
        return text
    return value


def trim_info(info: dict[str, Any]) -> dict[str, Any]:
    """Keep the fields that the commands read, and fewer formats and tracks."""
    drop = {
        "requested_formats",
        "requested_downloads",
        "requested_subtitles",
        "thumbnails",
    }
    out = {k: v for k, v in info.items() if k not in drop}
    out["formats"] = [
        f
        for f in info.get("formats") or []
        if f.get("ext") == "mhtml"
        or str(f.get("format_id")).split("-")[0] in KEEP_FORMATS
    ]
    out["subtitles"] = {
        lang: [t for t in tracks if t.get("ext") == "json3"]
        for lang, tracks in (info.get("subtitles") or {}).items()
    }
    out["automatic_captions"] = {
        lang: [t for t in tracks if t.get("ext") == "json3"]
        for lang, tracks in (info.get("automatic_captions") or {}).items()
        if lang.split("-")[0] == "en"
    }
    out["_fixture"] = {
        "trimmed": "formats (storyboards and itags "
        + ",".join(sorted(KEEP_FORMATS))
        + "), caption tracks (json3 only; automatic: en only), thumbnails",
        "automatic_caption_languages": len(info.get("automatic_captions") or {}),
        "stream_formats": sum(
            1 for f in info.get("formats") or [] if f.get("ext") != "mhtml"
        ),
    }
    return scrub(out)


def write_json(path: Path, data: Any) -> None:
    """Write JSON with a stable layout."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def fetch(url: str) -> tuple[bytes, str]:
    """Get a URL directly, as the tool will do, and return the body and its type.

    Only an ``https`` or ``http`` URL is requested; another scheme raises
    ``ValueError``.
    """
    if urllib.parse.urlsplit(url).scheme.lower() not in ("https", "http"):
        raise ValueError(f"not an https or http URL: {url[:60]!r}")
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read(), response.headers.get("Content-Type", "")


def require_source(label: str, source: str) -> str:
    """Return ``source`` or exit when it is empty."""
    if not source:
        sys.exit(
            f"set source for {label} in scripts/record_fixtures.py before recording"
        )
    return source


def apply_constructed_id(info: dict[str, Any], video_id: str, source: str) -> None:
    """Rewrite the live id fields to the constructed fixture id."""
    info["id"] = video_id
    info["display_id"] = video_id
    for key in ("webpage_url", "original_url", "webpage_url_basename"):
        value = info.get(key)
        if isinstance(value, str) and source in value:
            info[key] = value.replace(source, video_id)


def record_video(
    video_id: str, spec: dict[str, Any], recorded: str, version: str
) -> None:
    """Record metadata, one caption track and one storyboard image."""
    source = require_source(video_id, str(spec.get("source") or ""))
    out = FIXTURES / video_id
    meta = run([*YT_DLP, "-J", "--skip-download", "--", source])
    if meta.returncode != 0:
        sys.exit(f"metadata failed for {video_id}: {meta.stderr.strip()}")
    info = json.loads(meta.stdout)
    trimmed = trim_info(info)
    apply_constructed_id(trimmed, video_id, source)
    trimmed["_fixture"] |= {
        "role": spec["role"],
        "recorded": recorded,
        "yt_dlp": version,
    }
    write_json(out / "info.json", trimmed)

    if spec["captions"]:
        kind, lang = spec["captions"]
        url = next(t["url"] for t in info[kind][lang] if t["ext"] == "json3")
        body, _ = fetch(url)
        track = json.loads(body)
        if spec["caption_chapters"]:
            end_ms = info["chapters"][spec["caption_chapters"] - 1]["end_time"] * 1000
            track["events"] = [
                e for e in track["events"] if e.get("tStartMs", 0) < end_ms
            ]
        write_json(out / f"captions.{lang}.json3", track)

    if not (out / "comments.json").exists():
        print(
            f"no comments.json for {video_id}: write constructed comments by hand, "
            "do not record live comments",
            file=sys.stderr,
        )

    storyboards = [f for f in info["formats"] if f.get("ext") == "mhtml"]
    if storyboards:
        largest = max(storyboards, key=lambda f: f.get("width") or 0)
        body, kind = fetch(largest["fragments"][0]["url"])
        ext = kind.split("/")[-1].split(";")[0] or "bin"
        (out / f"storyboard.{largest['format_id']}.0.{ext}").write_bytes(body)
        print(
            f"warning: {video_id} still has live caption speech and a real "
            "storyboard frame; replace them before commit",
            file=sys.stderr,
        )


def record_failure(
    video_id: str, spec: dict[str, str], recorded: str, version: str
) -> None:
    """Record the downloader output for a video that fails or is restricted."""
    source = require_source(video_id, spec.get("source") or "")
    case = spec["case"]
    args = [*YT_DLP, "-J", "--skip-download", "--", source]
    result = run(args)
    out = FIXTURES / video_id
    stored = [*YT_DLP, "-J", "--skip-download", "--", video_id]
    stderr = result.stderr.replace(source, video_id)
    write_json(
        out / "downloader.json",
        {
            "case": case,
            "recorded": recorded,
            "yt_dlp": version,
            "command": stored,
            "exit_code": result.returncode,
            "stderr": stderr,
        },
    )
    if result.returncode == 0:
        info = trim_info(json.loads(result.stdout))
        apply_constructed_id(info, video_id, source)
        info["_fixture"] |= {"role": case, "recorded": recorded, "yt_dlp": version}
        write_json(out / "info.json", info)


def record_channel(recorded: str, version: str) -> None:
    """Record the channel metadata and its 10 most recent videos."""
    channel_id = CHANNEL["id"]
    url = require_source("CHANNEL", CHANNEL.get("source") or "")
    result = run(
        [*YT_DLP, "-J", "--flat-playlist", "--playlist-items", "1:10", "--", url]
    )
    if result.returncode != 0:
        sys.exit(f"channel failed: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    data.pop("thumbnails", None)
    for entry in data.get("entries") or []:
        entry.pop("thumbnails", None)
    data["id"] = channel_id
    data["channel_id"] = channel_id
    data["_fixture"] = {"role": "channel", "recorded": recorded, "yt_dlp": version}
    write_json(FIXTURES / channel_id / "channel.json", scrub(data))


def main() -> None:
    """Record all fixtures and check that no IP address remains."""
    version = run(["yt-dlp", "--version"]).stdout.strip()
    recorded = datetime.date.today().isoformat()
    for video_id, spec in VIDEOS.items():
        record_video(video_id, spec, recorded, version)
    for video_id, spec in FAILURES.items():
        record_failure(video_id, spec, recorded, version)
    record_channel(recorded, version)
    for path in FIXTURES.rglob("*.json*"):
        if IP_PARAM.search(path.read_text(encoding="utf-8")):
            sys.exit(f"{path} still contains an IP address")
    print(f"recorded fixtures with yt-dlp {version} in {FIXTURES}", file=sys.stderr)


if __name__ == "__main__":
    main()
