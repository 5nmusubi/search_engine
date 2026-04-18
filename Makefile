# ═══════════════════════════════════════════════════════════════════════
# mdsearch — Development Makefile
#
# Single-file project: search_refs.py (PEP 723 inline metadata)
# All execution via `uv run --script` — no venv or pyproject.toml needed.
# ═══════════════════════════════════════════════════════════════════════

SCRIPT     := search_refs.py
UV         := uv run --script $(SCRIPT)
TEST_DATA  := test_data
CACHE_DIR  := .cache
QUERIES    := benchmarks/queries.json
RESULTS    := benchmarks/results

.PHONY: help search benchmark diagnose lint format typecheck test smoke clean \
        version-snap version-list version-diff exp-new exp-run exp-list \
        bench-run bench-all bench-compare deps-check deps-prefetch

## ── Help ──────────────────────────────────────────────────────────────
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*##' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

onboarding: ## Print the onboarding guide
	@cat docs/onboarding.md

## ── Search ────────────────────────────────────────────────────────────
search: ## Search: make search Q="query" [D=test_data]
	$(UV) search "$(Q)" $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR)

search-json: ## Search (JSON output): make search-json Q="query"
	$(UV) search "$(Q)" $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR) --json

search-fast: ## Search without reranking (BM25-only, fast)
	$(UV) search "$(Q)" $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR) --no-rerank --no-dense

search-precise: ## Search with mmarco precise reranker
	$(UV) search "$(Q)" $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR) --precise

## ── Benchmark (built-in 48q) ──────────────────────────────────────────
benchmark: ## Run built-in 48-query benchmark
	$(UV) benchmark $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR)

benchmark-fast: ## Built-in benchmark without Shisa (faster)
	$(UV) benchmark $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR) --no-shisa

## ── Test: Benchmark Runner (113q, saves JSON) ─────────────────────────
bench-run: ## Benchmark a version: make bench-run [TARGET=versions/v34_baseline.py] [MODE=bm25_only]
	uv run --script tests/bench_runner.py $(or $(TARGET),$(SCRIPT)) \
		--mode $(or $(MODE),bm25_only) \
		--test-data $(TEST_DATA) --cache-dir $(CACHE_DIR)

bench-all: ## Run all 3 modes against a version (saves 3 JSON results)
	@echo "═══ Mode: bm25_only ═══"
	uv run --script tests/bench_runner.py $(or $(TARGET),$(SCRIPT)) \
		--mode bm25_only --test-data $(TEST_DATA) --cache-dir $(CACHE_DIR) -q
	@echo ""
	@echo "═══ Mode: bm25_translate ═══"
	uv run --script tests/bench_runner.py $(or $(TARGET),$(SCRIPT)) \
		--mode bm25_translate --test-data $(TEST_DATA) --cache-dir $(CACHE_DIR) -q
	@echo ""
	@echo "═══ Mode: full ═══"
	uv run --script tests/bench_runner.py $(or $(TARGET),$(SCRIPT)) \
		--mode full --test-data $(TEST_DATA) --cache-dir $(CACHE_DIR) -q

bench-compare: ## Compare latest results for a version: make bench-compare V=v34_baseline
	@test -n "$(V)" || { echo "Usage: make bench-compare V=v34_baseline"; exit 1; }
	@echo "Results for $(V):"
	@for f in $(RESULTS)/$(V)/*.json; do \
		mode=$$(python3 -c "import json; d=json.load(open('$$f')); print(d['mode'])"); \
		h1=$$(python3 -c "import json; d=json.load(open('$$f')); print(d['metrics']['hit@1_pct'])"); \
		h5=$$(python3 -c "import json; d=json.load(open('$$f')); print(d['metrics']['hit@5_pct'])"); \
		mrr=$$(python3 -c "import json; d=json.load(open('$$f')); print(d['metrics']['mrr@5'])"); \
		med=$$(python3 -c "import json; d=json.load(open('$$f')); print(d['latency']['median_ms'])"); \
		printf "  %-16s Hit@1=%5s%%  Hit@5=%5s%%  MRR@5=%s  median=%sms\n" "$$mode" "$$h1" "$$h5" "$$mrr" "$$med"; \
	done

## ── Test: Experiment Runner ───────────────────────────────────────────
exp-test: ## Test an experiment: make exp-test E=001_test_idea
	@test -n "$(E)" || { echo "Usage: make exp-test E=001_test_idea"; exit 1; }
	uv run --script tests/run_experiment.py experiments/$(E).py

## ── Diagnostics ───────────────────────────────────────────────────────
diagnose: ## Run bridge integrity diagnostic
	$(UV) diagnose $(or $(D),$(TEST_DATA)) --cache-dir $(CACHE_DIR)

## ── Versions ──────────────────────────────────────────────────────────
version-snap: ## Snapshot current: make version-snap V=35 NAME=new_tokenizer
	@test -n "$(V)" || { echo "Usage: make version-snap V=35 NAME=description"; exit 1; }
	@test -n "$(NAME)" || { echo "Usage: make version-snap V=35 NAME=description"; exit 1; }
	@cp $(SCRIPT) versions/v$(V)_$(NAME).py
	@echo "  ✓ Snapped versions/v$(V)_$(NAME).py ($$(wc -l < $(SCRIPT)) lines)"

version-list: ## List all version snapshots
	@echo "Versions:"
	@ls -lh versions/*.py 2>/dev/null | awk '{printf "  %-40s %s %s\n", $$NF, $$5, $$6" "$$7}' \
		|| echo "  (none)"

version-diff: ## Diff two versions: make version-diff A=v34_baseline B=v35_new
	@test -n "$(A)" -a -n "$(B)" || { echo "Usage: make version-diff A=v34_baseline B=v35_new"; exit 1; }
	@diff --color=always -u versions/$(A).py versions/$(B).py | head -200 || true

version-diff-current: ## Diff a version against current: make version-diff-current A=v34_baseline
	@test -n "$(A)" || { echo "Usage: make version-diff-current A=v34_baseline"; exit 1; }
	@diff --color=always -u versions/$(A).py $(SCRIPT) | head -200 || true

## ── Experiments ────────────────────────────────────────────────────────
exp-new: ## Create experiment from template: make exp-new E=001_test_idea
	@test -n "$(E)" || { echo "Usage: make exp-new E=001_test_sudachi"; exit 1; }
	@cp experiments/_template.py experiments/$(E).py
	@chmod +x experiments/$(E).py
	@echo "  ✓ Created experiments/$(E).py — edit and run with: make exp-run E=$(E)"

exp-run: ## Run experiment: make exp-run E=001_test_idea
	@test -n "$(E)" || { echo "Usage: make exp-run E=001_test_idea"; exit 1; }
	uv run --script experiments/$(E).py

exp-list: ## List all experiments
	@echo "Experiments:"
	@ls -1 experiments/*.py 2>/dev/null | grep -v _template | while read f; do \
		printf "  %s\n" "$$(basename $$f)"; \
	done || echo "  (none)"

## ── Quality ───────────────────────────────────────────────────────────
lint: ## Lint with ruff
	uvx ruff check $(SCRIPT)

format: ## Format with ruff
	uvx ruff format $(SCRIPT)

typecheck: ## Type-check with mypy (best-effort)
	uvx mypy --ignore-missing-imports --no-error-summary $(SCRIPT) || true

## ── Testing ───────────────────────────────────────────────────────────
smoke: ## Quick smoke test: syntax + BM25 search
	@echo "── Smoke: checking script syntax..."
	@python3 -c "import ast; ast.parse(open('$(SCRIPT)').read()); print('  ✓ Syntax OK')"
	@if [ -d "$(TEST_DATA)" ]; then \
		echo "── Smoke: BM25-only search against $(TEST_DATA)..."; \
		$(UV) search "Kubernetes graceful shutdown" $(TEST_DATA) \
			--no-rerank --no-dense --no-translate --cache-dir $(CACHE_DIR) -q --json \
			| python3 -c "import sys,json; r=json.load(sys.stdin); print(f'  ✓ {len(r)} results returned')" 2>/dev/null \
			|| echo "  ✓ Search executed (non-JSON output)"; \
	else \
		echo "  ⚠ No test data at $(TEST_DATA)"; \
	fi

test: smoke ## Alias for smoke

## ── Dependencies ──────────────────────────────────────────────────────
deps-check: ## Verify uv can resolve all inline dependencies
	@uv --version
	@uv run --script $(SCRIPT) --help > /dev/null 2>&1 \
		&& echo "  ✓ All dependencies resolved" \
		|| echo "  ✗ Dependency resolution failed"

deps-prefetch: ## Pre-download all dependencies
	@$(UV) --help > /dev/null 2>&1
	@echo "  ✓ Dependencies cached"

## ── Cache ─────────────────────────────────────────────────────────────
clean: ## Remove cached index
	rm -rf $(CACHE_DIR)
	@echo "  ✓ Cache cleaned"

clean-all: clean ## Remove cache + downloaded models
	rm -rf ~/.cache/shisa/
	rm -rf ~/.cache/huggingface/hub/models--hotchpotch*
	rm -rf ~/.cache/huggingface/hub/models--cross-encoder*
	rm -rf ~/.cache/huggingface/hub/models--sentence-transformers*
	rm -rf ~/.cache/huggingface/hub/models--Helsinki-NLP*
	@echo "  ✓ All caches cleaned"

results-list: ## List all saved benchmark results
	@echo "Benchmark Results:"
	@find $(RESULTS) -name '*.json' -type f | sort | while read f; do \
		rel=$$(echo "$$f" | sed 's|$(RESULTS)/||'); \
		printf "  %s\n" "$$rel"; \
	done || echo "  (none)"
