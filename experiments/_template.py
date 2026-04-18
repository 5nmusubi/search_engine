#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "fugashi[unidic-lite]>=1.4",
#     "rank-bm25>=0.2",
# ]
# ///
"""
Experiment: _template
=====================
Quick description of what this experiment validates.

Usage:
    uv run --script experiments/_template.py
    # or: make exp-run E=_template

Results:
    (fill in after running)
"""

from __future__ import annotations

import sys
from pathlib import Path

# ── Config ──────────────────────────────────────────────────────────────
TEST_DATA = Path(__file__).resolve().parent.parent / "test_data"
QUERIES_FILE = Path(__file__).resolve().parent.parent / "benchmarks" / "queries.json"


def main() -> None:
    print(f"Experiment: {Path(__file__).stem}")
    print(f"Test data:  {TEST_DATA}")
    print(f"Queries:    {QUERIES_FILE}")
    print()

    # ── Your experiment code here ──
    # Example: test a tokenization idea, try a new stemmer, etc.
    #
    # import json
    # queries = json.loads(QUERIES_FILE.read_text())["queries"]
    # for q in queries[:5]:
    #     print(f"  {q['direction']}  {q['query'][:40]}...")

    print("TODO: implement experiment")
    print("✓ Done")


if __name__ == "__main__":
    main()
