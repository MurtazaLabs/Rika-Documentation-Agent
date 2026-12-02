"""Run the curated answer-level set against a live Rika API.

Retrieval numbers say the right chunk came back; this asks the chat endpoint the
question and checks the answer itself:

    ..\\.venv\\Scripts\\python.exe -m evaluation.run_answer_eval \\
        --project-id <project-uuid> --output ../.tools/answers.json

Each case is one chat call, so a full run costs a generation per case (roughly
half a minute each on the local model). ``--limit`` runs a prefix for a smoke
test. Scoring is deterministic: expected documents, key facts, and the
``grounded`` flag the API already reports.

Gates: ``--min-fact-coverage`` and ``--min-citation-recall`` exit 1 when the
aggregate is below target, so this can guard a change the way the retrieval
harness does.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from app.retrieval.answer_evaluation import (
    AnswerMetrics,
    evaluate_answer,
    missing_facts,
    summarise_answers,
)

DEFAULT_CASES = Path(__file__).with_name("answer_cases.json")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument(
        "--timeout",
        type=float,
        default=240.0,
        help="Per-answer timeout in seconds (default: 240).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Run only the first N cases (0 = all), for a smoke test.",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--min-fact-coverage",
        type=float,
        default=None,
        metavar="TARGET",
        help="Exit 1 when mean fact coverage is below TARGET.",
    )
    parser.add_argument(
        "--min-citation-recall",
        type=float,
        default=None,
        metavar="TARGET",
        help="Exit 1 when mean citation recall is below TARGET.",
    )
    return parser.parse_args()


async def run(args: argparse.Namespace) -> dict[str, Any]:
    payload = json.loads(args.cases.read_text(encoding="utf-8"))
    cases = payload["cases"] if isinstance(payload, dict) else payload
    if args.limit:
        cases = cases[: args.limit]

    rows: list[dict[str, Any]] = []
    metrics: list[AnswerMetrics] = []

    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"), timeout=args.timeout
    ) as client:
        for case in cases:
            started = time.perf_counter()
            response = await client.post(
                f"/api/v1/projects/{args.project_id}/chat",
                json={"message": case["message"]},
            )
            elapsed = time.perf_counter() - started
            response.raise_for_status()
            body = response.json()
            citations = body.get("citations") or []
            cited_paths = [item.get("file_path", "") for item in citations]
            answer_metrics = evaluate_answer(
                answer=body.get("answer", ""),
                cited_paths=cited_paths,
                expected_paths=case.get("expected_citations", []),
                facts=case.get("key_facts", []),
                grounded=bool(body.get("grounded")),
            )
            metrics.append(answer_metrics)
            rows.append(
                {
                    "id": case["id"],
                    "message": case["message"],
                    "expected_citations": case.get("expected_citations", []),
                    "cited": cited_paths,
                    "key_facts": case.get("key_facts", []),
                    "missing_facts": missing_facts(
                        body.get("answer", ""), case.get("key_facts", [])
                    ),
                    "answer": body.get("answer", ""),
                    "retrieved_chunks": body.get("retrieved_chunks"),
                    "warnings": body.get("warnings"),
                    "elapsed_s": round(elapsed, 1),
                    **answer_metrics.as_dict(),
                }
            )
            print(
                f"  {case['id']}: facts {answer_metrics.fact_coverage:.2f} "
                f"citations {answer_metrics.citation_recall:.2f}/"
                f"{answer_metrics.citation_precision:.2f} "
                f"grounded={answer_metrics.grounded} "
                f"({elapsed:.0f}s)",
                file=sys.stderr,
            )

    aggregate = summarise_answers(metrics)
    report = {
        "project_id": args.project_id,
        "base_url": args.base_url,
        "cases": rows,
        "scored_cases": len(metrics),
        "aggregate": aggregate,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return report


def main() -> int:
    args = parse_args()
    report = asyncio.run(run(args))
    print(json.dumps(report["aggregate"], indent=2, ensure_ascii=False))
    failures: list[str] = []
    if args.min_fact_coverage is not None:
        value = report["aggregate"]["fact_coverage"]
        if value < args.min_fact_coverage:
            failures.append(
                f"fact coverage {value:.3f} (target {args.min_fact_coverage:.2f})"
            )
    if args.min_citation_recall is not None:
        value = report["aggregate"]["citation_recall"]
        if value < args.min_citation_recall:
            failures.append(
                f"citation recall {value:.3f} "
                f"(target {args.min_citation_recall:.2f})"
            )
    if failures:
        print(f"FAIL {'; '.join(failures)}", file=sys.stderr)
        return 1
    print("PASS", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
