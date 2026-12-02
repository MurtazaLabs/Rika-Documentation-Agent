"""Corpus inventory endpoint, used by the evaluation harness."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.corpus import CorpusRead
from app.database.session import get_session
from app.services import corpus_service

router = APIRouter(tags=["corpus"])


@router.get(
    "/projects/{project_id}/corpus",
    response_model=CorpusRead,
    summary="Inventory of a project's index",
    description=(
        "Document and chunk counts plus a hash over the indexed paths. An "
        "evaluation records this so two runs cannot be compared across "
        "different uploaded snapshots."
    ),
)
async def read_corpus(
    project_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> CorpusRead:
    inventory = await corpus_service.get_inventory(session, project_id)
    return CorpusRead(
        project_id=project_id,
        paths=list(inventory.paths),
        **inventory.as_dict(),
    )
