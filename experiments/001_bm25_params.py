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
# ]
# ///
"""
Experiment 001: BM25 k1/b Parameter Tuning
==========================================
Grid-search BM25Okapi parameters (k1, b) against the 113-query benchmark.
Also tests BM25L and BM25Plus variants.

The current engine uses k1=1.5, b=0.75 (rank_bm25 defaults).
Our corpus has short, dense technical chunks (~200 tokens avg) with
low length variance → candidates for lower b and tuned k1.

Usage:
    uv run --script experiments/001_bm25_params.py
    make exp-run E=001_bm25_params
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
TARGET = PROJECT_ROOT / "versions" / "v34_baseline.py"

# Grid search parameters
K1_VALUES = [0.5, 0.8, 1.0, 1.2, 1.5, 2.0]
B_VALUES = [0.3, 0.5, 0.65, 0.75, 0.85]
BM25_VARIANTS = ["BM25Okapi", "BM25L", "BM25Plus"]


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
    print(" Experiment 001: BM25 k1/b Parameter Tuning")
    print("=" * 70)

    # Load queries
    queries = json.loads(QUERIES_FILE.read_text())["queries"]
    print(f"  Queries: {len(queries)}")

    # Load the engine module
    mod = load_module(TARGET)

    # Build engine ONCE to get chunks + tokenizer (index is rebuilt per combo)
    print("  Building base engine...")
    engine = mod.SearchEngine.build(TEST_DATA, cache_dir=CACHE_DIR)
    chunks = engine.chunks
    tokenizer = engine._tokenizer
    print(f"  ✓ {len(chunks)} chunks loaded")
    print()

    # Get pre-tokenized docs (shared across all BM25 variants)
    from rank_bm25 import BM25Okapi, BM25L, BM25Plus

    bm25_classes = {"BM25Okapi": BM25Okapi, "BM25L": BM25L, "BM25Plus": BM25Plus}

    # Extract doc tokens once (expensive operation)
    doc_tokens = engine._bm25._doc_tokens
    print(f"  Doc tokens ready ({len(doc_tokens)} docs)")

    results_all: list[dict] = []
    best_score = 0.0
    best_config = ""

    # ── Phase 1: Grid search BM25Okapi k1/b ────────────────────────────
    print()
    print("─" * 70)
    print(f" Phase 1: BM25Okapi grid search ({len(K1_VALUES)}×{len(B_VALUES)} combos)")
    print("─" * 70)
    print(f"  {'k1':>4s}  {'b':>4s}  {'Hit@1':>6s}  {'Hit@5':>6s}  {'MRR@5':>7s}  {'time':>6s}")
    print(f"  {'─'*4}  {'─'*4}  {'─'*6}  {'─'*6}  {'─'*7}  {'─'*6}")

    for k1 in K1_VALUES:
        for b in B_VALUES:
            # Rebuild BM25 with these params
            bm25_idx = BM25Okapi(doc_tokens, k1=k1, b=b)

            t0 = time.perf_counter()
            ranks = []
            for q in queries:
                tokens = tokenizer.tokenize(q["query"])
                # Inject pretok if available
                if engine._pretok:
                    aug_query, injected, _ = engine._pretok.inject(q["query"])
                    if injected:
                        tokens = tokenizer.tokenize(aug_query)
                # Expand tokens
                expanded = engine._expander.expand(tokens)
                import numpy as np
                scores = bm25_idx.get_scores(expanded)
                ranked_idxs = np.argsort(scores)[::-1][:5]
                hits = []
                for rank, idx in enumerate(ranked_idxs, 1):
                    if scores[int(idx)] > 0:
                        c = chunks[int(idx)]
                        hits.append({
                            "rank": rank,
                            "body": c.search_text[:200],
                            "title": c.title,
                            "breadcrumb": c.breadcrumb_text,
                        })
                rank = find_rank(hits, q["target_substring"])
                ranks.append(rank)
            elapsed = time.perf_counter() - t0

            m = compute_metrics(ranks)
            marker = ""
            if m["mrr@5"] > best_score:
                best_score = m["mrr@5"]
                best_config = f"BM25Okapi k1={k1} b={b}"
                marker = " ★"

            is_default = (k1 == 1.5 and b == 0.75)
            default_marker = " ← current" if is_default else ""

            print(
                f"  {k1:4.1f}  {b:4.2f}  "
                f"{m['hit@1_pct']:5.1f}%  {m['hit@5_pct']:5.1f}%  "
                f"{m['mrr@5']:7.4f}  {elapsed:5.1f}s{marker}{default_marker}"
            )

            results_all.append({
                "variant": "BM25Okapi",
                "k1": k1,
                "b": b,
                **m,
                "elapsed_s": round(elapsed, 1),
            })

    # ── Phase 2: BM25L and BM25Plus (with default k1/b) ───────────────
    print()
    print("─" * 70)
    print(" Phase 2: BM25 Variant Comparison (default params)")
    print("─" * 70)

    for variant_name in ["BM25L", "BM25Plus"]:
        bm25_cls = bm25_classes[variant_name]
        # BM25L and BM25Plus use slightly different param names
        try:
            bm25_idx = bm25_cls(doc_tokens, k1=1.5, b=0.75)
        except TypeError:
            bm25_idx = bm25_cls(doc_tokens)

        t0 = time.perf_counter()
        ranks = []
        for q in queries:
            tokens = tokenizer.tokenize(q["query"])
            if engine._pretok:
                aug_query, injected, _ = engine._pretok.inject(q["query"])
                if injected:
                    tokens = tokenizer.tokenize(aug_query)
            expanded = engine._expander.expand(tokens)
            import numpy as np
            scores = bm25_idx.get_scores(expanded)
            ranked_idxs = np.argsort(scores)[::-1][:5]
            hits = []
            for rank, idx in enumerate(ranked_idxs, 1):
                if scores[int(idx)] > 0:
                    c = chunks[int(idx)]
                    hits.append({
                        "rank": rank,
                        "body": c.search_text[:200],
                        "title": c.title,
                        "breadcrumb": c.breadcrumb_text,
                    })
            rank = find_rank(hits, q["target_substring"])
            ranks.append(rank)
        elapsed = time.perf_counter() - t0

        m = compute_metrics(ranks)
        marker = ""
        if m["mrr@5"] > best_score:
            best_score = m["mrr@5"]
            best_config = f"{variant_name} default"
            marker = " ★"

        print(
            f"  {variant_name:12s}  "
            f"Hit@1={m['hit@1_pct']:5.1f}%  Hit@5={m['hit@5_pct']:5.1f}%  "
            f"MRR@5={m['mrr@5']:.4f}  {elapsed:.1f}s{marker}"
        )

        results_all.append({
            "variant": variant_name,
            "k1": 1.5,
            "b": 0.75,
            **m,
            "elapsed_s": round(elapsed, 1),
        })

    # ── Summary ──
    print()
    print("=" * 70)
    print(f" Best: {best_config}  (MRR@5={best_score:.4f})")
    print("=" * 70)

    # Save results
    out_dir = PROJECT_ROOT / "benchmarks" / "results" / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"001_bm25_params_{ts}.json"
    with open(out_path, "w") as f:
        json.dump({
            "experiment": "001_bm25_params",
            "timestamp": ts,
            "best_config": best_config,
            "best_mrr5": best_score,
            "results": results_all,
        }, f, indent=2)
    print(f"  ✓ Results saved to {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
