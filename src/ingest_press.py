import json
from pathlib import Path
import feedparser
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
SOURCES_FILE = ROOT / "dictionaries" / "sources.json"
OUT_FILE = ROOT / "data" / "raw_items.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PonglometrBot/1.0"
}


def extract_article_text(url: str) -> tuple[str, str]:
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
        tag.decompose()

    author = ""
    author_meta = soup.find("meta", attrs={"name": "author"})
    if author_meta and author_meta.get("content"):
        author = author_meta["content"].strip()

    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    clean_paragraphs = [p for p in paragraphs if len(p.split()) >= 5]
    return "\n".join(clean_paragraphs), author


def fetch_press_items() -> list[dict]:
    sources = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    items: list[dict] = []

    for feed_cfg in sources.get("press_feeds", []):
        feed_name = feed_cfg["name"]
        feed_url = feed_cfg["url"]
        print(f"Fetching RSS: {feed_name}...")
        parsed = feedparser.parse(feed_url)

        for entry in parsed.entries[:5]:
            url = entry.get("link")
            if not url:
                continue

            try:
                text, meta_author = extract_article_text(url)
            except Exception as exc:
                print(f"  Skipping {url}: {exc}")
                continue

            if len(text.split()) < 30:
                continue

            author = meta_author or entry.get("author") or feed_name
            items.append({
                "source_type": "press",
                "outlet": feed_name,
                "author": author.strip(),
                "title": entry.get("title", ""),
                "url": url,
                "text": text,
            })

    return items


if __name__ == "__main__":
    data = fetch_press_items()
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(data)} press articles to {OUT_FILE}")