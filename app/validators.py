"""Define the public request contract and reject unsafe control characters."""
from enum import StrEnum
from typing import Annotated
import unicodedata

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints, model_validator

from .privacy import TRACKING_PATTERN


# Keep public labels stable for the live board and timeline.
class Status(StrEnum):
    OPEN = "Open"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"


# Keeping this graph explicit prevents skipped and reversed transitions.
NEXT_STATUS = {Status.OPEN: Status.IN_PROGRESS, Status.IN_PROGRESS: Status.RESOLVED}


# Reject controls before trimming so hidden data cannot be silently accepted.
def clean(value):
    if not isinstance(value, str):
        return value
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in value):
        raise ValueError("Control characters are not allowed")
    return value.strip()


# Bound user text before it reaches database writes and similarity checks.
Title = Annotated[str, StringConstraints(min_length=3, max_length=100), BeforeValidator(clean)]
Description = Annotated[
    str, StringConstraints(min_length=10, max_length=1000), BeforeValidator(clean)
]
Building = Annotated[str, StringConstraints(min_length=2, max_length=60), BeforeValidator(clean)]
Contact = Annotated[str, StringConstraints(min_length=3, max_length=120), BeforeValidator(clean)]
Tracking = Annotated[str, StringConstraints(pattern=TRACKING_PATTERN)]


class Report(BaseModel):
    # Refuse unrecognized fields so accidental client mistakes are visible.
    model_config = ConfigDict(extra="forbid", strict=True)
    title: Title
    description: Description
    building: Building
    anonymous: bool = True
    contact: Contact | None = None

    @model_validator(mode="after")
    def check_contact(self):
        if not self.anonymous and self.contact is None:
            raise ValueError("Enter a contact or choose anonymous reporting")
        return self


# Keep public labels stable for the live board and timeline.
class StatusUpdate(BaseModel):
    # Status values are shared with filters and the transition service.
    model_config = ConfigDict(extra="forbid")
    status: Status
