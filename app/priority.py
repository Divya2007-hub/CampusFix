"""Score reports from urgency signals and the number of affected students."""
import re
from enum import StrEnum


class Priority(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


# Word boundaries prevent unrelated words from accidentally escalating an issue.
RULES = (
    (95, r"fire|aag|ragging|harass(?:ment|ed|ing)?|electric shock|gas leak|dhuan"),
    (70, r"flood(?:ing)?|exposed wire|sparks?|food poisoning|no water|paani nahi"),
    (45, r"wi[- ]?fi|internet|leak(?:ing)?|hygiene|ganda|blocked|overflow"),
    (15, r"fans?|bench(?:es)?|lights?|kursi|pankha"),
)
SIGNALS = tuple((score, re.compile(rf"\b(?:{rule})\b", re.I)) for score, rule in RULES)


def classify(score: int) -> Priority:
    # Ordered thresholds give callers a single mapping from score to label.
    for threshold, label in ((90, Priority.CRITICAL), (65, Priority.HIGH),
                             (35, Priority.MEDIUM)):
        if score >= threshold:
            return label
    return Priority.LOW


def score_priority(text: str, affected_students: int = 1) -> tuple[int, Priority]:
    base = next((score for score, pattern in SIGNALS if pattern.search(text)), 25)
    # Cap the crowd boost so volume alone cannot make minor repairs critical.
    score = min(100, base + min(30, max(0, affected_students - 1) * 5))
    return score, classify(score)
