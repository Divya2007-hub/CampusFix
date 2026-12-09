"""Private complaint lists, evidence, actions and notifications."""
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response

from . import database as db, panel_cases as cases
from .panel_auth import account, form_guard
from .panel_db import notify_overdue
from .panel_media import decode_photo
from .panel_models import Category, Reply, Stage, Submission, Update
from .priority import Priority
from .privacy import TRACKING_PATTERN

api = APIRouter(prefix="/api/panel")
Code = Annotated[str, Path(pattern=TRACKING_PATTERN)]
LIST = """
SELECT c.code,c.state,c.category,c.location,c.room,c.deadline,p.title,p.building,p.priority,
       p.created_at,p.updated_at,d.name AS department,
       CASE WHEN ?1 IS NULL THEN u.name ELSE NULL END AS reporter,
       CASE WHEN ?1 IS NULL THEN u.role ELSE NULL END AS reporter_role,
       (SELECT COALESCE(e.note,e.action) FROM case_events e LEFT JOIN users a ON a.id=e.actor_id
        WHERE e.code=c.code AND (?1 IS NULL OR a.role='admin' OR e.actor_id=?1 OR
        e.actor_id IS NULL) ORDER BY e.id DESC LIMIT 1) AS latest_update
FROM cases c JOIN complaints p ON p.tracking_id=c.code
LEFT JOIN departments d ON d.id=c.department_id LEFT JOIN users u ON u.id=c.owner_id
WHERE (?1 IS NULL OR EXISTS(SELECT 1 FROM case_reporters r WHERE r.code=c.code AND r.user_id=?1))
AND (?2 IS NULL OR c.state=?2) AND (?3 IS NULL OR p.priority=?3)
AND (?4 IS NULL OR c.department_id=?4) AND (?5 IS NULL OR c.category=?5)
AND (?6 = '' OR instr(lower(p.title),?6)>0 OR instr(lower(c.code),?6)>0
     OR instr(lower(p.building),?6)>0 OR (?1 IS NULL AND instr(lower(u.name),?6)>0))
ORDER BY CASE WHEN ?7='oldest' THEN p.created_at END ASC,
         CASE WHEN ?7='priority' THEN CASE p.priority
              WHEN 'CRITICAL' THEN 4 WHEN 'HIGH' THEN 3 WHEN 'MEDIUM' THEN 2 ELSE 1 END END DESC,
         CASE WHEN ?7='recent' THEN p.updated_at END DESC, p.created_at DESC, c.code DESC
LIMIT 21 OFFSET ?8
"""


def enforce_size(request):
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > 2_900_000):
        raise HTTPException(413, "The request is too large")


@api.post("/cases", status_code=201)
def submit(body: Submission, request: Request):
    form_guard(request)
    enforce_size(request)
    with db.connection(request.app.state.db) as conn:
        account(conn, request)
    photo = decode_photo(body.photo)
    with db.connection(request.app.state.db, write=True) as conn:
        user = account(conn, request)
        return cases.submit(conn, user["id"], body, photo)


@api.get("/cases")
def listing(
    request: Request,
    scope: Literal["mine", "admin"] = "mine",
    state: Stage | None = None,
    priority: Priority | None = None,
    department: Annotated[int | None, Query(gt=0)] = None,
    category: Category | None = None,
    q: Annotated[str, Query(max_length=120)] = "",
    sort: Literal["recent", "oldest", "priority"] = "recent",
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    with db.connection(request.app.state.db) as conn:
        user = account(conn, request, admin=scope == "admin")
        owner = None if scope == "admin" else user["id"]
        rows = conn.execute(LIST, (owner, state, priority, department, category,
                                 q.strip().lower(), sort, offset)).fetchall()
        return {"items": [dict(row) for row in rows[:20]], "more": len(rows) > 20}


@api.get("/cases/{code}")
def detail(code: Code, request: Request):
    with db.connection(request.app.state.db) as conn:
        return cases.details(conn, code, account(conn, request))


@api.post("/cases/{code}/admin")
def review(code: Code, body: Update, request: Request):
    form_guard(request)
    enforce_size(request)
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
    photo = decode_photo(body.photo)
    with db.connection(request.app.state.db, write=True) as conn:
        return cases.admin_update(conn, code, account(conn, request, admin=True), body, photo)


@api.post("/cases/{code}/reply")
def reply(code: Code, body: Reply, request: Request):
    form_guard(request)
    enforce_size(request)
    with db.connection(request.app.state.db) as conn:
        cases.visible_case(conn, code, account(conn, request))
    photo = decode_photo(body.photo)
    with db.connection(request.app.state.db, write=True) as conn:
        return cases.reporter_reply(conn, code, account(conn, request), body, photo)


@api.get("/cases/{code}/photos/{photo_id}")
def evidence(code: Code, photo_id: Annotated[int, Path(gt=0)], request: Request):
    with db.connection(request.app.state.db) as conn:
        user = account(conn, request)
        cases.visible_case(conn, code, user)
        row = conn.execute(
            """SELECT mime,contents FROM case_files WHERE id = ? AND code = ?
               AND (? = 1 OR uploader_id = ? OR kind = 'repair')""",
            (photo_id, code, user["role"] == "admin", user["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Photo was not found")
        return Response(row["contents"], media_type=row["mime"],
                        headers={"Content-Disposition": "inline", "Cache-Control": "no-store"})


@api.get("/notices")
def notices(request: Request, offset: Annotated[int, Query(ge=0, le=100000)] = 0):
    with db.connection(request.app.state.db, write=True) as conn:
        user = account(conn, request)
        if user["role"] == "admin":
            notify_overdue(conn)
        seen = conn.execute(
            "SELECT COUNT(*) FROM notices WHERE recipient_id=? AND seen=0", (user["id"],),
        ).fetchone()[0]
        rows = conn.execute(
            """SELECT id,code,message,seen,created_at FROM notices
               WHERE recipient_id=? ORDER BY id DESC LIMIT 31 OFFSET ?""", (user["id"], offset),
        ).fetchall()
        return {"unread": seen, "items": [dict(row) for row in rows[:30]], "more": len(rows) > 30}


@api.post("/notices/{notice_id}/read")
def read_notice(notice_id: Annotated[int, Path(gt=0)], request: Request):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        user = account(conn, request)
        result = conn.execute("UPDATE notices SET seen=1 WHERE id=? AND recipient_id=?",
                              (notice_id, user["id"]))
        if not result.rowcount:
            raise HTTPException(404, "Notification was not found")
        return {"seen": True}
