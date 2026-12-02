"""Curated model and runtime catalog.

The catalog is data, not code: it ships as JSON beside this module so a new
model can be added without a release of the application logic. Every entry is
pinned to a repository and file name; the downloader resolves the real size and
SHA-256 from Hugging Face before writing anything to disk.

Embedding entries declare the vector width they produce. The database column is
fixed at migration time, so switching to a different width requires re-embedding
the whole corpus; :class:`~app.model_runtime.manager.ModelRuntimeManager`
refuses the switch instead of silently mixing vector spaces.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

ModelKind = Literal["chat", "embedding"]
RuntimeBackend = Literal["cpu", "vulkan", "cuda"]


class RuntimeAsset(BaseModel):
    """One downloadable archive that makes up a runtime pack."""

    name: str
    url: HttpUrl
    size_bytes: int = Field(gt=0)
    sha256: str

    @field_validator("sha256")
    @classmethod
    def _check_sha256(cls, value: str) -> str:
        digest = value.strip().lower()
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError("runtime sha256 must be 64 hexadecimal characters")
        return digest


class RuntimePack(BaseModel):
    """A llama.cpp build for one acceleration backend."""

    id: str
    backend: RuntimeBackend
    label: str
    description: str
    bundled: bool = False
    assets: list[RuntimeAsset] = Field(default_factory=list)

    @field_validator("assets")
    @classmethod
    def _check_assets(cls, value: list[RuntimeAsset]) -> list[RuntimeAsset]:
        if not value:
            raise ValueError("a runtime pack needs at least one archive")
        return value


class ModelEntry(BaseModel):
    """One GGUF file the Models page can install."""

    id: str
    name: str
    kind: ModelKind
    family: str
    parameters_b: float = Field(gt=0)
    quantization: str
    source: Literal["huggingface"] = "huggingface"
    repo: str
    filename: str
    size_bytes: int = Field(gt=0)
    context_length: int = Field(gt=0)
    license: str
    license_url: HttpUrl
    description: str
    min_ram_gb: float = Field(gt=0)
    recommended_vram_gb: float = Field(gt=0)
    tags: list[str] = Field(default_factory=list)
    recommended: bool = False
    # Embedding-only fields.
    embedding_dimension: int | None = None
    pooling: Literal["mean", "last", "cls"] | None = None

    @model_validator(mode="after")
    def _check_embedding_fields(self) -> "ModelEntry":
        if self.kind == "embedding":
            if not self.embedding_dimension:
                raise ValueError("embedding entries must declare embedding_dimension")
            if not self.pooling:
                raise ValueError("embedding entries must declare pooling")
        return self

    @property
    def download_url(self) -> str:
        return f"https://huggingface.co/{self.repo}/resolve/main/{self.filename}"

    @property
    def size_gb(self) -> float:
        return self.size_bytes / (1024**3)


class Catalog(BaseModel):
    """Validated contents of ``catalog.json``."""

    schema_version: int = 1
    runtime_release: str
    updated: str
    notes: str | None = None
    runtimes: list[RuntimePack]
    models: list[ModelEntry]

    @model_validator(mode="after")
    def _check_unique_ids(self) -> "Catalog":
        runtime_ids = [runtime.id for runtime in self.runtimes]
        model_ids = [model.id for model in self.models]
        if len(runtime_ids) != len(set(runtime_ids)):
            raise ValueError("runtime ids must be unique")
        if len(model_ids) != len(set(model_ids)):
            raise ValueError("model ids must be unique")
        if not any(model.kind == "chat" for model in self.models):
            raise ValueError("catalog must offer at least one chat model")
        if not any(model.kind == "embedding" for model in self.models):
            raise ValueError("catalog must offer at least one embedding model")
        return self

    def runtime(self, runtime_id: str) -> RuntimePack:
        for runtime in self.runtimes:
            if runtime.id == runtime_id:
                return runtime
        raise KeyError(runtime_id)

    def model(self, model_id: str) -> ModelEntry:
        for entry in self.models:
            if entry.id == model_id:
                return entry
        raise KeyError(model_id)

    def models_of_kind(self, kind: ModelKind) -> list[ModelEntry]:
        return [entry for entry in self.models if entry.kind == kind]


def load_catalog(path: Path) -> Catalog:
    """Read and validate the catalog, raising a message that names the file."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"model catalog not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"model catalog is not valid JSON: {path}: {exc}") from exc
    try:
        return Catalog.model_validate(payload)
    except Exception as exc:  # pydantic's message already names the field
        raise ValueError(f"model catalog is invalid: {path}: {exc}") from exc
