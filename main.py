import sys
from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        # Deliberate print to stderr: the refuse-to-start message must land ABOVE
        # uvicorn's auto-logged traceback. logger.critical() lands BELOW it.
        # This is the single documented exception to the no-print rule (CLAUDE.md §Conventions).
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api")

    if WEB_DIST.exists():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")

    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=3003, reload=False)
