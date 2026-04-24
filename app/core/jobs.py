import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import anyio.abc

from app.api import events
from app.core.config import DATA_DIR, UPLOAD_DIR, UPLOAD_RETENTION_HOURS
from app.core.database import get_connection
from app.core.vcf_parser import process_vcf_file

logger = logging.getLogger(__name__)


_task_group: anyio.abc.TaskGroup | None = None


def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name


@asynccontextmanager
async def job_lifespan(app):
    global _task_group
    async with anyio.from_thread.BlockingPortal() as portal:
        events.set_portal(portal)
        async with anyio.create_task_group() as tg:
            _task_group = tg
            try:
                yield
            finally:
                _task_group = None
            # TaskGroup's __aexit__ has already waited for all in-flight tasks here.
        events.set_portal(None)  # clear after portal closes


def submit_ingest_job(upload_id: str, path: Path) -> None:
    assert _task_group is not None, "submit_ingest_job called outside lifespan"
    _task_group.start_soon(_run_ingest, upload_id, path)
    logger.info("Submitted ingest job for %s", upload_id)


async def _run_ingest(upload_id: str, path: Path) -> None:
    try:
        await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)
    except BaseException:
        logger.exception("Ingest job crashed for %s", upload_id)
        # process_vcf_file already wrote status='failed' via its own except (Phase 1 D-04).
        # Swallow intentionally — sibling ingest jobs in the TaskGroup must not be cancelled.
        return
    # Success path: delete raw upload (D-07)
    try:
        path.unlink(missing_ok=True)
        logger.info("Deleted raw upload for %s", _safe_relative(path))
    except OSError as exc:
        logger.warning(
            "Failed to delete raw upload %s: %s",
            _safe_relative(path), exc,
        )


def sweep_stale_upload_files(ttl_hours: float | None = None) -> int:
    if ttl_hours is None:
        ttl_hours = UPLOAD_RETENTION_HOURS
    now_ts = time.time()
    cutoff = now_ts - ttl_hours * 3600
    deleted = 0
    for path in UPLOAD_DIR.glob("*"):
        if path.is_file() and path.stat().st_mtime < cutoff:
            try:
                path.unlink(missing_ok=True)
                deleted += 1
            except OSError as exc:
                logger.warning(
                    "TTL sweep failed to delete %s: %s",
                    _safe_relative(path), exc,
                )
    if deleted > 0:
        logger.info("TTL sweep deleted %d stale upload(s)", deleted)
    return deleted


def reconcile_orphaned_uploads() -> int:
    """Re-label queued/processing rows as failed on startup (PLAT-03).

    Idempotent: first boot after a kill -9 moves orphans; every subsequent boot
    is a no-op because no rows remain in those states.

    Returns the number of rows re-labeled (useful for test introspection; Phase 5).
    """
    with get_connection() as con:
        before = con.execute(
            "SELECT COUNT(*) FROM uploads WHERE status IN ('queued', 'processing')"
        ).fetchone()[0]
        if before == 0:
            return 0
        con.execute(
            """
            UPDATE uploads
               SET status = 'failed',
                   error_message = 'Ingest interrupted by server restart.',
                   next_steps = 'Ingest was interrupted by a server restart. Re-upload to retry.'
             WHERE status IN ('queued', 'processing')
            """
        )
    logger.info("Reconciled %d orphaned upload(s) to failed", before)
    return before


def verify_completed_uploads() -> int:
    """Re-label completed uploads with zero variant rows as corrupted (PLAT-04).

    Closes Pitfall 16 ("completed ≠ durable"): if the process crashed between
    process_vcf_file's COMMIT and the out-of-transaction update_upload_status call
    (Phase 1 D-06), the uploads row can read status='completed' while the variants
    table holds zero rows for that upload_id. This function re-labels such rows
    as 'corrupted' so the UI never shows a status that lies about the durable state.

    Returns the number of rows re-labeled (useful for test introspection; Phase 5).
    """
    with get_connection() as con:
        before = con.execute(
            """
            SELECT COUNT(*)
              FROM uploads
             WHERE status = 'completed'
               AND upload_id NOT IN (SELECT DISTINCT upload_id FROM variants)
            """
        ).fetchone()[0]
        if before == 0:
            return 0
        con.execute(
            """
            UPDATE uploads
               SET status = 'corrupted',
                   error_message = 'Upload marked completed but no variant rows exist — possible crash between COMMIT and status update.',
                   next_steps = 'Re-upload the file to rebuild the variant table for this upload.'
             WHERE status = 'completed'
               AND upload_id NOT IN (SELECT DISTINCT upload_id FROM variants)
            """
        )
    logger.warning("Marked %d completed upload(s) as corrupted", before)
    return before
