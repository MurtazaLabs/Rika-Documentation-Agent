"""The settings page can start the ingestion worker on demand."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.api.schemas.system import WorkerStartResponse
from app.core.exceptions import AppError
from app.services import worker_service


async def _always_online() -> bool:
    return True


async def _never_online() -> bool:
    return False


async def test_an_existing_worker_is_reported_without_spawning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spawned: list[int] = []
    monkeypatch.setattr(worker_service, "worker_answers", _always_online)
    monkeypatch.setattr(worker_service, "_spawn_worker", lambda: spawned.append(1))

    result = await worker_service.start_worker()

    assert result.status == "already_running"
    assert result.pid is None
    assert spawned == []


async def test_a_missing_worker_is_spawned_and_confirmed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pings = {"count": 0}

    async def offline_then_online() -> bool:
        pings["count"] += 1
        return pings["count"] > 1

    monkeypatch.setattr(worker_service, "worker_answers", offline_then_online)
    monkeypatch.setattr(worker_service, "_spawn_worker", lambda: 4321)

    result = await worker_service.start_worker()

    assert result.status == "started"
    assert result.pid == 4321
    assert pings["count"] >= 2


async def test_a_slow_worker_is_reported_as_starting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker_service, "worker_answers", _never_online)
    monkeypatch.setattr(worker_service, "_spawn_worker", lambda: 987)
    monkeypatch.setattr(worker_service, "START_WAIT_SECONDS", 0.2)

    result = await worker_service.start_worker()

    assert result.status == "starting"
    assert result.pid == 987
    assert "987" in result.detail


async def test_a_spawn_failure_is_reported_as_an_application_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> int:
        raise OSError("celery executable is missing")

    monkeypatch.setattr(worker_service, "worker_answers", _never_online)
    monkeypatch.setattr(worker_service, "_spawn_worker", fail)

    with pytest.raises(AppError) as exc_info:
        await worker_service.start_worker()

    assert exc_info.value.code == "worker_start_failed"
    assert "celery executable is missing" in exc_info.value.message


async def test_worker_start_route_returns_the_outcome(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_start() -> WorkerStartResponse:
        return WorkerStartResponse(
            status="started", detail="The worker is online.", pid=99
        )

    monkeypatch.setattr("app.api.routes.system.start_worker", fake_start)

    response = await client.post("/api/v1/system/worker/start")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "status": "started",
        "detail": "The worker is online.",
        "pid": 99,
    }
