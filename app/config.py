"""Read deployment settings when the app opens its database."""
import os
from pathlib import Path


def database_path() -> Path:
    # Keep the database location configurable for deployments and test isolation.
    return Path(os.environ.get("CAMPUSFIX_DB", "data/campusfix.db"))


def allowed_origins() -> list[str]:
    # Ignore wildcards so a misconfigured deployment does not expose browser access.
    value = os.environ.get("CAMPUSFIX_ORIGINS", "http://localhost:8000")
    return [
        origin.strip() for origin in value.split(",")
        if origin.strip() and "*" not in origin
    ]
