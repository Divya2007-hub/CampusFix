"""Authorized management, account administration and live campus metrics."""
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request

from . import database as db
from .panel_auth import account, form_guard
from .panel_db import log
from .panel_models import AccountState, DepartmentChange, Settings

api = APIRouter(prefix="/api/panel/admin")
Id = Annotated[int, Path(gt=0)]


@api.get("/departments")
def departments(request: Request):
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        return [dict(row) for row in conn.execute(
            """SELECT d.id,d.name,d.active,COUNT(c.code) AS total,
               COUNT(CASE WHEN c.state='Closed' THEN 1 END) AS closed
               FROM departments d LEFT JOIN cases c ON c.department_id=d.id
               GROUP BY d.id ORDER BY d.name"""
        )]


def save_department(conn, user, body, key=None):
    row = conn.execute(
        "SELECT id FROM departments WHERE name = ? AND (? IS NULL OR id <> ?)",
        (body.name, key, key),
    ).fetchone()
    if row is not None:
        raise HTTPException(409, "That department name is in use")
    if key is None:
        result = conn.execute("INSERT INTO departments(name,active) VALUES (?, ?)",
                              (body.name, body.active))
        key = result.lastrowid
    else:
        result = conn.execute("UPDATE departments SET name=?,active=? WHERE id=?",
                              (body.name, body.active, key))
        if not result.rowcount:
            raise HTTPException(404, "Department was not found")
    log(conn, user["id"], "Saved department", key)
    return {"id": key, "name": body.name, "active": body.active}


@api.post("/departments", status_code=201)
def create_department(body: DepartmentChange, request: Request):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        return save_department(conn, account(conn, request, admin=True), body)


@api.patch("/departments/{key}")
def edit_department(key: Id, body: DepartmentChange, request: Request):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        return save_department(conn, account(conn, request, admin=True), body, key)


@api.get("/users")
def users(
    request: Request,
    q: Annotated[str, Query(max_length=120)] = "",
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    role: Literal["student", "staff"] | None = None,
    department: Annotated[str | None, Query(max_length=120)] = None,
):
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        rows = conn.execute(
            """SELECT u.id,u.name,u.email,u.identifier,u.role,u.active,
               COALESCE(u.campus_department,d.name) AS department,
               (SELECT COUNT(*) FROM case_reporters r WHERE r.user_id=u.id) AS reports
               FROM users u LEFT JOIN departments d ON d.id=u.department_id
               WHERE u.role!='admin' AND (?1 IS NULL OR u.role=?1)
               AND (?2 IS NULL OR COALESCE(u.campus_department,d.name)=?2)
               AND (?3='' OR instr(lower(u.name),?3)>0 OR instr(u.email,?3)>0
                    OR instr(lower(u.identifier),?3)>0)
               ORDER BY u.name,u.id LIMIT 31 OFFSET ?4""",
            (role, department, q.strip().lower(), offset),
        ).fetchall()
        return {"items": [dict(row) for row in rows[:30]], "more": len(rows) > 30}


@api.get("/users/{key}/history")
def user_history(key: Id, request: Request, offset: Annotated[int, Query(ge=0, le=100000)] = 0):
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        rows = conn.execute(
            """SELECT c.code,p.title,c.state,p.created_at
               FROM case_reporters r JOIN cases c ON c.code=r.code
               JOIN complaints p ON p.tracking_id=c.code WHERE r.user_id=?
               ORDER BY p.created_at DESC,c.code LIMIT 31 OFFSET ?""", (key, offset),
        ).fetchall()
        return {"items": [dict(row) for row in rows[:30]], "more": len(rows) > 30}


@api.patch("/users/{key}")
def change_user(key: Id, body: AccountState, request: Request):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        user = account(conn, request, admin=True)
        result = conn.execute("UPDATE users SET active=? WHERE id=? AND role!='admin'",
                              (body.active, key))
        if not result.rowcount:
            raise HTTPException(404, "Student or staff account was not found")
        if not body.active:
            conn.execute("DELETE FROM panel_sessions WHERE user_id=?", (key,))
        log(conn, user["id"], "Activated account" if body.active else "Deactivated account", key)
        return {"active": body.active}


@api.get("/settings")
def settings(request: Request):
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        days = conn.execute("SELECT value FROM panel_settings WHERE name='deadline_days'")
        return {"deadline_days": int(days.fetchone()[0])}


@api.patch("/settings")
def save_settings(body: Settings, request: Request):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        user = account(conn, request, admin=True)
        conn.execute("UPDATE panel_settings SET value=? WHERE name='deadline_days'",
                     (str(body.deadline_days),))
        log(conn, user["id"], "Changed deadline policy", body.deadline_days)
        return body


# Queries are static and restricted to live SQLite records.
CHARTS = {
    "categories": """SELECT category AS label,COUNT(*) AS count FROM cases
                     GROUP BY category ORDER BY count DESC, label""",
    "departments": """SELECT COALESCE(d.name,'Unassigned') AS label,COUNT(*) AS count,
                      COUNT(CASE WHEN c.state='Closed' THEN 1 END) AS closed
                      FROM cases c LEFT JOIN departments d ON d.id=c.department_id
                      GROUP BY c.department_id ORDER BY count DESC, label""",
    "states": "SELECT state AS label,COUNT(*) AS count FROM cases GROUP BY state ORDER BY label",
    "weeks": """SELECT strftime('%Y-W%W',p.created_at) AS label,COUNT(*) AS count
                FROM cases c JOIN complaints p ON p.tracking_id=c.code
                WHERE p.created_at >= date('now','-83 days') GROUP BY label ORDER BY label""",
    "months": """SELECT strftime('%Y-%m',p.created_at) AS label,COUNT(*) AS count
                 FROM cases c JOIN complaints p ON p.tracking_id=c.code
                 WHERE p.created_at >= date('now','start of month','-11 months')
                 GROUP BY label ORDER BY label""",
    "locations": """SELECT p.building || CASE WHEN c.location IS NULL THEN ''
                    ELSE ' / ' || c.location END AS label,COUNT(*) AS count
                    FROM cases c JOIN complaints p ON p.tracking_id=c.code
                    GROUP BY p.building_key,lower(c.location) ORDER BY count DESC,label LIMIT 10""",
}


@api.get("/stats")
def statistics(request: Request):
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        analytics = {name: [dict(row) for row in conn.execute(query)]
                     for name, query in CHARTS.items()}
        result = conn.execute(
            """SELECT COUNT(*) AS total,
               COUNT(CASE WHEN p.priority IN ('HIGH','CRITICAL') THEN 1 END) AS high,
               AVG(CASE WHEN c.state='Closed' AND c.closed_at IS NOT NULL
                        THEN (julianday(c.closed_at)-julianday(p.created_at))*24 END) AS hours
               FROM cases c JOIN complaints p ON p.tracking_id=c.code"""
        ).fetchone()
        closed = next((row["count"] for row in analytics["states"] if row["label"] == "Closed"), 0)
        total = result["total"]
        return dict(analytics, total=total, high=result["high"], hours=result["hours"],
                    rate=round(100 * closed / total, 1) if total else 0)


@api.get("/activity")
def activity(request: Request):
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        return [dict(row) for row in conn.execute(
            """SELECT a.action,a.target,a.created_at,u.name AS actor FROM activity a
               LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 30"""
        )]
