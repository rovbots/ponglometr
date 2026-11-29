import json
from pathlib import Path
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound, VideoUnavailable

ROOT = Path(__file__).resolve().parent.parent
SOURCES_FILE = ROOT / "dictionaries" / "sources.json"
RAW_FILE = ROOT / "data" / "raw_items.json"


def fetch_youtube_items() -> list[dict]:
    sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    ytt_api = YouTubeTranscriptApi()
    items: list[dict] = []

    for channel_cfg in sources.get("youtube_channels", []):
        channel_name = channel_cfg["name"]
        for video_id in channel_cfg.get("video_ids", []):
            try:
                transcript = ytt_api.fetch(video_id, languages=["pl"])
                text = " ".join(snippet.text.strip() for snippet in transcript if snippet.text.strip())
                if len(text.split()) < 30:
                    continue

                items.append({
                    "source_type": "youtube",
                    "outlet": channel_name,
                    "author": channel_name,
                    "title": f"YouTube Video {video_id}",
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "text": text,
                })
            except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable, Exception) as exc:
                print(f"Skipping video {video_id} ({channel_name}): {exc}")

    return items


if __name__ == "__main__":
    existing = []
    if RAW_FILE.exists():
        existing = json.loads(RAW_FILE.read_text(encoding="utf-8"))

    press_only = [row for row in existing if row.get("source_type") != "youtube"]
    yt_items = fetch_youtube_items()
    combined = press_only + yt_items

    RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
    RAW_FILE.write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(yt_items)} YouTube transcripts ({len(combined)} total items) to {RAW_FILE}")