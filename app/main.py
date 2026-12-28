"""FastAPI application: JSON API under /api, built frontend for everything else."""

import logging
import re
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    auth,
    blacklist,
    bookings,
    calendar,
    call,
    cv,
    firms,
    health,
    internal,
    links,
    partners,
    profile,
    ratings,
    search,
    session_changes,
    session_files,
    setup,
    slots,
)
from app.auth import public, require_login
from app.config import get_settings
from app.db import ReleasingRoute, counting_sessions, engine
from app.services import ics_parse, rate_limit

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

FEED_PATH = re.compile(r"/api/feed/+[^?\s\"]+")  # also /api/feed//<token> (fifth round)


class HideFeedTokens(logging.Filter):
    """The feed link is the key to a student's sessions (names, times, meeting links), and uvicorn
    logs the path of every request, which goes to the logs of Azure. The token is replaced
    (review of PR #14 by CS 2, fourth round)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                FEED_PATH.sub("/api/feed/***", a) if isinstance(a, str) else a for a in record.args
            )
        return True


logging.getLogger("uvicorn.access").addFilter(HideFeedTokens())
# The process that reads calendars, started now, before uvicorn serves, without the secrets of
# the environment (review of PR #14 by CS 2, sixth round; app/services/ics_parse.py).
ics_parse.start_fork_server()

# (prefix, router); tests/api/test_access_control.py walks this list as well.
ROUTERS = [
    ("/api", health.router),
    ("/api", auth.router),
    ("/api", firms.router),
    ("/api", cv.router),
    ("/api", profile.router),
    ("/api", slots.router),
    ("/api", bookings.router),
    ("/api", ratings.router),
    ("/api", blacklist.router),
    ("/api", search.router),
    ("/api", setup.router),
    ("/api", session_changes.router),
    ("/api", session_files.router),
    ("/api", partners.router),
    ("/api", calendar.router),
    ("/api", call.router),
    ("/internal", internal.router),
    ("", links.router),  # /s/{source}: short links for posters, before the frontend
]


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def create_app() -> FastAPI:
    settings = get_settings()
    # The daily budgets of the mails and the CV in the database, so they hold when the container
    # restarts (review of PR #35 by CS 2), on a pool of their own (db.counting_sessions, second
    # round). Postgres only: tests run on SQLite and count in memory.
    if engine.dialect.name == "postgresql":
        rate_limit.count_in_database(counting_sessions(settings.database_url))
    docs = settings.environment == "development"  # NFR-1: no API docs for visitors in production
    app = FastAPI(
        title="Sankt Ready",
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
        # NFR-1: every route requires a login unless it is listed in app.auth.PUBLIC_ROUTES.
        dependencies=[Depends(require_login)],
    )

    # Routes on the app itself give their connection back as well, like those of the routers
    # (db.ReleasingRoute; fifth review of PR #35 by CS 2).
    app.router.route_class = ReleasingRoute

    allowed_origins = {_origin(settings.app_base_url)}
    if settings.environment == "development":
        # Locally the same app is reachable as localhost and 127.0.0.1 (review of package B).
        for origin in list(allowed_origins):
            allowed_origins |= {
                origin.replace("://localhost", "://127.0.0.1"),
                origin.replace("://127.0.0.1", "://localhost"),
            }

    # www.sanktready.ch has its own certificate on Azure but only forwards to APP_BASE_URL:
    # the origin check below and the host-only session cookie work for one address only.
    # Only www is forwarded: the tick job and the deploy smoke test call the app by its
    # azurecontainerapps.io name, and a redirect would let them "succeed" without doing anything.
    base = urlsplit(settings.app_base_url)
    www_host = f"www.{base.hostname}"

    @app.middleware("http")
    async def origin_check_and_headers(request: Request, call_next):
        # "www.sanktready.ch." with the final dot is the same name (review of PR #21 by CS 2).
        if (request.url.hostname or "").rstrip(".") == www_host:
            target = request.url.replace(scheme=base.scheme, netloc=base.netloc)
            # 308, not 301: permanent as well, but a POST stays a POST with its body.
            return RedirectResponse(str(target), status_code=308)
        # CSRF: a browser always sends Origin with a cross-site POST. SameSite=Lax already keeps
        # the cookie away from such requests; this check is the second line of defence.
        origin = request.headers.get("origin")
        if request.method in UNSAFE_METHODS and origin and origin not in allowed_origins:
            return JSONResponse({"detail": "Cross-site request blocked."}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        # Links with tokens (/confirm?token=…) must not leak to other sites via the Referer.
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
        """FastAPI's own answer without the input. It repeated a password or a large body, and
        half an emoji ("\\ud83d", valid in JSON) has no UTF-8, so the refusal of any such text
        became a 500 (found with #91)."""
        errors = [{k: v for k, v in e.items() if k != "input"} for e in error.errors()]
        return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)

    for prefix, router in ROUTERS:
        app.include_router(router, prefix=prefix)

    # Unknown /api paths answer a JSON 404 for every method, never the HTML of the frontend
    # (review of PR #2, finding R6). Login is checked first, so visitors cannot probe routes.
    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def api_not_found(path: str) -> None:
        raise HTTPException(status_code=404)

    # Production: the Docker image contains the built frontend in static/.
    # Locally the Vite dev server serves the frontend and proxies /api to here.
    static = settings.static_dir
    if (static / "index.html").is_file():
        if (static / "assets").is_dir():  # finding R7: do not crash without assets
            app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        # HEAD as well: Outlook's link scanner checks links from e-mails with HEAD first.
        @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
        @public  # the HTML shell of the frontend holds no data (NFR-1)
        def spa(path: str) -> FileResponse:
            file = (static / path).resolve()
            if path and file.is_file() and file.is_relative_to(static.resolve()):
                return FileResponse(file)
            return FileResponse(static / "index.html")  # client-side routing

    return app


app = create_app()
