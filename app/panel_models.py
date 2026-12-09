"""Validate complaint, review and management requests."""
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from .priority import Priority
from .validators import Building, Description, Title, clean


class Category(StrEnum):
    ELECTRICAL = "Electrical"
    PLUMBING = "Water and Plumbing"
    CLASSROOM = "Classroom Infrastructure"
    IT = "Internet and IT"
    HOSTEL = "Hostel"
    MESS = "Mess and Canteen"
    HYGIENE = "Washroom and Hygiene"
    SECURITY = "Security"
    CLEANLINESS = "Cleanliness"
    LAB = "Laboratory Equipment"
    OTHER = "Other"


class Stage(StrEnum):
    SUBMITTED = "Submitted"
    REVIEW = "Under Review"
    ASSIGNED = "Assigned"
    WORKING = "In Progress"
    FIXED = "Fixed"
    CLOSED = "Closed"
    REJECTED = "Rejected"
    REOPENED = "Reopened"


# Bound both user-visible text and base64 payloads before decoding images.
Place = Annotated[str, StringConstraints(min_length=1, max_length=160), BeforeValidator(clean)]
Note = Annotated[str, StringConstraints(min_length=3, max_length=800), BeforeValidator(clean)]
Name = Annotated[str, StringConstraints(min_length=2, max_length=80), BeforeValidator(clean)]
Photo = Annotated[str, StringConstraints(max_length=2_800_000)]
Id = Annotated[int, Field(gt=0)]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Submission(Payload):
    title: Title
    description: Description
    building: Building
    category: Category
    room: Place | None = None
    location: Place | None = None
    urgency: Priority
    anonymous: bool = True
    photo: Photo | None = None


class Update(Payload):
    action: Literal[
        "review", "assign", "begin", "fix", "close", "reject", "reopen",
        "priority", "note", "request_information", "repair_evidence",
    ]
    note: Note | None = None
    department_id: Id | None = None
    priority: Priority | None = None
    photo: Photo | None = None


class Reply(Payload):
    action: Literal["confirm", "dispute", "information"]
    note: Note | None = None
    photo: Photo | None = None


class DepartmentChange(Payload):
    name: Name
    active: bool = True


class AccountState(Payload):
    active: bool


class Settings(Payload):
    deadline_days: Annotated[int, Field(ge=1, le=90)]
