"""Bounded coverage pass around single-pass retrieval.

The chat path retrieves once, so a compound question ("the voice pipeline and
the event system") is answered from whatever one query happened to return.
This module adds a bounded second look: split the question into the topics a
complete answer must cover, check the retrieved text against them, and issue
a few targeted follow-up queries for the gaps.

Every extra request is budgeted — rounds, follow-ups, total chunks, distinct
documents and wall clock — and a failed follow-up returns the single-pass
result instead of failing the caller. The orchestrator only calls the search
function it is given, so it reuses ``retrieval_service.search_project``
rather than reimplementing retrieval.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from time import perf_counter
from typing import Awaitable, Callable

from app.retrieval.hybrid import content_fingerprint
from app.retrieval.keyword_search import STOPWORDS
from app.retrieval.types import RetrievedChunk

SearchFn = Callable[[str, int], Awaitable[list[RetrievedChunk]]]

# A clause separator marks a second topic: "X and Y", "X or Y", "X with Y".
# Dots are deliberately not separators — they appear inside identifiers.
_CLAUSE = re.compile(r"[;?]|\s+(?:and|or|but|with|versus|vs)\s+|,\s*", re.IGNORECASE)
_WORD = re.compile(r"[0-9A-Za-z]+")

MIN_CLAUSE_TERMS = 2
# A clause counts as covered when most of its terms appear somewhere in the
# retrieved text; requiring every term would flag prose synonyms as gaps.
COVERED_FRACTION = 0.6
MAX_FOLLOWUP_QUERY_CHARS = 300


@dataclass(frozen=True, slots=True)
class Requirement:
    """One topic a complete answer has to cover."""

    text: str
    terms: tuple[str, ...]


@dataclass(slots=True)
class CoverageTrace:
    """What the coverage pass attempted, for logs and the API response."""

    rounds: int = 1
    gaps: tuple[str, ...] = ()
    followups: tuple[str, ...] = ()
    added_chunks: int = 0
    elapsed_ms: float = 0.0
    stopped: str = "complete"
    error: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "rounds": self.rounds,
            "gaps": list(self.gaps),
            "followups": list(self.followups),
            "added_chunks": self.added_chunks,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "stopped": self.stopped,
            "error": self.error,
        }


@dataclass(slots=True)
class CoverageResult:
    chunks: list[RetrievedChunk]
    trace: CoverageTrace


def question_requirements(question: str) -> list[Requirement]:
    """Split a question into the topics it asks about.

    A single-clause question has one topic and returns no requirements: there
    is nothing for a coverage pass to miss, so it must not spend a second
    retrieval call on it.
    """
    seen: set[tuple[str, ...]] = set()
    requirements: list[Requirement] = []
    for clause in _CLAUSE.split(question):
        text = " ".join(clause.split())
        terms = tuple(_terms(text))
        if len(terms) < MIN_CLAUSE_TERMS or terms in seen:
            continue
        seen.add(terms)
        requirements.append(Requirement(text=text, terms=terms))
    return requirements if len(requirements) > 1 else []


def uncovered_requirements(
    question: str, chunks: list[RetrievedChunk]
) -> list[Requirement]:
    """Requirements no single retrieved chunk actually carries."""
    tokens = _chunk_tokens(chunks)
    return [
        requirement
        for requirement in question_requirements(question)
        if not _covered(requirement, tokens)
    ]


async def retrieve_with_coverage(
    search: SearchFn,
    question: str,
    *,
    limit: int,
    max_rounds: int = 2,
    max_followups: int = 2,
    max_chunks: int = 12,
    max_documents: int = 6,
    deadline_ms: float = 2000.0,
) -> CoverageResult:
    """Run the initial pass, then bounded follow-ups for uncovered topics."""
    started = perf_counter()
    initial = await search(question, limit)

    chunks = list(initial)
    chunk_ids = {hit.chunk.id for hit in chunks}
    fingerprints = {content_fingerprint(hit.chunk) for hit in chunks}
    documents = {hit.chunk.document_id for hit in chunks}

    requirements = question_requirements(question)
    attempted: set[tuple[str, ...]] = set()
    gaps = _outstanding(requirements, chunks, attempted)
    trace = CoverageTrace(gaps=tuple(gap.text for gap in gaps))
    followups_done = 0
    stopped = "complete"

    for _ in range(max_rounds):
        if not gaps:
            break
        if followups_done >= max_followups:
            stopped = "followup_budget"
            break
        if len(chunks) >= max_chunks:
            stopped = "chunk_budget"
            break
        if _elapsed_ms(started) >= deadline_ms:
            stopped = "deadline"
            break

        for requirement in gaps:
            if followups_done >= max_followups:
                stopped = "followup_budget"
                break
            if len(chunks) >= max_chunks:
                stopped = "chunk_budget"
                break
            if _elapsed_ms(started) >= deadline_ms:
                stopped = "deadline"
                break

            query = _followup_query(requirement)
            trace.followups = (*trace.followups, query)
            attempted.add(requirement.terms)
            followups_done += 1
            try:
                extra = await search(query, limit)
            except Exception as exc:  # noqa: BLE001 - degrade, never fail the chat
                trace.error = f"{type(exc).__name__}: {exc}"
                trace.stopped = "error"
                trace.elapsed_ms = _elapsed_ms(started)
                # The single-pass answer is still a valid answer; a follow-up
                # that fails must not turn a working request into an error.
                return CoverageResult(chunks=list(initial), trace=trace)

            for hit in extra:
                if len(chunks) >= max_chunks:
                    stopped = "chunk_budget"
                    break
                fingerprint = content_fingerprint(hit.chunk)
                if hit.chunk.id in chunk_ids or fingerprint in fingerprints:
                    continue
                if (
                    hit.chunk.document_id not in documents
                    and len(documents) >= max_documents
                ):
                    continue
                chunk_ids.add(hit.chunk.id)
                fingerprints.add(fingerprint)
                documents.add(hit.chunk.document_id)
                chunks.append(hit)
                trace.added_chunks += 1

        trace.rounds += 1
        gaps = _outstanding(requirements, chunks, attempted)

    trace.gaps = tuple(gap.text for gap in gaps)
    trace.stopped = stopped
    trace.elapsed_ms = _elapsed_ms(started)
    if requirements and trace.added_chunks:
        # Appending follow-up hits after the initial list puts them past the
        # cut, where neither the model nor a top-k metric can see them. Order
        # by how many of the question's topics a chunk actually carries.
        chunks = _order_by_coverage(chunks, requirements)
    return CoverageResult(chunks=chunks, trace=trace)


def _order_by_coverage(
    chunks: list[RetrievedChunk], requirements: list[Requirement]
) -> list[RetrievedChunk]:
    """Stable sort: chunks covering more of the question's topics come first."""

    def carried(hit: RetrievedChunk) -> int:
        tokens = {word.lower() for word in _WORD.findall(hit.chunk.content or "")}
        return sum(1 for requirement in requirements if _covered(requirement, [tokens]))

    return sorted(chunks, key=lambda hit: -carried(hit))


def _elapsed_ms(started: float) -> float:
    return (perf_counter() - started) * 1000


def _terms(text: str) -> list[str]:
    terms: list[str] = []
    for word in _WORD.findall(text):
        term = word.lower()
        if len(term) < 2 or term in STOPWORDS or term in terms:
            continue
        terms.append(term)
    return terms


def _outstanding(
    requirements: list[Requirement],
    chunks: list[RetrievedChunk],
    attempted: set[tuple[str, ...]],
) -> list[Requirement]:
    """Topics still worth their own query.

    Every topic after the first gets a query of its own even when the text
    looks covered: token presence cannot tell that the *document* explaining
    it is missing ("event system" appears across half the vault), and asking
    each topic directly is what surfaces the second source.
    """
    outstanding = _gaps(requirements, chunks)
    for requirement in requirements[1:]:
        if requirement.terms not in attempted and requirement not in outstanding:
            outstanding.append(requirement)
    return [
        requirement
        for requirement in outstanding
        if requirement.terms not in attempted
    ]


def _gaps(
    requirements: list[Requirement], chunks: list[RetrievedChunk]
) -> list[Requirement]:
    """Topics with no supporting chunk, or supported by a single source.

    A two-part question answered by evidence from one document is still a
    gap: the retrieved text can mention both topics while only one file
    actually explains them, which is exactly how the two-document cases fail.
    """
    if not requirements:
        return []
    chunk_tokens = _chunk_tokens(chunks)
    carriers = [
        [index for index, tokens in enumerate(chunk_tokens) if _covered(requirement, [tokens])]
        for requirement in requirements
    ]
    gaps = [bool(not found) for found in carriers]
    covered = [index for index, found in enumerate(carriers) if found]
    if len(covered) > 1:
        documents: set[object] = set()
        for index in covered:
            documents.update(chunks[hit].chunk.document_id for hit in carriers[index])
        if len(documents) == 1:
            # Every topic is backed by the same single document; ask for the
            # remaining topics from somewhere else.
            for index in covered[1:]:
                gaps[index] = True
    return [
        requirement
        for requirement, is_gap in zip(requirements, gaps)
        if is_gap
    ]


def _chunk_tokens(chunks: list[RetrievedChunk]) -> list[set[str]]:
    """One token set per chunk: coverage needs a chunk that carries the topic.

    Counting terms across the whole result set was measured to hide gaps —
    "event" and "system" appear somewhere in almost any top-10 — so a
    requirement only counts as covered by evidence it could be answered from.
    """
    return [
        {word.lower() for word in _WORD.findall(hit.chunk.content or "")}
        for hit in chunks
    ]


def _covered(requirement: Requirement, chunk_tokens: list[set[str]]) -> bool:
    needed = max(1, math.ceil(len(requirement.terms) * COVERED_FRACTION))
    return any(
        sum(1 for term in requirement.terms if term in tokens) >= needed
        for tokens in chunk_tokens
    )


def _followup_query(requirement: Requirement) -> str:
    """Ask for the gap topic alone.

    Padding the query with the other clauses' words was measured to pull the
    results back towards the topics the first pass already covered, so the
    follow-up asks for exactly the missing clause.
    """
    return " ".join(requirement.text.split())[:MAX_FOLLOWUP_QUERY_CHARS]
