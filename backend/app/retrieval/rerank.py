"""Deterministic evidence reranking over the fused candidate pool.

Fusion orders chunks by how much two signals liked them; it never looks at the
question's words. On the curated corpora the evidence for a question routinely
lands at fused rank 13-40 and never reaches the returned window, even though
the chunk was a candidate all along.

This pass promotes the few chunks in the candidate tail with the most
recognisable evidence:

- the question names the chunk's symbol (weighted by how strongly),
- its words appear in the file path or name,
- its words appear in the chunk's heading or section path,
- its words appear in the chunk text.

Every share is weighted by how rare the word is *within this pool*, so matching
"isolation" counts for more than matching "the". Nothing is scored by a model,
and the same input always produces the same order.

Two limits were measured, not guessed. The fused head is left untouched: letting
evidence reorder it lifted chunks the two signals disagreed about and pushed
genuinely relevant hits out of the window. And promotion is bounded, so a chunk
never sinks further than the number of chunks promoted above it — sorting the
whole tail by evidence drove a zero-overlap but relevant file from rank 20 to
outside the 50 returned.

``score`` on the returned chunks stays the fused score: this pass changes the
order, not the numbers a caller may already have logged.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace
from typing import Iterable, Mapping, Sequence

from app.retrieval.keyword_search import STOPWORDS
from app.retrieval.symbol_boost import singular
from app.retrieval.types import RetrievedChunk

_WORD = re.compile(r"[0-9A-Za-z]+")

# Weights on one scale: every term but the symbol prior is a 0-1 share of the
# question's words, the symbol term is the mention strength.
SYMBOL_WEIGHT = 3.0
FILENAME_WEIGHT = 1.5
HEADING_WEIGHT = 1.0
CONTENT_WEIGHT = 1.0
RESERVED_HEAD = 5
MAX_PROMOTED = 4


def rerank(
    hits: Sequence[RetrievedChunk],
    *,
    query: str,
    mentions: Mapping[str, float],
    reserved_head: int = RESERVED_HEAD,
    max_promoted: int = MAX_PROMOTED,
) -> list[RetrievedChunk]:
    """Promote the tail chunks with the strongest evidence, keeping the head."""
    if not hits:
        return []
    terms = _query_terms(query)
    if not terms:
        return list(hits)

    head = list(hits[:reserved_head])
    tail = list(hits[len(head) :])
    weights = _term_weights(terms, hits)
    ranked = sorted(
        (
            (_evidence(hit, terms, weights, mentions), position, hit)
            for position, hit in enumerate(tail)
        ),
        key=lambda item: (-item[0], item[1]),
    )[:max_promoted]
    promoted = [hit for _, _, hit in ranked]
    if not promoted:
        return list(hits)

    promoted_ids = {hit.chunk.id for hit in promoted}
    ordered = head + promoted + [
        hit for hit in tail if hit.chunk.id not in promoted_ids
    ]
    return [
        replace(hit, rank=rank) for rank, hit in enumerate(ordered, start=1)
    ]


def _evidence(
    hit: RetrievedChunk,
    terms: Sequence[str],
    weights: Mapping[str, float],
    mentions: Mapping[str, float],
) -> float:
    return (
        SYMBOL_WEIGHT * mentions.get(hit.chunk.symbol_name or "", 0.0)
        + FILENAME_WEIGHT * _covered(terms, weights, hit.file_path)
        + HEADING_WEIGHT * _covered(terms, weights, _heading(hit))
        + CONTENT_WEIGHT * _covered(terms, weights, hit.chunk.content)
    )


def _heading(hit: RetrievedChunk) -> str:
    """The chunk's own heading and the path of headings above it."""
    metadata = hit.chunk.metadata_ or {}
    parts = [str(metadata.get("heading") or ""), str(metadata.get("section_path") or "")]
    return " ".join(part for part in parts if part)


def _query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for word in _WORD.findall(query or ""):
        term = singular(word)
        if len(term) < 2 or term in STOPWORDS or term in terms:
            continue
        terms.append(term)
    return terms


def _term_weights(terms: Iterable[str], hits: Sequence[RetrievedChunk]) -> dict[str, float]:
    """Rarity of each term inside this pool, so common words count for less."""
    documents = [_tokens(hit.chunk.content) for hit in hits]
    weights: dict[str, float] = {}
    for term in terms:
        seen = sum(1 for tokens in documents if term in tokens)
        weights[term] = math.log(1 + len(hits) / (1 + seen))
    return weights


def _covered(
    terms: Sequence[str], weights: Mapping[str, float], text: str
) -> float:
    """Weighted share of the question's words this text contains."""
    if not text:
        return 0.0
    tokens = _tokens(text)
    total = sum(weights[term] for term in terms)
    if total <= 0:
        return 0.0
    found = sum(weights[term] for term in terms if term in tokens)
    return found / total


def _tokens(text: str) -> set[str]:
    return {singular(word) for word in _WORD.findall((text or "").lower())}
