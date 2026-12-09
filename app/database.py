"""Store complaints and serialize writes that may change the same issue."""
from contextlib import contextmanager
import os
import sqlite3

from .duplicates import find_duplicate
from .priority import classify, score_priority
from .privacy import hash_contact, tracking_id
from .router import route_department
from .validators import NEXT_STATUS, Status


# SQLite assigns timestamps across all processes sharing this database.
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY,
    tracking_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    building TEXT NOT NULL,
    building_key TEXT NOT NULL,
    anonymous INTEGER NOT NULL,
    contact_hash TEXT,
    affected_students INTEGER NOT NULL DEFAULT 1,
    base_score INTEGER NOT NULL,
    score INTEGER NOT NULL,
    priority TEXT NOT NULL,
    department TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TEXT,
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS active_building ON complaints (building_key, status);
"""
# Public reads use a view so private fields never appear in a serialized row.
VIEW = """
CREATE VIEW IF NOT EXISTS public_complaints AS
SELECT tracking_id, title, description, building, affected_students, score, priority,
       department, status, created_at, updated_at, started_at, resolved_at
FROM complaints;
"""
LIST = """
SELECT * FROM public_complaints
WHERE (?1 IS NULL OR status = ?1)
  AND (?2 IS NULL OR department = ?2)
  AND (?3 IS NULL OR priority = ?3)
  AND (?4 IS NULL OR tracking_id IN (
      SELECT tracking_id FROM complaints WHERE building_key = ?4
  ))
ORDER BY CASE status WHEN 'Resolved' THEN 1 ELSE 0 END, score DESC,
         updated_at DESC, tracking_id
LIMIT ?5 OFFSET ?6
"""
# Aggregations are allowlisted and use the same read snapshot for all charts.
GROUPS = {
    "by_building": """
        SELECT MIN(building) AS label, COUNT(*) AS count FROM complaints
        GROUP BY building_key ORDER BY count DESC, label
    """,
    "by_department": """
        SELECT department AS label, COUNT(*) AS count FROM complaints
        GROUP BY department ORDER BY count DESC, label
    """,
    "by_priority": """
        SELECT priority AS label, COUNT(*) AS count FROM complaints GROUP BY priority
    """,
}

# A tracking-code collision can be retried without masking other write errors.
INSERT = """
INSERT INTO complaints (
    tracking_id, title, description, building, building_key, anonymous, contact_hash,
    base_score, score, priority, department
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (tracking_id) DO NOTHING
"""
# A shared lookup keeps the create, merge and tracking response shapes aligned.
GET = "SELECT * FROM public_complaints WHERE tracking_id = ?"


@contextmanager
def connection(path, *, write=False):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    # Named columns keep access stable if the public view grows.
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        # A reserved write lock makes duplicate lookup and count updates atomic.
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        # Closing an uncommitted connection rolls back any failed operation.
        db.close()


def initialize(path):
    # Create runtime storage lazily so a clean checkout needs no database file.
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    try:
        # Journal mode must be configured outside a transaction.
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        db.execute(VIEW)
        db.execute(
            "INSERT OR IGNORE INTO meta (name, value) VALUES (?, ?)",
            ("contact_salt", os.urandom(32)),
        )
        db.commit()
    finally:
        db.close()



# Group spelling differences without changing the building label users see.
def building_key(value: str) -> str:
    return " ".join(value.casefold().split())


def lookup(db, code):
    row = db.execute(GET, (code,)).fetchone()
    return dict(row) if row else None


def save_report(db, report):
    text = report.title + " " + report.description
    key = building_key(report.building)
    # Resolve historical incidents separately when a similar problem returns.
    candidates = db.execute(
        """SELECT * FROM complaints p WHERE p.building_key = ? AND p.status != ?
           AND NOT EXISTS(SELECT 1 FROM cases c WHERE c.code=p.tracking_id AND c.state='Rejected')
           ORDER BY p.id""",
        (key, Status.RESOLVED),
    )
    match = find_duplicate(text, candidates)
    base, priority = score_priority(text)
    if match:
        # Keep the strongest urgency signal seen in any matching report.
        count = match["affected_students"] + 1
        base = max(base, match["base_score"])
        score = min(100, base + min(30, (count - 1) * 5))
        db.execute(
            """UPDATE complaints SET affected_students = ?, base_score = ?, score = ?,
               priority = COALESCE(
                   (SELECT manual_priority FROM cases WHERE code=complaints.tracking_id), ?),
               updated_at = CURRENT_TIMESTAMP WHERE id = ?""",
            (count, base, score, classify(score), match["id"]),
        )
        return lookup(db, match["tracking_id"]), True

    # Hash optional contact at the storage boundary and never retain its raw value.
    digest = None
    if report.contact is not None:
        salt = db.execute("SELECT value FROM meta WHERE name = ?", ("contact_salt",)).fetchone()
        digest = hash_contact(report.contact, salt["value"])
    # Bound collision retries so a failure can return promptly.
    for _ in range(8):
        code = tracking_id()
        result = db.execute(
            INSERT, (code, report.title, report.description, report.building, key,
                     report.anonymous, digest, base, base, priority, route_department(text)),
        )
        if result.rowcount:
            return lookup(db, code), False
    raise sqlite3.OperationalError("Could not allocate a tracking ID")


def transition(db, code, target):
    row = lookup(db, code)
    # A missing record is distinct from an invalid transition.
    if row is None:
        return None
    if NEXT_STATUS.get(row["status"]) != target:
        raise ValueError("Choose the next status in the timeline")
    # Store milestone timestamps so progress survives reloads and later updates.
    db.execute(
        """UPDATE complaints SET status = ?, updated_at = CURRENT_TIMESTAMP,
           started_at = CASE WHEN ? = 'In Progress' THEN CURRENT_TIMESTAMP ELSE started_at END,
           resolved_at = CASE WHEN ? = 'Resolved' THEN CURRENT_TIMESTAMP ELSE resolved_at END
           WHERE tracking_id = ?""",
        (target, target, target, code),
    )
    return lookup(db, code)


def dashboard(db):
    counts = db.execute(
        """SELECT COUNT(*) AS total, COUNT(CASE WHEN status = 'Resolved' THEN 1 END)
           AS resolved, COALESCE(SUM(affected_students), 0) AS affected FROM complaints"""
    ).fetchone()
    # Resolve counts before assigning percentages to avoid cumulative rounding.
    total, resolved, affected = counts
    stats = {key: [dict(row) for row in db.execute(sql)] for key, sql in GROUPS.items()}
    # Keep an empty dashboard numerically valid for a new installation.
    return dict(stats, total=total, resolved=resolved, affected_students=affected,
                resolution_rate=round(100 * resolved / total, 1) if total else 0.0)
