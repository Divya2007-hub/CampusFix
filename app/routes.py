"""Expose reporting, tracking, filtering and aggregate endpoints."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response

from . import database as db
from .priority import Priority
from . import panel_cases
from .panel_auth import account, form_guard
from .panel_db import notify_admins
from .privacy import TRACKING_PATTERN
from .router import Department
from .validators import Building, Report, Status, StatusUpdate

# Keep static content and the public JSON endpoints on the same origin.
api = APIRouter(prefix="/api")
Code = Annotated[str, Path(pattern=TRACKING_PATTERN)]
# Bound pagination so a board request cannot return an unbounded result.
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100000)]


def require_report(report):
    # Use the same response for failed lookups and missing status targets.
    if report is None:
        raise HTTPException(404, "Tracking ID was not found")
    return report


@api.post("/complaints", status_code=201)
def create(report: Report, request: Request, response: Response):
    with db.connection(request.app.state.db, write=True) as conn:
        complaint, merged = db.save_report(conn, report)
        panel_cases.create_case(conn, complaint["tracking_id"])
        if complaint["priority"] == "CRITICAL":
            notify_admins(conn, complaint["tracking_id"], "A critical complaint needs review.")
    # A duplicate returns the existing resource with an updated student count.
    response.status_code = 200 if merged else 201
    return dict(complaint, merged=merged)


# Apply the same building normalization to filters and duplicate detection.
@api.get("/complaints")
def list_reports(
    request: Request,
    status: Status | None = None,
    department: Department | None = None,
    priority: Priority | None = None,
    building: Annotated[Building | None, Query()] = None,
    limit: Limit = 24,
    offset: Offset = 0,
):
    filters = (status, department, priority, db.building_key(building) if building else None,
               limit, offset)
    with db.connection(request.app.state.db) as conn:
        return [panel_cases.public_report(conn, dict(row)) for row in conn.execute(db.LIST, filters)]


@api.get("/complaints/{tracking_id}")
def track(tracking_id: Code, request: Request):
    with db.connection(request.app.state.db) as conn:
        item = require_report(db.lookup(conn, tracking_id))
        return panel_cases.public_report(conn, item, timeline=True)


@api.patch("/complaints/{tracking_id}/status")
def update(tracking_id: Code, payload: StatusUpdate, request: Request):
    # Retain the URL for older clients without allowing it to skip review and confirmation.
    form_guard(request)
    with db.connection(request.app.state.db) as conn:
        account(conn, request, admin=True)
        require_report(db.lookup(conn, tracking_id))
        raise HTTPException(409, "Use the administrator review workflow to change status")


# Read all chart series as one consistent snapshot.
@api.get("/dashboard")
def metrics(request: Request):
    with db.connection(request.app.state.db) as conn:
        return db.dashboard(conn)


@api.get("/health")
def health(request: Request):
    # Check schema availability so the health check reflects readiness.
    with db.connection(request.app.state.db) as conn:
        conn.execute("SELECT id FROM complaints LIMIT 1").fetchone()
    return {"status": "ok"}
