# CampusFix

## Overview

CampusFix gives students a public tracking ID for a campus issue and routes the report to the
department that can respond. CampusFix records the assignment on the report and serves the
reporting form, status timeline, triage board and dashboard.

## Problem

Students often report the same outage or maintenance issue through different channels, making
it hard to see who is affected or whether anyone has acted. CampusFix centralizes reports and
makes the repair status visible from submission through resolution.

## Features

- Report anonymously or provide an optional contact for hashing.
- Score urgency from English and Hinglish cues and the number of repeat reports.
- Merge similar active reports within the same building and reuse their tracking IDs.
- Filter the live board by status, department, priority and building.
- View building hotspots, department workload, priority counts and resolution rate.

## Tech Stack

Python 3.12, FastAPI, Uvicorn, Pydantic v2 and standard-library SQLite. The browser uses HTML,
CSS, vanilla JavaScript and inline SVG elements created through the DOM. Tests use pytest and
httpx. The repository also includes a Docker image definition and a GitHub Actions workflow.

## Architecture

The API validates a report before opening a SQLite write transaction. The storage layer checks
for active duplicates in the normalized building, then either increments the affected count or
creates a complaint. A reserved write lock prevents concurrent copies from inserting two rows.
Priority uses the strongest matching cue, with a bounded boost from repeat reports. Dashboard
queries share a read transaction so the totals and breakdowns reflect the same snapshot.

## Setup

Run from the project root with Python 3.12. The first two commands are for PowerShell.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --port 8000
pytest -q
docker build -t campusfix .
docker run --rm -p 8000:8000 -v campusfix-data:/srv/campusfix/data campusfix
```

Open `http://localhost:8000`. Stop the local Uvicorn process before running the Docker example
on the same port. A new installation starts empty and displays reports as students submit them.
`campusfix-data` preserves reports across container replacements. `CAMPUSFIX_DB` changes the path
`data/campusfix.db` and `CAMPUSFIX_ORIGINS` accepts comma-separated browser origins.

## Interface

CampusFix pairs a campus courtyard illustration with its reporting, tracking, board and
statistics views. The overview shows open, in-progress and resolved reports from live data.
Night Mode, visible focus and reduced-motion support are available across the views.

## API Endpoints

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/api/complaints` | Create a report (201) or merge a duplicate (200). |
| GET | `/api/complaints` | Filter by status, department, priority and building. |
| GET | `/api/complaints/{tracking_id}` | Look up the public details and timestamps. |
| PATCH | `/api/complaints/{tracking_id}/status` | Advance to the next status. |
| GET | `/api/dashboard` | Read counts for dashboard charts. |
| GET | `/api/health` | Verify the complaint schema is available. |

The POST body includes `title`, `description` and `building`, plus optional `anonymous`
and `contact` fields. The status body accepts one `status` field. The valid sequence is
Open → In Progress → Resolved. List requests accept `limit` and `offset`.

## Security

SQLite uses bound parameters, and the public view omits contact digests and internal IDs.
Contact digests use SHA-256 with a per-installation salt. The UI renders user content as plain
text, and the app applies a self-only Content Security Policy. Status updates are publicly
accessible through the live board. Public report titles and descriptions should omit personal
details.

## Student, staff and administrator panels

Open `/login` to register or sign in. Student and staff accounts share the reporting panel at
`/panel`. The protected `/admin` view contains queues, case reviews, department and user
management, activity history, settings, and analytics. Student and staff signup is self-service.
Administrator signup requires the secret `CAMPUSFIX_ADMIN_CODE` environment variable. The
configured code can create only the first administrator in a database and is consumed with that
account creation. Registration is disabled when the code is unset, and attempts are rate limited.
Set the secret in the Render dashboard; `render.yaml` deliberately does not contain its value.
Campus IDs and roles are self-reported and can be reviewed by an administrator. Registration
offers academic departments to students and both academic and administrative departments to
staff. Administrators do not select a department. These choices are stored on the account and
kept separate from the maintenance departments used to route complaints.

New reports receive a unique CampusFix tracking ID. The original reporter can confirm a fixed
complaint or reopen it with an explanation and optional evidence. Administrators can close a
fixed complaint with a recorded reason. Earlier and guest reports without a registered owner
can be closed by an administrator. Photos are private to administrators and the authorized
participants. Attachments accept PNG and JPEG files up to 2 MB.

## Migration and first administrator

Back up the SQLite file before an upgrade. Point `CAMPUSFIX_DB` at the same file you used before.
Startup applies additive migrations and adds the old reports to the new queues. Existing
tracking IDs and public report data are preserved. Previously resolved complaints import as
closed. Older guest reports have no account owner.

For local use, configure `CAMPUSFIX_ADMIN_CODE` in the environment and register an administrator
at `/login`. The optional local setup form uses the same code and is also one-time. For a
deployment, configure the secret in Render, serve the site over HTTPS, and register the first
administrator at `/login`. A trusted console with the same database path can also provision an
initial administrator.

```powershell
$env:CAMPUSFIX_ADMIN_CODE = Read-Host 'Set a private administrator access code'
$env:CAMPUSFIX_LOCAL_SETUP = '1'
uvicorn app.main:app --host 127.0.0.1 --port 8767
```

The interactive console alternative is `python -m app.panel_setup`. It does not take the
passphrase as a command-line argument.

## Optional development demo

Use a new database path for the demonstration. The command refuses to populate an existing
file. It prompts for a shared demo passphrase, then creates sample complaints at different
stages and three sign-in identities. Unset the demo flag and database path before regular use.

```powershell
$env:CAMPUSFIX_DEMO = '1'
$env:CAMPUSFIX_DB = Join-Path $env:TEMP ('campusfix-demo-' + [guid]::NewGuid() + '.db')
python -m app.panel_setup demo
uvicorn app.main:app --host 127.0.0.1 --port 8768
```

Sign in at `/login` as `student@demo.test`, `staff@demo.test`, or `admin@demo.test` using the
passphrase you chose. Notifications are in-app. Overdue alerts are generated when an admin
checks notifications, including during the admin panel's periodic refresh.

## Testing

Run `pytest -q`. The suite covers report scoring, routing, duplicate merging, contact hashing,
input validation, rendering-related response behavior and the API lifecycle. API tests use
isolated temporary databases.

## Links

- Demo video: https://drive.google.com/file/d/1un5Zcj5L4wjPlv_HzM7SWReDQ2hSyMz6/view?usp=sharing
- Live project: https://campusfix-chzs.onrender.com
- LinkedIn post: https://www.linkedin.com/feed/update/urn:li:activity:7536374583633960962/

Built for the hackathon by Team CampusFix. Thanks to @COPG Global and @Zero Day Arena.
