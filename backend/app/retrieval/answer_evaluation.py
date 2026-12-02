"""Scoring for the answer-level evaluation.

Retrieval metrics say whether the right chunk was returned; they say nothing
about whether the answer used it. Three cheap, deterministic checks close that
gap without another model call:

- **citation recall** — did the answer cite a document that actually answers
  the question?
- **citation precision** — how much of what it cited was on target?
- **fact coverage** — does the answer state the key facts, in any wording?

Matching is normalised text (case, whitespace, ``_``/``-``), so ``project_id``
and "project id" are the same fact. Nothing here judges prose quality: a fact
phrase can be present in a wrong answer, which is why coverage is reported next
to citation precision rather than instead of it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

_NON_WORD = re.compile(r"[^a-z0-9]+")


def normalise_text(text: str) -> str:
    """Lowercase, fold separators, collapse runs of non-word characters."""
    return _NON_WORD.sub(" ", (text or "").casefold()).strip()


def missing_facts(answer: str, facts: Sequence[str]) -> list[str]:
    """Facts whose normalised form does not appear in the answer."""
    haystack = f" {normalise_text(answer)} "
    return [
        fact
        for fact in facts
        if f" {normalise_text(fact)} " not in haystack
    ]


def fact_coverage(answer: str, facts: Sequence[str]) -> float:
    """Share of the key facts the answer states; 1.0 when there are none."""
    if not facts:
        return 1.0
    return (len(facts) - len(missing_facts(answer, facts))) / len(facts)


def citation_scores(
    cited_paths: Sequence[str], expected_paths: Sequence[str]
) -> tuple[float, float]:
    """(recall, precision) of citations against the expected documents."""
    cited = {path.strip().casefold() for path in cited_paths if path}
    expected = {path.strip().casefold() for path in expected_paths if path}
    if not expected:
        return 1.0, 1.0
    if not cited:
        return 0.0, 0.0
    hits = cited & expected
    return len(hits) / len(expected), len(hits) / len(cited)


@dataclass(frozen=True, slots=True)
class AnswerMetrics:
    """One question's answer quality, as far as it can be checked cheaply."""

    citation_recall: float
    citation_precision: float
    fact_coverage: float
    grounded: bool

    def as_dict(self) -> dict[str, float | bool]:
        return {
            "citation_recall": self.citation_recall,
            "citation_precision": self.citation_precision,
            "fact_coverage": self.fact_coverage,
            "grounded": self.grounded,
        }


def evaluate_answer(
    *,
    answer: str,
    cited_paths: Sequence[str],
    expected_paths: Sequence[str],
    facts: Sequence[str],
    grounded: bool,
) -> AnswerMetrics:
    """Score one answer against its expected citations and facts."""
    recall, precision = citation_scores(cited_paths, expected_paths)
    return AnswerMetrics(
        citation_recall=recall,
        citation_precision=precision,
        fact_coverage=fact_coverage(answer, facts),
        grounded=grounded,
    )


def summarise_answers(metrics: Sequence[AnswerMetrics]) -> dict[str, float]:
    """Mean of each answer metric across cases."""
    if not metrics:
        return {
            "citation_recall": 0.0,
            "citation_precision": 0.0,
            "fact_coverage": 0.0,
            "grounded_rate": 0.0,
        }
    count = len(metrics)
    return {
        "citation_recall": sum(m.citation_recall for m in metrics) / count,
        "citation_precision": sum(m.citation_precision for m in metrics) / count,
        "fact_coverage": sum(m.fact_coverage for m in metrics) / count,
        "grounded_rate": sum(1 for m in metrics if m.grounded) / count,
    }
