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
Experiment 005: Multi-Query Expansion + RRF (Translation-Free)
==============================================================
Instead of expensive machine translation, generate multiple lightweight
query variants using the existing bilingual dictionary, then fuse
BM25 results via Reciprocal Rank Fusion.

Query variants:
  1. Original query (as-is)
  2. PreTok-augmented query (existing: JA compounds → EN terms)
  3. Reverse PreTok augmented query (NEW: EN terms → JA katakana)
  4. Dictionary-expanded keyword-only query (nouns only)

This targets the EN→JA weakness (38.6% Hit@1, 51.4% Hit@5) by
generating JA query variants from EN input without any neural model.

Usage:
    uv run --script experiments/005_multiquery_rrf.py
    make exp-run E=005_multiquery_rrf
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

RRF_K = 60  # standard RRF constant


def load_module(script_path: Path):
    spec = importlib.util.spec_from_file_location("mdsearch_target", script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {script_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mdsearch_target"] = mod
    spec.loader.exec_module(mod)
    return mod


def find_rank_in_list(results: list[tuple[int, float]], chunks, target_substring: str) -> int | None:
    """Find target in ranked chunk list (list of (chunk_idx, score))."""
    target_lower = target_substring.lower()
    for rank, (idx, _score) in enumerate(results, 1):
        c = chunks[idx]
        body = (c.search_text[:500] or "").lower()
        title = (c.title or "").lower()
        breadcrumb = (c.breadcrumb_text or "").lower()
        if target_lower in body or target_lower in title or target_lower in breadcrumb:
            return rank
    return None


def rrf_fuse(*result_lists, k=60, top_k=20):
    """Reciprocal Rank Fusion of multiple result lists."""
    scores: dict[int, float] = {}
    for result_list in result_lists:
        for rank, (idx, _) in enumerate(result_list):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank + 1)
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return [(idx, s) for idx, s in ranked[:top_k]]


def build_reverse_pretok_index(pretok_index):
    """Build EN→JA reverse index from the PreTokInjector's JA→EN index.
    
    The PreTokInjector already has a rich JA→EN dictionary.
    We reverse it: for each EN value, create a key that maps back to JA.
    """
    reverse: list[tuple[str, list[str]]] = []
    seen: set[str] = set()
    for ja_key, en_values in pretok_index:
        for en_val in en_values:
            en_lower = en_val.lower().strip()
            if en_lower in seen or len(en_lower) < 5:
                continue
            seen.add(en_lower)
            reverse.append((en_lower, [ja_key]))
    # Sort by length descending (longest match first)
    reverse.sort(key=lambda x: -len(x[0]))
    return reverse


def reverse_inject(query: str, reverse_index) -> tuple[str, list[str]]:
    """Inject JA terms into EN query using reverse index."""
    query_lower = query.lower()
    covered: set[int] = set()
    injected: list[str] = []
    MAX_INJECTIONS = 5
    
    for en_key, ja_values in reverse_index:
        if len(injected) >= MAX_INJECTIONS:
            break
        start = 0
        while True:
            pos = query_lower.find(en_key, start)
            if pos == -1:
                break
            end = pos + len(en_key)
            span = set(range(pos, end))
            if not span & covered:
                for ja in ja_values:
                    if ja not in injected and len(injected) < MAX_INJECTIONS:
                        injected.append(ja)
                covered |= span
            start = end
    
    if injected:
        return query + " " + " ".join(injected), injected
    return query, []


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
    import numpy as np

    print("=" * 70)
    print(" Experiment 005: Multi-Query Expansion + RRF")
    print("=" * 70)

    queries = json.loads(QUERIES_FILE.read_text())["queries"]
    print(f"  Queries: {len(queries)}")

    mod = load_module(TARGET)
    print("  Building engine...")
    engine = mod.SearchEngine.build(TEST_DATA, cache_dir=CACHE_DIR)
    chunks = engine.chunks
    tokenizer = engine._tokenizer
    expander = engine._expander
    bm25 = engine._bm25
    pretok = engine._pretok
    print(f"  ✓ {len(chunks)} chunks, {len(pretok._index)} pretok keys")

    # Build reverse pretok index (EN→JA)
    reverse_index = build_reverse_pretok_index(pretok._index)
    print(f"  ✓ Reverse pretok index: {len(reverse_index)} EN→JA keys")
    print()

    # ── Strategy definitions ──
    def bm25_search(tokens, top_k=20):
        scores = bm25._index.get_scores(tokens)
        ranked = np.argsort(scores)[::-1][:top_k]
        return [(int(i), float(scores[int(i)])) for i in ranked if scores[int(i)] > 0]

    strategies = {}

    def run_strategy(name, query_text):
        """Run a single strategy and return BM25 results."""
        if name == "original":
            tokens = tokenizer.tokenize(query_text)
            expanded = expander.expand(tokens)
            return bm25_search(expanded)

        elif name == "pretok":
            aug_query, inj, _ = pretok.inject(query_text)
            tokens = tokenizer.tokenize(aug_query)
            expanded = expander.expand(tokens)
            return bm25_search(expanded)

        elif name == "reverse_pretok":
            rev_query, inj = reverse_inject(query_text, reverse_index)
            tokens = tokenizer.tokenize(rev_query)
            expanded = expander.expand(tokens)
            return bm25_search(expanded)

        elif name == "pretok_plus_reverse":
            # Forward pretok (JA→EN) + reverse pretok (EN→JA) combined
            aug_query, inj_fwd, _ = pretok.inject(query_text)
            rev_query, inj_rev = reverse_inject(aug_query, reverse_index)
            tokens = tokenizer.tokenize(rev_query)
            expanded = expander.expand(tokens)
            return bm25_search(expanded)

        return []

    # ── Test each strategy individually ──
    print("─" * 70)
    print(" Phase 1: Individual Strategies")
    print("─" * 70)

    strategy_names = ["original", "pretok", "reverse_pretok", "pretok_plus_reverse"]
    strategy_ranks: dict[str, list[int | None]] = {s: [] for s in strategy_names}
    strategy_details: dict[str, list[dict]] = {s: [] for s in strategy_names}

    for i, q in enumerate(queries, 1):
        for sname in strategy_names:
            results = run_strategy(sname, q["query"])
            rank = find_rank_in_list(results[:5], chunks, q["target_substring"])
            strategy_ranks[sname].append(rank)

    for sname in strategy_names:
        m = compute_metrics(strategy_ranks[sname])
        is_current = sname in ("original", "pretok")
        marker = " ← current pipeline" if sname == "pretok" else ""
        print(
            f"  {sname:25s}  Hit@1={m['hit@1_pct']:5.1f}%  "
            f"Hit@5={m['hit@5_pct']:5.1f}%  MRR@5={m['mrr@5']:.4f}{marker}"
        )

    # ── Test RRF fusion combinations ──
    print()
    print("─" * 70)
    print(" Phase 2: RRF Fusion Combinations")
    print("─" * 70)

    fusion_configs = [
        ("pretok + reverse_pretok", ["pretok", "reverse_pretok"]),
        ("pretok + reverse + original", ["pretok", "reverse_pretok", "original"]),
        ("all_four", strategy_names),
    ]

    best_mrr = 0.0
    best_fusion = ""

    for fusion_name, components in fusion_configs:
        ranks: list[int | None] = []
        for i, q in enumerate(queries):
            result_lists = []
            for sname in components:
                result_lists.append(run_strategy(sname, q["query"]))
            fused = rrf_fuse(*result_lists, k=RRF_K, top_k=5)
            rank = find_rank_in_list(fused, chunks, q["target_substring"])
            ranks.append(rank)

        m = compute_metrics(ranks)
        marker = " ★" if m["mrr@5"] > best_mrr else ""
        if m["mrr@5"] > best_mrr:
            best_mrr = m["mrr@5"]
            best_fusion = fusion_name
        print(
            f"  {fusion_name:35s}  Hit@1={m['hit@1_pct']:5.1f}%  "
            f"Hit@5={m['hit@5_pct']:5.1f}%  MRR@5={m['mrr@5']:.4f}{marker}"
        )

    # ── Direction breakdown for best fusion ──
    print()
    print("─" * 70)
    print(" Phase 3: Direction Breakdown (best fusion vs baseline)")
    print("─" * 70)

    # Re-run best fusion with direction tracking
    best_components = [c for fn, c in fusion_configs if fn == best_fusion][0]
    fusion_ranks: list[int | None] = []
    baseline_ranks: list[int | None] = []
    for q in queries:
        # Best fusion
        result_lists = [run_strategy(sname, q["query"]) for sname in best_components]
        fused = rrf_fuse(*result_lists, k=RRF_K, top_k=5)
        fusion_ranks.append(find_rank_in_list(fused, chunks, q["target_substring"]))
        # Baseline (pretok = current pipeline)
        baseline_ranks.append(strategy_ranks["pretok"][queries.index(q)])

    for direction in ["JA→EN", "EN→JA"]:
        dir_idx = [i for i, q in enumerate(queries) if q["direction"] == direction]
        base_sub = [baseline_ranks[i] for i in dir_idx]
        fuse_sub = [fusion_ranks[i] for i in dir_idx]
        base_m = compute_metrics(base_sub)
        fuse_m = compute_metrics(fuse_sub)
        h5_delta = fuse_m["hit@5_pct"] - base_m["hit@5_pct"]
        print(f"  {direction} ({len(dir_idx)} queries):")
        print(f"    Baseline:  Hit@1={base_m['hit@1_pct']:5.1f}%  Hit@5={base_m['hit@5_pct']:5.1f}%  MRR@5={base_m['mrr@5']:.4f}")
        print(f"    Fusion:    Hit@1={fuse_m['hit@1_pct']:5.1f}%  Hit@5={fuse_m['hit@5_pct']:5.1f}%  MRR@5={fuse_m['mrr@5']:.4f}  (Δ={h5_delta:+.1f}%)")

    # ── Rescue analysis: what did fusion fix? ──
    print()
    print("─" * 70)
    print(" Phase 4: Rescue Analysis")
    print("─" * 70)

    rescued = []
    regressed = []
    for i, q in enumerate(queries):
        base_r = baseline_ranks[i]
        fuse_r = fusion_ranks[i]
        base_hit = base_r is not None and base_r <= 5
        fuse_hit = fuse_r is not None and fuse_r <= 5
        if fuse_hit and not base_hit:
            rescued.append((i + 1, q["query"][:50], q["direction"], fuse_r))
        elif base_hit and not fuse_hit:
            regressed.append((i + 1, q["query"][:50], q["direction"], base_r))

    if rescued:
        print(f"  Rescued ({len(rescued)}):")
        for idx, qtext, direction, rank in rescued:
            print(f"    [{idx:3d}] rank={rank}  {direction:6s}  {qtext}")
    else:
        print("  No rescues (fusion didn't recover any misses)")

    if regressed:
        print(f"  Regressed ({len(regressed)}):")
        for idx, qtext, direction, rank in regressed:
            print(f"    [{idx:3d}] was rank={rank}  {direction:6s}  {qtext}")
    else:
        print("  No regressions ✓")

    print()
    print("=" * 70)
    print(f" Best fusion: {best_fusion}  (MRR@5={best_mrr:.4f})")
    print("=" * 70)

    # Save results
    out_dir = PROJECT_ROOT / "benchmarks" / "results" / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"005_multiquery_rrf_{ts}.json"
    with open(out_path, "w") as f:
        json.dump({
            "experiment": "005_multiquery_rrf",
            "timestamp": ts,
            "best_fusion": best_fusion,
            "best_mrr5": best_mrr,
            "individual_strategies": {
                s: compute_metrics(strategy_ranks[s]) for s in strategy_names
            },
        }, f, indent=2)
    print(f"  ✓ Results saved to {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
