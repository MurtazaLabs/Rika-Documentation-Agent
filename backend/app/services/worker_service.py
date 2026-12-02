"""Start the ingestion worker from inside the application.

The API and the Celery worker are separate processes. A session that starts
only the API leaves every upload ``queued`` forever, so the UI can launch the
worker instead of asking for a terminal command.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from starlette.concurrency import run_in_threadpool

from app.api.schemas.system import WorkerStartResponse
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)

# Identical to the command ``scripts/start.ps1`` runs, so both start the same
# worker.
WORKER_ARGS = (
    "-m",
    "celery",
    "-A",
    "app.workers.celery_app",
    "worker",
    "--loglevel=INFO",
)

# ``app/services/worker_service.py`` -> ``backend/``, the worker's import root.
BACKEND_ROOT = Path(__file__).resolve().parents[2]

# A control ping is a blocking broker round trip; three of them fit comfortably
# inside the start request.
PING_TIMEOUT = 1.0

# How long the request waits for a freshly spawned worker to answer.
START_WAIT_SECONDS = 8.0

# Detached children are never waited on, so keep the handles to reap finished
# ones on the next start instead of leaving zombies behind on POSIX.
_launched: list[subprocess.Popen[bytes]] = []


def worker_log_path() -> Path:
    """Where the worker's stdout and stderr are appended."""
    return Path(tempfile.gettempdir()) / "rika-celery-worker.log"


def _ping() -> list[dict[str, object]]:
    from app.workers.celery_app import celery_app

    return celery_app.control.ping(timeout=PING_TIMEOUT)


async def worker_answers() -> bool:
    """True when any Celery worker replies to a control ping."""
    try:
        replies = await asyncio.wait_for(
            run_in_threadpool(_ping), timeout=PING_TIMEOUT + 0.5
        )
    except Exception:  # noqa: BLE001 - a silent broker means "no worker"
        logger.debug("worker ping failed", exc_info=True)
        return False
    return bool(replies)


def _spawn_worker() -> int:
    """Launch a detached worker and return its pid."""
    log_path = worker_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)

    with open(log_path, "ab") as log:
        options: dict[str, object] = {
            "cwd": str(BACKEND_ROOT),
            "stdin": subprocess.DEVNULL,
            "stdout": log,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
        }
        if sys.platform == "win32":
            # Detach so reloading or stopping the API leaves the worker running.
            options["creationflags"] = (
                subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
        else:
            options["start_new_session"] = True
        process = subprocess.Popen([sys.executable, *WORKER_ARGS], **options)  # type: ignore[arg-type]

    _launched[:] = [child for child in _launched if child.poll() is None]
    _launched.append(process)
    return process.pid


async def start_worker() -> WorkerStartResponse:
    """Make sure a worker is listening, launching one when none is.

    The new process is given a moment to answer a ping so the caller can report
    what happened instead of "probably starting".
    """
    if await worker_answers():
        return WorkerStartResponse(
            status="already_running", detail="A worker was already online."
        )

    try:
        pid = await run_in_threadpool(_spawn_worker)
    except OSError as exc:
        raise AppError(
            f"The worker could not be started: {exc}",
            code="worker_start_failed",
            details={"log_path": str(worker_log_path())},
        ) from exc

    logger.info("started celery worker pid=%s from the UI", pid)

    deadline = asyncio.get_running_loop().time() + START_WAIT_SECONDS
    while asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.5)
        if await worker_answers():
            return WorkerStartResponse(
                status="started", detail="The worker is online.", pid=pid
            )

    return WorkerStartResponse(
        status="starting",
        detail=f"Worker {pid} was launched but has not answered yet.",
        pid=pid,
    )
