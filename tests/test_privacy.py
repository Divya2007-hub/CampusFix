"""Verify contact digests and the public identifier format."""
import hashlib
import re

from app.privacy import TRACKING_PATTERN, hash_contact, tracking_id


def test_digest_normalizes_and_matches_sha256():
    # Public responses never need the original input to identify a report.
    expected = hashlib.sha256(b"salt" + b"student@example.test").hexdigest()
    assert hash_contact(" Student@Example.Test ", b"salt") == expected
    assert len(expected) == 64
    assert "student" not in expected


def test_installation_salts_change_the_digest():
    assert hash_contact("student@example.test", b"one") != hash_contact(
        "student@example.test", b"two"
    )


def test_tracking_code_is_unambiguous():
    # Schema and generator must agree even for every distinct digit or letter.
    codes = {tracking_id() for _ in range(16)}
    assert len(codes) > 1
    assert all(re.fullmatch(TRACKING_PATTERN, code) for code in codes)
