import json
from pathlib import Path
import feedparser
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled, VideoUnavailable

ROOT = Path(__file__).resolve().parent.parent
SOURCES_FILE = ROOT / "dictionaries" / "sources.json"
RAW_FILE = ROOT / "data" / "raw_items.json"


def get_recent_video_entries(channel_cfg: dict, limit: int = 3) -> list[dict]:
    entries: list[dict] = []
    channel_id = channel_cfg.get("channel_id", "").strip()

    if channel_id and not channel_id.startswith("UCxxxx"):
        rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        parsed = feedparser.parse(rss_url)
        for entry in parsed.entries[:limit]:
            vid = entry.get("yt_videoid")
            if not vid and "link" in entry and "v=" in entry["link"]:
                vid = entry["link"].split("v=")[-1].split("&")[0]
            if vid:
                entries.append({
                    "video_id": vid,
                    "title": entry.get("title", f"YouTube Video {vid}"),
                    "url": entry.get("link", f"https://www.youtube.com/watch?v={vid}"),
                })

    for manual_id in channel_cfg.get("video_ids", []):
        if manual_id and not manual_id.startswith("REPLACE_"):
            entries.append({
                "video_id": manual_id,
                "title": f"YouTube Video {manual_id}",
                "url": f"https://www.youtube.com/watch?v={manual_id}",
            })

    return entries


def fetch_youtube_items() -> list[dict]:
    sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    ytt_api = YouTubeTranscriptApi()
    items: list[dict] = []

    for channel_cfg in sources.get("youtube_channels", []):
        channel_name = channel_cfg["name"]
        video_entries = get_recent_video_entries(channel_cfg, limit=3)

        for vid_meta in video_entries:
            video_id = vid_meta["video_id"]
            try:
                transcript = ytt_api.fetch(video_id, languages=["pl"])
                text = " ".join(
                    snippet.text.strip() for snippet in transcript if snippet.text.strip()
                )
                if len(text.split()) < 30:
                    continue

                items.append({
                    "source_type": "youtube",
                    "outlet": channel_name,
                    "author": channel_name,
                    "title": vid_meta["title"],
                    "url": vid_meta["url"],
                    "text": text,
                })
                print(f"  Fetched transcript: {channel_name} - {vid_meta['title'][:50]}")
            except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable, Exception) as exc:
                print(f"  Skipping video {video_id} ({channel_name}): {exc}")

    return items


if __name__ == "__main__":
    existing = []
    if RAW_FILE.exists() and RAW_FILE.stat().st_size > 0:
        content = RAW_FILE.read_text(encoding="utf-8").strip()
        if content:
            existing = json.loads(content)

    press_only = [row for row in existing if row.get("source_type") != "youtube"]
    yt_items = fetch_youtube_items()
    combined = press_only + yt_items

    RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
    RAW_FILE.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(yt_items)} YouTube transcripts ({len(combined)} total items) to {RAW_FILE}")
