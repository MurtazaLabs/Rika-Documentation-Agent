"""Resumable model and runtime downloads.

Two sources are supported:

* Hugging Face model files. The real size and SHA-256 are read from the
  repository API, so the catalog does not have to guess them and a changed file
  is detected instead of installed.
* GitHub release archives for the llama.cpp runtime. Size and digest come from
  the catalog, which pins the release and its published checksums.

Downloads write to a ``.part`` file, resume with a range request when the server
supports it, verify the digest, then move the file into place atomically.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Literal

import httpx

from app.model_runtime.catalog import ModelEntry, RuntimePack

logger = logging.getLogger(__name__)

DownloadStatus = Literal[
    "queued", "resolving", "downloading", "verifying", "extracting",
    "completed", "failed", "cancelled",
]

_CHUNK = 1024 * 1024
_HF_API = "https://huggingface.co/api/models/{repo}/tree/main?recursive=true"
_MAX_ARCHIVE_RATIO = 6
_MAX_ARCHIVE_EXTRA_BYTES = 200 * 1024 * 1024


@dataclass(slots=True)
class DownloadState:
    id: str
    kind: Literal["model", "runtime"]
    label: str
    status: DownloadStatus = "queued"
    filename: str | None = None
    destination: str | None = None
    total_bytes: int | None = None
    downloaded_bytes: int = 0
    sha256: str | None = None
    error: str | None = None
    started_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    @property
    def fraction(self) -> float:
        if not self.total_bytes:
            return 0.0
        return min(1.0, self.downloaded_bytes / self.total_bytes)

    @property
    def speed_bps(self) -> float:
        elapsed = max(0.001, time.time() - self.started_at)
        return self.downloaded_bytes / elapsed

    def public(self) -> dict[str, object]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "status": self.status,
            "filename": self.filename,
            "destination": self.destination,
            "total_bytes": self.total_bytes,
            "downloaded_bytes": self.downloaded_bytes,
            "fraction": round(self.fraction, 4),
            "speed_bps": int(self.speed_bps),
            "sha256": self.sha256,
            "error": self.error,
            "started_at": datetime.fromtimestamp(
                self.started_at, tz=timezone.utc
            ).isoformat(),
            "updated_at": datetime.fromtimestamp(
                self.updated_at, tz=timezone.utc
            ).isoformat(),
        }


class DownloadError(RuntimeError):
    """A download could not be resolved, transferred or verified."""


@dataclass(frozen=True, slots=True)
class RemoteFileInfo:
    size_bytes: int
    sha256: str


async def resolve_huggingface_file(
    client: httpx.AsyncClient, repo: str, filename: str
) -> RemoteFileInfo:
    """Read the exact size and LFS digest Hugging Face publishes."""
    url = _HF_API.format(repo=repo)
    try:
        response = await client.get(url, timeout=30.0)
    except httpx.HTTPError as exc:
        raise DownloadError(f"could not reach Hugging Face: {exc.__class__.__name__}") from exc
    if response.status_code == 404:
        raise DownloadError(f"Hugging Face repository not found: {repo}")
    if response.status_code >= 400:
        raise DownloadError(
            f"Hugging Face returned {response.status_code} for {repo}"
        )
    try:
        entries = response.json()
    except ValueError as exc:
        raise DownloadError("Hugging Face returned a non-JSON file listing") from exc
    if isinstance(entries, dict):
        entries = entries.get("siblings") or entries.get("files") or []
    if not isinstance(entries, list):
        raise DownloadError("Hugging Face returned an unexpected file listing")

    for item in entries:
        if not isinstance(item, dict) or item.get("path") != filename:
            continue
        lfs = item.get("lfs") if isinstance(item.get("lfs"), dict) else None
        size = int(lfs.get("size") or item.get("size") or 0) if lfs else int(
            item.get("size") or 0
        )
        digest = str(lfs.get("oid") or "").lower() if lfs else ""
        if size <= 0:
            raise DownloadError(f"Hugging Face reports no size for {filename}")
        if len(digest) != 64:
            raise DownloadError(
                f"Hugging Face publishes no SHA-256 for {filename}; refusing an "
                "unverifiable model file"
            )
        return RemoteFileInfo(size_bytes=size, sha256=digest)
    raise DownloadError(f"{filename} is not present in {repo}")


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_extract(archive: Path, destination: Path, *, expected_size: int) -> None:
    """Extract a runtime ZIP with traversal, symlink and bomb guards."""
    destination.mkdir(parents=True, exist_ok=True)
    max_total = expected_size * _MAX_ARCHIVE_RATIO + _MAX_ARCHIVE_EXTRA_BYTES
    total = 0
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            name = PurePosixPath(info.filename.replace("\\", "/"))
            if name.is_absolute() or ".." in name.parts:
                raise DownloadError(f"archive contains an unsafe path: {info.filename}")
            if info.is_dir():
                continue
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise DownloadError(f"archive contains a symlink: {info.filename}")
            total += info.file_size
            if total > max_total:
                raise DownloadError("runtime archive expands beyond its safe limit")
            target = destination.joinpath(*name.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(info) as source, target.open("wb") as sink:
                shutil.copyfileobj(source, sink, length=_CHUNK)
    if not any(destination.glob("**/llama-server.exe")):
        raise DownloadError("runtime archive did not contain llama-server.exe")


class DownloadManager:
    """Owns in-flight downloads and exposes their progress."""

    def __init__(
        self,
        *,
        models_root: Path,
        downloads_root: Path,
        vendor_root: Path,
        max_download_bytes: int,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.models_root = models_root
        self.downloads_root = downloads_root
        self.vendor_root = vendor_root
        self.max_download_bytes = max_download_bytes
        self._client = client
        self._owns_client = client is None
        self._states: dict[str, DownloadState] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._lock = asyncio.Lock()

    # -- lifecycle ---------------------------------------------------------
    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            # Hugging Face redirects to a CDN, so redirects must be followed.
            self._client = httpx.AsyncClient(
                follow_redirects=True,
                timeout=httpx.Timeout(60.0, read=120.0),
            )
        return self._client

    async def aclose(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None

    # -- state -------------------------------------------------------------
    def state(self, download_id: str) -> DownloadState | None:
        return self._states.get(download_id)

    def states(self) -> list[DownloadState]:
        return sorted(self._states.values(), key=lambda item: item.started_at)

    def _update(self, state: DownloadState, **changes: object) -> None:
        for key, value in changes.items():
            setattr(state, key, value)
        state.updated_at = time.time()

    # -- public API --------------------------------------------------------
    async def start_model(self, entry: ModelEntry) -> DownloadState:
        return await self._start(
            download_id=entry.id,
            kind="model",
            label=entry.name,
            runner=lambda state: self._install_model(entry, state),
        )

    async def start_runtime(self, pack: RuntimePack) -> DownloadState:
        return await self._start(
            download_id=pack.id,
            kind="runtime",
            label=pack.label,
            runner=lambda state: self._install_runtime(pack, state),
        )

    async def _start(
        self,
        *,
        download_id: str,
        kind: Literal["model", "runtime"],
        label: str,
        runner,
    ) -> DownloadState:
        async with self._lock:
            existing = self._tasks.get(download_id)
            state = self._states.get(download_id)
            if existing and not existing.done() and state:
                return state
            state = DownloadState(id=download_id, kind=kind, label=label)
            self._states[download_id] = state
            task = asyncio.create_task(self._run(state, runner), name=f"download:{download_id}")
            self._tasks[download_id] = task
            task.add_done_callback(lambda _: self._tasks.pop(download_id, None))
            return state

    async def _run(self, state: DownloadState, runner) -> None:
        try:
            await runner(state)
        except asyncio.CancelledError:
            self._update(state, status="cancelled", error="Download cancelled")
        except DownloadError as exc:
            logger.warning("download %s failed: %s", state.id, exc)
            self._update(state, status="failed", error=str(exc))
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            logger.exception("download %s crashed", state.id)
            self._update(
                state, status="failed", error=f"{exc.__class__.__name__}: {exc}"
            )

    async def wait(self, download_id: str) -> DownloadState:
        task = self._tasks.get(download_id)
        if task:
            await task
        state = self._states.get(download_id)
        if state is None:
            raise KeyError(download_id)
        return state

    # -- model files -------------------------------------------------------
    async def _install_model(self, entry: ModelEntry, state: DownloadState) -> None:
        target_dir = self.models_root / ("llm" if entry.kind == "chat" else "embeddings")
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / entry.filename

        self._update(state, status="resolving", filename=entry.filename)
        remote = await resolve_huggingface_file(self._http(), entry.repo, entry.filename)
        self._check_limits(remote.size_bytes)
        self._update(
            state,
            status="downloading",
            total_bytes=remote.size_bytes,
            sha256=remote.sha256,
            destination=str(target),
        )

        if target.exists() and target.stat().st_size == remote.size_bytes:
            self._update(state, status="verifying")
            if _sha256_of(target) == remote.sha256:
                self._update(
                    state,
                    status="completed",
                    downloaded_bytes=remote.size_bytes,
                )
                return

        partial = self.downloads_root / f"{entry.id}-{entry.filename}.part"
        await self._download(
            entry.download_url,
            partial,
            expected_size=remote.size_bytes,
            expected_sha256=remote.sha256,
            state=state,
        )
        self._update(state, status="verifying")
        if _sha256_of(partial) != remote.sha256:
            partial.unlink(missing_ok=True)
            raise DownloadError(
                "downloaded file failed SHA-256 verification; it was deleted"
            )
        target.unlink(missing_ok=True)
        partial.replace(target)
        self._update(state, status="completed", destination=str(target))

    # -- runtime packs -----------------------------------------------------
    async def _install_runtime(self, pack: RuntimePack, state: DownloadState) -> None:
        total = sum(asset.size_bytes for asset in pack.assets)
        self._check_limits(total)
        self._update(state, status="downloading", total_bytes=total)

        staging = self.vendor_root / ".staging" / pack.id
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True, exist_ok=True)

        downloaded = 0
        try:
            for asset in pack.assets:
                archive = self.downloads_root / asset.name
                await self._download(
                    str(asset.url),
                    archive,
                    expected_size=asset.size_bytes,
                    expected_sha256=asset.sha256,
                    state=state,
                    base_bytes=downloaded,
                )
                downloaded += asset.size_bytes
                self._update(state, status="extracting")
                _safe_extract(archive, staging, expected_size=asset.size_bytes)
                archive.unlink(missing_ok=True)

            destination = self.vendor_root / "llama" / pack.id
            backup = destination.with_name(f"{destination.name}.old")
            destination.parent.mkdir(parents=True, exist_ok=True)
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
            if destination.exists():
                destination.replace(backup)
            staging.replace(destination)
            shutil.rmtree(backup, ignore_errors=True)
            self._update(
                state,
                status="completed",
                destination=str(destination),
                downloaded_bytes=total,
            )
        finally:
            shutil.rmtree(staging.parent, ignore_errors=True)

    # -- transfer ----------------------------------------------------------
    def _check_limits(self, size_bytes: int) -> None:
        if size_bytes > self.max_download_bytes:
            raise DownloadError(
                f"file is {size_bytes / 1024**3:.1f} GB, above the configured "
                f"{self.max_download_bytes / 1024**3:.0f} GB download limit"
            )
        free = shutil.disk_usage(self.models_root).free
        if free < size_bytes + 1024**3:
            raise DownloadError(
                f"not enough free disk space: need "
                f"{(size_bytes + 1024**3) / 1024**3:.1f} GB, "
                f"have {free / 1024**3:.1f} GB"
            )

    async def _download(
        self,
        url: str,
        destination: Path,
        *,
        expected_size: int,
        expected_sha256: str,
        state: DownloadState,
        base_bytes: int = 0,
    ) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        resume_from = destination.stat().st_size if destination.exists() else 0
        if resume_from > expected_size:
            destination.unlink()
            resume_from = 0

        self._update(
            state,
            status="downloading",
            filename=destination.name,
            total_bytes=state.total_bytes,
            downloaded_bytes=base_bytes + resume_from,
        )

        headers = {"Range": f"bytes={resume_from}-"} if resume_from else {}
        try:
            async with self._http().stream("GET", url, headers=headers) as response:
                if response.status_code == 416:
                    # The partial file is already the whole object.
                    if resume_from == expected_size:
                        return
                    destination.unlink(missing_ok=True)
                    raise DownloadError("server rejected the resume range")
                if response.status_code >= 400:
                    raise DownloadError(
                        f"download returned HTTP {response.status_code}"
                    )
                if resume_from and response.status_code != 206:
                    # The server ignored the range; start the file again.
                    resume_from = 0
                    self._update(state, downloaded_bytes=base_bytes)

                mode = "ab" if resume_from else "wb"
                with destination.open(mode) as sink:
                    async for chunk in response.aiter_bytes(_CHUNK):
                        if not chunk:
                            continue
                        sink.write(chunk)
                        resume_from += len(chunk)
                        self._update(
                            state, downloaded_bytes=base_bytes + resume_from
                        )
        except httpx.HTTPError as exc:
            raise DownloadError(
                f"download interrupted: {exc.__class__.__name__}: {exc}"
            ) from exc

        if resume_from != expected_size:
            raise DownloadError(
                f"download ended at {resume_from} bytes, expected {expected_size}"
            )
        self._update(
            state,
            status="verifying",
            downloaded_bytes=base_bytes + expected_size,
        )
        actual = _sha256_of(destination)
        if actual != expected_sha256:
            destination.unlink(missing_ok=True)
            raise DownloadError(
                "download failed SHA-256 verification; the partial file was deleted"
            )
