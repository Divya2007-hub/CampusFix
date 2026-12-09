"""Exercise request normalization and schema rejections."""
import pytest
from pydantic import ValidationError

from app.validators import Report, StatusUpdate


# Compare reports with clean field values regardless of surrounding spaces.
def test_whitespace_is_trimmed(payload):
    assert Report(**dict(payload, building=" Library ")).building == "Library"


# Validate malformed content before storage or keyword matching can run.
@pytest.mark.parametrize("changes", [
    {"title": "  a  "}, {"description": "short"}, {"building": "x" * 61},
    {"title": "Control\x07char"}, {"building": "Hidden\u200bMark"},
    {"anonymous": "true"}, {"anonymous": False}, {"unexpected": "value"},
])
def test_invalid_fields(payload, changes):
    with pytest.raises(ValidationError) as error:
        Report(**(payload | changes))
    assert error.value.error_count() >= 1


def test_non_anonymous_report_accepts_contact(payload):
    # A non-anonymous report needs enough contact text to hash.
    report = Report(**payload, anonymous=False, contact=" student@example.test ")
    assert report.contact == "student@example.test"


def test_status_is_an_enum():
    with pytest.raises(ValidationError) as error:
        StatusUpdate(status="Deleted")
    assert error.value.errors()[0]["loc"] == ("status",)
