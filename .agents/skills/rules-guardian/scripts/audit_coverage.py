#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "rank-bm25==0.2.2",
#     "nltk==3.9.1",
# ]
# ///
"""
audit_coverage — Test whether a skill's references answer expected questions.

This is the "blind reader" for self-improving documentation skills.
It reads evals/coverage_queries.json, runs each query through the
skill's own search_refs.py, and classifies results as:

  COVERED  — top result scores above threshold (references answer this)
  WEAK     — some results but low confidence (references mention this
             but don't answer clearly)
  GAP      — nothing relevant found (references don't cover this topic)

The gap report tells you exactly which topics need new or improved
reference sections. Run it after adding references, after user reports
of missing information, or periodically to catch drift.

Usage:
    uv run audit_coverage.py <skill_dir>
    uv run audit_coverage.py <skill_dir> --json
    uv run audit_coverage.py <skill_dir> --log
    uv run audit_coverage.py <skill_dir> --threshold 2.0

Exit codes:
    0  All queries covered or weak (no gaps)
    1  One or more gaps found
    2  Input error
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def load_coverage_queries(skill_dir: Path) -> list[dict]:
    """Load coverage queries from evals/coverage_queries.json."""
    queries_path = skill_dir / "evals" / "coverage_queries.json"
    if not queries_path.exists():
        print(f"ERROR: {queries_path} not found", file=sys.stderr)
        print(
            "Create it with questions your references should answer.", file=sys.stderr
        )
        sys.exit(2)

    data = json.loads(queries_path.read_text(encoding="utf-8"))
    queries = data.get("queries", [])
    if not queries:
        print("ERROR: No queries in coverage_queries.json", file=sys.stderr)
        sys.exit(2)
    return queries


def run_search(skill_dir: Path, query: str, k: int = 3) -> list | dict | None:
    """Run search_refs.py (mdsearch v34) and parse JSON output."""
    search_script = skill_dir / "scripts" / "search_refs.py"
    if not search_script.exists():
        print(f"ERROR: {search_script} not found", file=sys.stderr)
        sys.exit(2)

    refs_dir = skill_dir / "references"
    if not refs_dir.is_dir():
        print(f"ERROR: {refs_dir} not found", file=sys.stderr)
        sys.exit(2)

    try:
        result = subprocess.run(
            [
                "uv",
                "run",
                str(search_script),
                "search",
                query,
                str(refs_dir),
                "--json",
                "--top-k",
                str(k),
                "-q",
            ],
            capture_output=True,
            text=True,
            timeout=600,
        )
    except FileNotFoundError:
        # Fall back to python if uv not available
        result = subprocess.run(
            [
                sys.executable,
                str(search_script),
                "search",
                query,
                str(refs_dir),
                "--json",
                "--top-k",
                str(k),
                "-q",
            ],
            capture_output=True,
            text=True,
            timeout=600,
        )

    if result.returncode == 2:
        # Input error from search script
        return None

    # Exit code 1 means no results above threshold — that's a GAP
    if result.returncode == 1:
        return []

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def classify_result(search_output: list | dict | None, threshold: float) -> str:
    """Classify search result as COVERED, WEAK, or GAP."""
    if not search_output:
        return "GAP"

    if isinstance(search_output, dict):
        results = search_output.get("results", [])
    else:
        results = search_output

    if not results:
        return "GAP"

    top_score = results[0].get("score", 0.0)
    if top_score >= threshold:
        return "COVERED"
    elif top_score > 0:
        return "WEAK"
    else:
        return "GAP"


def main():
    parser = argparse.ArgumentParser(
        description="Audit reference coverage against expected queries"
    )
    parser.add_argument("skill_dir", type=Path, help="Path to the skill directory")
    parser.add_argument(
        "--json", action="store_true", dest="json_output", help="Output results as JSON"
    )
    parser.add_argument(
        "--log", action="store_true", help="Append results to COVERAGE_LOG.md"
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=1.5,
        help="BM25 score threshold for COVERED (default: 1.5)",
    )
    parser.add_argument(
        "-k",
        type=int,
        default=3,
        help="Number of search results per query (default: 3)",
    )
    args = parser.parse_args()

    skill_dir = args.skill_dir.resolve()
    if not skill_dir.is_dir():
        print(f"ERROR: {skill_dir} is not a directory", file=sys.stderr)
        sys.exit(2)

    queries = load_coverage_queries(skill_dir)

    # ── Run each query through search ────────────────────────────
    results = []
    for entry in queries:
        query_text = entry.get("query", "")
        expected_ref = entry.get("expected_ref")
        category = entry.get("category", "general")

        if not query_text:
            continue

        search_output = run_search(skill_dir, query_text, k=args.k)
        classification = classify_result(search_output, args.threshold)

        # Check if the expected reference file was in the results
        matched_expected = False
        top_file = None
        top_score = 0.0
        if search_output:
            results_list = (
                search_output.get("results", [])
                if isinstance(search_output, dict)
                else search_output
            )
            if results_list:
                top_result = results_list[0]
                top_file = top_result.get("file_path", "")
                top_score = top_result.get("score", 0.0)
                if expected_ref:
                    matched_expected = any(
                        expected_ref in r.get("file_path", "") for r in results_list
                    )

        results.append(
            {
                "query": query_text,
                "category": category,
                "status": classification,
                "top_score": round(top_score, 3),
                "top_file": top_file,
                "expected_ref": expected_ref,
                "matched_expected": matched_expected if expected_ref else None,
            }
        )

    # ── Summarize ────────────────────────────────────────────────
    covered = [r for r in results if r["status"] == "COVERED"]
    weak = [r for r in results if r["status"] == "WEAK"]
    gaps = [r for r in results if r["status"] == "GAP"]
    misrouted = [
        r
        for r in results
        if r["expected_ref"] and not r["matched_expected"] and r["status"] != "GAP"
    ]

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_queries": len(results),
        "covered": len(covered),
        "weak": len(weak),
        "gaps": len(gaps),
        "misrouted": len(misrouted),
        "coverage_pct": round(len(covered) / len(results) * 100, 1) if results else 0,
        "threshold": args.threshold,
    }

    # ── Output ───────────────────────────────────────────────────
    if args.json_output:
        output = {"summary": summary, "results": results}
        print(json.dumps(output, indent=2))
    else:
        # Human-readable report
        print(f"Coverage Audit — {skill_dir.name}")
        print(f"{'=' * 50}")
        print(
            f"Queries: {summary['total_queries']}  "
            f"Covered: {summary['covered']}  "
            f"Weak: {summary['weak']}  "
            f"Gaps: {summary['gaps']}  "
            f"Coverage: {summary['coverage_pct']}%"
        )
        print()

        if gaps:
            print("GAPS (references don't cover these topics):")
            for r in gaps:
                print(f"  ✗ [{r['category']}] {r['query']}")
            print()

        if weak:
            print("WEAK (mentioned but not clearly answered):")
            for r in weak:
                print(
                    f"  ~ [{r['category']}] {r['query']}  "
                    f"(best: {r['top_score']} in {r['top_file']})"
                )
            print()

        if misrouted:
            print("MISROUTED (found, but not in expected reference):")
            for r in misrouted:
                print(f"  ? [{r['category']}] {r['query']}")
                print(f"    expected: {r['expected_ref']}  found in: {r['top_file']}")
            print()

        if not gaps and not weak:
            print("All queries covered.")

    # ── Log to COVERAGE_LOG.md ───────────────────────────────────
    if args.log:
        log_path = skill_dir / "COVERAGE_LOG.md"
        is_new = not log_path.exists()

        with open(log_path, "a", encoding="utf-8") as f:
            if is_new:
                f.write("# Coverage Audit Log\n\n")
                f.write(
                    "Auto-generated by audit_coverage.py. Each entry "
                    "records which queries\nthe skill's references "
                    "answered (COVERED), partially answered (WEAK),\n"
                    "or missed entirely (GAP).\n\n---\n\n"
                )

            f.write(f"## {summary['timestamp'][:10]}\n\n")
            f.write(
                f"Coverage: {summary['coverage_pct']}% "
                f"({summary['covered']}/{summary['total_queries']})\n\n"
            )

            if gaps:
                f.write("**Gaps:**\n")
                for r in gaps:
                    f.write(f"- [{r['category']}] {r['query']}\n")
                f.write("\n")

            if weak:
                f.write("**Weak:**\n")
                for r in weak:
                    f.write(
                        f"- [{r['category']}] {r['query']} (score: {r['top_score']})\n"
                    )
                f.write("\n")

            f.write("---\n\n")

        print(f"Logged to {log_path}")

    # ── Exit code: 1 if any gaps, 0 otherwise ────────────────────
    sys.exit(1 if gaps else 0)


if __name__ == "__main__":
    main()
