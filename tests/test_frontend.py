"""Verify that every CampusFix asset ships with the FastAPI application."""
import struct
from xml.etree import ElementTree

import pytest

SVG = "{http://www.w3.org/2000/svg}"

# List the public artwork explicitly so accidental deletion fails a test.
ART = (
    "kira-idle", "kira-happy", "kira-worried", "kira-sleepy",
    "bolt-idle", "empty-reports", "not-found", "favicon",
    "icons/electrical", "icons/hostel", "icons/it", "icons/mess", "icons/admin", "icons/shield",
)
# Keep the stylesheet manifest aligned with the document head.
CSS = ("tokens", "base", "layout", "buttons", "cards", "nav", "path", "charts",
       "animations", "panels")
MODULES = (
    "api", "dom", "theme", "storage", "toast", "mascot", "report", "track",
    "board", "stats", "report-summary", "main", "panels", "panel-ui", "panel-login",
    "panel-cases", "panel-admin", "panel-campus",
)


def get_asset(client, path):
    # Hit the mounted route so missing files and server MIME errors are both visible.
    response = client.get("/static/" + path)
    assert response.status_code == 200
    return response


@pytest.mark.parametrize("name", ART)
def test_art_is_titled_svg(client, name):
    response = get_asset(client, f"img/{name}.svg")
    assert response.headers["content-type"].startswith("image/svg+xml")
    # Parsing the response catches malformed XML as well as missing title elements.
    root = ElementTree.fromstring(response.content)
    assert root.tag == SVG + "svg"
    assert root.findtext(SVG + "title").strip()


@pytest.mark.parametrize("name", CSS)
def test_stylesheet_is_served_as_css(client, name):
    response = get_asset(client, f"css/{name}.css")
    assert response.headers["content-type"].startswith("text/css")


@pytest.mark.parametrize("name", MODULES)
def test_module_is_served_as_javascript(client, name):
    # Windows and Linux MIME databases can register different valid JavaScript types.
    response = get_asset(client, f"js/{name}.js")
    mime = response.headers["content-type"].split(";")[0]
    assert mime in {"text/javascript", "application/javascript"}


def test_home_references_the_entry_module_and_all_stylesheets(client):
    # The entry document must load the same files verified through the static mount.
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert '<script type="module" src="/static/js/main.js"></script>' in response.text
    assert all(f'href="/static/css/{name}.css"' in response.text for name in CSS
               if name != "panels")
    assert "img-src 'self' data:" in response.headers["content-security-policy"]


def test_login_loads_panel_entry_and_admin_requires_sign_in(client):
    page = client.get("/login")
    assert '/static/js/panels.js' in page.text and '/static/css/panels.css' in page.text
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/login"


def test_home_hero_is_a_png_with_matching_dimensions(client):
    # Match the declared image proportions to the PNG header without a decoder dependency.
    asset = "img/icons/hero-campus.png"
    response = get_asset(client, asset)
    assert response.headers["content-type"].startswith("image/png")
    assert response.content.startswith(bytes.fromhex("89504e470d0a1a0a"))
    assert response.content[12:16] == b"IHDR"
    width, height = struct.unpack(">II", response.content[16:24])
    home = client.get("/").text
    assert f'src="/static/{asset}"' in home
    assert f'width="{width}" height="{height}"' in home
