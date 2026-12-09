"""Route urgency-sensitive issues before looking for maintenance keywords."""
import re
from enum import StrEnum


# Share department spelling with storage and API filters.
class Department(StrEnum):
    ELECTRICAL = "Electrical"
    HOSTEL = "Hostel"
    IT = "IT"
    MESS = "Mess"
    ADMIN = "Admin"
    ANTI_RAGGING = "Anti-Ragging Cell"


# Responsibility for a safety incident takes precedence over its location.
ROUTES = (
    (Department.ANTI_RAGGING, r"ragging|harass(?:ment|ed|ing)?|bullying"),
    (Department.ADMIN, r"fire|aag|gas leak|dhuan"),
    (Department.ELECTRICAL, r"sparks?|electric(?:al)?|exposed wire|fans?|lights?|pankha"),
    (Department.IT, r"wi[- ]?fi|internet|network|routers?|login"),
    (Department.MESS, r"mess|food|hygiene|khana|canteen"),
    (Department.HOSTEL, r"hostel|water|paani|plumbing|leak(?:ing)?|washroom"),
)


# Order matters when the same report refers to multiple service areas.
def route_department(text: str) -> Department:
    for department, pattern in ROUTES:
        if re.search(rf"\b(?:{pattern})\b", text, re.I):
            return department
    return Department.ADMIN
