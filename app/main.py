"""Assemble the application, security headers and static frontend."""
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import allowed_origins, database_path
from .panel_db import migrate
from .panel_limit import BoundedBody
from . import database as db, panel_admin, panel_auth, panel_profile, panel_routes
from .routes import api

# Resolve static files relative to the installed application directory.
STATIC = Path(__file__).resolve().parents[1] / "static"
LOG = logging.getLogger(__name__)


# Startup completes database initialization before accepting health checks.
@asynccontextmanager
async def lifespan(application):
    application.state.db = database_path()
    migrate(application.state.db)
    yield


# Disable generated docs because they depend on external browser assets by default.
app = FastAPI(title="CampusFix", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(BoundedBody)
# Browser clients need only the methods and headers used by this API.
app.add_middleware(
    CORSMiddleware, allow_origins=allowed_origins(), allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type"],
)
app.include_router(api)
for panel in (panel_auth, panel_routes, panel_admin, panel_profile):
    app.include_router(panel.api)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # Restrict executable content to the bundled application files.
    response.headers.update({
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
            "form-action 'self'; object-src 'none'; img-src 'self' data:"
        ),
    })
    if request.url.path.startswith(("/api/account/", "/api/panel/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, error):
    # Omit raw inputs, which may include the reporter's contact.
    fields = [".".join(map(str, item["loc"])) for item in error.errors()]
    return JSONResponse({"detail": "Check the supplied fields.", "fields": fields}, 422)


@app.exception_handler(sqlite3.Error)
async def storage_error(_request, error):
    LOG.error("Storage operation failed", exc_info=error)
    return JSONResponse({"detail": "Storage is temporarily unavailable."}, 503)


# Return the entry page separately from the static asset mount.
@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/login", include_in_schema=False)
def login_page():
    return FileResponse(STATIC / "panels.html")


@app.get("/panel", include_in_schema=False)
@app.get("/admin", include_in_schema=False)
def panels(request: Request):
    # Enforce the role on the document route as well as every API operation.
    with db.connection(request.app.state.db) as conn:
        try:
            user = panel_auth.account(conn, request)
        except HTTPException as error:
            if error.status_code == 401:
                return RedirectResponse("/login")
            raise
    expected = "/admin" if user["role"] == "admin" else "/panel"
    if request.url.path != expected:
        return RedirectResponse(expected)
    return FileResponse(STATIC / "panels.html", headers={"Cache-Control": "no-store"})
