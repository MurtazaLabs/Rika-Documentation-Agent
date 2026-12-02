"""Resolve document references inside one project.

The rules live in :mod:`app.retrieval.references`; this service supplies the
project's documents (and their derived titles), scopes everything to the
project in the path, and follows explicit Markdown links between documents
with a hop limit and cycle detection.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Document, DocumentChunk
from app.retrieval.references import (
    DocumentRef,
    Resolution,
    heading_of,
    join_reference,
    markdown_links,
    resolve,
    resolve_heading,
)
from app.services.project_service import get_project

MAX_DOCUMENTS = 5_000
MAX_HOPS = 3
# Enough of a document to find the links it carries; a document that links
# from chunk 200 is a corpus problem, not a reason to scan 2 MB per request.
MAX_LINK_CHUNKS = 40


@dataclass(frozen=True, slots=True)
class ReferenceHop:
    reference: str
    state: str
    matched_by: str | None
    file_path: str | None
    heading: str | None = None


@dataclass(slots=True)
class ReferenceOutcome:
    reference: str
    state: str
    matched_by: str | None
    document: DocumentRef | None
    candidates: tuple[DocumentRef, ...]
    heading: str | None
    hops: list[ReferenceHop] = field(default_factory=list)
    stopped: str = "complete"


async def resolve_reference(
    session: AsyncSession,
    project_id: uuid.UUID,
    reference: str,
    *,
    max_hops: int = 1,
) -> ReferenceOutcome:
    """Resolve a reference, optionally following links for up to ``max_hops``."""
    # An unknown or foreign project is a 404, never an empty search.
    await get_project(session, project_id)

    documents = list(
        await session.scalars(
            select(Document)
            .where(Document.project_id == project_id)
            .order_by(Document.original_path)
            .limit(MAX_DOCUMENTS)
        )
    )
    titles = await _first_headings(session, project_id)
    refs = [
        DocumentRef(
            id=document.id,
            file_path=document.original_path,
            filename=document.filename,
            title=titles.get(document.id),
        )
        for document in documents
    ]

    first = resolve(reference, refs)
    state = first.state
    matched_by = first.matched_by
    document = first.document
    heading = first.heading

    if state == "resolved" and document is not None and heading:
        contents = await _chunk_contents(session, document.id, limit=None)
        resolved_heading = resolve_heading(document, heading, contents)
        state = resolved_heading.state
        matched_by = "heading"
        heading = resolved_heading.heading

    hops = [
        ReferenceHop(
            reference=first.reference,
            state=state,
            matched_by=matched_by,
            file_path=document.file_path if document else None,
            heading=heading,
        )
    ]
    stopped = "complete"

    if state == "resolved" and document is not None:
        visited = {str(document.id)}
        current = document
        hops_taken = 1
        while hops_taken < max(1, min(max_hops, MAX_HOPS)):
            link = await _first_link(session, current, refs)
            if link is None:
                break
            target, followed = link
            hops.append(
                ReferenceHop(
                    reference=target,
                    state=followed.state,
                    matched_by=followed.matched_by,
                    file_path=(
                        followed.document.file_path if followed.document else None
                    ),
                )
            )
            if followed.state != "resolved" or followed.document is None:
                # A link that the project cannot pin down is reported, never
                # followed: choosing one of several candidates would silently
                # walk into the wrong document.
                stopped = followed.state
                break
            if str(followed.document.id) in visited:
                stopped = "cycle"
                break
            visited.add(str(followed.document.id))
            current = followed.document
            hops_taken += 1
        if hops_taken >= max(1, min(max_hops, MAX_HOPS)):
            stopped = stopped if stopped == "cycle" else "max_hops"

    return ReferenceOutcome(
        reference=reference,
        state=state,
        matched_by=matched_by,
        document=document if state == "resolved" else None,
        candidates=first.candidates,
        heading=heading,
        hops=hops,
        stopped=stopped,
    )


async def _first_headings(
    session: AsyncSession, project_id: uuid.UUID
) -> dict[uuid.UUID, str]:
    """First heading of each document, taken from its first chunk."""
    rows = await session.execute(
        select(DocumentChunk.document_id, DocumentChunk.content).where(
            DocumentChunk.project_id == project_id,
            DocumentChunk.chunk_index == 0,
        )
    )
    titles: dict[uuid.UUID, str] = {}
    for document_id, content in rows:
        title = heading_of(content or "")
        if title:
            titles[document_id] = title
    return titles


async def _chunk_contents(
    session: AsyncSession, document_id: uuid.UUID, *, limit: int | None
) -> list[str]:
    statement = (
        select(DocumentChunk.content)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    )
    if limit is not None:
        statement = statement.limit(limit)
    return [content for content in await session.scalars(statement) if content]


async def _first_link(
    session: AsyncSession, document: DocumentRef, refs: list[DocumentRef]
) -> tuple[str, Resolution] | None:
    """First relative Markdown link the project can resolve or calls ambiguous.

    The link is resolved once against the whole project, not against a single
    document: a bare ``README.md`` that several documents share must surface as
    ambiguity instead of matching whichever document happened to be first.
    Links that resolve to nothing are skipped; a link that resolves to a
    specific document or to several is returned so the caller can report it.
    """
    contents = await _chunk_contents(session, document.id, limit=MAX_LINK_CHUNKS)
    for content in contents:
        for target in markdown_links(content):
            joined = join_reference(document.file_path, target)
            resolution = resolve(joined, refs)
            if resolution.state in {"resolved", "ambiguous"}:
                return joined, resolution
    return None
