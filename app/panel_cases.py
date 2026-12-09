"""Apply complaint workflow and keep legacy public status in sync."""
from fastapi import HTTPException

from . import database as db
from .panel_db import log, notify_admins, notify_reporters
from .panel_media import store_photo
from .panel_models import Stage
from .validators import Report

STEPS = {
    "review": ({Stage.SUBMITTED, Stage.REOPENED}, Stage.REVIEW),
    "assign": ({Stage.REVIEW, Stage.ASSIGNED, Stage.WORKING}, Stage.ASSIGNED),
    "begin": ({Stage.ASSIGNED}, Stage.WORKING),
    "fix": ({Stage.WORKING}, Stage.FIXED),
    "close": ({Stage.FIXED}, Stage.CLOSED),
    "reject": ({Stage.REVIEW, Stage.REOPENED}, Stage.REJECTED),
    "reopen": ({Stage.FIXED, Stage.CLOSED, Stage.REJECTED}, Stage.REOPENED),
}
PUBLIC = {
    Stage.SUBMITTED: "Open", Stage.REVIEW: "Open", Stage.ASSIGNED: "Open",
    Stage.WORKING: "In Progress", Stage.FIXED: "In Progress", Stage.CLOSED: "Resolved",
    Stage.REJECTED: "Open", Stage.REOPENED: "Open",
}
NOTICE = {
    "review": "Your complaint is under review.",
    "assign": "Your complaint was assigned to a department.",
    "begin": "Work has started on your complaint.",
    "fix": "A repair is marked fixed. Please confirm whether it worked.",
    "close": "Your complaint was closed.",
    "reject": "Your complaint was rejected. View the reason in its history.",
    "reopen": "Your complaint was reopened for review.",
    "priority": "The administrator changed your complaint’s priority.",
    "note": "An administrator added a progress update.",
    "request_information": "An administrator requested more information.",
    "repair_evidence": "An administrator uploaded repair evidence.",
}
SELECT = """
SELECT c.*, p.title, p.description, p.building, p.priority, p.affected_students,
       p.created_at, p.updated_at, d.name AS department, u.name AS reporter,
       u.role AS reporter_role, u.email AS reporter_email, u.identifier AS reporter_identifier
FROM cases c JOIN complaints p ON p.tracking_id = c.code
LEFT JOIN departments d ON d.id = c.department_id LEFT JOIN users u ON u.id = c.owner_id
WHERE c.code = ?
"""


def event(conn, code, actor, action, stage, note=None):
    conn.execute(
        "INSERT INTO case_events(code,actor_id,action,state,note) VALUES (?, ?, ?, ?, ?)",
        (code, actor, action, stage, note),
    )
    log(conn, actor, action, code)


def create_case(conn, code, owner=None, data=None):
    days = conn.execute("SELECT value FROM panel_settings WHERE name = 'deadline_days'").fetchone()[0]
    created = conn.execute(
        """INSERT INTO cases(code,owner_id,state,category,room,location,urgency,deadline)
           VALUES (?, ?, 'Submitted', ?, ?, ?, ?, datetime('now', ?))
           ON CONFLICT(code) DO NOTHING""",
        (code, owner, data.category if data else "Other", data.room if data else None,
         data.location if data else None, data.urgency if data else None, f"+{days} days"),
    )
    if created.rowcount:
        event(conn, code, owner, "Submitted", Stage.SUBMITTED)
        notify_admins(conn, code, "A new complaint was submitted.")


def submit(conn, actor, body, image):
    # Reuse the original scoring, priority, tracking and duplicate behavior.
    report = Report(title=body.title, description=body.description, building=body.building)
    item, merged = db.save_report(conn, report)
    code = item["tracking_id"]
    create_case(conn, code, actor, body)
    conn.execute(
        """INSERT OR IGNORE INTO case_reporters(code,user_id,anonymous) VALUES (?, ?, ?)""",
        (code, actor, body.anonymous),
    )
    store_photo(conn, code, actor, "submission", image)
    conn.execute("INSERT INTO notices(recipient_id,code,message) VALUES (?, ?, ?)",
                 (actor, code, "Complaint submitted. Keep your tracking ID."))
    if item["priority"] == "CRITICAL" or body.urgency == "CRITICAL":
        notify_admins(conn, code, "A complaint was flagged critical and needs review.")
    return dict(item, merged=merged, state=lookup(conn, code)["state"])


def lookup(conn, code):
    row = conn.execute(SELECT, (code,)).fetchone()
    if not row:
        raise HTTPException(404, "Complaint was not found")
    return dict(row)


def visible_case(conn, code, user):
    item = lookup(conn, code)
    if user["role"] != "admin" and not conn.execute(
        "SELECT 1 FROM case_reporters WHERE code = ? AND user_id = ?", (code, user["id"]),
    ).fetchone():
        raise HTTPException(404, "Complaint was not found")
    return item


def public_report(conn, item, *, timeline=False):
    # A name is public only when the original reporter explicitly opted in.
    case = conn.execute(
        """SELECT c.state,d.name AS assigned_department,
                  CASE WHEN r.anonymous=0 THEN u.name END AS public_reporter
           FROM cases c LEFT JOIN departments d ON d.id=c.department_id
           LEFT JOIN users u ON u.id=c.owner_id
           LEFT JOIN case_reporters r ON r.code=c.code AND r.user_id=c.owner_id
           WHERE c.code=?""", (item["tracking_id"],),
    ).fetchone()
    if case:
        item = dict(item, workflow_status=case["state"],
                    assigned_department=case["assigned_department"],
                    public_reporter=case["public_reporter"])
    if timeline:
        item["timeline"] = [dict(row) for row in conn.execute(
            """SELECT DISTINCT state, created_at FROM case_events
               WHERE code=? AND action NOT IN
                 ('Note','Priority','Request information','Repair evidence','Information')
               ORDER BY id""", (item["tracking_id"],),
        )]
    return item


def details(conn, code, user):
    item = visible_case(conn, code, user)
    admin = user["role"] == "admin"
    item["can_confirm"] = item["owner_id"] == user["id"] and item["state"] == Stage.FIXED
    item["events"] = [dict(row) for row in conn.execute(
        """SELECT e.action,e.state,e.note,e.created_at,
           CASE WHEN ? = 1 THEN u.name ELSE NULL END AS actor
           FROM case_events e LEFT JOIN users u ON u.id = e.actor_id
           WHERE e.code = ? AND (? = 1 OR e.actor_id IS NULL OR u.role = 'admin' OR e.actor_id = ?)
           ORDER BY e.id""", (admin, code, admin, user["id"]),
    )]
    item["files"] = [dict(row) for row in conn.execute(
        """SELECT id,kind,mime FROM case_files WHERE code = ?
           AND (? = 1 OR uploader_id = ? OR kind = 'repair') ORDER BY id""",
        (code, admin, user["id"]),
    )]
    if admin:
        item["reporters"] = [dict(row) for row in conn.execute(
            """SELECT u.name,u.email,u.identifier,u.role,r.anonymous
               FROM case_reporters r JOIN users u ON u.id = r.user_id
               WHERE r.code = ? ORDER BY r.created_at""", (code,),
        )]
    else:
        for key in ("reporter", "reporter_email", "reporter_identifier", "reporter_role", "owner_id"):
            item.pop(key)
    return item


def change_state(conn, item, state):
    # Reopening clears closure metrics and resets the response deadline.
    days = conn.execute("SELECT value FROM panel_settings WHERE name = 'deadline_days'").fetchone()[0]
    code = item["code"]
    conn.execute(
        """UPDATE cases SET state = ?1,
           fixed_at = CASE WHEN ?1 = 'Fixed' THEN CURRENT_TIMESTAMP
                           WHEN ?1 = 'Reopened' THEN NULL ELSE fixed_at END,
           closed_at = CASE WHEN ?1 = 'Closed' THEN CURRENT_TIMESTAMP ELSE NULL END,
           deadline = CASE WHEN ?1 = 'Reopened' THEN datetime('now', ?2) ELSE deadline END
           WHERE code = ?3""", (state, f"+{days} days", code),
    )
    conn.execute(
        """UPDATE complaints SET status = ?1, updated_at = CURRENT_TIMESTAMP,
           started_at = CASE WHEN ?2 = 'In Progress'
                             THEN COALESCE(started_at, CURRENT_TIMESTAMP) ELSE started_at END,
           resolved_at = CASE WHEN ?2 = 'Closed' THEN CURRENT_TIMESTAMP ELSE NULL END
           WHERE tracking_id = ?3""", (PUBLIC[state], state, code),
    )
    if state == Stage.REOPENED:
        conn.execute("DELETE FROM deadline_alerts WHERE code = ?", (code,))


def admin_update(conn, code, user, body, image):
    item = lookup(conn, code)
    action, state = body.action, item["state"]
    if action in {"reject", "close", "reopen", "note", "request_information"} and not body.note:
        raise HTTPException(422, "Enter an explanation or update")
    if action in STEPS:
        before, after = STEPS[action]
        if state not in before:
            raise HTTPException(409, "This action is not allowed at the current status")
        change_state(conn, item, after)
        state = after
    if action == "assign":
        if not conn.execute("SELECT id FROM departments WHERE id = ? AND active = 1",
                            (body.department_id,)).fetchone():
            raise HTTPException(422, "Select an active department")
        conn.execute("UPDATE cases SET department_id = ? WHERE code = ?",
                     (body.department_id, code))
    if action == "priority":
        if not body.priority:
            raise HTTPException(422, "Select a priority")
        conn.execute("UPDATE complaints SET priority = ? WHERE tracking_id = ?",
                     (body.priority, code))
        conn.execute("UPDATE cases SET manual_priority = ? WHERE code = ?", (body.priority, code))
        if body.priority == "CRITICAL":
            notify_admins(conn, code, "A complaint was raised to critical priority.")
    if action == "repair_evidence" and not image:
        raise HTTPException(422, "Select a photo of the repair")
    if image and action not in {"fix", "repair_evidence"}:
        raise HTTPException(422, "Use a repair action to upload evidence")
    store_photo(conn, code, user["id"], "repair", image)
    conn.execute("UPDATE complaints SET updated_at = CURRENT_TIMESTAMP WHERE tracking_id = ?",
                 (code,))
    event(conn, code, user["id"], action.replace("_", " ").capitalize(), state, body.note)
    notify_reporters(conn, code, NOTICE[action])
    return details(conn, code, user)


def reporter_reply(conn, code, user, body, image):
    item = visible_case(conn, code, user)
    action, state = body.action, item["state"]
    if action in {"confirm", "dispute"}:
        if user["id"] != item["owner_id"]:
            raise HTTPException(403, "Only the original reporter can confirm a repair")
        if state != Stage.FIXED:
            raise HTTPException(409, "This complaint is not awaiting confirmation")
        if action == "dispute" and not body.note:
            raise HTTPException(422, "Explain what still needs fixing")
        state = Stage.CLOSED if action == "confirm" else Stage.REOPENED
        change_state(conn, item, state)
        message = "The reporter confirmed resolution." if action == "confirm" else (
            "The reporter reopened a complaint."
        )
    else:
        if not body.note:
            raise HTTPException(422, "Enter the additional information")
        if state in {Stage.CLOSED, Stage.REJECTED}:
            raise HTTPException(409, "This complaint is already closed")
        message = "A reporter added information."
    store_photo(conn, code, user["id"], "follow-up", image)
    conn.execute("UPDATE complaints SET updated_at = CURRENT_TIMESTAMP WHERE tracking_id = ?",
                 (code,))
    event(conn, code, user["id"], action.capitalize(), state, body.note)
    notify_admins(conn, code, message)
    return details(conn, code, user)
