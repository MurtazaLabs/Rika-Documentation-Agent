"""Deterministic document reference resolution.

A reference ("the setup guide", ``docs/setup.md``, a filename, a heading) is
matched against the documents of one project in a fixed order:

1. document id (a UUID),
2. exact path,
3. exact filename,
4. normalised title or alias,
5. path suffix (``services/chat_service.py`` names a tail of the path).

Each attempt ends ``resolved``, ``ambiguous`` or ``unresolved``. Ambiguity is
reported with the candidate documents and is never silently collapsed into a
guess: a wrong document is worse than a question back. Nothing here touches
the database or the network, so the rules are testable on their own.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Literal, Sequence

ResolutionState = Literal["resolved", "ambiguous", "unresolved"]

MAX_CANDIDATES = 5

_ARTICLES = frozenset({"the", "a", "an"})
_QUOTES = re.compile(r"[\"'`]+")
# Dashes and colons are separators in the same way as slashes: "Rika —
# Project Plan" and "docs/setup.md" are both names, not sentences.
_SEPARATORS = re.compile(r"[-_\\/\u2013\u2014|:]+")
_SPACE = re.compile(r"\s+")
_EXTENSION = re.compile(r"\.[a-z0-9]{1,8}$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*\S)\s*$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class DocumentRef:
    """What resolution needs to know about a document."""

    id: uuid.UUID | str
    file_path: str
    filename: str
    title: str | None = None


@dataclass(slots=True)
class Resolution:
    reference: str
    state: ResolutionState
    document: DocumentRef | None = None
    matched_by: str | None = None
    candidates: tuple[DocumentRef, ...] = ()
    heading: str | None = None


def normalise(text: str, *, keep_extension: bool = False) -> str:
    """Casefold, drop quotes and turn separators into single spaces.

    A trailing extension is dropped unless ``keep_extension`` is set, so
    ``Voice Pipeline.md`` and ``voice-pipeline`` compare equal.
    """
    value = unicodedata.normalize("NFKC", text).casefold()
    value = _QUOTES.sub(" ", value).strip()
    if not keep_extension:
        value = _EXTENSION.sub("", value)
    value = _SEPARATORS.sub(" ", value)
    return _SPACE.sub(" ", value).strip(" .")


def _phrase(text: str, *, keep_extension: bool = False) -> str:
    """Normalise a human phrase, dropping a leading article.

    Articles are stripped only for titles and references: a path component
    really can be called ``a``, and ``a/README.md`` must not collapse to
    ``readme``.
    """
    words = normalise(text, keep_extension=keep_extension).split()
    while words and words[0] in _ARTICLES:
        words.pop(0)
    return " ".join(words)


def reference_keys(reference: str) -> frozenset[str]:
    """Both spellings of a reference: with and without its extension."""
    return frozenset(
        key
        for key in (
            _phrase(reference),
            _phrase(reference, keep_extension=True),
        )
        if key
    )


def document_keys(document: DocumentRef) -> list[tuple[str, str]]:
    """Normalised ``(key, rule)`` pairs a document answers to.

    A key can belong to more than one rule: ``README.md`` yields the same
    normalised filename in two documents, and the same string can be both a
    filename and a title. Keeping them as separate pairs is what lets an
    ambiguous filename be reported as ambiguity instead of collapsing into
    whichever rule was indexed first.
    """
    pairs: list[tuple[str, str]] = []
    for value in (
        normalise(document.file_path),
        normalise(document.file_path, keep_extension=True),
    ):
        if value:
            pairs.append((value, "path"))
    for value in (
        normalise(document.filename),
        normalise(document.filename, keep_extension=True),
    ):
        if value:
            pairs.append((value, "filename"))
            # An alias is the filename without its extension: "chat service"
            # for chat_service.py.
            pairs.append((value, "alias"))
    if document.title:
        title = _phrase(document.title)
        if title:
            pairs.append((title, "title"))
    return list(dict.fromkeys(pairs))


def heading_of(content: str) -> str | None:
    """First Markdown heading in a chunk, used as a document title."""
    match = _HEADING.search(content or "")
    return match.group(1).strip() if match else None


def resolve(reference: str, documents: Sequence[DocumentRef]) -> Resolution:
    """Resolve one reference against one project's documents."""
    raw = reference.strip()
    if not raw:
        return Resolution(reference=raw, state="unresolved")

    target, _, heading = raw.partition("#")
    target = target.strip() or raw.strip()

    wanted = _as_uuid(target)
    if wanted is not None:
        for document in documents:
            if str(document.id) == str(wanted):
                return Resolution(
                    reference=raw,
                    state="resolved",
                    document=document,
                    matched_by="id",
                    heading=heading.strip() or None,
                )
        return Resolution(reference=raw, state="unresolved", matched_by="id")

    keys = reference_keys(target)
    index: dict[str, list[tuple[DocumentRef, str]]] = {}
    for document in documents:
        for key, rule in document_keys(document):
            index.setdefault(key, []).append((document, rule))

    for rule in ("path", "filename", "alias", "title"):
        matches: dict[str, DocumentRef] = {}
        for key in keys:
            for document, document_rule in index.get(key, ()):
                if document_rule == rule:
                    matches[str(document.id)] = document
        if len(matches) == 1:
            return Resolution(
                reference=raw,
                state="resolved",
                document=next(iter(matches.values())),
                matched_by=rule,
                heading=heading.strip() or None,
            )
        if len(matches) > 1:
            return Resolution(
                reference=raw,
                state="ambiguous",
                matched_by=rule,
                candidates=tuple(list(matches.values())[:MAX_CANDIDATES]),
            )

    suffix = normalise(target)
    if suffix:
        tail_matches: dict[str, DocumentRef] = {}
        for document in documents:
            path = normalise(document.file_path)
            if path == suffix or path.endswith(f" {suffix}"):
                tail_matches[str(document.id)] = document
        if len(tail_matches) == 1:
            return Resolution(
                reference=raw,
                state="resolved",
                document=next(iter(tail_matches.values())),
                matched_by="path_suffix",
                heading=heading.strip() or None,
            )
        if len(tail_matches) > 1:
            return Resolution(
                reference=raw,
                state="ambiguous",
                matched_by="path_suffix",
                candidates=tuple(list(tail_matches.values())[:MAX_CANDIDATES]),
            )

    return Resolution(reference=raw, state="unresolved")


def resolve_heading(
    document: DocumentRef, heading: str, contents: Sequence[str]
) -> Resolution:
    """Resolve a heading inside one already-resolved document."""
    wanted = normalise(heading)
    for content in contents:
        for candidate in _HEADING.findall(content or ""):
            if normalise(candidate) == wanted:
                return Resolution(
                    reference=f"{document.file_path}#{heading}",
                    state="resolved",
                    document=document,
                    matched_by="heading",
                    heading=candidate.strip(),
                )
    return Resolution(
        reference=f"{document.file_path}#{heading}",
        state="unresolved",
        matched_by="heading",
    )


def markdown_links(content: str) -> list[str]:
    """Relative Markdown link targets in one chunk, e.g. ``](./guide.md)``."""
    links: list[str] = []
    for match in re.finditer(r"\]\(([^)\s]+)\)", content or ""):
        target = match.group(1).split("#", 1)[0].strip()
        if not target or "://" in target or target.startswith(("mailto:", "#", "/")):
            continue
        links.append(target)
    return links


def join_reference(source_path: str, target: str) -> str:
    """Resolve a relative link against the document that contains it."""
    base = source_path.replace("\\", "/").rsplit("/", 1)[0] if "/" in source_path else ""
    parts = [part for part in (base.split("/") if base else []) if part]
    for piece in target.replace("\\", "/").split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            if parts:
                parts.pop()
            continue
        parts.append(piece)
    return "/".join(parts)


def _as_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
