"""Corpus inventory response schema."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class CorpusRead(BaseModel):
    """What one project's index holds, with a fingerprint over its paths."""

    project_id: uuid.UUID
    documents: int
    chunks: int
    embedded_chunks: int
    path_count: int
    paths_sha256: str
    paths_truncated: bool
    paths: list[str] = Field(
        default_factory=list,
        description=(
            "Indexed paths, sorted. Truncated at 5000; the hash covers every "
            "path, so a truncated list never hides a corpus change."
        ),
    )
