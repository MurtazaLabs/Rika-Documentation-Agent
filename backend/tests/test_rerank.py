"""Tests for the deterministic evidence reranker."""

from __future__ import annotations

import uuid

from app.database.models import DocumentChunk
from app.retrieval.rerank import rerank
from app.retrieval.types import RetrievedChunk


def _hit(
    *,
    position: int,
    content: str,
    file_path: str = "src/app.py",
    symbol: str | None = None,
    metadata: dict | None = None,
) -> RetrievedChunk:
    chunk = DocumentChunk(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=position,
        content=content,
        content_type="code",
        symbol_name=symbol,
        metadata_=metadata or {},
    )
    return RetrievedChunk(
        chunk=chunk,
        file_path=file_path,
        filename=file_path.rsplit("/", 1)[-1],
        file_type="code",
        rank=position,
        score=1.0 / position,
    )


def test_filename_terms_promote_a_deep_chunk() -> None:
    hits = [
        _hit(position=1, content="nothing relevant"),
        _hit(position=2, content="also nothing"),
        _hit(position=3, content="still nothing"),
        _hit(position=4, content="unrelated", file_path="backend/app/api/routes/uploads.py"),
    ]

    ordered = rerank(
        hits,
        query="where is the upload queue drained?",
        mentions={},
        reserved_head=2,
        max_promoted=1,
    )

    assert ordered[2].file_path == "backend/app/api/routes/uploads.py"


def test_symbol_mention_is_promoted_first() -> None:
    hits = [
        _hit(position=1, content="nothing"),
        _hit(position=2, content="nothing"),
        _hit(position=3, content="parse a pdf", symbol="_parse_pdf"),
        _hit(position=4, content="pdf pages page number"),
    ]

    ordered = rerank(
        hits, query="how are pdf pages parsed?", mentions={"_parse_pdf": 1.0}, reserved_head=2
    )

    assert ordered[2].chunk.symbol_name == "_parse_pdf"
    assert ordered[0].chunk.content == "nothing"


def test_heading_match_promotes_without_content_overlap() -> None:
    hits = [
        _hit(position=1, content="unrelated"),
        _hit(position=2, content="unrelated"),
        _hit(position=3, content="see elsewhere"),
        _hit(position=4, content="see elsewhere", metadata={"heading": "Project isolation"}),
    ]

    ordered = rerank(
        hits, query="how is project isolation enforced?", mentions={}, reserved_head=2
    )

    assert ordered[2].chunk.metadata_["heading"] == "Project isolation"


def test_reserved_head_is_never_reordered() -> None:
    hits = [
        _hit(position=1, content="nothing relevant"),
        _hit(position=2, content="also nothing"),
        _hit(position=3, content="uploads queue drained"),
    ]

    ordered = rerank(
        hits, query="where is the upload queue drained?", mentions={}, reserved_head=2
    )

    assert [hit.chunk.content for hit in ordered[:2]] == ["nothing relevant", "also nothing"]
    assert [hit.rank for hit in ordered] == [1, 2, 3]


def test_a_chunk_is_never_demoted_further_than_the_promotions() -> None:
    hits = [_hit(position=i, content="upload queue") for i in range(1, 7)]

    ordered = rerank(
        hits,
        query="where is the upload queue drained?",
        mentions={},
        reserved_head=2,
        max_promoted=2,
    )

    # Equal evidence keeps fused order, so the result is unchanged.
    assert [hit.chunk.content for hit in ordered] == [hit.chunk.content for hit in hits]


def test_no_matching_terms_leaves_the_order_alone() -> None:
    hits = [_hit(position=i, content="alpha") for i in range(1, 6)]

    ordered = rerank(hits, query="zzz qqq", mentions={})

    assert [hit.chunk for hit in ordered] == [hit.chunk for hit in hits]


def test_empty_query_and_empty_pool_are_no_ops() -> None:
    hits = [_hit(position=1, content="anything")]

    assert rerank([], query="how does it work?", mentions={}) == []
    assert [hit.chunk for hit in rerank(hits, query="   ", mentions={})] == [
        hit.chunk for hit in hits
    ]
