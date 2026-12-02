import re
from collections import Counter

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from", "has", "have", "in", "is", "it",
    "its", "of", "on", "or", "that", "the", "this", "to", "was", "were", "will", "with", "we", "you", "our",
}


def execute(input, context):
    text = input["text"]
    words = re.findall(r"[A-Za-z0-9']+", text)
    sentences = [s for s in re.split(r"[.!?]+(?:\s|$)", text) if s.strip()]
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    top = Counter(w.lower() for w in words if w.lower() not in STOP_WORDS and len(w) > 2)
    wpm = input.get("words_per_minute") or 230
    context.log(f"{len(words)} words")
    return {
        "characters": len(text),
        "words": len(words),
        "sentences": len(sentences),
        "paragraphs": len(paragraphs),
        "average_sentence_words": round(len(words) / len(sentences), 1) if sentences else 0,
        "reading_minutes": round(len(words) / wpm, 1),
        "top_words": [{"word": w, "count": c} for w, c in top.most_common(input.get("top", 5))],
    }
