"""Run the curated retrieval baseline against a live Rika API.

Start the API, index the repository as one project (ZIP upload is the easiest
way), then run from ``backend/``:

    ..\\.venv\\Scripts\\python.exe -m evaluation.run_retrieval_eval \\
        --project-id <project-uuid> --snapshot ../.tools/baseline.json

Two things make the numbers reviewable rather than memorable. The run records
the corpus inventory (document and chunk counts plus a hash of the indexed
paths), because the index is an uploaded snapshot and a run against a different
snapshot is not comparable. And with ``--snapshot`` each case's metrics and the
rank of every expected item are stored and diffed against the previous run, so a
change that trades one case against another is visible instead of hiding in the
aggregate.

No reranker is applied here; this measures the configured retrieval pipeline.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx

from app.retrieval.evaluation import (
    CaseMetrics,
    ExpectedEvidence,
    evaluate_case,
    expected_ranks,
    summarise,
)

DEFAULT_CASES = Path(__file__).with_name("retrieval_cases.json")
DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_VERSION = 1
# Metrics move in steps of 1/expected_items; smaller than this is noise.
METRIC_FLOOR = 0.0005
# Directories that are never part of an upload, so their files are not "missing"
# from the index when the harness compares it with the working tree.
IGNORED_DIRECTORIES = {
    ".git",
    ".tools",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "storage",
}
DRIFT_EXAMPLES = 5


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-id",
        required=True,
        help="Project whose indexed chunks are searched.",
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="API origin (default: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=DEFAULT_CASES,
        help="Curated case file (default: retrieval_cases.json).",
    )
    parser.add_argument(
        "--mode",
        choices=("hybrid", "vector", "keyword"),
        default=None,
        help="Override each case's mode, for a vector/keyword baseline run.",
    )
    parser.add_argument(
        "--coverage",
        action="store_true",
        help=(
            "Measure the bounded coverage pass instead of the single-pass "
            "baseline (adds follow-up queries for uncovered parts of a query)."
        ),
    )
    parser.add_argument(
        "--k",
        type=int,
        default=10,
        help="Precision cutoff (1-50, default: 10). Recall@5/10 are always reported.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="HTTP timeout in seconds.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path for the JSON report.",
    )
    parser.add_argument(
        "--diagnose-depth",
        type=int,
        default=0,
        metavar="DEPTH",
        help=(
            "Also fetch DEPTH results per case (11-50) and report the best "
            "rank of each expected item; 0 disables. Metrics still come from "
            "the normal request, so recall is unaffected."
        ),
    )
    parser.add_argument(
        "--snapshot",
        type=Path,
        default=None,
        metavar="PATH",
        help=(
            "Compare this run case-by-case against the snapshot at PATH. When "
            "the file does not exist it is written instead."
        ),
    )
    parser.add_argument(
        "--update-snapshot",
        action="store_true",
        help="Overwrite an existing snapshot with this run.",
    )
    parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help=(
            "Exit 1 when the snapshot comparison finds a case that got worse, "
            "or when the corpus changed since the snapshot."
        ),
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=DEFAULT_REPO_ROOT,
        help=(
            "Working tree to compare with the index, to warn when the uploaded "
            "snapshot has drifted from the repository."
        ),
    )
    parser.add_argument(
        "--min-reference-accuracy",
        type=float,
        default=None,
        metavar="TARGET",
        help="Exit 1 when reference resolution accuracy is below TARGET.",
    )
    parser.add_argument(
        "--min-recall",
        type=float,
        default=None,
        metavar="TARGET",
        help=(
            "Exit 1 when aggregate Recall@5 is below TARGET, e.g. 0.85. "
            "Use it as a regression gate on a full-repository index."
        ),
    )
    parser.add_argument(
        "--min-precision",
        type=float,
        default=None,
        metavar="TARGET",
        help=(
            "Exit 1 when aggregate precision is below TARGET. Precision is the "
            "share of returned chunks that cite expected evidence, so it is the "
            "counterweight to recall when a change floods the context."
        ),
    )
    args = parser.parse_args()
    if not 1 <= args.k <= 50:
        parser.error("--k must be between 1 and 50")
    if args.diagnose_depth and not 11 <= args.diagnose_depth <= 50:
        parser.error("--diagnose-depth must be between 11 and 50, or 0")
    if args.update_snapshot and args.snapshot is None:
        parser.error("--update-snapshot requires --snapshot")
    return args


async def run(args: argparse.Namespace) -> dict[str, Any]:
    payload = json.loads(args.cases.read_text(encoding="utf-8"))
    cases = payload["cases"] if isinstance(payload, dict) else payload
    rows: list[dict[str, Any]] = []
    reference_rows: list[dict[str, Any]] = []
    metrics: list[CaseMetrics] = []

    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"), timeout=args.timeout
    ) as client:
        corpus = await _read_corpus(client, args.project_id)
        for case in cases:
            if case.get("kind") == "reference":
                # Reference cases exercise the deterministic resolver, not
                # ranking, so they never enter the recall aggregate.
                reference_rows.append(
                    await _resolve_reference(client, args.project_id, case)
                )
                continue
            mode = args.mode or case.get("mode", "hybrid")
            request: dict[str, Any] = {
                "query": case["query"],
                "mode": mode,
                "limit": max(args.k, 10),
            }
            if case.get("filters"):
                request["filters"] = case["filters"]
            if args.coverage:
                request["coverage"] = True

            response = await client.post(
                f"/api/v1/projects/{args.project_id}/search", json=request
            )
            response.raise_for_status()
            body = response.json()
            results = body["items"]
            expected = [
                ExpectedEvidence.from_mapping(item)
                for item in case["expected"]
            ]
            case_metrics = evaluate_case(results, expected, k=args.k)
            # A case with no expected evidence asks about something the corpus
            # cannot answer. Recall would be 1.0 by definition, so it is
            # reported for inspection but never averaged into the aggregate.
            scored = bool(expected)
            if scored:
                metrics.append(case_metrics)
            row: dict[str, Any] = {
                "id": case["id"],
                "query": case["query"],
                "mode": mode,
                "expected": [item for item in case["expected"]],
                "notes": case.get("notes"),
                "scored": scored,
                "returned": len(results),
                **case_metrics.as_dict(),
            }
            if args.coverage:
                row["coverage"] = body.get("coverage")
            if args.diagnose_depth and expected:
                deep = await client.post(
                    f"/api/v1/projects/{args.project_id}/search",
                    json={**request, "limit": args.diagnose_depth},
                )
                deep.raise_for_status()
                row["expected_ranks"] = expected_ranks(
                    deep.json()["items"], expected
                )
            if not scored:
                # Recall against no expectations is not a measurement; report
                # it as absent instead of a perfect score.
                row["recall@5"] = None
                row["recall@10"] = None
            rows.append(row)

    aggregate = summarise(metrics)
    rank_rows = [
        item for row in rows for item in row.get("expected_ranks", [])
    ]
    if rank_rows:
        aggregate["diagnostics"] = {
            "expected_items": len(rank_rows),
            "in_top_5": sum(1 for item in rank_rows if 1 <= item["rank"] <= 5),
            "in_top_10": sum(1 for item in rank_rows if 1 <= item["rank"] <= 10),
            "ranked_after_10": sum(1 for item in rank_rows if item["rank"] > 10),
            "not_retrieved": sum(1 for item in rank_rows if item["rank"] == 0),
        }
    correct_references = sum(1 for row in reference_rows if row["correct"])
    aggregate["reference_cases"] = len(reference_rows)
    aggregate["reference_accuracy"] = (
        round(correct_references / len(reference_rows), 3)
        if reference_rows
        else None
    )
    drift = _corpus_drift(corpus["paths"], args.repo_root)
    report = {
        "project_id": args.project_id,
        "base_url": args.base_url,
        "mode_override": args.mode,
        "coverage": args.coverage,
        "corpus": {key: corpus[key] for key in corpus if key != "paths"},
        "corpus_drift": drift,
        "cases": rows,
        "scored_cases": len(metrics),
        "diagnostic_cases": len(rows) - len(metrics),
        "reference_cases": reference_rows,
        "aggregate": aggregate,
    }
    if args.snapshot:
        report["snapshot"] = _handle_snapshot(args, report)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return report


async def _read_corpus(
    client: httpx.AsyncClient, project_id: str
) -> dict[str, Any]:
    """Fetch the index inventory; a missing endpoint is reported, not fatal."""
    response = await client.get(f"/api/v1/projects/{project_id}/corpus")
    if response.status_code == 404:
        return {"available": False, "paths": []}
    response.raise_for_status()
    body = response.json()
    return {"available": True, **body}


def _corpus_drift(paths: list[str], repo_root: Path) -> dict[str, Any]:
    """Compare the indexed paths with the working tree.

    The index is an upload, so it can describe an older commit. This is
    advisory: ingestion deliberately skips files, so a difference is a prompt
    to look, not a failure.
    """
    if not paths or not repo_root.is_dir():
        return {"checked": False}

    indexed = set(paths)
    suffixes = {Path(path).suffix.lower() for path in paths if Path(path).suffix}
    on_disk: set[str] = set()
    for path in repo_root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in suffixes:
            continue
        relative = path.relative_to(repo_root)
        if any(part in IGNORED_DIRECTORIES for part in relative.parts):
            continue
        on_disk.add(relative.as_posix())

    stale = sorted(indexed - on_disk)
    unindexed = sorted(on_disk - indexed)
    return {
        "checked": True,
        "repo_root": str(repo_root),
        "indexed": len(indexed),
        "on_disk": len(on_disk),
        "stale_in_index": len(stale),
        "missing_from_index": len(unindexed),
        "stale_examples": stale[:DRIFT_EXAMPLES],
        "missing_examples": unindexed[:DRIFT_EXAMPLES],
    }


def _snapshot_view(report: dict[str, Any]) -> dict[str, Any]:
    """The stable, diffable part of a run: corpus, aggregate and per case."""
    return {
        "version": SNAPSHOT_VERSION,
        "project_id": report["project_id"],
        "corpus": report["corpus"],
        "aggregate": report["aggregate"],
        "cases": {
            row["id"]: {
                "scored": row["scored"],
                "recall@5": row.get("recall@5"),
                "recall@10": row.get("recall@10"),
                "precision": row.get("precision"),
                "expected_ranks": {
                    item["file_path"]: item["rank"]
                    for item in row.get("expected_ranks", [])
                },
            }
            for row in report["cases"]
        },
    }


def _handle_snapshot(
    args: argparse.Namespace, report: dict[str, Any]
) -> dict[str, Any]:
    """Compare against the stored snapshot, then store this run."""
    current = _snapshot_view(report)
    path: Path = args.snapshot
    if not path.exists() or args.update_snapshot:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(current, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return {"path": str(path), "written": True, "compared": False}

    previous = json.loads(path.read_text(encoding="utf-8"))
    diff = _compare_snapshots(previous, current)
    diff.update({"path": str(path), "written": False, "compared": True})
    path.write_text(
        json.dumps(current, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return diff


def _compare_snapshots(
    previous: dict[str, Any], current: dict[str, Any]
) -> dict[str, Any]:
    """Per-case metric and rank changes, separating regressions from gains."""
    regressions: list[str] = []
    improvements: list[str] = []
    before_cases = previous.get("cases", {})
    after_cases = current.get("cases", {})

    for case_id, after in after_cases.items():
        before = before_cases.get(case_id)
        if before is None:
            improvements.append(f"{case_id}: new case")
            continue
        for metric in ("recall@5", "recall@10", "precision"):
            old, new = before.get(metric), after.get(metric)
            if old is None or new is None:
                continue
            if new < old - METRIC_FLOOR:
                regressions.append(f"{case_id}: {metric} {old:.3f} -> {new:.3f}")
            elif new > old + METRIC_FLOOR:
                improvements.append(f"{case_id}: {metric} {old:.3f} -> {new:.3f}")
        old_ranks = before.get("expected_ranks", {})
        for path, rank in after.get("expected_ranks", {}).items():
            old_rank = old_ranks.get(path)
            if old_rank is None:
                continue
            name = path.rsplit("/", 1)[-1]
            if old_rank == rank:
                continue
            if rank == 0 or (old_rank > 0 and rank > old_rank):
                regressions.append(f"{case_id}: {name} rank {old_rank} -> {rank}")
            else:
                improvements.append(f"{case_id}: {name} rank {old_rank} -> {rank}")

    previous_corpus = previous.get("corpus") or {}
    current_corpus = current.get("corpus") or {}
    corpus_changed = (
        previous_corpus.get("paths_sha256") != current_corpus.get("paths_sha256")
        or previous_corpus.get("chunks") != current_corpus.get("chunks")
    )
    return {
        "corpus_changed": corpus_changed,
        "previous_corpus": previous_corpus,
        "current_corpus": current_corpus,
        "regressions": regressions,
        "improvements": improvements,
    }


async def _resolve_reference(
    client: httpx.AsyncClient, project_id: str, case: dict[str, Any]
) -> dict[str, Any]:
    """Resolve one reference case and score it against the expectation."""
    response = await client.post(
        f"/api/v1/projects/{project_id}/references/resolve",
        json={
            "reference": case["reference"],
            "max_hops": case.get("max_hops", 1),
        },
    )
    response.raise_for_status()
    body = response.json()
    expected = case.get("expected") or []
    expected_path = expected[0].get("file_path") if expected else None
    expected_state = case.get("expect_state", "resolved")
    document = body.get("document") or {}
    correct = body["state"] == expected_state and (
        expected_path is None or document.get("file_path") == expected_path
    )
    return {
        "id": case["id"],
        "kind": "reference",
        "reference": case["reference"],
        "state": body["state"],
        "expected_state": expected_state,
        "matched_by": body.get("matched_by"),
        "file_path": document.get("file_path"),
        "expected_file_path": expected_path,
        "heading": body.get("heading"),
        "candidates": [
            item.get("file_path") for item in body.get("candidates") or []
        ],
        "hops": body.get("hops") or [],
        "stopped": body.get("stopped"),
        "correct": correct,
        "notes": case.get("notes"),
    }


def _report_snapshot(snapshot: dict[str, Any] | None) -> None:
    """Print the corpus and case-level diff so review sees it without a tool."""
    if not snapshot:
        return
    if snapshot.get("written"):
        print(f"snapshot written: {snapshot['path']}", file=sys.stderr)
        return
    if snapshot.get("corpus_changed"):
        before = snapshot.get("previous_corpus", {})
        after = snapshot.get("current_corpus", {})
        print(
            "CORPUS CHANGED: "
            f"{before.get('documents')} docs/{before.get('chunks')} chunks -> "
            f"{after.get('documents')} docs/{after.get('chunks')} chunks",
            file=sys.stderr,
        )
    for line in snapshot.get("regressions", []):
        print(f"  regression: {line}", file=sys.stderr)
    for line in snapshot.get("improvements", []):
        print(f"  improved:   {line}", file=sys.stderr)
    if not snapshot.get("regressions"):
        print("no per-case regressions", file=sys.stderr)


def _report_drift(drift: dict[str, Any]) -> None:
    if not drift.get("checked"):
        return
    if drift["stale_in_index"] or drift["missing_from_index"]:
        print(
            "corpus drift: "
            f"{drift['stale_in_index']} indexed paths missing from the "
            f"repository, {drift['missing_from_index']} repository files not "
            "indexed (re-upload to measure the current tree)",
            file=sys.stderr,
        )


def main() -> int:
    args = parse_args()
    report = asyncio.run(run(args))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    _report_drift(report.get("corpus_drift") or {})
    _report_snapshot(report.get("snapshot"))
    failures: list[str] = []
    if args.min_recall is not None:
        recall = report["aggregate"]["recall@5"]
        if recall < args.min_recall:
            failures.append(
                f"recall@5 {recall:.3f} (target {args.min_recall:.2f})"
            )
    if args.min_precision is not None:
        precision = report["aggregate"]["precision"]
        if precision < args.min_precision:
            failures.append(
                f"precision {precision:.3f} (target {args.min_precision:.2f})"
            )
    if args.min_reference_accuracy is not None:
        accuracy = report["aggregate"].get("reference_accuracy")
        if accuracy is None or accuracy < args.min_reference_accuracy:
            failures.append(
                f"reference accuracy {accuracy} "
                f"(target {args.min_reference_accuracy:.2f})"
            )
    if args.fail_on_regression and report.get("snapshot", {}).get("compared"):
        snapshot = report["snapshot"]
        if snapshot.get("corpus_changed"):
            failures.append("the corpus changed since the snapshot")
        if snapshot.get("regressions"):
            failures.append(
                f"{len(snapshot['regressions'])} case regression(s)"
            )
    if failures:
        print(f"FAIL {'; '.join(failures)}", file=sys.stderr)
        return 1
    print("PASS", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
