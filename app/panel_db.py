"""Keep dual-panel records alongside the original complaint and tracking tables."""
from . import database as db

DEPARTMENTS = (
    "Electrical Maintenance", "Civil Maintenance", "IT Support", "Hostel Administration",
    "Mess Administration", "Housekeeping", "Security", "Academic Administration",
)
# Migrate older records in place without changing their public tracking IDs.
SCHEMA = """
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
    identifier TEXT NOT NULL UNIQUE COLLATE NOCASE, department_id INTEGER REFERENCES departments,
    campus_department TEXT,
    role TEXT NOT NULL CHECK(role IN ('student','staff','admin')),
    active INTEGER NOT NULL DEFAULT 1, salt BLOB NOT NULL, digest BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS panel_sessions (
    digest BLOB PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_attempts (
    peer TEXT PRIMARY KEY, window INTEGER NOT NULL, attempts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS registration_attempts (
    peer TEXT PRIMARY KEY, window INTEGER NOT NULL, attempts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    code TEXT PRIMARY KEY REFERENCES complaints(tracking_id), owner_id INTEGER REFERENCES users,
    state TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'Other',
    room TEXT, location TEXT, urgency TEXT, department_id INTEGER REFERENCES departments,
    deadline TEXT, closed_at TEXT, fixed_at TEXT, manual_priority TEXT
);
CREATE TABLE IF NOT EXISTS case_reporters (
    code TEXT REFERENCES cases, user_id INTEGER REFERENCES users,
    anonymous INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(code, user_id)
);
CREATE TABLE IF NOT EXISTS case_events (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL REFERENCES cases,
    actor_id INTEGER REFERENCES users, action TEXT NOT NULL, state TEXT NOT NULL, note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS case_files (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL REFERENCES cases,
    uploader_id INTEGER NOT NULL REFERENCES users, kind TEXT NOT NULL,
    mime TEXT NOT NULL, contents BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY, recipient_id INTEGER NOT NULL REFERENCES users,
    code TEXT REFERENCES cases, message TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS panel_settings (
    name TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users, action TEXT NOT NULL,
    target TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS deadline_alerts (code TEXT PRIMARY KEY REFERENCES cases);
CREATE INDEX IF NOT EXISTS cases_queue ON cases(state, department_id);
CREATE INDEX IF NOT EXISTS case_reporters_owner ON case_reporters(user_id, code);
CREATE INDEX IF NOT EXISTS case_events_code ON case_events(code, id);
CREATE INDEX IF NOT EXISTS notices_recipient ON notices(recipient_id, seen, id);
"""
BACKFILL = """
INSERT OR IGNORE INTO cases (code, state, fixed_at, closed_at, deadline)
SELECT tracking_id, CASE status WHEN 'Resolved' THEN 'Closed'
       WHEN 'In Progress' THEN 'In Progress' ELSE 'Submitted' END,
       resolved_at, resolved_at, datetime(created_at, '+7 days') FROM complaints
"""


def migrate(path):
    # All new tables are additive, so migration is safe to run at every startup.
    db.initialize(path)
    with db.connection(path) as conn:
        conn.executescript(SCHEMA)
    with db.connection(path, write=True) as conn:
        if not any(row["name"] == "manual_priority"
                   for row in conn.execute("PRAGMA table_info(cases)")):
            conn.execute("ALTER TABLE cases ADD COLUMN manual_priority TEXT")
        if not any(row["name"] == "campus_department"
                   for row in conn.execute("PRAGMA table_info(users)")):
            conn.execute("ALTER TABLE users ADD COLUMN campus_department TEXT")
        conn.executemany("INSERT OR IGNORE INTO departments(name) VALUES (?)",
                         ((name,) for name in DEPARTMENTS))
        conn.execute("INSERT OR IGNORE INTO panel_settings VALUES (?, ?)", ("deadline_days", "7"))
        conn.execute(BACKFILL)
        conn.execute(
            """INSERT INTO case_events(code, action, state, created_at)
               SELECT c.code, 'Imported report', c.state, p.created_at
               FROM cases c JOIN complaints p ON p.tracking_id = c.code
               WHERE NOT EXISTS(SELECT 1 FROM case_events e WHERE e.code = c.code)"""
        )


def log(conn, actor, action, target):
    conn.execute("INSERT INTO activity(actor_id, action, target) VALUES (?, ?, ?)",
                 (actor, action, str(target)))


def notify_admins(conn, code, message):
    # Store separate read state for every active administrator.
    conn.execute(
        """INSERT INTO notices(recipient_id, code, message)
           SELECT id, ?, ? FROM users WHERE role = 'admin' AND active = 1""", (code, message),
    )


def notify_reporters(conn, code, message):
    conn.execute(
        """INSERT INTO notices(recipient_id, code, message)
           SELECT r.user_id, r.code, ? FROM case_reporters r JOIN users u ON u.id = r.user_id
           WHERE r.code = ? AND u.active = 1""", (message, code),
    )


def notify_overdue(conn):
    # Persist a marker to avoid issuing the same alert on every refresh.
    rows = conn.execute(
        """SELECT c.code FROM cases c WHERE c.deadline <= CURRENT_TIMESTAMP
           AND c.state NOT IN ('Closed','Rejected','Fixed')
           AND NOT EXISTS (SELECT 1 FROM deadline_alerts a WHERE a.code = c.code)"""
    ).fetchall()
    for row in rows:
        code = row["code"]
        notify_admins(conn, code, "A complaint passed its resolution deadline.")
        conn.execute("INSERT INTO deadline_alerts VALUES (?)", (code,))
