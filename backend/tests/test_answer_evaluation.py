"""Answer-level scoring: fact coverage and citation precision/recall."""

from __future__ import annotations

from app.retrieval.answer_evaluation import (
    citation_scores,
    evaluate_answer,
    fact_coverage,
    missing_facts,
    normalise_text,
    summarise_answers,
)


def test_normalise_folds_case_separators_and_punctuation() -> None:
    assert normalise_text("  Project_ID, kept! ") == "project id kept"
    assert normalise_text("project_id") == normalise_text("Project id")


def test_fact_coverage_matches_spoken_and_written_forms() -> None:
    answer = "Each query carries the project_id, so nothing crosses projects."

    assert fact_coverage(answer, ["project_id", "project"]) == 1.0
    assert missing_facts(answer, ["redis"]) == ["redis"]


def test_fact_coverage_is_partial_and_totals_one_for_no_facts() -> None:
    assert fact_coverage("it uses HNSW", ["hnsw", "cosine"]) == 0.5
    assert fact_coverage("anything", []) == 1.0


def test_citation_scores_reward_expected_documents_and_punish_spread() -> None:
    recall, precision = citation_scores(
        ["a.py", "other.py"], ["a.py", "b.py"]
    )
    assert recall == 0.5
    assert precision == 0.5

    assert citation_scores([], ["a.py"]) == (0.0, 0.0)
    assert citation_scores(["a.py"], []) == (1.0, 1.0)


def test_evaluate_and_summarise_one_case() -> None:
    metrics = evaluate_answer(
        answer="The agent reads 8080 for chat.",
        cited_paths=["backend/app/llm/llama_client.py"],
        expected_paths=["backend/app/llm/llama_client.py"],
        facts=["8080", "http"],
        grounded=True,
    )

    assert metrics.citation_recall == 1.0
    assert metrics.citation_precision == 1.0
    assert metrics.fact_coverage == 0.5
    assert metrics.grounded is True

    summary = summarise_answers([metrics])
    assert summary["fact_coverage"] == 0.5
    assert summary["grounded_rate"] == 1.0
