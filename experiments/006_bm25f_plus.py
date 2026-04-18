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
#     "numpy>=1.24",
# ]
# ///
"""
Experiment 006: BM25F+Plus Proper Scorer
=========================================
The current BM25F implementation uses token-repetition (title×3, breadcrumb×2,
body×1) as an approximation. This has two known problems:

1. Length normalization is wrong: inflated title/breadcrumb tokens distort dl/avgdl
2. Saturation is wrong: token repetition inflates TF before saturation,
   causing over-saturation for terms in multiple short fields (Robertson 2004)

This experiment implements proper BM25F with:
- Per-field TF weighted by field weight w_z
- Per-field length normalization with separate b_z per field
- Single saturation applied to the weighted pseudo-TF
- BM25+ delta correction (δ=1.0) for bilingual EN↔JA corpora

Compares:
  A) Current: rank_bm25 BM25Okapi with token repetition (k1=0.8, b=0.3)
  B) Proper BM25F+Plus with per-field scoring (numpy-based)
  C) BM25F+Plus with tuned per-field b values

Usage:
    uv run --script experiments/006_bm25f_plus.py
    make exp-run E=006_bm25f_plus
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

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


# ═══════════════════════════════════════════════════════════════════════
# Proper BM25F+Plus Scorer
# ═══════════════════════════════════════════════════════════════════════

class BM25FPlusScorer:
    """Proper BM25F with BM25+ delta correction.

    Formula:
        tf_tilde(t, D) = sum_z  w_z * tf(t, D_z) / ((1 - b_z) + b_z * dl_z / avgdl_z)
        score(Q, D)    = sum_{t in Q}  IDF(t) * (tf_tilde * (k1+1)) / (tf_tilde + k1) + delta

    Each field has its own weight w_z and length normalization b_z.
    IDF is computed globally (does the term appear in any field of the doc).
    BM25+ adds delta=1.0 after saturation to guarantee every match contributes.
    """

    def __init__(
        self,
        field_configs: list[dict],
        k1: float = 1.2,
        delta: float = 1.0,
    ):
        """
        Args:
            field_configs: list of {"name": str, "weight": float, "b": float}
            k1: term frequency saturation parameter
            delta: BM25+ bonus (0 = standard BM25F, 1.0 = BM25F+)
        """
        self.field_configs = field_configs
        self.k1 = k1
        self.delta = delta
        self.n_fields = len(field_configs)

        # Per-doc / per-field data (populated by index())
        self._n_docs = 0
        self._field_tfs: list[list[dict[str, int]]] = []  # [doc_idx][field_idx]{term: count}
        self._field_lengths: list[list[int]] = []  # [doc_idx][field_idx]
        self._avgdl: list[float] = []  # [field_idx]
        self._df: dict[str, int] = {}  # term → num docs containing it (any field)
        self._idf: dict[str, float] = {}

    def index(self, docs: list[list[list[str]]]) -> None:
        """Build the index from tokenized documents.

        Args:
            docs: list of documents, each is a list of fields,
                  each field is a list of tokens.
                  Field order must match field_configs.
        """
        self._n_docs = len(docs)
        self._field_tfs = []
        self._field_lengths = []

        field_length_sums = [0] * self.n_fields
        df_counter: dict[str, int] = defaultdict(int)

        for doc_fields in docs:
            doc_tfs: list[dict[str, int]] = []
            doc_lens: list[int] = []

            terms_in_doc: set[str] = set()
            for f_idx in range(self.n_fields):
                tokens = doc_fields[f_idx] if f_idx < len(doc_fields) else []
                tf: dict[str, int] = defaultdict(int)
                for tok in tokens:
                    tf[tok] += 1
                    terms_in_doc.add(tok)
                doc_tfs.append(dict(tf))
                doc_lens.append(len(tokens))
                field_length_sums[f_idx] += len(tokens)

            self._field_tfs.append(doc_tfs)
            self._field_lengths.append(doc_lens)

            for term in terms_in_doc:
                df_counter[term] += 1

        # Average field lengths
        self._avgdl = [
            s / self._n_docs if self._n_docs > 0 else 1.0
            for s in field_length_sums
        ]

        # IDF with BM25 standard formula: log((N - df + 0.5) / (df + 0.5) + 1)
        self._df = dict(df_counter)
        self._idf = {}
        for term, df in self._df.items():
            self._idf[term] = math.log(
                (self._n_docs - df + 0.5) / (df + 0.5) + 1.0
            )

    def search(self, query_tokens: list[str], top_k: int = 30) -> list[tuple[int, float]]:
        """Score all documents against query and return top-k."""
        scores = np.zeros(self._n_docs)
        k1 = self.k1
        delta = self.delta

        for term in query_tokens:
            idf = self._idf.get(term, 0.0)
            if idf <= 0:
                continue

            for doc_idx in range(self._n_docs):
                # Compute weighted pseudo-TF across fields
                tf_tilde = 0.0
                for f_idx in range(self.n_fields):
                    raw_tf = self._field_tfs[doc_idx][f_idx].get(term, 0)
                    if raw_tf == 0:
                        continue
                    w = self.field_configs[f_idx]["weight"]
                    b = self.field_configs[f_idx]["b"]
                    dl = self._field_lengths[doc_idx][f_idx]
                    avgdl = self._avgdl[f_idx]
                    # Per-field length-normalized TF
                    norm = (1 - b) + b * dl / avgdl if avgdl > 0 else 1.0
                    tf_tilde += w * raw_tf / norm

                if tf_tilde > 0:
                    # Single saturation + BM25+ delta
                    sat = (tf_tilde * (k1 + 1)) / (tf_tilde + k1) + delta
                    scores[doc_idx] += idf * sat

        # Top-k
        if top_k >= self._n_docs:
            ranked = np.argsort(scores)[::-1]
        else:
            ranked = np.argpartition(scores, -top_k)[-top_k:]
            ranked = ranked[np.argsort(scores[ranked])[::-1]]

        return [(int(i), float(scores[i])) for i in ranked if scores[i] > 0][:top_k]


# ═══════════════════════════════════════════════════════════════════════
# Benchmark harness
# ═══════════════════════════════════════════════════════════════════════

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


def run_variant(
    name: str,
    engine,
    mod,
    queries: list[dict],
    bm25_search_fn,
) -> dict:
    """Run a single BM25 variant and return metrics."""
    print(f"\n{'─'*70}")
    print(f" {name}")
    print(f"{'─'*70}")

    ranks: list[int | None] = []
    latencies: list[float] = []
    direction_ranks: dict[str, list[int | None]] = {"JA→EN": [], "EN→JA": []}

    for q in queries:
        query_text = q["query"]

        t0 = time.perf_counter()
        # Apply same pipeline: pretok → tokenize → expand → BM25 → rerank
        if engine._pretok:
            query_text, _, _ = engine._pretok.inject(query_text)
        tokens = engine._tokenizer.tokenize(query_text)
        expanded = engine._expander.expand(tokens)
        candidates = bm25_search_fn(expanded, top_k=30)

        # Rerank with engine's reranker
        if candidates and engine._reranker:
            candidate_indices = [idx for idx, _ in candidates]
            reranked = engine._reranker.rerank(
                q["query"], engine.chunks, candidate_indices, top_k=5
            )
        else:
            reranked = candidates[:5]

        latency_ms = (time.perf_counter() - t0) * 1000
        latencies.append(latency_ms)

        # Build results for rank detection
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
    med_lat = statistics.median(latencies) if latencies else 0
    p95_lat = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0

    print(f"  Hit@1: {m['hit@1_pct']:5.1f}%   Hit@5: {m['hit@5_pct']:5.1f}%   MRR@5: {m['mrr@5']:.4f}")
    print(f"  Latency:  median={med_lat:.0f}ms  p95={p95_lat:.0f}ms")
    for direction in ["JA→EN", "EN→JA"]:
        dm = compute_metrics(direction_ranks[direction])
        print(f"  {direction}: Hit@1={dm['hit@1_pct']:5.1f}%  Hit@5={dm['hit@5_pct']:5.1f}%  MRR@5={dm['mrr@5']:.4f}")

    return {
        "name": name,
        "median_ms": round(med_lat, 0),
        "p95_ms": round(p95_lat, 0),
        **m,
    }


def main() -> None:
    print("=" * 70)
    print(" Experiment 006: BM25F+Plus Proper Scorer")
    print("=" * 70)

    queries = json.loads(QUERIES_FILE.read_text())["queries"]
    print(f"  Queries: {len(queries)}")

    mod = load_module(TARGET)

    # Build engine
    print("  Building engine...")
    engine = mod.SearchEngine.build(TEST_DATA, cache_dir=CACHE_DIR)
    chunks = engine.chunks
    tokenizer = engine._tokenizer
    print(f"  ✓ {len(chunks)} chunks")

    results_all: list[dict] = []

    # ── Variant A: Current (token-repetition BM25Okapi) ──
    r_a = run_variant(
        "A: Current (token-rep k1=0.8, b=0.3)",
        engine, mod, queries,
        bm25_search_fn=engine._bm25.search,
    )
    results_all.append(r_a)

    # ── Build proper BM25F+Plus scorer ──
    print("\n  Building BM25F+Plus indices...")

    # Tokenize each field separately for all chunks
    field_configs_b = [
        {"name": "title", "weight": 3.0, "b": 0.75},
        {"name": "breadcrumb", "weight": 2.0, "b": 0.3},
        {"name": "body", "weight": 1.0, "b": 0.5},
    ]
    field_configs_c = [
        {"name": "title", "weight": 3.0, "b": 0.75},
        {"name": "breadcrumb", "weight": 2.0, "b": 0.1},  # breadcrumbs very uniform
        {"name": "body", "weight": 1.0, "b": 0.3},  # lower for EN/JA length disparity
    ]

    docs_fields: list[list[list[str]]] = []
    t_tok = time.perf_counter()
    for c in chunks:
        title_tokens = tokenizer.tokenize(c.title)
        bread_tokens = tokenizer.tokenize(c.breadcrumb_text)
        body_tokens = tokenizer.tokenize(c.search_text)
        # Apply content-type weighting to body
        ct_weight = {"md": 1.0, "py": 0.5, "yaml": 0.5, "json": 0.5}.get(c.content_type, 0.5)
        if ct_weight < 1.0:
            keep = max(1, int(len(body_tokens) * ct_weight))
            body_tokens = body_tokens[:keep]
        docs_fields.append([title_tokens, bread_tokens, body_tokens])
    tok_ms = (time.perf_counter() - t_tok) * 1000
    print(f"  ✓ Tokenized {len(docs_fields)} docs in {tok_ms:.0f}ms")

    # ── Variant B: BM25F+Plus (k1=1.2, standard field b's) ──
    scorer_b = BM25FPlusScorer(field_configs=field_configs_b, k1=1.2, delta=1.0)
    t_idx = time.perf_counter()
    scorer_b.index(docs_fields)
    idx_ms = (time.perf_counter() - t_idx) * 1000
    print(f"  ✓ BM25F+Plus B indexed in {idx_ms:.0f}ms")

    r_b = run_variant(
        "B: BM25F+Plus (k1=1.2, δ=1.0, standard b)",
        engine, mod, queries,
        bm25_search_fn=scorer_b.search,
    )
    results_all.append(r_b)

    # ── Variant C: BM25F+Plus with tuned per-field b ──
    scorer_c = BM25FPlusScorer(field_configs=field_configs_c, k1=0.8, delta=1.0)
    scorer_c.index(docs_fields)

    r_c = run_variant(
        "C: BM25F+Plus (k1=0.8, δ=1.0, tuned b)",
        engine, mod, queries,
        bm25_search_fn=scorer_c.search,
    )
    results_all.append(r_c)

    # ── Variant D: BM25F (no Plus, delta=0) ──
    scorer_d = BM25FPlusScorer(field_configs=field_configs_b, k1=1.2, delta=0.0)
    scorer_d.index(docs_fields)

    r_d = run_variant(
        "D: BM25F (k1=1.2, δ=0, standard b)",
        engine, mod, queries,
        bm25_search_fn=scorer_d.search,
    )
    results_all.append(r_d)

    # ── Summary table ──
    print()
    print("=" * 70)
    print(" Summary")
    print("=" * 70)
    print(f"  {'Variant':<40s}  {'Hit@1':>6s}  {'Hit@5':>6s}  {'MRR@5':>7s}  {'Med ms':>7s}")
    print(f"  {'─'*40}  {'─'*6}  {'─'*6}  {'─'*7}  {'─'*7}")
    for r in results_all:
        marker = " ★" if r["mrr@5"] == max(x["mrr@5"] for x in results_all) else ""
        print(
            f"  {r['name']:<40s}  {r['hit@1_pct']:5.1f}%  {r['hit@5_pct']:5.1f}%  "
            f"{r['mrr@5']:7.4f}  {r['median_ms']:6.0f}{marker}"
        )

    # Save
    out_dir = PROJECT_ROOT / "benchmarks" / "results" / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"006_bm25f_plus_{ts}.json"
    with open(out_path, "w") as f:
        json.dump({
            "experiment": "006_bm25f_plus",
            "timestamp": ts,
            "results": results_all,
        }, f, indent=2)
    print(f"\n  ✓ Results saved to {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
