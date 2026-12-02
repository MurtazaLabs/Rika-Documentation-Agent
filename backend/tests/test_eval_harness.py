"""Snapshot comparison and corpus drift in the retrieval harness."""

from __future__ import annotations

from pathlib import Path

from evaluation.run_retrieval_eval import (
    _compare_snapshots,
    _corpus_drift,
    _snapshot_view,
)


def _snapshot(**cases) -> dict:
    return {
        "version": 1,
        "project_id": "p",
        "corpus": {"documents": 2, "chunks": 9, "paths_sha256": "aaa"},
        "aggregate": {},
        "cases": cases,
    }


def _case(recall5: float, ranks: dict[str, int]) -> dict:
    return {
        "scored": True,
        "recall@5": recall5,
        "recall@10": recall5,
        "precision": recall5,
        "expected_ranks": ranks,
    }


def test_compare_reports_regressions_and_improvements_per_case() -> None:
    previous = _snapshot(
        a=_case(1.0, {"x.py": 1}),
        b=_case(0.0, {"y.py": 0}),
    )
    current = _snapshot(
        a=_case(0.5, {"x.py": 4}),
        b=_case(1.0, {"y.py": 3}),
    )

    diff = _compare_snapshots(previous, current)

    assert any("a: recall@5 1.000 -> 0.500" in line for line in diff["regressions"])
    assert any("a: x.py rank 1 -> 4" in line for line in diff["regressions"])
    assert any("b: y.py rank 0 -> 3" in line for line in diff["improvements"])
    assert diff["corpus_changed"] is False


def test_compare_flags_a_changed_corpus_and_a_lost_item() -> None:
    previous = _snapshot(a=_case(1.0, {"x.py": 2}))
    current = _snapshot(a=_case(0.0, {"x.py": 0}))
    current["corpus"] = {"documents": 3, "chunks": 11, "paths_sha256": "bbb"}

    diff = _compare_snapshots(previous, current)

    assert diff["corpus_changed"] is True
    assert any("x.py rank 2 -> 0" in line for line in diff["regressions"])


def test_snapshot_view_keeps_metrics_and_ranks_only() -> None:
    report = {
        "project_id": "p",
        "corpus": {"documents": 1},
        "aggregate": {"recall@5": 0.5},
        "cases": [
            {
                "id": "case",
                "scored": True,
                "recall@5": 0.5,
                "recall@10": 0.5,
                "precision": 0.25,
                "expected_ranks": [
                    {
                        "file_path": "x.py",
                        "symbol_name": "s",
                        "page_number": None,
                        "rank": 3,
                    }
                ],
            }
        ],
    }

    view = _snapshot_view(report)

    assert view["cases"]["case"]["expected_ranks"] == {"x.py": 3}
    assert view["cases"]["case"]["recall@5"] == 0.5


def test_corpus_drift_separates_stale_and_unindexed(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "kept.md").write_text("kept", encoding="utf-8")
    (tmp_path / "docs" / "added.md").write_text("added", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "ignored.md").write_text("x", encoding="utf-8")

    drift = _corpus_drift(["docs/kept.md", "docs/removed.md"], tmp_path)

    assert drift["stale_examples"] == ["docs/removed.md"]
    assert drift["missing_examples"] == ["docs/added.md"]
    assert drift["stale_in_index"] == 1
    assert drift["missing_from_index"] == 1


def test_corpus_drift_is_skipped_without_paths_or_root(tmp_path: Path) -> None:
    assert _corpus_drift([], tmp_path) == {"checked": False}
    assert _corpus_drift(["a.md"], tmp_path / "missing") == {"checked": False}
