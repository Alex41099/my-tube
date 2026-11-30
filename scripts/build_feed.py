#!/usr/bin/env python3
"""Build docs/feed.json from channels.yaml by fetching YouTube channel RSS."""
from __future__ import annotations

import json
import logging
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parent.parent
CHANNELS_FILE = ROOT / "channels.yaml"
FEED_FILE = ROOT / "docs" / "feed.json"

RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
SHORTS_URL = "https://www.youtube.com/shorts/{video_id}"
THUMB_URL = "https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

SHORTS_MODES = ("exclude", "only", "include")

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

REQUEST_TIMEOUT = 10
RETRIES = 2
USER_AGENT = "my-tube-feed-builder/1.0 (+https://github.com/Alex41099/my-tube)"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("build_feed")


class ConfigError(Exception):
    pass


def load_config() -> dict:
    if not CHANNELS_FILE.exists():
        raise ConfigError(f"channels.yaml not found at {CHANNELS_FILE}")
    with CHANNELS_FILE.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    settings = data.get("settings") or {}
    channels = data.get("channels") or []
    tags_dict = data.get("tags") or {}

    if not isinstance(settings, dict):
        raise ConfigError("`settings` must be a mapping")
    if not isinstance(channels, list):
        raise ConfigError("`channels` must be a list")
    if not isinstance(tags_dict, dict):
        raise ConfigError("`tags` must be a mapping")

    max_videos = int(settings.get("max_videos_per_channel", 15))
    max_age_days = int(settings.get("max_age_days", 365))
    shorts_raw = settings.get("shorts", "exclude")
    if shorts_raw is False:
        shorts_mode = "exclude"
    elif shorts_raw is True:
        shorts_mode = "include"
    elif isinstance(shorts_raw, str) and shorts_raw in SHORTS_MODES:
        shorts_mode = shorts_raw
    else:
        raise ConfigError(
            f"`shorts` must be one of {SHORTS_MODES} (or boolean), got {shorts_raw!r}"
        )

    seen_ids: set[str] = set()
    normalized_channels = []
    for i, ch in enumerate(channels):
        if not isinstance(ch, dict):
            raise ConfigError(f"channel #{i} is not a mapping")
        cid = ch.get("id")
        name = ch.get("name")
        ctags = ch.get("tags") or []
        if not cid or not isinstance(cid, str):
            raise ConfigError(f"channel #{i}: missing string `id`")
        if not re.match(r"^UC[A-Za-z0-9_-]{22}$", cid):
            raise ConfigError(f"channel #{i}: id `{cid}` doesn't look like a channel_id")
        if cid in seen_ids:
            raise ConfigError(f"duplicate channel id `{cid}`")
        seen_ids.add(cid)
        if not name or not isinstance(name, str):
            raise ConfigError(f"channel #{i} ({cid}): missing string `name`")
        if not isinstance(ctags, list) or not all(isinstance(t, str) for t in ctags):
            raise ConfigError(f"channel #{i} ({cid}): `tags` must be a list of strings")
        for t in ctags:
            if t not in tags_dict:
                raise ConfigError(
                    f"channel #{i} ({cid}): tag `{t}` not declared in top-level `tags`"
                )
        normalized_channels.append({"id": cid, "name": name, "tags": ctags})

    return {
        "max_videos_per_channel": max_videos,
        "max_age_days": max_age_days,
        "shorts_mode": shorts_mode,
        "channels": normalized_channels,
        "tags": tags_dict,
    }


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_err: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as e:
            last_err = e
            if attempt < RETRIES:
                pause = 2**attempt
                log.warning("fetch %s failed (%s), retry in %ss", url, e, pause)
                time.sleep(pause)
    assert last_err is not None
    raise last_err


def is_short(video_id: str) -> bool | None:
    """Probe /shorts/{id}: 200 OK = is a Short; 303 redirect to /watch = regular.

    Returns None on network error so the caller can decide (keep or drop).
    """
    url = SHORTS_URL.format(video_id=video_id)
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=REQUEST_TIMEOUT) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            return False
        return e.code == 200
    except Exception as e:
        log.warning("shorts check failed for %s: %s", video_id, e)
        return None


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    entries = []
    for entry in root.findall("atom:entry", NS):
        vid_el = entry.find("yt:videoId", NS)
        title_el = entry.find("atom:title", NS)
        published_el = entry.find("atom:published", NS)
        author_el = entry.find("atom:author/atom:name", NS)
        if vid_el is None or title_el is None or published_el is None:
            continue
        entries.append(
            {
                "video_id": (vid_el.text or "").strip(),
                "title": (title_el.text or "").strip(),
                "published": (published_el.text or "").strip(),
                "author": (author_el.text or "").strip() if author_el is not None else "",
            }
        )
    return entries


def build() -> int:
    try:
        cfg = load_config()
    except ConfigError as e:
        log.error("config error: %s", e)
        return 2

    log.info(
        "config: %d channel(s), max_videos=%d, max_age_days=%d, shorts=%s",
        len(cfg["channels"]),
        cfg["max_videos_per_channel"],
        cfg["max_age_days"],
        cfg["shorts_mode"],
    )

    now = datetime.now(timezone.utc)
    age_cutoff = now.timestamp() - cfg["max_age_days"] * 86400

    all_videos: dict[str, dict] = {}
    ok_channels = 0
    failed_channels: list[str] = []

    for ch in cfg["channels"]:
        url = RSS_URL.format(channel_id=ch["id"])
        try:
            xml_bytes = fetch(url)
        except Exception as e:
            log.warning("channel %s (%s) fetch failed: %s", ch["id"], ch["name"], e)
            failed_channels.append(ch["id"])
            continue

        try:
            entries = parse_feed(xml_bytes)
        except ET.ParseError as e:
            log.warning("channel %s (%s) parse failed: %s", ch["id"], ch["name"], e)
            failed_channels.append(ch["id"])
            continue

        kept = 0
        for entry in entries[: cfg["max_videos_per_channel"]]:
            try:
                dt = datetime.fromisoformat(entry["published"].replace("Z", "+00:00"))
            except ValueError:
                continue
            if dt.timestamp() < age_cutoff:
                continue

            vid = entry["video_id"]
            if not vid or vid in all_videos:
                continue

            short = None
            if cfg["shorts_mode"] != "include":
                short = is_short(vid)
                if cfg["shorts_mode"] == "exclude" and short is True:
                    log.info("skip short: %s (%s)", vid, entry["title"])
                    continue
                if cfg["shorts_mode"] == "only" and short is not True:
                    log.info("skip non-short: %s (%s)", vid, entry["title"])
                    continue

            all_videos[vid] = {
                "video_id": vid,
                "title": entry["title"],
                "channel": ch["id"],
                "channel_name": ch["name"],
                "tags": ch["tags"],
                "published": entry["published"],
                "thumbnail": THUMB_URL.format(video_id=vid),
                "is_short": bool(short) if short is not None else False,
            }
            kept += 1

        log.info("channel %s (%s): %d kept", ch["id"], ch["name"], kept)
        ok_channels += 1

    videos = sorted(all_videos.values(), key=lambda v: v["published"], reverse=True)

    feed = {
        "generated_at": now.isoformat(),
        "tags": cfg["tags"],
        "videos": videos,
    }

    FEED_FILE.parent.mkdir(parents=True, exist_ok=True)
    with FEED_FILE.open("w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, indent=2)

    log.info(
        "wrote %s: %d video(s), %d ok channel(s), %d failed",
        FEED_FILE,
        len(videos),
        ok_channels,
        len(failed_channels),
    )

    if cfg["channels"] and ok_channels == 0:
        log.error("all channels failed to fetch")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(build())
