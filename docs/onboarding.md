# 🚀 mdsearch Onboarding Guide

Welcome to the **mdsearch** project! This is a state-of-the-art, offline-capable bilingual (EN↔JA) Search Engine built specifically for software engineering documentation.

## 🏗 Core Philosophy & Constraints

The defining characteristic of this project is its strict adherence to a **Single-File Architecture**:
1. **`search_refs.py`**: The entire application — from tokenization, dictionary harmonization, and BM25 indexing, to cross-lingual query translation and dense retrieval/reranking — is housed within this single file. 
2. **PEP 723 Inline Dependencies**: We don't use global environments, `requirements.txt`, or `pyproject.toml`. Dependencies are meticulously hard-coded into the top-level block of `search_refs.py` and are executed seamlessly using `uv run --script`.

> [!IMPORTANT]
> **Why a single file?** It ensures unparalleled agility and portability. End users or developers simply download `search_refs.py` and run it instantly via `uv`, with dependencies magically provisioned on the fly. 

## 📂 Project Structure

Before diving into code, familiarize yourself with the workspace elements:

* **`/search_refs.py`**: The live, active pipeline. **Do your core feature development here.**
* **`/test_data/`**: The standard ground-truth bilingual corpus (`en/` and `ja/`). It contains mixed files (Markdown, Python, Go, Rust, JSON) reflecting real-world codebases.
* **`/benchmarks/`**: Contains `queries.json` (113 validated standard cross-language queries spanning various difficulties) and a `results/` folder organizing JSON outputs.
* **`/tests/`**: High-fidelity benchmark harnesses. Contains `bench_runner.py` (which exhaustively measures load times, latency percentiles, Hits@5, and MRR@5) and `run_experiment.py`.
* **`/versions/`**: Checkpointed snapshot releases mapping to stable milestones (e.g., `v44_master.py`, `v45_master.py`). We benchmark against these snapshots continuously to track regressions.
* **`/experiments/`**: Small script sandboxes to validate algorithmic ideas (like trying out an alternative parser or stemmer) before polluting the main codebase. 

## 🛠 The Developer Iteration Loop

Because we operate in a single file and track tight performance margins in accuracy (Hit@5) and latency (ms), our workflow is heavily automated.

1. **Snapshot the Baseline**: Before beginning any large refactor, checkpoint the current working state to `versions/`.
   ```bash
   make version-snap V=46 NAME=pre_refactor
   ```
2. **Sandbox Ideas**: Create an isolated experiment using:
   ```bash
   make exp-new E=001_fast_tokenizer
   make exp-run E=001_fast_tokenizer
   ```
3. **Draft the Implementation**: Once confident, merge your concepts into `search_refs.py`.
4. **Validate Through Benchmarks**: Run the 113-query cross-language benchmark suite against both the baseline and your updated script:
   ```bash
   # Test baseline accuracy
   make bench-run TARGET=versions/v45_master.py MODE=bm25_translate
   # Test your newly modified script accuracy
   make bench-run TARGET=search_refs.py MODE=bm25_translate
   ```
   *Watch the terminal logs closely! Even minor algorithm changes can drastically decrease JA→EN retrieval precision by splitting dictionaries or altering stemming behavior.*
5. **Diff & Review**: Review precise line differences effortlessly via:
   ```bash
   make version-diff-current A=v45_master
   ```

## 📋 Tips for Success
- **Embrace Offline Execution**: Always test that your functions gracefully degrade if the network cuts out or external APIs are disconnected.
- **Rely on `Makefile`**: Need a quick way to clean indices or start a search query? Run `make help` for all the shortcut bindings.

You take control of an incredibly responsive and resilient search engine. Happy coding!
