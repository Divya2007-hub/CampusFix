"""Check department ownership and urgent routing precedence."""
import pytest

from app.router import route_department


# Safety ownership must override a maintenance cue in the same report.
@pytest.mark.parametrize(("text", "expected"), [
    ("Pankha is broken", "Electrical"),
    ("Hostel washroom water leak", "Hostel"),
    ("Campus wi-fi failed", "IT"),
    ("Khana is cold", "Mess"),
    ("Bench leg is loose", "Admin"),
    ("Harassment in mess", "Anti-Ragging Cell"),
    ("Fire beside exposed wire", "Admin"),
])
def test_departments(text, expected):
    assert route_department(text) == expected
