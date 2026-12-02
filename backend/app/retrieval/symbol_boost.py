"""Deterministic symbol matching for retrieval.

Code questions name things in prose ("page numbers") that the corpus spells as
identifiers (``page_number``). Matching a query's words against the project's
own symbol vocabulary is exact, explainable and needs no model.

A symbol is considered mentioned when

- its identifier appears verbatim in the query, or
- the query covers enough of its word parts, weighted by how common each part
  is in this project's vocabulary.

The weighting is what keeps a generic word from pulling every symbol that
contains it: ``project`` occurs in many symbols, ``pdf`` in a few, so
``_parse_pdf`` is mentioned by "How are PDF pages stored?" while
``create_project`` is not mentioned by "How are projects isolated?".
"""

from __future__ import annotations

import math
import re
from dataclasses import replace
from typing import Iterable, Mapping, Sequence

from app.retrieval.types import RetrievedChunk

_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_WORD = re.compile(r"[A-Za-z0-9]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

# A symbol needs at least this share of its weighted parts in the query.
# Half is enough for two-part names (``_parse_pdf`` from "PDF pages"), while
# the IDF weighting still keeps a common part from mentioning a symbol on its
# own — ``project`` is shared by many symbols and carries little evidence.
MENTION_THRESHOLD = 0.5


def identifier_tokens(query: str) -> set[str]:
    """Identifiers written literally in the query, e.g. ``_parse_pdf``."""
    tokens: set[str] = set()
    for match in _IDENTIFIER.findall(query or ""):
        if "_" in match or any(char.isupper() for char in match[1:]):
            tokens.add(match)
    return tokens


def singular(word: str) -> str:
    """Fold simple plurals so "page numbers" meets ``page_number``."""
    value = word.lower()
    if len(value) > 3 and value.endswith("ies"):
        return value[:-3] + "y"
    if len(value) > 3 and value.endswith(("ses", "xes", "ches", "shes")):
        return value[:-2]
    if len(value) > 3 and value.endswith("s") and not value.endswith("ss"):
        return value[:-1]
    return value


def symbol_parts(name: str) -> set[str]:
    """Word parts of an identifier: ``list_project_documents`` → three words."""
    spaced = _CAMEL.sub(" ", name or "")
    parts = {singular(part) for part in _WORD.findall(spaced)}
    return {part for part in parts if len(part) >= 2}


def symbol_mentions(query: str, symbols: Iterable[str]) -> dict[str, float]:
    """Symbols this query names, mapped to how strong the evidence is.

    The strength is the IDF-weighted share of a symbol's parts the query
    covers; a symbol written verbatim scores 1.0. Promotion needs it: without
    an ordering, the first matched chunks in fused order take the promotion
    slots, and a weak match (``_one_line`` from "one project") outranks the
    symbol the question is actually about (``list_project_documents``).
    """
    vocabulary = [symbol for symbol in symbols if symbol]
    if not vocabulary:
        return {}

    exact = identifier_tokens(query)
    query_words = {singular(word) for word in _WORD.findall(query or "")}
    if not query_words:
        return {symbol: 1.0 for symbol in exact}

    # Document frequency of each part across this project's vocabulary is the
    # weight: a part shared by many symbols carries little evidence.
    parts_by_symbol = {symbol: symbol_parts(symbol) for symbol in vocabulary}
    frequency: dict[str, int] = {}
    for parts in parts_by_symbol.values():
        for part in parts:
            frequency[part] = frequency.get(part, 0) + 1

    def weight(part: str) -> float:
        # Smoothed inverse document frequency, floored so no part is free.
        return max(math.log(1 + len(vocabulary) / (1 + frequency.get(part, 0))), 0.05)

    mentioned: dict[str, float] = {}
    for symbol in vocabulary:
        if symbol in exact:
            mentioned[symbol] = 1.0
            continue
        parts = parts_by_symbol[symbol]
        if len(parts) < 2:
            continue
        total = sum(weight(part) for part in parts)
        if total <= 0:
            continue
        covered = sum(weight(part) for part in parts if part in query_words)
        strength = covered / total
        if strength >= MENTION_THRESHOLD:
            mentioned[symbol] = strength
    return mentioned


# A mention reorders the candidate tail only: boosting across the whole list
# pushed already-correct top hits down and lost more at recall@10 than it
# gained (plan section 4.8).
PINNED_TOP = 3
# Each promotion displaces something relevant, so only the best few move up.
MAX_PROMOTED = 2


def boost_symbol_hits(
    hits: Sequence[RetrievedChunk],
    mentions: Mapping[str, float],
    *,
    pinned_top: int = PINNED_TOP,
    max_promoted: int = MAX_PROMOTED,
) -> list[RetrievedChunk]:
    """Promote the strongest mentioned symbols, keeping the fused head fixed."""
    if not mentions:
        return list(hits)
    head = list(hits[:pinned_top])
    tail = list(hits[len(head) :])
    promoted = sorted(
        (hit for hit in tail if hit.chunk.symbol_name in mentions),
        key=lambda hit: -mentions[hit.chunk.symbol_name],
    )[:max_promoted]
    if not promoted:
        return list(hits)
    promoted_ids = {hit.chunk.id for hit in promoted}
    ordered = head + promoted + [
        hit for hit in tail if hit.chunk.id not in promoted_ids
    ]
    return [replace(hit, rank=index) for index, hit in enumerate(ordered, start=1)]
