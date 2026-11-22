"""FastAPI application: JSON API under /api, built frontend for everything else."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import health
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Sankt Ready", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.include_router(health.router, prefix="/api")

    # Production: the Docker image contains the built frontend in static/.
    # Locally the Vite dev server serves the frontend and proxies /api to here.
    static = settings.static_dir
    if (static / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(status_code=404)
            file = (static / path).resolve()
            if path and file.is_file() and file.is_relative_to(static.resolve()):
                return FileResponse(file)
            return FileResponse(static / "index.html")  # client-side routing

    return app


app = create_app()
