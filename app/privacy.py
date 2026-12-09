"""Derive stable local contact digests and opaque public tracking IDs."""
import hashlib
import secrets

ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
TRACKING_PATTERN = rf"^CF-[{ALPHABET}]{{6}}$"


def hash_contact(contact: str, salt: bytes) -> str:
    # Case-fold before hashing so spelling variations share a local digest.
    return hashlib.sha256(salt + contact.strip().casefold().encode("utf-8")).hexdigest()


def tracking_id() -> str:
    # Excluding visually ambiguous characters makes IDs easier to transcribe.
    return "CF-" + "".join(secrets.choice(ALPHABET) for _ in range(6))
