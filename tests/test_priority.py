"""Check priority bands, Hinglish cues and bounded crowd boosts."""
import pytest

from app.priority import Priority, score_priority


# Report wording maps to the same labels used in the public API.
@pytest.mark.parametrize(("text", "expected"), [
    ("There is aag in the corridor", Priority.CRITICAL),
    ("Ragging near the steps", Priority.CRITICAL),
    ("Harassment in the hostel", Priority.CRITICAL),
    ("Paani nahi in hostel", Priority.HIGH),
    ("WiFi down", Priority.MEDIUM),
    ("Leak under sink", Priority.MEDIUM),
    ("Pankha stopped", Priority.LOW),
    ("Benches wobble", Priority.LOW),
    ("Need a new fireproof cabinet", Priority.LOW),
])
def test_keyword_priority(text, expected):
    score, label = score_priority(text)
    assert 0 <= score <= 100
    assert label == expected


def test_boost_crosses_band():
    assert score_priority("WiFi down", 5) == (65, Priority.HIGH)


def test_boost_and_total_are_capped():
    # Repeat reports saturate without exceeding the public score range.
    assert score_priority("aag", 1000) == (100, Priority.CRITICAL)
    assert score_priority("fan", 1000) == (45, Priority.MEDIUM)


# A minor maintenance cue cannot downgrade a concurrent safety issue.
def test_highest_signal_wins():
    assert score_priority("fan is next to the fire")[1] == Priority.CRITICAL
