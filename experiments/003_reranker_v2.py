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
#     "transformers>=4.48",
#     "sentencepiece>=0.1",
#     "abbreviations>=0.2",
#     "abbreviation-extractor>=0.1",
#     "llama-cpp-python>=0.3",
#     "huggingface-hub>=0.20",
# ]
# ///
"""
Experiment 003: Reranker Model Comparison
=========================================
Compare current CE (hotchpotch/japanese-reranker-cross-encoder-xsmall-v1)
against the newer v2 series (ModernBERT-based, smaller, faster, higher scores).

Tests:
  1. xsmall-v1 (current default) — 100M params, XLM-RoBERTa
  2. xsmall-v2 (ModernBERT 36M) — benchmarks 0.870 avg vs 0.813
  3. tiny-v2 (ModernBERT ~10M) — benchmarks 0.814, GPU 2.1s
  4. mmarco (current --precise) — 117M, multilingual cross-encoder

All models are query-time only — zero index cost.

Usage:
    uv run --script experiments/003_reranker_v2.py
    make exp-run E=003_reranker_v2
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

# ── Config ──────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA = PROJECT_ROOT / "test_data"
QUERIES_FILE = PROJECT_ROOT / "benchmarks" / "queries.json"
CACHE_DIR = PROJECT_ROOT / ".cache"
TARGET = PROJECT_ROOT / "search_refs.py"

RERANKER_MODELS = [
    {
        "name": "xsmall-v1 (current default)",
        "model": "hotchpotch/japanese-reranker-cross-encoder-xsmall-v1",
        "topk": 30,
    },
    {
        "name": "xsmall-v2 (ModernBERT 36M)",
        "model": "hotchpotch/japanese-reranker-xsmall-v2",
        "topk": 30,
    },
    {
        "name": "tiny-v2 (ModernBERT ~10M)",
        "model": "hotchpotch/japanese-reranker-tiny-v2",
        "topk": 30,
    },
    {
        "name": "mmarco (current --precise)",
        "model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        "topk": 15,
    },
]


def load_module(script_path: Path):
    spec = importlib.util.spec_from_file_location("mdsearch_target", script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {script_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mdsearch_target"] = mod
    spec.loader.exec_module(mod)
    return mod


def find_rank(results: list[dict], target_substring: str) -> int | None:
    target_lower = target_substring.lower()
    for r in results:
        body = (r.get("body", "") or "").lower()
        title = (r.get("title", "") or "").lower()
        breadcrumb = (r.get("breadcrumb", "") or "").lower()
        if target_lower in body or target_lower in title or target_lower in breadcrumb:
            return r["rank"]
    return None


def compute_metrics(ranks: list[int | None]) -> dict:
    n = len(ranks)
    if n == 0:
        return {}
    hit1 = sum(1 for r in ranks if r is not None and r <= 1)
    hit5 = sum(1 for r in ranks if r is not None and r <= 5)
    rr_sum = sum(1.0 / r for r in ranks if r is not None and r <= 5)
    return {
        "hit@1": hit1,
        "hit@1_pct": round(hit1 / n * 100, 1),
        "hit@5": hit5,
        "hit@5_pct": round(hit5 / n * 100, 1),
        "mrr@5": round(rr_sum / n, 4),
    }


def main() -> None:
    print("=" * 70)
    print(" Experiment 003: Reranker Model Comparison")
    print("=" * 70)

    queries = json.loads(QUERIES_FILE.read_text())["queries"]
    print(f"  Queries: {len(queries)}")

    mod = load_module(TARGET)

    # Build engine once (shared across all reranker tests)
    print("  Building engine...")
    engine = mod.SearchEngine.build(TEST_DATA, cache_dir=CACHE_DIR)
    chunks = engine.chunks
    print(f"  ✓ {len(chunks)} chunks")
    print()

    results_all: list[dict] = []

    # ── First: get BM25 candidates for all queries (shared) ──
    print("  Pre-computing BM25 candidates for all queries...")
    bm25_results: list[tuple[str, list[tuple[int, float]]]] = []

    for q in queries:
        # Run BM25 directly to get candidates
        query_text = q["query"]
        # Apply pretok injection first (as the pipeline does)
        if engine._pretok:
            query_text, _, _ = engine._pretok.inject(query_text)
        tokens = engine._tokenizer.tokenize(query_text)
        expanded = engine._expander.expand(tokens)
        candidates = engine._bm25.search(expanded, top_k=30)
        bm25_results.append((q["query"], candidates))

    print(f"  ✓ {len(bm25_results)} queries pre-computed")
    print()

    # ── Test each reranker ──
    for model_info in RERANKER_MODELS:
        name = model_info["name"]
        model_id = model_info["model"]
        topk = model_info["topk"]

        print("─" * 70)
        print(f" {name}")
        print(f" Model: {model_id}")
        print("─" * 70)

        # Load reranker
        print("  Loading reranker...")
        t_load = time.perf_counter()
        try:
            reranker = mod.Reranker(model=model_id)
        except Exception as e:
            print(f"  ✗ Failed to load: {e}")
            continue
        load_s = time.perf_counter() - t_load
        print(f"  ✓ Loaded in {load_s:.1f}s")

        ranks: list[int | None] = []
        latencies: list[float] = []
        direction_ranks: dict[str, list[int | None]] = {"JA→EN": [], "EN→JA": []}

        for i, (q, (query_text, candidates)) in enumerate(zip(queries, bm25_results)):
            # Get candidate indices (top `topk`)
            candidate_indices = [idx for idx, _ in candidates[:topk]]

            t0 = time.perf_counter()
            if candidate_indices:
                reranked = reranker.rerank(
                    query_text, chunks, candidate_indices, top_k=5
                )
            else:
                reranked = []
            latency_ms = (time.perf_counter() - t0) * 1000
            latencies.append(latency_ms)

            # Build result list for rank detection
            hits = []
            for rank, (idx, score) in enumerate(reranked, 1):
                c = chunks[idx]
                hits.append({
                    "rank": rank,
                    "body": c.search_text[:500],
                    "title": c.title,
                    "breadcrumb": c.breadcrumb_text,
                })
            r = find_rank(hits, q["target_substring"])
            ranks.append(r)
            direction_ranks[q["direction"]].append(r)

        m = compute_metrics(ranks)
        import statistics

        med_lat = statistics.median(latencies) if latencies else 0
        p95_lat = (
            sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0
        )

        print(f"  Results:")
        print(f"    Hit@1: {m['hit@1_pct']:5.1f}%   Hit@5: {m['hit@5_pct']:5.1f}%   MRR@5: {m['mrr@5']:.4f}")
        print(f"    Latency:  median={med_lat:.0f}ms  p95={p95_lat:.0f}ms")

        for direction in ["JA→EN", "EN→JA"]:
            dm = compute_metrics(direction_ranks[direction])
            print(f"    {direction}: Hit@1={dm['hit@1_pct']:5.1f}%  Hit@5={dm['hit@5_pct']:5.1f}%  MRR@5={dm['mrr@5']:.4f}")

        results_all.append({
            "name": name,
            "model": model_id,
            "topk": topk,
            "load_s": round(load_s, 1),
            "median_ms": round(med_lat, 0),
            "p95_ms": round(p95_lat, 0),
            **m,
        })
        print()

    # ── Summary table ──
    print("=" * 70)
    print(" Summary")
    print("=" * 70)
    print(f"  {'Model':<35s}  {'Hit@1':>6s}  {'Hit@5':>6s}  {'MRR@5':>7s}  {'Med ms':>7s}")
    print(f"  {'─'*35}  {'─'*6}  {'─'*6}  {'─'*7}  {'─'*7}")
    for r in results_all:
        marker = " ★" if r["mrr@5"] == max(x["mrr@5"] for x in results_all) else ""
        print(
            f"  {r['name']:<35s}  {r['hit@1_pct']:5.1f}%  {r['hit@5_pct']:5.1f}%  "
            f"{r['mrr@5']:7.4f}  {r['median_ms']:6.0f}{marker}"
        )

    # Save
    out_dir = PROJECT_ROOT / "benchmarks" / "results" / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"003_reranker_v2_{ts}.json"
    with open(out_path, "w") as f:
        json.dump({
            "experiment": "003_reranker_v2",
            "timestamp": ts,
            "results": results_all,
        }, f, indent=2)
    print(f"\n  ✓ Results saved to {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
