"""Tests for the bounded coverage pass.

The orchestrator is exercised through an injected async search function, so
these tests need no database and no model server.
"""

from __future__ import annotations

import uuid

import pytest

from app.database.models import DocumentChunk
from app.retrieval.coverage import (
    question_requirements,
    retrieve_with_coverage,
    uncovered_requirements,
)
from app.retrieval.types import RetrievedChunk

QUESTION = "How does the voice pipeline interact with the event system?"


def _hit(
    document_id: uuid.UUID,
    content: str,
    *,
    chunk_index: int = 0,
    rank: int = 1,
) -> RetrievedChunk:
    chunk = DocumentChunk(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        document_id=document_id,
        chunk_index=chunk_index,
        content=content,
        content_type="document",
    )
    return RetrievedChunk(
        chunk=chunk,
        file_path="docs/mai.md",
        filename="mai.md",
        file_type="markdown",
        rank=rank,
        score=1.0,
        matched_by=("vector",),
    )


class ScriptedSearch:
    """Returns scripted results per call and records the queries it received."""

    def __init__(self, *batches: list[RetrievedChunk] | Exception) -> None:
        self.batches = list(batches)
        self.queries: list[str] = []
        self.depths: list[int] = []

    async def __call__(self, query: str, limit: int) -> list[RetrievedChunk]:
        self.queries.append(query)
        self.depths.append(limit)
        batch = self.batches[min(len(self.queries) - 1, len(self.batches) - 1)]
        if isinstance(batch, Exception):
            raise batch
        return list(batch)


def test_compound_question_yields_requirements_and_single_topic_does_not() -> None:
    requirements = question_requirements(QUESTION)
    assert len(requirements) == 2
    assert "event" in requirements[1].terms

    assert question_requirements("How does Rika chunk Python functions?") == []


def test_uncovered_topic_is_detected_from_retrieved_text() -> None:
    voice_only = [_hit(uuid.uuid4(), "The voice pipeline streams audio frames.")]

    gaps = uncovered_requirements(QUESTION, voice_only)

    assert [gap.text for gap in gaps] == ["the event system"]


async def test_followup_runs_for_the_uncovered_topic() -> None:
    voice = _hit(uuid.uuid4(), "The voice pipeline streams audio frames.")
    events = _hit(uuid.uuid4(), "The event system publishes typed events.")
    search = ScriptedSearch([voice], [events])

    result = await retrieve_with_coverage(search, QUESTION, limit=8)

    assert len(search.queries) == 2
    assert "event system" in search.queries[1]
    assert [hit.chunk.content for hit in result.chunks] == [
        voice.chunk.content,
        events.chunk.content,
    ]
    assert result.trace.rounds == 2
    assert result.trace.added_chunks == 1
    assert result.trace.stopped == "complete"
    assert result.trace.gaps == ()


async def test_duplicate_evidence_is_not_added_twice() -> None:
    first = _hit(uuid.uuid4(), "The voice pipeline streams audio frames.")
    duplicate_id = RetrievedChunk(
        chunk=first.chunk,
        file_path=first.file_path,
        filename=first.filename,
        file_type=first.file_type,
        rank=1,
        score=1.0,
        matched_by=("keyword",),
    )
    same_text = _hit(first.chunk.document_id, first.chunk.content, chunk_index=1)
    new = _hit(uuid.uuid4(), "The event system publishes typed events.")
    search = ScriptedSearch([first], [duplicate_id, same_text, new])

    result = await retrieve_with_coverage(search, QUESTION, limit=8)

    assert [hit.chunk.content for hit in result.chunks] == [
        first.chunk.content,
        new.chunk.content,
    ]
    assert result.trace.added_chunks == 1


async def test_chunk_budget_prevents_followup_queries() -> None:
    search = ScriptedSearch([_hit(uuid.uuid4(), "The voice pipeline streams audio.")])

    result = await retrieve_with_coverage(
        search, QUESTION, limit=8, max_chunks=1
    )

    assert len(search.queries) == 1
    assert result.trace.stopped == "chunk_budget"
    assert result.trace.rounds == 1


async def test_followup_budget_caps_extra_queries() -> None:
    voice = _hit(uuid.uuid4(), "The voice pipeline streams audio.")
    search = ScriptedSearch([voice], [voice])

    result = await retrieve_with_coverage(
        search, QUESTION, limit=8, max_followups=1
    )

    assert len(search.queries) == 2
    assert len(result.trace.followups) == 1
    # The budget holds even though the second topic was never asked for.
    assert result.trace.stopped in {"complete", "followup_budget"}


async def test_document_budget_caps_new_documents() -> None:
    voice = _hit(uuid.uuid4(), "The voice pipeline streams audio.")
    other = _hit(uuid.uuid4(), "The event system publishes typed events.")
    search = ScriptedSearch([voice], [other])

    result = await retrieve_with_coverage(
        search, QUESTION, limit=8, max_documents=1
    )

    assert [hit.chunk.content for hit in result.chunks] == [voice.chunk.content]
    assert result.trace.added_chunks == 0


async def test_zero_deadline_skips_followups() -> None:
    search = ScriptedSearch([_hit(uuid.uuid4(), "The voice pipeline streams audio.")])

    result = await retrieve_with_coverage(search, QUESTION, limit=8, deadline_ms=0.0)

    assert len(search.queries) == 1
    assert result.trace.stopped == "deadline"


async def test_followup_failure_falls_back_to_the_single_pass() -> None:
    voice = _hit(uuid.uuid4(), "The voice pipeline streams audio.")
    search = ScriptedSearch([voice], RuntimeError("model server down"))

    result = await retrieve_with_coverage(search, QUESTION, limit=8)

    assert [hit.chunk.content for hit in result.chunks] == [voice.chunk.content]
    assert result.trace.stopped == "error"
    assert result.trace.error is not None
    assert "model server down" in result.trace.error


async def test_single_topic_question_never_calls_search_twice() -> None:
    hit = _hit(uuid.uuid4(), "Chunking splits source into symbol-aligned parts.")
    search = ScriptedSearch([hit])

    result = await retrieve_with_coverage(
        search, "How does Rika chunk Python functions?", limit=8
    )

    assert len(search.queries) == 1
    assert result.trace.rounds == 1
    assert result.trace.followups == ()


async def test_gap_covering_followup_is_promoted_into_the_ranking() -> None:
    filler = _hit(uuid.uuid4(), "Unrelated release notes about version numbers.")
    other = _hit(uuid.uuid4(), "Changelog entries for an older release.")
    events = _hit(uuid.uuid4(), "The event system publishes typed events.")
    search = ScriptedSearch([filler, other], [events])

    result = await retrieve_with_coverage(search, QUESTION, limit=2)

    # The follow-up is the only chunk that carries a topic, so it leads; the
    # initial order is preserved for the rest.
    assert [hit.chunk.content for hit in result.chunks] == [
        events.chunk.content,
        filler.chunk.content,
        other.chunk.content,
    ]


async def test_topics_backed_by_one_document_trigger_a_second_source() -> None:
    # One chunk carries both topics, but only one document is represented: a
    # two-part question still lacks a second source, so coverage must follow up.
    both = _hit(
        uuid.uuid4(),
        "The voice pipeline feeds the event system with transcript events.",
    )
    second_source = _hit(
        uuid.uuid4(), "The event system publishes typed events to subscribers."
    )
    search = ScriptedSearch([both], [second_source])

    result = await retrieve_with_coverage(search, QUESTION, limit=2)

    assert len(search.queries) == 2
    assert "event system" in search.queries[1]
    assert [hit.chunk.document_id for hit in result.chunks] == [
        both.chunk.document_id,
        second_source.chunk.document_id,
    ]
