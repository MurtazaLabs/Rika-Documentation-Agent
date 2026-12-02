"""Supervision of the two managed ``llama-server`` processes.

The chat model and the embedding model each get their own process and port.
The supervisor starts them from the vendored runtime, waits for ``/health``,
keeps their logs, and terminates them cleanly when the app shuts down or the
active model changes.
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.model_runtime.catalog import ModelEntry, RuntimeBackend

logger = logging.getLogger(__name__)

ServerKind = Literal["chat", "embedding"]
ServerState = Literal["stopped", "starting", "running", "error"]

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_LOG_LIMIT_BYTES = 10 * 1024 * 1024


@dataclass(slots=True)
class ServerStatus:
    kind: ServerKind
    state: ServerState = "stopped"
    model_id: str | None = None
    model_name: str | None = None
    backend: RuntimeBackend | None = None
    port: int | None = None
    pid: int | None = None
    error: str | None = None
    started_at: float | None = None

    def public(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "state": self.state,
            "model_id": self.model_id,
            "model_name": self.model_name,
            "backend": self.backend,
            "port": self.port,
            "pid": self.pid,
            "error": self.error,
            "started_at": self.started_at,
        }


@dataclass(slots=True)
class _Process:
    popen: subprocess.Popen[bytes]
    log_handle: object
    log_path: Path
    model_id: str
    model_name: str
    backend: RuntimeBackend
    port: int
    started_at: float = field(default_factory=time.time)


def _port_from_url(url: str) -> tuple[str, int]:
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return host, port


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.25)
        return probe.connect_ex((host, port)) != 0


class LlamaRuntime:
    """Owns the two ``llama-server`` child processes in managed mode."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.chat_host, self.chat_port = _port_from_url(settings.chat_base_url)
        self.embedding_host, self.embedding_port = _port_from_url(
            settings.embedding_base_url
        )
        self._processes: dict[ServerKind, _Process] = {}
        self._status: dict[ServerKind, ServerStatus] = {
            "chat": ServerStatus(kind="chat", port=self.chat_port),
            "embedding": ServerStatus(kind="embedding", port=self.embedding_port),
        }
        self._lock = asyncio.Lock()
        self._logs_root = settings.model_logs_root
        self._logs_root.mkdir(parents=True, exist_ok=True)

    # -- inspection --------------------------------------------------------
    def status(self, kind: ServerKind) -> ServerStatus:
        process = self._processes.get(kind)
        state = self._status[kind]
        if process is not None:
            code = process.popen.poll()
            if code is not None:
                # The child ended without stop() being called.
                state.state = "error"
                state.error = self._tail(process.log_path, 8) or (
                    f"llama-server exited with code {code}"
                )
                self._status[kind] = state
        return state

    def all_status(self) -> list[ServerStatus]:
        return [self.status("chat"), self.status("embedding")]

    def log_path(self, kind: ServerKind) -> Path:
        return self._logs_root / f"{kind}-server.log"

    def tail_log(self, kind: ServerKind, lines: int = 80) -> str:
        return self._tail(self.log_path(kind), lines)

    @staticmethod
    def _tail(path: Path, lines: int) -> str:
        try:
            with path.open("rb") as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                handle.seek(max(0, size - 64 * 1024))
                data = handle.read().decode("utf-8", errors="replace")
        except OSError:
            return ""
        return "\n".join(data.splitlines()[-lines:])

    # -- binary and arguments ---------------------------------------------
    def binary_for(self, backend: RuntimeBackend) -> Path | None:
        root = self.settings.vendor_root / "llama" / f"win-{backend}"
        candidates = sorted(root.glob("**/llama-server.exe"))
        return candidates[0] if candidates else None

    def installed_backends(self) -> set[RuntimeBackend]:
        return {
            backend
            for backend in ("cpu", "vulkan", "cuda")
            if self.binary_for(backend)  # type: ignore[arg-type]
        }

    def build_args(
        self,
        *,
        kind: ServerKind,
        model: ModelEntry,
        model_path: Path,
        backend: RuntimeBackend,
        port: int,
    ) -> list[str]:
        context = self.settings.managed_chat_context
        gpu_layers = (
            self.settings.managed_chat_gpu_layers
            if kind == "chat"
            else self.settings.managed_embedding_gpu_layers
        )
        if backend == "cpu":
            gpu_layers = 0
        alias = (
            self.settings.chat_model_name
            if kind == "chat"
            else self.settings.embedding_model_name
        )
        args = [
            "--model",
            str(model_path),
            "--host",
            self.chat_host if kind == "chat" else self.embedding_host,
            "--port",
            str(port),
            "--ctx-size",
            str(context),
            "--n-gpu-layers",
            str(gpu_layers),
            "--parallel",
            "1",
            "--alias",
            alias,
            "--jinja",
        ]
        if backend == "cpu":
            args.extend(["--n-gpu-layers", "0"])
        if kind == "embedding":
            args.extend(["--embeddings", "--pooling", model.pooling or "mean"])
        if self.settings.model_gpu_device:
            args.extend(["--device", self.settings.model_gpu_device])
        return args

    # -- lifecycle ---------------------------------------------------------
    async def start(
        self,
        kind: ServerKind,
        model: ModelEntry,
        model_path: Path,
        backend: RuntimeBackend,
        *,
        wait: bool = True,
    ) -> ServerStatus:
        async with self._lock:
            current = self._status[kind]
            process = self._processes.get(kind)
            if (
                process is not None
                and process.popen.poll() is None
                and current.model_id == model.id
                and current.backend == backend
                and current.state == "running"
            ):
                return current

            await self._stop_locked(kind)

            binary = self.binary_for(backend)
            if binary is None:
                return self._fail(
                    kind,
                    f"The {backend.upper()} runtime is not installed. "
                    "Install it from the Models page.",
                )
            if not model_path.exists():
                return self._fail(kind, f"Model file is missing: {model_path}")

            port = self.chat_port if kind == "chat" else self.embedding_port
            host = self.chat_host if kind == "chat" else self.embedding_host
            if not _port_free(host, port):
                return self._fail(
                    kind,
                    f"Port {port} is already in use. Stop the other process or "
                    "change the configured model server URL.",
                )

            log_path = self.log_path(kind)
            self._rotate_log(log_path)
            log_handle = log_path.open("ab")
            args = self.build_args(
                kind=kind,
                model=model,
                model_path=model_path,
                backend=backend,
                port=port,
            )
            logger.info("starting %s llama-server (%s): %s", kind, backend, " ".join(args))
            try:
                popen = subprocess.Popen(
                    [str(binary), *args],
                    cwd=str(binary.parent),
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    creationflags=_CREATE_NO_WINDOW,
                )
            except OSError as exc:
                log_handle.close()
                return self._fail(kind, f"Could not start llama-server: {exc}")

            self._processes[kind] = _Process(
                popen=popen,
                log_handle=log_handle,
                log_path=log_path,
                model_id=model.id,
                model_name=model.name,
                backend=backend,
                port=port,
            )
            self._status[kind] = ServerStatus(
                kind=kind,
                state="starting",
                model_id=model.id,
                model_name=model.name,
                backend=backend,
                port=port,
                pid=popen.pid,
                started_at=time.time(),
            )

        if wait:
            return await self._wait_healthy(kind)
        return self._status[kind]

    async def _wait_healthy(self, kind: ServerKind) -> ServerStatus:
        host, port = (
            (self.chat_host, self.chat_port)
            if kind == "chat"
            else (self.embedding_host, self.embedding_port)
        )
        deadline = time.monotonic() + self.settings.model_start_timeout
        url = f"http://{host}:{port}/health"
        async with httpx.AsyncClient(timeout=2.0) as client:
            while time.monotonic() < deadline:
                process = self._processes.get(kind)
                if process is None:
                    break
                code = process.popen.poll()
                if code is not None:
                    detail = self._tail(process.log_path, 12)
                    return self._fail(
                        kind,
                        f"llama-server exited with code {code}"
                        + (f": {detail}" if detail else ""),
                    )
                try:
                    response = await client.get(url)
                    if response.status_code == 200:
                        status = self._status[kind]
                        status.state = "running"
                        status.error = None
                        return status
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.5)
        return self._fail(
            kind,
            f"llama-server did not become healthy within "
            f"{self.settings.model_start_timeout:.0f}s. See the runtime log.",
        )

    def _fail(self, kind: ServerKind, error: str) -> ServerStatus:
        logger.warning("%s model server unavailable: %s", kind, error)
        status = self._status[kind]
        status.state = "error"
        status.error = error
        self._stop_process(kind)
        return status

    async def stop(self, kind: ServerKind) -> ServerStatus:
        async with self._lock:
            await self._stop_locked(kind)
            return self._status[kind]

    async def stop_all(self) -> None:
        async with self._lock:
            await self._stop_locked("chat")
            await self._stop_locked("embedding")

    async def _stop_locked(self, kind: ServerKind) -> None:
        self._stop_process(kind)
        self._status[kind] = ServerStatus(
            kind=kind,
            port=self.chat_port if kind == "chat" else self.embedding_port,
        )

    def _stop_process(self, kind: ServerKind) -> None:
        process = self._processes.pop(kind, None)
        if process is None:
            return
        if process.popen.poll() is None:
            process.popen.terminate()
            try:
                process.popen.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.popen.kill()
                try:
                    process.popen.wait(timeout=5)
                except subprocess.TimeoutExpired:  # pragma: no cover
                    logger.error("llama-server %s did not exit", kind)
        try:
            process.log_handle.close()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass

    def _rotate_log(self, path: Path) -> None:
        try:
            if path.exists() and path.stat().st_size > _LOG_LIMIT_BYTES:
                previous = path.with_suffix(".1.log")
                previous.unlink(missing_ok=True)
                path.replace(previous)
        except OSError:
            pass
