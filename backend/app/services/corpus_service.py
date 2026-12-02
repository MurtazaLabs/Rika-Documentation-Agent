"""Corpus inventory: what the index actually holds, and in which shape.

Retrieval numbers only compare if both runs searched the same uploaded
snapshot. The index is an upload, not the working tree, so a run can silently
describe an older commit: a file added after the upload is not searchable at
all. This service reports the inventory a harness records next to its metrics —
document and chunk counts plus a hash over the indexed paths, so a snapshot
comparison notices when the corpus moved underneath it.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Document, DocumentChunk
from app.services.project_service import get_project

# Enough for a large repository while keeping the payload small; the hash still
# covers every path, so a truncated list never hides a change.
MAX_PATHS = 5_000


@dataclass(frozen=True, slots=True)
class CorpusInventory:
    """Counts and a stable fingerprint of one project's index."""

    documents: int
    chunks: int
    embedded_chunks: int
    path_count: int
    paths_sha256: str
    paths: tuple[str, ...]

    @property
    def paths_truncated(self) -> bool:
        return len(self.paths) < self.path_count

    def as_dict(self) -> dict[str, object]:
        return {
            "documents": self.documents,
            "chunks": self.chunks,
            "embedded_chunks": self.embedded_chunks,
            "path_count": self.path_count,
            "paths_sha256": self.paths_sha256,
            "paths_truncated": self.paths_truncated,
        }


def fingerprint(paths: list[str]) -> str:
    """Hash of the sorted indexed paths; order of discovery never matters."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


async def get_inventory(
    session: AsyncSession, project_id: uuid.UUID
) -> CorpusInventory:
    """Read the project's inventory; an unknown project is a 404."""
    await get_project(session, project_id)

    documents = await session.scalar(
        select(func.count(Document.id)).where(Document.project_id == project_id)
    )
    chunk_rows = await session.execute(
        select(
            func.count(DocumentChunk.id),
            func.count(DocumentChunk.embedding),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.project_id == project_id)
    )
    chunks, embedded = chunk_rows.one()
    path_count = await session.scalar(
        select(func.count(func.distinct(Document.original_path))).where(
            Document.project_id == project_id
        )
    )
    paths = list(
        (
            await session.scalars(
                select(Document.original_path)
                .where(Document.project_id == project_id)
                .order_by(Document.original_path)
                .limit(MAX_PATHS)
            )
        ).all()
    )
    return CorpusInventory(
        documents=int(documents or 0),
        chunks=int(chunks or 0),
        embedded_chunks=int(embedded or 0),
        path_count=int(path_count or 0),
        paths_sha256=fingerprint(paths),
        paths=tuple(paths),
    )
