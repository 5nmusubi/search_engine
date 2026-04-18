#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "fugashi[unidic-lite]>=1.4",
#     "rank-bm25>=0.2",
#     "sentence-transformers>=4.0",
#     "jamdict>=0.1a11",
#     "jamdict-data>=1.5",
#     "nltk>=3.9",
#     "torch>=2.0",
#     "transformers>=4.40",
#     "sentencepiece>=0.1",
#     "abbreviations>=0.2",
#     "abbreviation-extractor>=0.1",
#     "llama-cpp-python>=0.3",
#     "huggingface-hub>=0.20",
#     "numpy>=1.24",
#     "ahocorasick-rs>=0.22",
#     "unidic-lite",
# ]
# ///
"""
bench_runner.py — Performance benchmark for mdsearch versions.

Measures:
  1. Load time       — SearchEngine.build() wall-clock time
  2. Per-query latency — retrieval_ms + rerank_ms from _debug
  3. Accuracy         — Hit@1, Hit@3, Hit@5, MRR@5

Results are always saved as JSON to:
  benchmarks/results/<version_name>/<mode>_<timestamp>.json

Usage:
  uv run --script tests/bench_runner.py versions/v34_baseline.py
  uv run --script tests/bench_runner.py versions/v34_baseline.py --mode bm25_only
  uv run --script tests/bench_runner.py versions/v34_baseline.py --mode bm25_translate
  uv run --script tests/bench_runner.py versions/v34_baseline.py --mode full

  # via Makefile:
  make bench-run TARGET=versions/v34_baseline.py
  make bench-run TARGET=versions/v34_baseline.py MODE=bm25_only
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
import time
from pathlib import Path

# ── Resolve project root (tests/ is one level below root) ──────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARKS_DIR = PROJECT_ROOT / "benchmarks"
RESULTS_DIR = BENCHMARKS_DIR / "results"
DEFAULT_QUERIES = BENCHMARKS_DIR / "queries.json"
DEFAULT_TEST_DATA = PROJECT_ROOT / "test_data"
DEFAULT_CACHE = PROJECT_ROOT / ".cache"

# ── Mode presets ────────────────────────────────────────────────────────
MODES = {
    "bm25_only": {"no_rerank": True, "no_dense": True, "no_translate": True},
    "bm25_translate": {"no_rerank": True, "no_dense": True, "no_translate": False},
    "full": {"no_rerank": False, "no_dense": False, "no_translate": False},
}


# ── Dynamic import ──────────────────────────────────────────────────────
def load_module(script_path: Path):
    """Dynamically import a .py file as a module."""
    spec = importlib.util.spec_from_file_location("mdsearch_target", script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {script_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mdsearch_target"] = mod
    spec.loader.exec_module(mod)
    return mod


# ── Accuracy helpers ────────────────────────────────────────────────────
def find_rank(results: list[dict], target_substring: str) -> int | None:
    """Return 1-based rank of first result whose body/title/breadcrumb contains target."""
    target_lower = target_substring.lower()
    for r in results:
        body = (r.get("body", "") or "").lower()
        title = (r.get("title", "") or "").lower()
        breadcrumb = (r.get("breadcrumb", "") or "").lower()
        if target_lower in body or target_lower in title or target_lower in breadcrumb:
            return r["rank"]
    return None


def compute_metrics(ranks: list[int | None], k_values: list[int] = [1, 3, 5]) -> dict:
    """Compute Hit@K and MRR@K from a list of ranks (None = miss)."""
    n = len(ranks)
    if n == 0:
        return {}
    metrics: dict[str, float] = {}
    for k in k_values:
        hits = sum(1 for r in ranks if r is not None and r <= k)
        metrics[f"hit@{k}"] = hits
        metrics[f"hit@{k}_pct"] = round(hits / n * 100, 1)
    mrr_k = max(k_values)
    rr_sum = 0.0
    for r in ranks:
        if r is not None and r <= mrr_k:
            rr_sum += 1.0 / r
    metrics[f"mrr@{mrr_k}"] = round(rr_sum / n, 4)
    return metrics


def latency_stats(latencies: list[float]) -> dict:
    """Compute latency statistics."""
    if not latencies:
        return {}
    s = sorted(latencies)
    return {
        "min_ms": round(s[0], 1),
        "median_ms": round(statistics.median(s), 1),
        "p95_ms": round(s[int(len(s) * 0.95)], 1),
        "max_ms": round(s[-1], 1),
        "mean_ms": round(statistics.mean(s), 1),
        "total_s": round(sum(s) / 1000, 1),
    }


# ── Main ────────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark a mdsearch version against queries.json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Modes:\n  bm25_only       BM25 only (no rerank, no dense, no translate)\n"
               "  bm25_translate  BM25 + translation (no rerank, no dense)\n"
               "  full            Full pipeline (BM25 + translate + rerank + dense)\n",
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=str(PROJECT_ROOT / "search_refs.py"),
        help="Path to search_refs.py version to test",
    )
    parser.add_argument(
        "--mode", choices=list(MODES.keys()), default="bm25_only",
        help="Test mode preset (default: bm25_only)",
    )
    parser.add_argument("--queries", default=str(DEFAULT_QUERIES))
    parser.add_argument("--test-data", default=str(DEFAULT_TEST_DATA))
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--quiet", "-q", action="store_true",
        help="Suppress per-query output",
    )
    args = parser.parse_args()

    target_path = Path(args.target).resolve()
    queries_path = Path(args.queries).resolve()
    test_data = Path(args.test_data).resolve()

    for label, p in [("Target", target_path), ("Queries", queries_path), ("Test data", test_data)]:
        if not p.exists():
            print(f"ERROR: {label} not found: {p}", file=sys.stderr)
            sys.exit(1)

    # Resolve mode flags
    mode_flags = MODES[args.mode]
    no_rerank = mode_flags["no_rerank"]
    no_dense = mode_flags["no_dense"]
    no_translate = mode_flags["no_translate"]

    # Load queries
    with open(queries_path) as f:
        qdata = json.load(f)
    queries = qdata["queries"]

    version_name = target_path.stem  # e.g. "v34_baseline"
    ts = time.strftime("%Y%m%d_%H%M%S")

    print("=" * 70)
    print(f" mdsearch Benchmark Runner")
    print("=" * 70)
    print(f"  Target:     {target_path.name}")
    print(f"  Version:    {version_name}")
    print(f"  Mode:       {args.mode}")
    print(f"  Queries:    {len(queries)} from {queries_path.name}")
    print(f"  Corpus:     {test_data}")
    print(f"  Rerank:     {'OFF' if no_rerank else 'ON'}")
    print(f"  Dense:      {'OFF' if no_dense else 'ON'}")
    print(f"  Translate:  {'OFF' if no_translate else 'ON'}")
    print(f"  Top-K:      {args.top_k}")
    print()

    # ── Phase 1: Load ──
    print("─" * 70)
    print(" Phase 1: Loading engine...")
    mod = load_module(target_path)

    t_load_start = time.perf_counter()
    engine = mod.SearchEngine.build(test_data, cache_dir=Path(args.cache_dir))
    t_load_s = time.perf_counter() - t_load_start
    n_chunks = len(engine.chunks)
    print(f"  ✓ Engine loaded in {t_load_s:.2f}s ({n_chunks} chunks)")
    print()

    # ── Phase 2: Run queries ──
    print("─" * 70)
    print(f" Phase 2: Running {len(queries)} queries...")
    print()

    ranks: list[int | None] = []
    latencies: list[float] = []
    details: list[dict] = []

    for i, q in enumerate(queries, 1):
        query_text = q["query"]
        target_sub = q["target_substring"]

        t0 = time.perf_counter()
        hits = engine.query(
            query_text,
            top_k=args.top_k,
            no_rerank=no_rerank,
            no_dense=no_dense,
            no_translate=no_translate,
        )
        lat_ms = (time.perf_counter() - t0) * 1000

        rank = find_rank(hits, target_sub)
        ranks.append(rank)
        latencies.append(lat_ms)

        debug = hits[0].get("_debug", {}) if hits else {}
        direction = q.get("direction", "?")
        difficulty = q.get("difficulty", "?")

        details.append({
            "idx": i,
            "query": query_text,
            "target": target_sub,
            "source_doc": q.get("source_doc", ""),
            "direction": direction,
            "difficulty": difficulty,
            "rank": rank,
            "latency_ms": round(lat_ms, 1),
            "retrieval_ms": debug.get("retrieval_ms", 0),
            "rerank_ms": debug.get("rerank_ms", 0),
            "pretok_injected": debug.get("pretok_injected", []),
            "translated": debug.get("translated", False),
        })

        if not args.quiet:
            icon = "✓" if rank and rank <= 5 else "✗"
            status = f"rank={rank}" if rank else "MISS"
            print(
                f"  {icon} [{i:3d}/{len(queries)}] {status:>8s}  "
                f"{lat_ms:7.0f}ms  {direction:6s} [{difficulty:6s}]  "
                f"{query_text[:45]}"
            )

    # ── Phase 3: Results ──
    print()
    print("=" * 70)
    print(" RESULTS")
    print("=" * 70)

    metrics = compute_metrics(ranks)
    n = len(queries)
    lstats = latency_stats(latencies)

    print(f"\n  Accuracy ({n} queries):")
    print(f"    Hit@1:  {metrics['hit@1']:3d}/{n}  ({metrics['hit@1_pct']:.1f}%)")
    print(f"    Hit@3:  {metrics['hit@3']:3d}/{n}  ({metrics['hit@3_pct']:.1f}%)")
    print(f"    Hit@5:  {metrics['hit@5']:3d}/{n}  ({metrics['hit@5_pct']:.1f}%)")
    print(f"    MRR@5:  {metrics['mrr@5']:.4f}")

    print(f"\n  Timing:")
    print(f"    Load time:     {t_load_s:.2f}s")
    print(f"    Latency (ms):  min={lstats['min_ms']}  "
          f"median={lstats['median_ms']}  "
          f"p95={lstats['p95_ms']}  "
          f"max={lstats['max_ms']}  "
          f"mean={lstats['mean_ms']}")
    print(f"    Total query:   {lstats['total_s']}s")

    # Direction breakdown
    for direction in ["JA→EN", "EN→JA"]:
        subset = [d for d in details if d["direction"] == direction]
        if subset:
            sub_ranks = [d["rank"] for d in subset]
            sub_lats = [d["latency_ms"] for d in subset]
            sub_m = compute_metrics(sub_ranks)
            print(f"\n  {direction} ({len(subset)} queries):")
            print(f"    Hit@1: {sub_m['hit@1_pct']:.1f}%  "
                  f"Hit@5: {sub_m['hit@5_pct']:.1f}%  "
                  f"MRR@5: {sub_m['mrr@5']:.4f}  "
                  f"median: {statistics.median(sub_lats):.0f}ms")

    # Difficulty breakdown
    for diff in ["easy", "medium", "hard"]:
        subset = [d for d in details if d["difficulty"] == diff]
        if subset:
            sub_m = compute_metrics([d["rank"] for d in subset])
            print(f"\n  [{diff}] ({len(subset)} queries):")
            print(f"    Hit@1: {sub_m['hit@1_pct']:.1f}%  "
                  f"Hit@5: {sub_m['hit@5_pct']:.1f}%  "
                  f"MRR@5: {sub_m['mrr@5']:.4f}")

    # Misses
    misses = [d for d in details if d["rank"] is None or d["rank"] > 5]
    if misses:
        print(f"\n  Misses ({len(misses)}):")
        for d in misses:
            rank_str = f"rank={d['rank']}" if d["rank"] else "MISS"
            print(f"    [{d['idx']:3d}] {rank_str:>8s}  {d['direction']:6s}  "
                  f"[{d['difficulty']:6s}]  {d['query'][:50]}")

    # ── Always save JSON ──
    result_dir = RESULTS_DIR / version_name
    result_dir.mkdir(parents=True, exist_ok=True)
    json_path = result_dir / f"{args.mode}_{ts}.json"

    output = {
        "version": version_name,
        "target": str(target_path.name),
        "mode": args.mode,
        "timestamp": ts,
        "config": {
            "queries": n,
            "corpus": str(test_data),
            "chunks": n_chunks,
            "rerank": not no_rerank,
            "dense": not no_dense,
            "translate": not no_translate,
            "top_k": args.top_k,
        },
        "metrics": metrics,
        "load_time_s": round(t_load_s, 2),
        "latency": lstats,
        "details": details,
    }
    with open(json_path, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\n  ✓ Results saved to {json_path.relative_to(PROJECT_ROOT)}")
    print()


if __name__ == "__main__":
    main()
