"""Catalog of academic and administrative departments for account registration.

These names describe who a person belongs to on campus. They are intentionally
kept apart from the maintenance departments that complaints are routed to, so
registration choices can change without affecting automatic assignment.
"""

ACADEMIC_CORE = (
    "Computer Science and Engineering (CSE)",
    "Information Science and Engineering (ISE)",
    "Information Technology (IT)",
    "Artificial Intelligence and Machine Learning (AIML)",
    "Artificial Intelligence and Data Science (AIDS)",
    "Electronics and Communication Engineering (ECE)",
    "Electrical and Electronics Engineering (EEE)",
    "Mechanical Engineering (ME)",
    "Civil Engineering (CE)",
    "Electronics and Instrumentation Engineering (EIE)",
    "Cyber Security",
    "Biotechnology",
    "Basic Sciences and Humanities",
)
ADMINISTRATIVE = (
    "Academic Administration",
    "Civil Maintenance",
    "Electrical Maintenance",
    "Hostel Administration",
    "Housekeeping",
    "IT Support",
    "Mess Administration",
    "Security",
    "Library",
    "Accounts and Finance",
    "Human Resources",
    "Examination Department",
)
OTHER = "Other"

# Students choose an academic department only.
ACADEMIC = ACADEMIC_CORE + (OTHER,)
# Staff can belong to an academic or an administrative department.
STAFF = ACADEMIC_CORE + ADMINISTRATIVE + (OTHER,)


def for_role(role: str) -> list[str]:
    """Return the departments a student or staff member may select."""
    return list(ACADEMIC if role == "student" else STAFF)
