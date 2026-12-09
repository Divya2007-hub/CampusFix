"""Read personal metrics and maintain the signed-in reporter's profile."""
from fastapi import APIRouter, Request

from . import database as db
from .panel_auth import account, form_guard, profile
from .panel_models import Name, Payload

api = APIRouter(prefix="/api/panel/profile")


class ProfileChange(Payload):
    name: Name


@api.get("/stats")
def statistics(request: Request):
    with db.connection(request.app.state.db) as conn:
        actor = account(conn, request)["id"]
        personal = [dict(row) for row in conn.execute(
            """SELECT c.state,COUNT(*) AS count FROM case_reporters r
               JOIN cases c ON c.code=r.code WHERE r.user_id=? GROUP BY c.state""", (actor,),
        )]
        recent = [dict(row) for row in conn.execute(
            """SELECT c.code,c.state,p.title,p.updated_at FROM case_reporters r
               JOIN cases c ON c.code=r.code JOIN complaints p ON p.tracking_id=c.code
               WHERE r.user_id=? ORDER BY p.updated_at DESC,c.code LIMIT 6""", (actor,),
        )]
        improvements = [dict(row) for row in conn.execute(
            """SELECT c.code,p.title,p.building,c.closed_at FROM cases c
               JOIN complaints p ON p.tracking_id=c.code WHERE c.state='Closed'
               ORDER BY c.closed_at DESC,c.code LIMIT 5"""
        )]
        notices = [dict(row) for row in conn.execute(
            """SELECT id,code,message,seen,created_at FROM notices WHERE recipient_id=?
               ORDER BY id DESC LIMIT 4""", (actor,),
        )]
        return dict(personal=personal, recent=recent, improvements=improvements, notices=notices)


@api.patch("")
def change_profile(body: ProfileChange, request: Request):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        actor = account(conn, request)["id"]
        conn.execute("UPDATE users SET name=? WHERE id=?", (body.name, actor))
        return profile(conn, actor)
