# mdsearch — Bilingual EN↔JA Search Engine

Single-file bilingual search engine for software engineering documentation.
All dependencies are declared inline via [PEP 723](https://peps.python.org/pep-0723/) and managed by [`uv`](https://docs.astral.sh/uv/).

## Prerequisites

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
chmod +x search_refs.py
```

No `pip install`, no `venv`, no `pyproject.toml`. `uv run --script` handles everything.

## Project Structure

```
search_engine/
├── search_refs.py              # THE search engine (always latest, PEP 723)
├── Makefile                    # Dev workflow shortcuts
├── README.md
├── .gitignore
│
├── docs/                       # Project documentation
│   └── onboarding.md           #   Guide for new developers
│
├── test_data/                  # Shared bilingual corpus
│   ├── en/                     #   EN docs (md/py/yaml/json/go/rs/ts)
│   └── ja/                     #   JA docs (md/py/json)
│
├── benchmarks/                 # Query sets + results
│   ├── queries.json            #   113 cross-language ground-truth benchmark queries
│   └── results/                #   Timestamped benchmark outputs
│
├── tests/                      # Tools for testing and benchmarking
│   ├── bench_runner.py         #   Runner measuring accuracy/latency per query
│   └── run_experiment.py       #   Wrapper that logs experiment outputs
│
├── versions/                   # Snapshots before risky changes
│   └── v45_master.py           #   Latest stable snapshot
│
├── experiments/                # Throwaway concept-validation scripts
│   └── _template.py            #   Copy this to start a new experiment
│
└── .cache/                     # BM25 index cache (gitignored)
```

## Quick Start

```bash
# Search
make search Q="サーキットブレーカー"
make search-json Q="circuit breaker"
make search-fast Q="graceful shutdown"      # BM25-only, no rerank
make search-precise Q="CQRS event sourcing" # mmarco reranker

# Benchmark
make benchmark                               # Full pipeline
make benchmark-fast                          # Skip translation
make benchmark-save                          # Save timestamped results
```

## Experiment Workflow

```bash
# 1. Snap current version before changes
make version-snap V=35 NAME=before_stemmer_change

# 2. Create an experiment
make exp-new E=001_test_snowball_vs_sudachi
# Edit experiments/001_test_snowball_vs_sudachi.py...

# 3. Run it
make exp-run E=001_test_snowball_vs_sudachi

# 4. If experiment succeeds, apply changes to search_refs.py
# 5. Benchmark to verify
make benchmark-save

# 6. Compare versions
make version-diff A=v34_baseline B=v35_before_stemmer_change
make version-diff-current A=v35_before_stemmer_change
```

## All Commands

```bash
make help           # Show all targets

# Search
make search Q="..."           make search-json Q="..."
make search-fast Q="..."      make search-precise Q="..."

# Benchmark
make benchmark                make benchmark-fast
make benchmark-save

# Versions
make version-snap V=N NAME=x  make version-list
make version-diff A=x B=y     make version-diff-current A=x

# Experiments
make exp-new E=NNN_name       make exp-run E=NNN_name
make exp-list

# Quality
make lint    make format    make typecheck    make smoke

# Maintenance
make clean    make clean-all    make deps-check    make deps-prefetch
```
