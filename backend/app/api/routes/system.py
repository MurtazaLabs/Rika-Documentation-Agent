"""Local system controls the UI needs beyond configuration.

Today that is one action: starting the Celery worker that drains uploads.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas.system import WorkerStartResponse
from app.services.worker_service import start_worker

router = APIRouter(tags=["system"])


@router.post(
    "/system/worker/start",
    response_model=WorkerStartResponse,
    summary="Start the ingestion worker",
    description=(
        "Launches the Celery worker with the same command scripts/start.ps1 "
        "runs and waits briefly for it to answer. Idempotent: reports "
        "`already_running` when a worker is already listening."
    ),
)
async def start_worker_endpoint() -> WorkerStartResponse:
    return await start_worker()
