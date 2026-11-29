import html
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANALYZED_FILE = ROOT / "data" / "analyzed_items.json"
LEADERBOARD_FILE = ROOT / "data" / "leaderboard.json"

EMAIL_AUTHOR_RE = re.compile(r"^[^\s@]+@[^\s@]+\s*\(([^)]+)\)$")


def clean_author_name(raw_author: str, outlet: str) -> str:
    cleaned = html.unescape(raw_author or "").strip()
    match = EMAIL_AUTHOR_RE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    if not cleaned or cleaned.lower() in {"red", "red.", "redakcja", "pap"}:
        return f"{outlet} (Redakcja)"
    return cleaned


def aggregate_group(items: list[dict], key_field: str) -> list[dict]:
    buckets = defaultdict(lambda: {
        "name": "",
        "outlet": "",
        "source_type": "press",
        "items_analyzed": 0,
        "total_words": 0,
        "ponglish_count": 0,
        "weighted_score": 0.0,
        "term_counter": Counter(),
        "equivalents": {},
        "top_article": None,
    })

    for item in items:
        outlet = item.get("outlet", "Unknown")
        if key_field == "author":
            entity_name = clean_author_name(item.get("author", ""), outlet)
        else:
            entity_name = outlet

        b = buckets[entity_name]
        b["name"] = entity_name
        b["outlet"] = outlet
        b["source_type"] = item.get("source_type", "press")
        b["items_analyzed"] += 1
        b["total_words"] += item.get("total_words", 0)
        b["ponglish_count"] += item.get("ponglish_count", 0)
        b["weighted_score"] += item.get("weighted_score", 0.0)

        for m in item.get("matches", []):
            term = m.get("lemma") or m.get("token", "").lower()
            b["term_counter"][term] += 1
            if term not in b["equivalents"]:
                b["equivalents"][term] = m.get("polish_equivalent", "")

        item_density = item.get("ponglish_density_per_1k", 0.0)
        if item_density > 0 and (
            b["top_article"] is None or item_density > b["top_article"]["density"]
        ):
            b["top_article"] = {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "density": item_density,
            }

    ranked = []
    for entity in buckets.values():
        total_words = entity["total_words"]
        density = (
            round((entity["weighted_score"] / total_words) * 1000, 2)
            if total_words > 0
            else 0.0
        )
        top_offenses = [
            {
                "term": term,
                "count": count,
                "polish_equivalent": entity["equivalents"].get(term, ""),
            }
            for term, count in entity["term_counter"].most_common(3)
        ]
        ranked.append({
            "name": entity["name"],
            "outlet": entity["outlet"],
            "source_type": entity["source_type"],
            "items_analyzed": entity["items_analyzed"],
            "total_words": total_words,
            "ponglish_count": entity["ponglish_count"],
            "weighted_score": round(entity["weighted_score"], 2),
            "ponglish_density_per_1k": density,
            "top_offenses": top_offenses,
            "worst_offense_source": entity["top_article"],
        })

    ranked.sort(key=lambda x: (-x["ponglish_density_per_1k"], -x["weighted_score"], x["name"]))
    for idx, row in enumerate(ranked, start=1):
        row["rank"] = idx

    return ranked


def main() -> None:
    items = json.loads(ANALYZED_FILE.read_text(encoding="utf-8"))
    leaderboard = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_items_analyzed": len(items),
        "total_words_processed": sum(i.get("total_words", 0) for i in items),
        "outlets_ranking": aggregate_group(items, "outlet"),
        "authors_ranking": aggregate_group(items, "author"),
    }

    LEADERBOARD_FILE.parent.mkdir(parents=True, exist_ok=True)
    LEADERBOARD_FILE.write_text(
        json.dumps(leaderboard, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated leaderboard with {len(leaderboard['outlets_ranking'])} outlets -> {LEADERBOARD_FILE}")


if __name__ == "__main__":
    main()