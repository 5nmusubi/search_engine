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
#     "ahocorasick-rs>=1.0",
# ]
# ///
"""
Experiment 007: Aho-Corasick PreTokInjector
============================================
Replace the O(n×m) PreTokInjector scan (17K keys × query length)
with ahocorasick_rs LeftmostLongest automaton scan (O(n + z)).

Expected: ~1000× speedup for PreTok injection, zero accuracy change
(same matches, same longest-match semantics). This validates the
ahocorasick_rs integration before merging into search_refs.py.

Usage:
    uv run --script experiments/007_aho_pretok.py
    make exp-run E=007_aho_pretok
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


def load_module(script_path: Path):
    spec = importlib.util.spec_from_file_location("mdsearch_target", script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {script_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mdsearch_target"] = mod
    spec.loader.exec_module(mod)
    return mod


class AhoCorasickPreTokInjector:
    """Drop-in replacement for PreTokInjector using ahocorasick_rs.

    Uses LeftmostLongest match mode for greedy non-overlapping matches,
    equivalent to the current sorted-by-length + covered-set approach.
    """

    def __init__(self, original_injector):
        """Build Aho-Corasick automaton from existing PreTokInjector data."""
        from ahocorasick_rs import AhoCorasick, MatchKind

        self._orig = original_injector
        # Extract patterns and translations from original index
        self._patterns: list[str] = []
        self._translations: list[list[str]] = []

        for key, vals in original_injector._index:
            self._patterns.append(key)
            self._translations.append(vals)

        # Build automaton with LeftmostLongest (same as sorted-by-length scan)
        t0 = time.perf_counter()
        self._ac = AhoCorasick(
            self._patterns,
            matchkind=MatchKind.LeftmostLongest,
        )
        build_ms = (time.perf_counter() - t0) * 1000
        print(f"  Aho-Corasick automaton built: {len(self._patterns)} patterns in {build_ms:.1f}ms")

    def inject(self, query_text: str) -> tuple[str, list[str], float]:
        """Same interface as PreTokInjector.inject()."""
        t0 = time.perf_counter()
        MAX_INJECTIONS = 5
        injected: list[str] = []

        # LeftmostLongest returns non-overlapping matches
        matches = self._ac.find_matches_as_indexes(query_text)

        for pattern_idx, _start, _end in matches:
            if len(injected) >= MAX_INJECTIONS:
                break
            translations = self._translations[pattern_idx]
            for t in translations:
                if t not in injected and len(injected) < MAX_INJECTIONS:
                    injected.append(t)

        overhead_ms = (time.perf_counter() - t0) * 1000

        if injected:
            augmented = query_text + " " + " ".join(injected)
        else:
            augmented = query_text

        return augmented, injected, overhead_ms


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


def run_benchmark(
    name: str,
    engine,
    queries: list[dict],
    pretok_fn,
) -> dict:
    """Run benchmark with a given PreTok injection function."""
    print(f"\n{'─'*70}")
    print(f" {name}")
    print(f"{'─'*70}")

    ranks: list[int | None] = []
    pretok_latencies: list[float] = []
    total_latencies: list[float] = []
    direction_ranks: dict[str, list[int | None]] = {"JA→EN": [], "EN→JA": []}

    for q in queries:
        query_text = q["query"]

        t0 = time.perf_counter()

        # PreTok injection
        if pretok_fn:
            query_text, injected, pretok_ms = pretok_fn(query_text)
            pretok_latencies.append(pretok_ms)

        # Tokenize + expand + BM25 + rerank (same pipeline)
        tokens = engine._tokenizer.tokenize(query_text)
        expanded = engine._expander.expand(tokens)
        candidates = engine._bm25.search(expanded, top_k=30)

        if candidates and engine._reranker:
            candidate_indices = [idx for idx, _ in candidates]
            reranked = engine._reranker.rerank(
                q["query"], engine.chunks, candidate_indices, top_k=5
            )
        else:
            reranked = candidates[:5]

        total_ms = (time.perf_counter() - t0) * 1000
        total_latencies.append(total_ms)

        hits = []
        for rank, (idx, score) in enumerate(reranked, 1):
            c = engine.chunks[idx]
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

    med_total = statistics.median(total_latencies) if total_latencies else 0
    p95_total = sorted(total_latencies)[int(len(total_latencies) * 0.95)] if total_latencies else 0

    if pretok_latencies:
        med_pretok = statistics.median(pretok_latencies)
        p95_pretok = sorted(pretok_latencies)[int(len(pretok_latencies) * 0.95)]
        sum_pretok = sum(pretok_latencies)
        print(f"  PreTok:  median={med_pretok:.3f}ms  p95={p95_pretok:.3f}ms  total={sum_pretok:.1f}ms")

    print(f"  Total:   median={med_total:.0f}ms  p95={p95_total:.0f}ms")
    print(f"  Hit@1: {m['hit@1_pct']:5.1f}%   Hit@5: {m['hit@5_pct']:5.1f}%   MRR@5: {m['mrr@5']:.4f}")
    for direction in ["JA→EN", "EN→JA"]:
        dm = compute_metrics(direction_ranks[direction])
        print(f"  {direction}: Hit@1={dm['hit@1_pct']:5.1f}%  Hit@5={dm['hit@5_pct']:5.1f}%  MRR@5={dm['mrr@5']:.4f}")

    return {
        "name": name,
        "median_total_ms": round(med_total, 0),
        "median_pretok_ms": round(statistics.median(pretok_latencies), 3) if pretok_latencies else 0,
        "sum_pretok_ms": round(sum(pretok_latencies), 1) if pretok_latencies else 0,
        **m,
    }


def main() -> None:
    print("=" * 70)
    print(" Experiment 007: Aho-Corasick PreTokInjector")
    print("=" * 70)

    queries = json.loads(QUERIES_FILE.read_text())["queries"]
    print(f"  Queries: {len(queries)}")

    mod = load_module(TARGET)

    print("  Building engine...")
    engine = mod.SearchEngine.build(TEST_DATA, cache_dir=CACHE_DIR)
    print(f"  ✓ {len(engine.chunks)} chunks")

    original_pretok = engine._pretok
    if not original_pretok:
        print("  ✗ No PreTokInjector found in engine, aborting.")
        return

    print(f"  PreTokInjector has {len(original_pretok._index)} entries")
    results_all: list[dict] = []

    # ── A: Current (linear scan) ──
    r_a = run_benchmark(
        "A: Current O(n×m) linear scan",
        engine, queries,
        pretok_fn=original_pretok.inject,
    )
    results_all.append(r_a)

    # ── B: Aho-Corasick LeftmostLongest ──
    ac_pretok = AhoCorasickPreTokInjector(original_pretok)

    # First, verify correctness: same injections for all queries
    print("\n  Verifying match correctness...")
    mismatches = 0
    for q in queries:
        query_text = q["query"]
        _, orig_inj, _ = original_pretok.inject(query_text)
        _, ac_inj, _ = ac_pretok.inject(query_text)
        if orig_inj != ac_inj:
            mismatches += 1
            print(f"    MISMATCH: '{query_text}' → orig={orig_inj} vs ac={ac_inj}")
    if mismatches == 0:
        print(f"  ✓ All {len(queries)} queries produce identical injections")
    else:
        print(f"  ⚠ {mismatches} mismatches found!")

    r_b = run_benchmark(
        "B: Aho-Corasick LeftmostLongest",
        engine, queries,
        pretok_fn=ac_pretok.inject,
    )
    results_all.append(r_b)

    # ── Summary ──
    print()
    print("=" * 70)
    print(" Summary")
    print("=" * 70)
    print(f"  {'Variant':<35s}  {'PreTok ms':>10s}  {'Hit@1':>6s}  {'Hit@5':>6s}  {'MRR@5':>7s}")
    print(f"  {'─'*35}  {'─'*10}  {'─'*6}  {'─'*6}  {'─'*7}")
    for r in results_all:
        print(
            f"  {r['name']:<35s}  {r['sum_pretok_ms']:9.1f}  {r['hit@1_pct']:5.1f}%  "
            f"{r['hit@5_pct']:5.1f}%  {r['mrr@5']:7.4f}"
        )

    if len(results_all) >= 2:
        speedup = results_all[0]["sum_pretok_ms"] / max(results_all[1]["sum_pretok_ms"], 0.001)
        print(f"\n  PreTok speedup: {speedup:.0f}×")

    # Save
    out_dir = PROJECT_ROOT / "benchmarks" / "results" / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"007_aho_pretok_{ts}.json"
    with open(out_path, "w") as f:
        json.dump({
            "experiment": "007_aho_pretok",
            "timestamp": ts,
            "results": results_all,
            "mismatches": mismatches,
        }, f, indent=2)
    print(f"\n  ✓ Results saved to {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
