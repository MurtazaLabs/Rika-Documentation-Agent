"""System control response models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class WorkerStartResponse(BaseModel):
    """Outcome of starting the ingestion worker from the UI.

    ``started`` means the new worker answered a ping; ``starting`` means the
    process exists but has not answered yet; ``already_running`` means none was
    launched because one was listening.
    """

    status: Literal["started", "already_running", "starting"]
    detail: str
    pid: int | None = None
