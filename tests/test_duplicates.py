"""Test normalization and candidate ranking with realistic descriptions."""
from app.duplicates import find_duplicate, normalize, similarity


def test_normalization():
    # Case, punctuation, spacing and token order are intentionally ignored.
    assert normalize("Broken FAN,  in lab!") == normalize("lab in FAN broken")


def test_minor_variation_remains_similar():
    ratio = similarity("hostel water leak under basin", "hostel water leaks under basin")
    assert 0.83 < ratio < 1


def test_distinct_issue_is_skipped():
    row = {"title": "Broken bench", "description": "A leg has snapped"}
    assert find_duplicate("Network drops often in class", [row]) is None


def test_best_match_wins():
    # A close earlier match cannot displace a later exact match.
    first = {"title": "Water leak", "description": "Under basins"}
    best = {"title": "Water leak", "description": "Under basin"}
    assert find_duplicate("water leak under basin", [first, best]) == best


def test_empty_strings_do_not_match():
    assert similarity("?", "!") == 0.0
