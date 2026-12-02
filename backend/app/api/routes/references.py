"""Document reference resolution endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.reference import (
    ReferenceDocument,
    ReferenceHopModel,
    ReferenceRequest,
    ReferenceResponse,
)
from app.database.session import get_session
from app.retrieval.references import DocumentRef
from app.services import reference_service

router = APIRouter(tags=["references"])


@router.post(
    "/projects/{project_id}/references/resolve",
    response_model=ReferenceResponse,
    summary="Resolve a document reference inside one project",
    description=(
        "Deterministic resolution by document id, exact path, exact "
        "filename, normalised title or alias, and heading inside a document. "
        "Ambiguous references return their candidates instead of a guess, and "
        "explicit Markdown links can be followed with a hop limit and cycle "
        "detection. Resolution never leaves the project."
    ),
)
async def resolve_reference(
    project_id: uuid.UUID,
    payload: ReferenceRequest,
    session: AsyncSession = Depends(get_session),
) -> ReferenceResponse:
    outcome = await reference_service.resolve_reference(
        session,
        project_id,
        payload.reference,
        max_hops=payload.max_hops,
    )
    return ReferenceResponse(
        reference=outcome.reference,
        state=outcome.state,
        matched_by=outcome.matched_by,
        heading=outcome.heading,
        document=_to_document(outcome.document),
        candidates=[_to_document(item) for item in outcome.candidates if item],
        hops=[
            ReferenceHopModel(
                reference=hop.reference,
                state=hop.state,
                matched_by=hop.matched_by,
                file_path=hop.file_path,
                heading=hop.heading,
            )
            for hop in outcome.hops
        ],
        stopped=outcome.stopped,
    )


def _to_document(document: DocumentRef | None) -> ReferenceDocument | None:
    if document is None:
        return None
    return ReferenceDocument(
        id=str(document.id),
        file_path=document.file_path,
        filename=document.filename,
        title=document.title,
    )
