"""Keyword search over indexed chunks.

PostgreSQL full-text search uses the generated ``search_vector`` column and its
GIN index from migration ``0003``. The ``simple`` configuration is deliberate:
it does not stem, so identifiers stay exact. It does tokenise punctuation
though, so ``search_vector`` is indexed as ``search`` and ``vector``, and
``project-scoped`` as ``project``, ``scoped`` and ``project-scoped``.

Queries are reduced to the same plain lexemes before becoming a disjunction.
Two constructs are avoided on purpose, both measured against the curated set:
``websearch_to_tsquery`` turns punctuation into phrase and negation operators
(``full-text`` became ``'full-text' <-> 'full' <-> 'text'``) and ANDs every
term, which over small chunks leaves nothing to rank at all; and an unweighted
``ts_rank_cd`` disjunction let a README repeating common words outrank the
chunk that answers the question. Ranking therefore counts how many distinct
query terms a chunk contains and uses proximity only to break ties.

SQLite has no ``tsvector`` implementation, so the test fallback tokenises the
query and scores term hits in Python with the same coverage-first ordering.
"""

from __future__ import annotations

import re
import uuid

from sqlalchemy import Text, bindparam, func, literal_column, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Document, DocumentChunk
from app.retrieval._dialect import dialect_name
from app.retrieval.filters import build_sql_conditions, matches_filters
from app.retrieval.types import ChunkCandidate, SearchFilters

_COLUMNS = (
    DocumentChunk,
    Document.original_path,
    Document.filename,
    Document.file_type,
)

# The ``simple`` parser emits alphanumeric word tokens; splitting the query the
# same way is what makes ``_parse_pdf`` match the indexed ``parse`` and ``pdf``.
_WORD = re.compile(r"[0-9A-Za-z]+")

# Function words carry no signal but are tokenised like any other lexeme, and
# each would count towards coverage.
# Public alias: the coverage pass needs the same notion of a content term.
_STOPWORDS = STOPWORDS = frozenset(
    """a an and are as at be been but by can do does for from had has have how
    if in into is it its of on or than that the their them then there these
    they this those to was were what when where which who why will with would
    you your""".split()
)

# Bounded so a long question cannot build an enormous tsquery.
MAX_QUERY_TERMS = 32


async def keyword_search(
    session: AsyncSession,
    project_id: uuid.UUID,
    query: str,
    filters: SearchFilters,
    *,
    limit: int,
) -> list[ChunkCandidate]:
    """Return chunks matching the query's terms, best first."""
    if dialect_name(session) == "postgresql":
        return await _postgres_keyword_search(
            session, project_id, query, filters, limit=limit
        )
    return await _fallback_keyword_search(
        session, project_id, query, filters, limit=limit
    )


async def _postgres_keyword_search(
    session: AsyncSession,
    project_id: uuid.UUID,
    query: str,
    filters: SearchFilters,
    *,
    limit: int,
) -> list[ChunkCandidate]:
    terms = _query_terms(query)
    if not terms:
        return []

    search_vector = literal_column("document_chunks.search_vector")
    phrase = _identifier_phrase(query)
    if phrase is not None:
        # A bare identifier is a precision query: the lexemes must appear
        # together, so ``calculate_tax`` does not also match prose about tax.
        tsquery = func.to_tsquery(
            literal_column("'simple'"), " <-> ".join(f"'{term}'" for term in phrase)
        )
        coverage = literal_column("1")
    else:
        tsquery = func.to_tsquery(literal_column("'simple'"), _disjunction(terms))
        # How many of the query's lexemes this chunk contains: the ordering
        # signal that keeps a chunk matching five terms above one matching two.
        # PostgreSQL has no array intersection operator, so the overlap is an
        # INTERSECT over unnested lexemes.
        coverage = text(
            "cardinality(array((SELECT unnest(tsvector_to_array("
            "document_chunks.search_vector)) INTERSECT SELECT unnest(:keyword_terms))))"
            " DESC"
        ).bindparams(bindparam("keyword_terms", terms, type_=ARRAY(Text)))
    rank = func.ts_rank_cd(search_vector, tsquery)

    statement = (
        select(*_COLUMNS, rank.label("rank"))
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            *build_sql_conditions(project_id, filters),
            search_vector.op("@@")(tsquery),
        )
        .order_by(coverage, rank.desc(), DocumentChunk.chunk_index)
        .limit(limit)
    )

    rows = (await session.execute(statement)).all()
    return [
        ChunkCandidate(
            chunk=chunk,
            file_path=file_path,
            filename=filename,
            file_type=file_type,
            keyword_score=float(score),
        )
        for chunk, file_path, filename, file_type, score in rows
    ]


async def _fallback_keyword_search(
    session: AsyncSession,
    project_id: uuid.UUID,
    query: str,
    filters: SearchFilters,
    *,
    limit: int,
) -> list[ChunkCandidate]:
    terms = _query_terms(query)
    if not terms:
        return []

    statement = (
        select(*_COLUMNS)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*build_sql_conditions(project_id, filters, include_json=False))
    )
    rows = (await session.execute(statement)).all()

    phrase = _identifier_phrase(query)
    scored: list[tuple[int, float, ChunkCandidate]] = []
    for chunk, file_path, filename, file_type in rows:
        if not matches_filters(chunk, file_path, file_type, filters):
            continue
        coverage, score = _term_score(
            terms,
            content=chunk.content,
            symbol_name=chunk.symbol_name or "",
            file_path=file_path,
            phrase=phrase,
        )
        if coverage == 0:
            continue
        scored.append(
            (
                coverage,
                score,
                ChunkCandidate(
                    chunk=chunk,
                    file_path=file_path,
                    filename=filename,
                    file_type=file_type,
                    keyword_score=score,
                ),
            )
        )

    scored.sort(
        key=lambda item: (
            -item[0],
            -item[1],
            item[2].chunk.chunk_index,
            str(item[2].chunk.id),
        )
    )
    return [candidate for _, _, candidate in scored[:limit]]


def _query_terms(query: str) -> list[str]:
    """Split a query into the plain lexemes the ``simple`` parser indexes.

    ``to_tsquery('simple', 'search_vector')`` builds the phrase
    ``'search' <-> 'vector'``, which only matches text written that way, while
    the stored vector holds the two separate lexemes.
    """
    terms: list[str] = []
    for word in _WORD.findall(query):
        term = word.lower()
        if len(term) < 2 or term in _STOPWORDS or term in terms:
            continue
        terms.append(term)
    return terms[:MAX_QUERY_TERMS]


def _disjunction(terms: list[str]) -> str:
    """Build an OR tsquery; terms are alphanumeric, so no quoting is needed."""
    return " | ".join(f"'{term}'" for term in terms)


_IDENTIFIER = re.compile(r"[0-9A-Za-z][0-9A-Za-z_.]*")


def _identifier_phrase(query: str) -> list[str] | None:
    """Lexemes that must appear together, when the query is one identifier."""
    if not _IDENTIFIER.fullmatch(query.strip()):
        return None
    terms = _query_terms(query)
    return terms if len(terms) > 1 else None


def _term_score(
    terms: list[str],
    *,
    content: str,
    symbol_name: str,
    file_path: str,
    phrase: list[str] | None = None,
) -> tuple[int, float]:
    """Return (distinct terms matched, weighted score) for one chunk.

    The weight mirrors the tsvector's A/B/C weighting: an exact symbol hit
    counts above body text, which counts above the file path. When ``phrase``
    is given the identifier must appear intact, matching the PostgreSQL path.
    """
    content_lower = content.lower()
    symbol_lower = symbol_name.lower()
    path_lower = file_path.lower()
    if phrase is not None:
        identifier = "_".join(phrase)
        score = 0.0
        if identifier in symbol_lower or identifier in content_lower:
            score += 3.0 if identifier in symbol_lower else 1.0
        if identifier in path_lower:
            score += 0.5
        return (1 if score else 0), score
    matched = 0
    score = 0.0
    for term in terms:
        hit = False
        if term in symbol_lower:
            score += 3.0
            hit = True
        if term in content_lower:
            score += 1.0
            hit = True
        if term in path_lower:
            score += 0.5
            hit = True
        if hit:
            matched += 1
    return matched, score
