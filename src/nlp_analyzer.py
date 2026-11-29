import csv
import json
import re
from pathlib import Path

try:
    import spacy
    HAS_SPACY = True
except Exception:
    spacy = None
    HAS_SPACY = False

ROOT = Path(__file__).resolve().parent.parent
LEXICON_FILE = ROOT / "dictionaries" / "ponglish_lexicon.csv"
RAW_FILE = ROOT / "data" / "raw_items.json"
OUT_FILE = ROOT / "data" / "analyzed_items.json"

WORD_RE = re.compile(r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]+")

HYBRID_PATTERN = re.compile(
    r"^(?:z|za|od|wy|prze|pod|na)?(focus|scroll|cringe|push|cancel|feedback|target|brief|pitch|research|check|share|like|follow|hype|vibe|deadline|dedlajn)(?:ować|uje|ujesz|ował|owanie|em|owi|ach|y|a|e|i|u)?$",
    re.IGNORECASE,
)

PL_CASE_SUFFIXES = (
    "owaniu", "owanie", "ować", "ował", "uje", "ujesz",
    "ami", "ach", "owi", "em", "om", "ów", "ie", "y", "a", "e", "i", "u"
)


def load_lexicon() -> dict[str, dict]:
    lexicon: dict[str, dict] = {}
    with LEXICON_FILE.open(mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            term = str(row.get("term", "")).strip().lower()
            if not term:
                continue
            lexicon[term] = {
                "category": str(row.get("category", "General")).strip(),
                "polish_equivalent": str(row.get("polish_equivalent", "")).strip(),
                "weight": float(row.get("weight", 1.0)),
            }
    return lexicon


def simple_polish_lemma(word: str) -> str:
    lower = word.lower()
    for suffix in PL_CASE_SUFFIXES:
        if len(lower) > len(suffix) + 3 and lower.endswith(suffix):
            return lower[: -len(suffix)]
    return lower


def extract_tokens(text: str, nlp=None) -> list[tuple[str, str]]:
    if nlp is not None:
        doc = nlp(text)
        return [(tok.text, tok.lemma_.lower()) for tok in doc if tok.is_alpha]

    tokens = WORD_RE.findall(text)
    return [(tok, simple_polish_lemma(tok)) for tok in tokens]


def analyze_text(text: str, lexicon: dict[str, dict], nlp=None) -> dict:
    token_pairs = extract_tokens(text, nlp=nlp)
    total_words = len(token_pairs)

    matches: list[dict] = []
    weighted_sum = 0.0

    for raw_tok, lemma_lower in token_pairs:
        raw_lower = raw_tok.lower()

        if raw_lower in lexicon:
            meta = lexicon[raw_lower]
            matches.append({
                "token": raw_tok,
                "lemma": lemma_lower,
                "match_type": "lexicon_exact",
                "category": meta["category"],
                "polish_equivalent": meta["polish_equivalent"],
                "weight": meta["weight"],
            })
            weighted_sum += meta["weight"]
        elif lemma_lower in lexicon:
            meta = lexicon[lemma_lower]
            matches.append({
                "token": raw_tok,
                "lemma": lemma_lower,
                "match_type": "lexicon_lemma",
                "category": meta["category"],
                "polish_equivalent": meta["polish_equivalent"],
                "weight": meta["weight"],
            })
            weighted_sum += meta["weight"]
        elif HYBRID_PATTERN.match(raw_lower):
            fallback_meta = lexicon.get(raw_lower, {})
            weight = fallback_meta.get("weight", 1.5)
            matches.append({
                "token": raw_tok,
                "lemma": lemma_lower,
                "match_type": "morphological_hybrid",
                "category": fallback_meta.get("category", "Hybrid"),
                "polish_equivalent": fallback_meta.get("polish_equivalent", "sprawdź odpowiednik PL"),
                "weight": weight,
            })
            weighted_sum += weight

    density_per_1k = round((weighted_sum / total_words) * 1000, 2) if total_words > 0 else 0.0

    return {
        "total_words": total_words,
        "ponglish_count": len(matches),
        "weighted_score": round(weighted_sum, 2),
        "ponglish_density_per_1k": density_per_1k,
        "matches": matches,
    }


def main() -> None:
    nlp = None
    engine_label = "pure-python-stemmer"

    if HAS_SPACY:
        model_name = "pl_core_news_lg" if spacy.util.is_package("pl_core_news_lg") else "pl_core_news_sm"
        if spacy.util.is_package(model_name):
            nlp = spacy.load(model_name)
            engine_label = f"spacy:{model_name}"

    lexicon = load_lexicon()
    raw_items = json.loads(RAW_FILE.read_text(encoding="utf-8"))
    analyzed = []

    for item in raw_items:
        stats = analyze_text(item.get("text", ""), lexicon, nlp=nlp)
        analyzed.append({
            **{k: v for k, v in item.items() if k != "text"},
            **stats,
        })

    OUT_FILE.write_text(json.dumps(analyzed, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Analyzed {len(analyzed)} items using [{engine_label}] -> {OUT_FILE}")


if __name__ == "__main__":
    main()