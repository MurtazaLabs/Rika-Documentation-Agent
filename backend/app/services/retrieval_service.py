"""Orchestration for project-scoped hybrid retrieval.

This is the only place that calls the embedding server for a query. The
service enforces the project boundary before embedding anything, keeps the
candidate depth larger than the requested result count, and leaves reranking
out of the baseline.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database.models import DocumentChunk
from app.core.constants import EMBEDDING_VECTOR_DIMENSION
from app.core.exceptions import ConfigurationError, ModelServerError
from app.llm.llama_client import ModelServerClient
from app.retrieval.coverage import CoverageResult, retrieve_with_coverage
from app.retrieval.hybrid import fuse, rank_hits
from app.retrieval.keyword_search import keyword_search
from app.retrieval.rerank import rerank
from app.retrieval.symbol_boost import boost_symbol_hits, symbol_mentions
from app.retrieval.types import RetrievedChunk, SearchFilters
from app.retrieval.vector_search import vector_search
from app.services.project_service import get_project

VALID_MODES = frozenset({"hybrid", "vector", "keyword"})
# The pool is what boosting and any later reranking can reach, not what the
# caller sees. Measured on the Rika corpus, expected evidence that a question
# does name sits at fused ranks 54-94, so a pool of four times a small result
# limit (32-40 chunks for a chat request) could never contain it. The floor is
# the depth the evaluation already uses, so search behaves the same for a
# 10-result request as for the 50-result diagnostic.
MIN_CANDIDATES = 100
MAX_CANDIDATES = 200
MAX_SYMBOLS = 5_000


async def search_project(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    query: str,
    mode: str,
    limit: int,
    filters: SearchFilters,
    embedding_client: ModelServerClient,
    settings: Settings,
) -> list[RetrievedChunk]:
    """Run vector and/or keyword search and return the best unique chunks."""
    # Resolve the project first: an unknown or foreign id must be a 404, and
    # it must not reach the embedding server.
    await get_project(session, project_id)

    text = query.strip()
    if not text:
        raise ValueError("query must not be empty")
    if mode not in VALID_MODES:
        raise ValueError(f"unsupported retrieval mode: {mode}")

    candidate_limit = min(max(limit * 4, MIN_CANDIDATES), MAX_CANDIDATES)
    vector_hits = []
    keyword_hits = []

    if mode in {"vector", "hybrid"}:
        query_vector = await _embed_query(embedding_client, text, settings)
        vector_hits = await vector_search(
            session,
            project_id,
            query_vector,
            filters,
            limit=candidate_limit,
            embedding_model=settings.embedding_model_name,
        )

    if mode in {"keyword", "hybrid"}:
        keyword_hits = await keyword_search(
            session,
            project_id,
            text,
            filters,
            limit=candidate_limit,
        )

    if mode == "vector":
        return rank_hits(
            vector_hits,
            source="vector",
            limit=limit,
            min_score=settings.retrieval_min_score,
        )
    if mode == "keyword":
        return rank_hits(
            keyword_hits,
            source="keyword",
            limit=limit,
            min_score=settings.retrieval_min_score,
        )
    fused = fuse(
        vector_hits,
        keyword_hits,
        strategy=settings.retrieval_fusion,
        limit=candidate_limit,
        vector_weight=settings.retrieval_vector_weight,
        keyword_weight=settings.retrieval_keyword_weight,
        min_score=settings.retrieval_min_score,
    )
    if settings.retrieval_symbol_boost or settings.retrieval_rerank:
        mentioned = symbol_mentions(
            text, await _project_symbols(session, project_id)
        )
        if settings.retrieval_symbol_boost:
            fused = boost_symbol_hits(fused, mentioned)
        if settings.retrieval_rerank:
            fused = rerank(fused, query=text, mentions=mentioned)
    return fused[:limit]


async def _project_symbols(
    session: AsyncSession, project_id: uuid.UUID
) -> list[str]:
    """Distinct symbol names indexed for this project, for query matching."""
    rows = await session.scalars(
        select(DocumentChunk.symbol_name)
        .where(
            DocumentChunk.project_id == project_id,
            DocumentChunk.symbol_name.is_not(None),
        )
        .distinct()
        .limit(MAX_SYMBOLS)
    )
    return [name for name in rows if name]


async def search_project_with_coverage(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    query: str,
    mode: str,
    limit: int,
    filters: SearchFilters,
    embedding_client: ModelServerClient,
    settings: Settings,
) -> CoverageResult:
    """Single pass, then budgeted follow-ups for uncovered parts of the query.

    Reuses :func:`search_project` for every request, so modes, filters, project
    isolation and fusion behave exactly as they do on the single-pass path.
    """

    async def search(text: str, cap: int) -> list[RetrievedChunk]:
        return await search_project(
            session,
            project_id,
            query=text,
            mode=mode,
            limit=cap,
            filters=filters,
            embedding_client=embedding_client,
            settings=settings,
        )

    return await retrieve_with_coverage(
        search,
        query,
        limit=limit,
        max_rounds=settings.chat_coverage_max_rounds,
        max_followups=settings.chat_coverage_max_followups,
        max_chunks=settings.chat_coverage_max_chunks,
        max_documents=settings.chat_coverage_max_documents,
        deadline_ms=settings.chat_coverage_deadline_ms,
    )


async def _embed_query(
    client: ModelServerClient, query: str, settings: Settings
) -> list[float]:
    """Embed the query and refuse a vector wider than the stored column."""
    expected = EMBEDDING_VECTOR_DIMENSION
    if (
        settings.embedding_dimension is not None
        and settings.embedding_dimension != expected
    ):
        raise ConfigurationError(
            f"EMBEDDING_DIMENSION is {settings.embedding_dimension}, but "
            f"document_chunks.embedding is {expected} wide; correct .env and "
            "reindex before searching"
        )

    vectors = await client.embed([query])
    if len(vectors) != 1 or not vectors[0]:
        raise ModelServerError(
            "Embedding server did not return one query vector"
        )

    vector = vectors[0]
    if len(vector) != expected:
        raise ModelServerError(
            "Embedding server returned a "
            f"{len(vector)}-dimension query vector; document_chunks.embedding "
            f"is {expected} wide. Refusing to compare incompatible vectors."
        )
    return vector
