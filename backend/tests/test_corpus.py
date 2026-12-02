"""Corpus inventory: counts, path fingerprint and project scoping."""

from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.database.models import Document, DocumentChunk
from app.services.corpus_service import fingerprint


def test_fingerprint_ignores_order_and_separates_content() -> None:
    assert fingerprint(["a.md", "b.py"]) == fingerprint(["b.py", "a.md"])
    assert fingerprint(["a.md"]) != fingerprint(["a.md", "b.py"])


async def test_inventory_counts_documents_chunks_and_paths(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    settings = Settings()
    async with session_factory() as session:
        project = (
            await client.post(
                "/api/v1/projects", json={"name": "corpus project", "description": ""}
            )
        ).json()
        document = Document(
            project_id=uuid.UUID(project["id"]),
            filename="notes.md",
            original_path="docs/notes.md",
            stored_path="storage/docs/notes.md",
            file_type="markdown",
            size=10,
            content_hash="a" * 64,
            status="indexed",
        )
        other = Document(
            project_id=uuid.UUID(project["id"]),
            filename="main.py",
            original_path="src/main.py",
            stored_path="storage/src/main.py",
            file_type="code",
            size=10,
            content_hash="b" * 64,
            status="indexed",
        )
        session.add_all([document, other])
        await session.flush()
        session.add_all(
            [
                DocumentChunk(
                    project_id=uuid.UUID(project["id"]),
                    document_id=document.id,
                    chunk_index=0,
                    content="notes",
                ),
                DocumentChunk(
                    project_id=uuid.UUID(project["id"]),
                    document_id=document.id,
                    chunk_index=1,
                    content="more notes",
                ),
                DocumentChunk(
                    project_id=uuid.UUID(project["id"]),
                    document_id=other.id,
                    chunk_index=0,
                    content="print('hi')",
                ),
            ]
        )
        await session.commit()

    response = await client.get(f"/api/v1/projects/{project['id']}/corpus")
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["documents"] == 2
    assert body["chunks"] == 3
    assert body["embedded_chunks"] == 0
    assert body["path_count"] == 2
    assert body["paths"] == ["docs/notes.md", "src/main.py"]
    assert body["paths_sha256"] == fingerprint(["docs/notes.md", "src/main.py"])
    assert body["paths_truncated"] is False


async def test_inventory_is_scoped_and_404s_for_unknown_projects(
    client: AsyncClient,
) -> None:
    missing = await client.get(f"/api/v1/projects/{uuid.uuid4()}/corpus")
    assert missing.status_code == 404
