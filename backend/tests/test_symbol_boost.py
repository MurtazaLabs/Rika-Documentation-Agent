"""Tests for deterministic symbol matching and the retrieval boost."""

from __future__ import annotations

import uuid

from app.database.models import DocumentChunk
from app.retrieval.evaluation import ExpectedEvidence, expected_ranks
from app.retrieval.symbol_boost import (
    boost_symbol_hits,
    identifier_tokens,
    symbol_mentions,
    symbol_parts,
)
from app.retrieval.types import RetrievedChunk

VOCABULARY = [
    "page_number",
    "_parse_pdf",
    "search_vector",
    "create_project",
    "list_project_documents",
    "chunk_text",
    "extract_zip",
]


def test_identifier_tokens_find_written_identifiers_only() -> None:
    tokens = identifier_tokens("Where is search_vector set and how does parsePdf work?")

    assert tokens == {"search_vector", "parsePdf"}
    assert identifier_tokens("How are pages stored?") == set()


def test_symbol_parts_split_camel_case_and_fold_plurals() -> None:
    assert symbol_parts("list_project_documents") == {"list", "project", "document"}
    assert symbol_parts("parsePdfPages") == {"parse", "pdf", "page"}


def test_phrase_query_mentions_the_symbol_it_describes() -> None:
    mentioned = symbol_mentions(
        "How are PDF page numbers preserved for citations?", VOCABULARY
    )

    assert "page_number" in mentioned
    assert "_parse_pdf" in mentioned


def test_common_word_does_not_mention_every_symbol_containing_it() -> None:
    mentioned = symbol_mentions(
        "How are projects kept apart from each other?", VOCABULARY
    )

    assert "create_project" not in mentioned
    assert "list_project_documents" not in mentioned


def test_document_queries_mention_the_document_service_functions() -> None:
    mentioned = symbol_mentions(
        "How are document queries kept inside one project?", VOCABULARY
    )

    assert "list_project_documents" in mentioned


def test_written_identifier_is_always_mentioned() -> None:
    mentioned = symbol_mentions("What does extract_zip validate?", VOCABULARY)
    assert "extract_zip" in mentioned


def _hit(symbol: str | None, rank: int) -> RetrievedChunk:
    chunk = DocumentChunk(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=rank,
        content="content",
        content_type="code",
        symbol_name=symbol,
    )
    return RetrievedChunk(
        chunk=chunk,
        file_path="src/x.py",
        filename="x.py",
        file_type="code",
        rank=rank,
        score=1.0,
    )


def test_boost_moves_mentioned_symbols_first_when_nothing_is_pinned() -> None:
    hits = [
        _hit(None, 1),
        _hit("unrelated", 2),
        _hit("page_number", 3),
        _hit("_parse_pdf", 4),
    ]

    boosted = boost_symbol_hits(
        hits,
        {"page_number": 1.0, "_parse_pdf": 1.0},
        pinned_top=0,
        max_promoted=2,
    )

    assert [hit.chunk.symbol_name for hit in boosted] == [
        "page_number",
        "_parse_pdf",
        None,
        "unrelated",
    ]
    assert [hit.rank for hit in boosted] == [1, 2, 3, 4]


def test_boost_never_displaces_the_pinned_top() -> None:
    hits = [
        _hit("best", 1),
        _hit(None, 2),
        _hit(None, 3),
        _hit("page_number", 4),
    ]

    boosted = boost_symbol_hits(hits, {"page_number": 1.0}, pinned_top=3)

    assert [hit.chunk.symbol_name for hit in boosted] == [
        "best",
        None,
        None,
        "page_number",
    ]


def test_boost_is_a_no_op_without_mentioned_symbols() -> None:
    hits = [_hit(None, 1), _hit("x", 2)]
    assert boost_symbol_hits(hits, {}, pinned_top=0, max_promoted=2) == hits


def test_expected_ranks_report_position_and_absence() -> None:
    results = [
        {"file_path": "a.py", "symbol_name": "other"},
        {"file_path": "a.py", "symbol_name": "target"},
    ]
    expected = [
        ExpectedEvidence(file_path="a.py", symbol_name="target"),
        ExpectedEvidence(file_path="missing.py"),
    ]

    ranks = expected_ranks(results, expected)

    assert ranks[0]["rank"] == 2
    assert ranks[1]["rank"] == 0


def test_promotion_is_capped_so_a_symbol_cannot_flood_the_top() -> None:
    hits = [
        _hit("page_number", 1),
        _hit(None, 2),
        _hit("page_number", 3),
        _hit("page_number", 4),
        _hit(None, 5),
    ]

    boosted = boost_symbol_hits(hits, {"page_number": 1.0}, pinned_top=0, max_promoted=2)

    assert [hit.rank for hit in boosted] == [1, 2, 3, 4, 5]
    assert [hit.chunk.symbol_name for hit in boosted] == [
        "page_number",
        "page_number",
        None,
        "page_number",
        None,
    ]


def test_promotion_follows_mention_strength_not_fused_order() -> None:
    hits = [
        _hit(None, 1),
        _hit(None, 2),
        _hit(None, 3),
        _hit("weak_match", 4),
        _hit("strong_match", 5),
        _hit(None, 6),
    ]

    boosted = boost_symbol_hits(
        hits,
        {"weak_match": 0.5, "strong_match": 0.9},
        pinned_top=3,
        max_promoted=2,
    )

    assert [hit.chunk.symbol_name for hit in boosted] == [
        None,
        None,
        None,
        "strong_match",
        "weak_match",
        None,
    ]


def test_mentions_carry_their_strength_and_exact_identifiers_win() -> None:
    mentions = symbol_mentions(
        "How does list_project_documents keep one project apart?",
        ["list_project_documents", "_one_line", "page_number"],
    )

    assert mentions["list_project_documents"] == 1.0
    assert "page_number" not in mentions
    assert all(0.0 < strength <= 1.0 for strength in mentions.values())
