import errno
import os
import sys
from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders

from app.api import events as events_module
from app.api.routes import router as api_router
from app.core.database import initialize_database, DatabaseVersionError
from app.core.jobs import (
    job_lifespan,
    reconcile_orphaned_uploads,
    sweep_stale_upload_files,
    verify_completed_uploads,
)


ROOT = Path(__file__).parent
WEB_DIST = ROOT / "app" / "web" / "dist"


class NoStoreApiMiddleware:
    """Sets Cache-Control: no-store on all /api/* responses (REQ PLAT-09, D-17).

    Registered as the outermost middleware so it wraps all routes including SSE,
    404 responses, and error handlers. Starlette runs middleware in reverse
    registration order on request, forward on response.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        async def _send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(raw=message.setdefault("headers", []))
                headers["cache-control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send=_send)


class SpaStaticFiles(StaticFiles):
    """Per-path Cache-Control for the built SPA (REQ PLAT-09, D-18).

    assets/* (hashed) → immutable (1 year cache safe)
    index.html + SPA catch-all → no-store, must-revalidate (never serve stale pointer)
    everything else (favicons, robots.txt) → no-cache (safe default)
    """

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            if path.startswith("assets/"):
                response.headers["cache-control"] = "public, max-age=31536000, immutable"
            elif path in ("index.html", "") or path.endswith(".html"):
                response.headers["cache-control"] = "no-store, must-revalidate"
            else:
                response.headers["cache-control"] = "no-cache"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        # Deliberate print to stderr: the refuse-to-start message must land ABOVE
        # uvicorn's auto-logged traceback. logger.critical() lands BELOW it.
        # This is the FIRST documented exception to the no-print rule (CLAUDE.md §Conventions).
        # See _serve() below for the SECOND documented exception (PLAT-07 EADDRINUSE catch).
        print(str(exc), file=sys.stderr)
        raise
    reconcile_orphaned_uploads()
    verify_completed_uploads()
    sweep_stale_upload_files()
    async with job_lifespan(app):
        yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="HelixArchive",
        description="Local-first VCF research dashboard. Not for clinical or diagnostic use.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # D-17: API cache hygiene — no-store on all /api/* responses (outermost middleware).
    app.add_middleware(NoStoreApiMiddleware)

    # Route registration order is critical (D-16, D-20):
    # /api/* routes MUST be registered before the SPA catch-all mount.
    app.include_router(api_router, prefix="/api")
    # SSE events router from plan 04-01 — registered before mount so it is not shadowed.
    app.include_router(events_module.router, prefix="/api")

    if WEB_DIST.exists():
        # UI-01: SPA served same-origin at / via SpaStaticFiles (html=True preserves SPA catch-all).
        # D-20: this satisfies REQ UI-01 without rebuild; Route ordering: /api/* before mount.
        app.mount("/", SpaStaticFiles(directory=WEB_DIST, html=True), name="web")

    return app


app = create_app()


def _serve() -> None:
    port = int(os.environ.get("PORT", "3003"))
    try:
        uvicorn.run("main:app", host="127.0.0.1", port=port, reload=False)
    except OSError as exc:
        # belt-and-suspenders: errno.EADDRINUSE is platform-correct; 48 (macOS) and
        # 98 (Linux) are the literal numeric fallbacks per RESEARCH §5.
        if exc.errno in (errno.EADDRINUSE, 48, 98):
            # Deliberate print to stderr: this is the SECOND documented exception to
            # the no-print rule (CLAUDE.md §Conventions). Lifespan refuse-to-start (above)
            # is the first; PLAT-07 EADDRINUSE catch is the second.
            print(
                f"Port {port} already in use — set PORT=… or stop the other process.",
                file=sys.stderr,
            )
            sys.exit(1)
        raise


if __name__ == "__main__":
    _serve()
