"""Reference resolution tests: pure rules, the endpoint, and link chains."""

from __future__ import annotations

import hashlib
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database.models import Document, DocumentChunk
from app.retrieval.references import (
    DocumentRef,
    join_reference,
    markdown_links,
    normalise,
    resolve,
)

PROJECT_ID = uuid.uuid4()

DOCS = [
    DocumentRef(id="a", file_path="backend/app/retrieval/hybrid.py", filename="hybrid.py"),
    DocumentRef(id="b", file_path="docs/setup-guide.md", filename="setup-guide.md"),
    DocumentRef(id="c", file_path="docs/deep/setup-guide.md", filename="setup-guide.md"),
    DocumentRef(
        id="d",
        file_path="docs/plan.md",
        filename="plan.md",
        title="Rika — Project Plan",
    ),
]


def test_normalise_folds_case_separators_and_extensions() -> None:
    assert normalise("The Setup-Guide.md") == "the setup guide"
    assert normalise("docs/setup_guide.md") == "docs setup guide"
    assert normalise("Rika — Project Plan") == "rika project plan"
    assert normalise("Voice Pipeline.md", keep_extension=True) == "voice pipeline.md"
    # A directory really can be called "a": articles are only dropped from
    # titles and references, never from paths.
    assert normalise("a/README.md") == "a readme"


def test_resolve_by_path_filename_and_alias() -> None:
    by_path = resolve("backend/app/retrieval/hybrid.py", DOCS)
    assert by_path.state == "resolved"
    assert by_path.document is not None and by_path.document.id == "a"

    by_alias = resolve("hybrid", DOCS)
    assert by_alias.state == "resolved"
    assert by_alias.document is not None and by_alias.document.id == "a"

    by_title = resolve("rika project plan", DOCS)
    assert by_title.state == "resolved"
    assert by_title.document is not None and by_title.document.id == "d"
    assert by_title.matched_by == "title"


def test_duplicate_filenames_are_ambiguous_not_guessed() -> None:
    resolution = resolve("setup-guide.md", DOCS)

    assert resolution.state == "ambiguous"
    assert resolution.document is None
    assert {candidate.id for candidate in resolution.candidates} == {"b", "c"}


def test_path_suffix_disambiguates_duplicates() -> None:
    resolution = resolve("deep/setup-guide.md", DOCS)

    assert resolution.state == "resolved"
    assert resolution.document is not None and resolution.document.id == "c"


def test_unknown_reference_is_unresolved() -> None:
    assert resolve("the invoicing specification", DOCS).state == "unresolved"


def test_document_id_wins_over_everything_else() -> None:
    resolution = resolve("a", DOCS)
    assert resolution.state == "unresolved"  # "a" is not a UUID

    real_id = uuid.uuid4()
    docs = [DocumentRef(id=real_id, file_path="x/y.md", filename="y.md")]
    by_id = resolve(str(real_id), docs)
    assert by_id.state == "resolved"
    assert by_id.matched_by == "id"


def test_markdown_links_are_relative_and_ignored_when_external() -> None:
    content = "See [the guide](./guide.md) and [web](https://example.com)."
    assert markdown_links(content) == ["./guide.md"]
    assert join_reference("docs/setup/README.md", "../guide.md") == "docs/guide.md"
    assert join_reference("README.md", "docs/guide.md") == "docs/guide.md"


async def create_project(client: AsyncClient, name: str = "References") -> str:
    response = await client.post("/api/v1/projects", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def add_document(
    session_factory: async_sessionmaker[AsyncSession],
    project_id: str,
    path: str,
    *chunks: str,
) -> str:
    digest = hashlib.sha256(f"{project_id}:{path}".encode()).hexdigest()
    async with session_factory() as session:
        document = Document(
            project_id=uuid.UUID(project_id),
            original_path=path,
            stored_path=f"{project_id}/{digest}",
            filename=path.rsplit("/", 1)[-1],
            file_type="markdown",
            content_hash=digest,
            size=10,
            status="indexed",
        )
        session.add(document)
        await session.flush()
        for index, content in enumerate(chunks):
            session.add(
                DocumentChunk(
                    project_id=uuid.UUID(project_id),
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                    content_type="document",
                    metadata_={},
                )
            )
        await session.commit()
        return str(document.id)


async def resolve_reference(client: AsyncClient, project_id: str, reference: str, **extra):
    return await client.post(
        f"/api/v1/projects/{project_id}/references/resolve",
        json={"reference": reference, **extra},
    )


async def test_endpoint_resolves_by_title_and_heading(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    project_id = await create_project(client)
    await add_document(
        session_factory,
        project_id,
        "docs/guide.md",
        "# Setup Guide\n\nHow to install.",
        "## Rollback\n\nHow to undo it.",
    )

    by_title = await resolve_reference(client, project_id, "setup guide")
    assert by_title.status_code == 200, by_title.text
    assert by_title.json()["state"] == "resolved"
    assert by_title.json()["document"]["file_path"] == "docs/guide.md"
    assert by_title.json()["matched_by"] in {"title", "alias", "filename"}

    by_heading = await resolve_reference(
        client, project_id, "docs/guide.md#Rollback"
    )
    assert by_heading.status_code == 200, by_heading.text
    body = by_heading.json()
    assert body["state"] == "resolved"
    assert body["matched_by"] == "heading"
    assert body["heading"] == "Rollback"

    missing_heading = await resolve_reference(
        client, project_id, "docs/guide.md#Nonexistent"
    )
    assert missing_heading.json()["state"] == "unresolved"


async def test_endpoint_reports_ambiguity_and_unresolved(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    project_id = await create_project(client)
    await add_document(session_factory, project_id, "a/README.md", "# A")
    await add_document(session_factory, project_id, "b/README.md", "# B")

    ambiguous = await resolve_reference(client, project_id, "README.md")
    body = ambiguous.json()
    assert body["state"] == "ambiguous"
    assert body["document"] is None
    assert len(body["candidates"]) == 2

    unresolved = await resolve_reference(client, project_id, "the billing runbook")
    assert unresolved.json()["state"] == "unresolved"


async def test_reference_cannot_resolve_into_another_project(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    mine = await create_project(client, "Mine")
    other = await create_project(client, "Other")
    await add_document(session_factory, other, "secret/notes.md", "# Secret")

    response = await resolve_reference(client, mine, "secret/notes.md")

    assert response.status_code == 200
    assert response.json()["state"] == "unresolved"


async def test_unknown_project_is_not_found(client: AsyncClient) -> None:
    response = await resolve_reference(client, str(uuid.uuid4()), "README.md")
    assert response.status_code == 404


async def test_link_cycle_is_detected(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    project_id = await create_project(client)
    await add_document(
        session_factory,
        project_id,
        "docs/a.md",
        "# A\n\nSee [B](./b.md).",
    )
    await add_document(
        session_factory,
        project_id,
        "docs/b.md",
        "# B\n\nBack to [A](./a.md).",
    )

    response = await resolve_reference(
        client, project_id, "docs/a.md", max_hops=3
    )

    body = response.json()
    assert body["state"] == "resolved"
    assert body["stopped"] == "cycle"
    # The closing edge back to a.md is reported, then the chain stops.
    assert [hop["file_path"] for hop in body["hops"]] == [
        "docs/a.md",
        "docs/b.md",
        "docs/a.md",
    ]


async def test_hop_limit_stops_a_chain(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    project_id = await create_project(client)
    await add_document(session_factory, project_id, "docs/a.md", "# A\n\nSee [B](./b.md).")
    await add_document(session_factory, project_id, "docs/b.md", "# B\n\nSee [C](./c.md).")
    await add_document(session_factory, project_id, "docs/c.md", "# C")

    response = await resolve_reference(client, project_id, "docs/a.md", max_hops=2)
    body = response.json()

    assert body["stopped"] == "max_hops"
    assert len(body["hops"]) == 2


@pytest.mark.parametrize("payload", [{}, {"reference": "   "}, {"reference": "x", "max_hops": 9}])
async def test_request_is_validated(client: AsyncClient, payload: dict) -> None:
    project_id = await create_project(client)
    response = await client.post(
        f"/api/v1/projects/{project_id}/references/resolve", json=payload
    )
    assert response.status_code == 422


async def test_ambiguous_markdown_link_is_reported_not_followed(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    project_id = await create_project(client)
    await add_document(session_factory, project_id, "a/README.md", "# A")
    await add_document(session_factory, project_id, "b/README.md", "# B")
    await add_document(
        session_factory,
        project_id,
        "index.md",
        "# Index\n\nSee [readme](README.md).",
    )

    response = await resolve_reference(client, project_id, "index.md", max_hops=2)

    body = response.json()
    assert body["state"] == "resolved"
    assert body["document"]["file_path"] == "index.md"
    # The link matches two documents, so the chain stops and says why.
    assert body["stopped"] == "ambiguous"
    assert [hop["state"] for hop in body["hops"]] == ["resolved", "ambiguous"]
    assert body["hops"][1]["file_path"] is None
