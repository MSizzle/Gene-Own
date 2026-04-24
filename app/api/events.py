import json
import logging
from datetime import datetime, timezone
from typing import Any

import anyio
import anyio.abc
from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from app.core.database import get_upload

logger = logging.getLogger(__name__)

router = APIRouter()

# Per D-04: per-upload subscriber list keyed by upload_id.
# Each value is a list of MemoryObjectSendStream[dict].
_subscribers: dict[str, list[anyio.abc.ObjectSendStream]] = {}

# Per D-05: set once during job_lifespan; None before lifespan or after shutdown.
_portal: anyio.from_thread.BlockingPortal | None = None

# Per D-07 / D-08: terminal statuses trigger generator return after final yield.
_TERMINAL_STATUSES = frozenset({"completed", "failed", "corrupted"})


def _now_iso() -> str:
    """UTC ISO-8601 timestamp with millisecond precision."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def set_portal(portal: "anyio.from_thread.BlockingPortal | None") -> None:
    """Called from job_lifespan in jobs.py to register the async portal (per D-05)."""
    global _portal
    _portal = portal


def publish(upload_id: str, event: dict[str, Any]) -> None:
    """Thread-safe fire-and-forget publish from ingest worker thread (per D-05).

    publish() is called from the vcf_parser.py worker thread inside
    anyio.to_thread.run_sync. The BlockingPortal bridges the sync-thread
    boundary into the async event loop without asyncio.run_coroutine_threadsafe.
    If the portal is None (pre-lifespan or post-shutdown) the call is a no-op.
    """
    portal = _portal
    if portal is None:
        return
    try:
        portal.start_task_soon(_dispatch, upload_id, event)
    except RuntimeError:
        # Portal closed (server shutting down while ingest winding down). Swallow.
        return


async def _dispatch(upload_id: str, event: dict[str, Any]) -> None:
    """Async fanout to all subscribers for upload_id (per D-04).

    Dropped events on full buffer (WouldBlock) are intentional — events are
    monotonic state snapshots; a later event supersedes a dropped one.
    """
    for send in list(_subscribers.get(upload_id, ())):
        try:
            send.send_nowait(event)
        except anyio.WouldBlock:
            pass  # D-04: slow subscriber; drop silently
        except anyio.BrokenResourceError:
            pass  # subscriber disconnected between list-snapshot and send


@router.get("/uploads/{upload_id}/events")
async def stream_events(upload_id: str):
    """SSE endpoint for in-flight ingest progress (REQ UI-05, D-01, D-07, D-08).

    Emits one synthetic 'snapshot' event immediately on subscribe (D-07),
    then live 'progress' events from the in-process broadcaster.
    On terminal status the generator returns; EventSourceResponse closes cleanly.
    """
    upload = await anyio.to_thread.run_sync(get_upload, upload_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")

    snapshot: dict[str, Any] = {
        "upload_id": upload_id,
        "status": upload["status"],
        "processed": upload.get("processed_variants") or 0,
        "total": upload.get("total_variants"),
        "high_impact": upload.get("high_impact_variants") or 0,
        "ts": _now_iso(),
    }

    # D-04: buffer=100 generous for human-rate progress events.
    send, receive = anyio.create_memory_object_stream(100)
    _subscribers.setdefault(upload_id, []).append(send)
    logger.info(
        "SSE subscriber added: upload_id=%s subscribers=%d",
        upload_id,
        len(_subscribers[upload_id]),
    )

    async def gen():
        try:
            # D-07: snapshot-first guarantees client always resolves in one RTT.
            yield {"event": "snapshot", "data": json.dumps(snapshot)}
            if snapshot["status"] in _TERMINAL_STATUSES:
                return  # D-08: already terminal; close immediately after snapshot
            async for event in receive:
                yield {"event": "progress", "data": json.dumps(event)}
                if event["status"] in _TERMINAL_STATUSES:
                    return  # D-08: terminal event; generator returns cleanly
        finally:
            # Cleanup regardless of how the generator exits (normal, error, disconnect).
            subs = _subscribers.get(upload_id, [])
            if send in subs:
                subs.remove(send)
            if not subs:
                _subscribers.pop(upload_id, None)
            send.close()
            receive.close()
            logger.info("SSE subscriber removed: upload_id=%s", upload_id)

    return EventSourceResponse(gen())
