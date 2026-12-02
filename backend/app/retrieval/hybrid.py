"""Hybrid ranking: two ranked lists combined into one.

Two strategies exist. ``rank`` orders a chunk by the best rank either signal
gave it, with the fused score as tie-break; ``rrf`` orders by reciprocal rank
fusion alone:

``score = sum(weight / (k + rank))``

RRF never compares raw scores (a cosine similarity and a ``ts_rank_cd`` value
are not on the same scale). ``rank`` is the default because the keyword list
is dense: many chunks tie on the same handful of matched terms, so RRF
outranked chunks the vector list placed highly (plan section 4.5). Chunks are
deduplicated by id and by normalised text, so a result found by both signals
appears once with both component scores and repeated text is never shown
twice.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from typing import Literal

from app.database.models import DocumentChunk
from app.retrieval.types import ChunkCandidate, RetrievedChunk

RRF_K = 60

FusionStrategy = Literal["rank", "rrf"]

_WHITESPACE = re.compile(r"\s+")


def content_fingerprint(chunk: DocumentChunk) -> tuple[str, str]:
    """Identify a chunk by its document and normalised text.

    Chunk ids only catch a repeated chunk; two chunks of the same document can
    hold the same text (overlapping splits, repeated boilerplate), and showing
    both wastes context and invites duplicate citations.
    """
    text = _WHITESPACE.sub(" ", chunk.content or "").strip().casefold()
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (str(chunk.document_id), digest)


@dataclass(slots=True)
class _Merged:
    candidate: ChunkCandidate
    score: float = 0.0
    vector_score: float | None = None
    keyword_score: float | None = None
    vector_rank: int | None = None
    keyword_rank: int | None = None
    matched_by: list[str] = field(default_factory=list)

    @property
    def best_rank(self) -> int:
        ranks = [
            rank
            for rank in (self.vector_rank, self.keyword_rank)
            if rank is not None
        ]
        return min(ranks) if ranks else 0


def _accumulate(
    vector_hits: list[ChunkCandidate],
    keyword_hits: list[ChunkCandidate],
    *,
    k: int,
    vector_weight: float,
    keyword_weight: float,
) -> dict[uuid.UUID, _Merged]:
    """Merge both lists into one entry per kept chunk.

    A chunk found by both signals accumulates one weighted term per signal; a
    repeated chunk id is counted once per signal, and identical text from a
    different chunk of the same document is dropped.
    """
    merged: dict[uuid.UUID, _Merged] = {}
    seen_content: set[tuple[str, str]] = set()

    for hits, weight, source in (
        (vector_hits, vector_weight, "vector"),
        (keyword_hits, keyword_weight, "keyword"),
    ):
        rank = 0
        for hit in hits:
            entry = merged.get(hit.chunk.id)
            if entry is None:
                fingerprint = content_fingerprint(hit.chunk)
                if fingerprint in seen_content:
                    continue
                seen_content.add(fingerprint)
                entry = _Merged(candidate=hit)
                merged[hit.chunk.id] = entry
            already = entry.vector_rank if source == "vector" else entry.keyword_rank
            if already is not None:
                continue
            rank += 1
            if source == "vector":
                entry.vector_score = hit.vector_score
                entry.vector_rank = rank
            else:
                entry.keyword_score = hit.keyword_score
                entry.keyword_rank = rank
            entry.score += weight / (k + rank)
            entry.matched_by.append(source)

    return merged


def _to_results(
    ordered: list[_Merged], *, limit: int, min_score: float
) -> list[RetrievedChunk]:
    kept = [entry for entry in ordered if entry.score >= min_score]
    return [
        RetrievedChunk(
            chunk=entry.candidate.chunk,
            file_path=entry.candidate.file_path,
            filename=entry.candidate.filename,
            file_type=entry.candidate.file_type,
            rank=rank,
            score=entry.score,
            vector_score=entry.vector_score,
            keyword_score=entry.keyword_score,
            matched_by=tuple(entry.matched_by),
        )
        for rank, entry in enumerate(kept[:limit], start=1)
    ]


def reciprocal_rank_fusion(
    vector_hits: list[ChunkCandidate],
    keyword_hits: list[ChunkCandidate],
    *,
    limit: int,
    k: int = RRF_K,
    vector_weight: float = 1.0,
    keyword_weight: float = 1.0,
    min_score: float = 0.0,
) -> list[RetrievedChunk]:
    """Order by fused score, then by best single-signal rank."""
    merged = _accumulate(
        vector_hits,
        keyword_hits,
        k=k,
        vector_weight=vector_weight,
        keyword_weight=keyword_weight,
    )
    ordered = sorted(
        merged.values(),
        key=lambda entry: (
            -entry.score,
            entry.best_rank,
            entry.candidate.chunk.chunk_index,
            str(entry.candidate.chunk.id),
        ),
    )
    return _to_results(ordered, limit=limit, min_score=min_score)


def best_signal_fusion(
    vector_hits: list[ChunkCandidate],
    keyword_hits: list[ChunkCandidate],
    *,
    limit: int,
    k: int = RRF_K,
    vector_weight: float = 1.0,
    keyword_weight: float = 1.0,
    min_score: float = 0.0,
) -> list[RetrievedChunk]:
    """Order by best single-signal rank, with the fused score as tie-break.

    A chunk the vector list placed 4th stays ahead of keyword-only chunks that
    merely tie on matched terms, while a chunk both signals like (rank 1 and
    rank 1) still wins the tie-break on its fused score.
    """
    merged = _accumulate(
        vector_hits,
        keyword_hits,
        k=k,
        vector_weight=vector_weight,
        keyword_weight=keyword_weight,
    )
    ordered = sorted(
        merged.values(),
        key=lambda entry: (
            entry.best_rank,
            -entry.score,
            entry.candidate.chunk.chunk_index,
            str(entry.candidate.chunk.id),
        ),
    )
    return _to_results(ordered, limit=limit, min_score=min_score)


def fuse(
    vector_hits: list[ChunkCandidate],
    keyword_hits: list[ChunkCandidate],
    *,
    strategy: FusionStrategy = "rank",
    limit: int,
    k: int = RRF_K,
    vector_weight: float = 1.0,
    keyword_weight: float = 1.0,
    min_score: float = 0.0,
) -> list[RetrievedChunk]:
    """Combine both signals with the configured strategy."""
    combine = best_signal_fusion if strategy == "rank" else reciprocal_rank_fusion
    return combine(
        vector_hits,
        keyword_hits,
        limit=limit,
        k=k,
        vector_weight=vector_weight,
        keyword_weight=keyword_weight,
        min_score=min_score,
    )


def rank_hits(
    hits: list[ChunkCandidate],
    *,
    source: str,
    limit: int,
    min_score: float = 0.0,
) -> list[RetrievedChunk]:
    """Rank one signal's hits without fusion (used by ``mode=vector|keyword``)."""
    seen: set[uuid.UUID] = set()
    seen_content: set[tuple[str, str]] = set()
    results: list[RetrievedChunk] = []
    for hit in hits:
        if hit.chunk.id in seen:
            continue
        seen.add(hit.chunk.id)
        fingerprint = content_fingerprint(hit.chunk)
        if fingerprint in seen_content:
            continue
        seen_content.add(fingerprint)
        if float(
            (hit.vector_score if source == "vector" else hit.keyword_score) or 0.0
        ) < min_score:
            continue
        score = (
            hit.vector_score
            if source == "vector"
            else hit.keyword_score
        )
        results.append(
            RetrievedChunk(
                chunk=hit.chunk,
                file_path=hit.file_path,
                filename=hit.filename,
                file_type=hit.file_type,
                rank=len(results) + 1,
                score=float(score or 0.0),
                vector_score=hit.vector_score,
                keyword_score=hit.keyword_score,
                matched_by=(source,),
            )
        )
        if len(results) >= limit:
            break
    return results
