"""Find near-identical descriptions using order-insensitive normalization."""
from difflib import SequenceMatcher
import re
import unicodedata


def normalize(text: str) -> str:
    # Sorting tokens handles reordered titles while retaining repeated words.
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(sorted(re.findall(r"[^\W_]+", folded)))


def similarity(left: str, right: str) -> float:
    a, b = sorted((normalize(left), normalize(right)))
    return SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


def find_duplicate(text: str, candidates):
    # The caller limits candidates to active reports in the same building.
    best, threshold = None, 0.83
    for candidate in candidates:
        other = candidate["title"] + " " + candidate["description"]
        score = similarity(text, other)
        if score > threshold:
            best, threshold = candidate, score
    return best
