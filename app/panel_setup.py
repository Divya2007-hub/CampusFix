"""Provision an administrator or a development-only set of sample accounts."""
from getpass import getpass
import os
import sys

from pydantic import ValidationError

from . import database as db
from . import panel_auth, panel_cases
from .config import database_path
from .panel_db import migrate
from .panel_models import Reply, Submission, Update


def setup_admin():
    # Interactive input keeps passphrases out of shell history and source code.
    body = panel_auth.AdminSetup(
        name=input("Administrator name: "), identifier=input("Administrator campus ID: "),
        email=input("Administrator email: "), passphrase=getpass("Passphrase (12+ characters): "),
    )
    path = database_path()
    migrate(path)
    with db.connection(path, write=True) as conn:
        if conn.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
            raise SystemExit("An administrator already exists.")
        panel_auth.create_user(conn, body, "admin")


def demo():
    if os.environ.get("CAMPUSFIX_DEMO") != "1" or not os.environ.get("CAMPUSFIX_DB"):
        raise SystemExit("Set CAMPUSFIX_DEMO=1 and choose a separate CAMPUSFIX_DB file.")
    path = database_path()
    if path.exists():
        raise SystemExit("Choose a new database file for demo data.")
    value = getpass("Choose one demo passphrase (12+ characters): ")
    migrate(path)
    with db.connection(path, write=True) as conn:
        department = conn.execute(
            "SELECT id FROM departments WHERE name = ?", ("Electrical Maintenance",),
        ).fetchone()[0]
        actors = {}
        for role in ("student", "staff", "admin"):
            body = panel_auth.AdminSetup(name=f"Demo {role}", identifier=f"demo-{role}",
                                         email=f"{role}@demo.test", passphrase=value)
            campus = {"student": "Computer Science and Engineering (CSE)",
                      "staff": "IT Support"}.get(role)
            actors[role] = panel_auth.create_user(conn, body, role, department,
                                                  campus_department=campus)
        sample_cases(conn, actors, department)


def sample_cases(conn, actors, department):
    examples = [
        ("Classroom fan stopped", "The classroom fan no longer spins.", "Electrical", 0),
        ("Water tap leaking", "There is a slow leak beside the washbasins.", "Water and Plumbing", 1),
        ("Library WiFi drops", "The library internet disconnects every afternoon.", "Internet and IT", 3),
        ("Worn laboratory bench", "The lab bench surface needs repair.", "Laboratory Equipment", 4),
        ("Dining chairs broken", "Two dining chairs have damaged legs.", "Mess and Canteen", 5),
        ("Hallway lights flicker", "The hallway lights flicker between lectures.", "Electrical", 6),
    ]
    admin = {"id": actors["admin"], "role": "admin"}
    reporter = {"id": actors["student"], "role": "student"}
    actions = [
        ("review", {}), ("assign", {"department_id": department}), ("begin", {}),
        ("fix", {"note": "Demo repair logged."}),
    ]
    for index, (title, description, category, stage) in enumerate(examples):
        who = actors["staff"] if index % 2 else actors["student"]
        body = Submission(title=title, description=description, category=category,
                          building="Academic Block", location=f"Wing {index + 1}", urgency="MEDIUM")
        item = panel_cases.submit(conn, who, body, None)
        for action, fields in actions[:stage]:
            panel_cases.admin_update(conn, item["tracking_id"], admin,
                                     Update(action=action, **fields), None)
        if stage == 5:
            panel_cases.admin_update(conn, item["tracking_id"], admin,
                                     Update(action="close", note="Demo confirmation."), None)
        if stage == 6:
            panel_cases.reporter_reply(conn, item["tracking_id"], {"id": who, "role": "staff"},
                                       Reply(action="dispute", note="Still needs work."), None)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["demo"]:
            demo()
        else:
            setup_admin()
    except ValidationError:
        raise SystemExit("Check the account details and use a passphrase of 12–128 characters.") from None
