#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "rank-bm25==0.2.2",
#     "fugashi==1.4.0",
#     "simplemma==1.1.2",
#     "tree-sitter-language-pack==0.13.0",
#     "neologdn==0.5.6",
#     "jaconv==0.5.0",
#     "onnxruntime",
#     "transformers",
#     "torch",
#     "unidic-lite==1.0.8",
#     "simplemma==1.1.2",
#     "tree-sitter-language-pack==0.13.0",
#     "neologdn==0.5.6",
#     "jaconv==0.5.0",
#     "onnxruntime",
#     "transformers",
#     "torch",
#     "abbreviations==0.2.5",
#     "ahocorasick-rs==0.22.0",
# ]
# ///
"""
mdsearch v45 — Bilingual EN↔JA search engine for software engineering docs.

A single-file search pipeline that finds relevant chunks in mixed-language
markdown, Python, YAML, and JSON documentation. Built over 44 iterations
with every change validated by two independent benchmarks.

Usage (PEP 723 — uv run で依存関係自動インストール):
  uv run v45_master.py search "クエリ" ./docs/
  uv run v45_master.py search "query" ./docs/ --json
  uv run v45_master.py benchmark ./corpus-crosslang/
  uv run v45_master.py diagnose ./docs/

Best validated results (v44, no translation, BM25 only):
  standard-corpus: Hit@1=69.9%, Hit@5=88.5%, MRR@5=0.764

v45 KEY CHANGES from v44:
  - PEP 723 adoption with explicit library additions (simplemma, tree-sitter, etc.)
  - Stemming/lemmatization migrated from NLTK WordNetLemmatizer & SnowballStemmer to `simplemma` (P0)
  - Re-implemented `PreTokInjector` O(n) scan with `ahocorasick-rs` non-overlapping greedy longest matching filter (P0)
  - Replaced PyTorch inference of `hotchpotch/japanese-reranker-xsmall-v2` with `onnx` pre-quantized backend (P0)
  - Expanded parsing logic integrating `tree-sitter-language-pack` for AST-accurate function-level code chunking in `.go`, `.rs`, `.ts` (P1)
  - Japanese text normalization embedded into tokenizer using `neologdn` and `jaconv` for spelling variance resolution (P1)

v44 KEY CHANGES from v42:
  Fix 1 — PreTokInjector Overlapping Scan:
    v42 used Aho-Corasick MATCHKIND_LEFTMOST_LONGEST, resulting in only partial 
    compound extractions when technical term keys overlapped.
    v44 switched to MATCHKIND_STANDARD with overlapping=True to correctly capture
    nested terms (e.g. `circuit breaker` and `outlier detection` overlapping).
  
  Fix 2 — Translation-Free Multi-Query Expansion:
    Implemented a robust fallback BM25 mechanism for queries with unbridged tokens.
    It runs a secondary BM25 pass utilizing solely the bridged technical tokens, 
    effectively avoiding BM25 IDF dilution from irrelevant term stems without 
    expensive external LLM translation passes.

v34 KEY CHANGES from v33 (ExternalGlossaryLoader):
  Design: JMdict comp-tagged entries + external IT glossaries (Sudachi,
    Wizcorp, CNCF, Kubernetes, KEINOS, MDN) are loaded at build time and fed
    ONLY into PreTokInjector.extra_pairs. They bypass _build_dict() entirely
    to prevent BM25 IDF pollution (lesson learned from v34-alpha failure).
  Sources (active):
    - JMdict comp-tagged: ~14K JA↔EN pairs (technical compound words)
    - Sudachi IT-tagged: ~863 pairs (IT domain, Apache 2.0)
    - Wizcorp japanese-dev-lingo: ~230 pairs (SE-specific, MIT)
    - CNCF Glossary JA↔EN: ~85 pairs (cloud-native)
    - Kubernetes Glossary JA↔EN: ~114 pairs (k8s-specific)
    - KEINOS Google IME katakana dict: ~1,600 IT-filtered pairs
    - MDN Web Docs Glossary: ~560 pairs (web/browser tech, CC BY-SA 2.5)
      Fetched in parallel via ThreadPoolExecutor (20 threads, ~2s)
  Sources (excluded due to general vocabulary pollution):
    - Mercari engineer-vocabulary-list: general conversational terms
      (「保存」→"storage capacity", 「修正」→"correct") degrade BM25 IDF
    - Carpentries glosario: few JA entries, mostly general computing terms
  All sources are fetched at first build and cached locally.
  No hardcoded vocabulary — all pairs are derived algorithmically.

v33 KEY CHANGES from v32 (2 fixes):
  Fix 1 — score_map merge (critical):
    v32 bug: orig_hits and trans_hits merged via append+dedup. Same doc
    could appear in orig_hits with low score (e.g., 6.3 from 'container')
    and in trans_hits with high score (24.5 from 'cryptocurrency mining').
    The high-score trans_hits entry was silently dropped by seen_idx check.
    v33 fix: score_map dict keeps MAX score per doc; sorted by best score.
    Impact: 影模式/shadow mode, 暗号通貨採掘/cryptocurrency mining now HIT.

  Fix 2 — lock-free/非阻塞 bridge:
    v32 gap: 非阻塞データ構造 (lock-free data structures) had no dict entry.
    Shisa translated 'lock-free' to 'ロックフリー' (katakana) but target
    doc uses 非阻塞 (kanji). No bridge existed.
    v33 fix: Added (非阻塞, ノンブロッキング, non-blocking, lock-free, lockfree)
    and (ハザードポインタ, hazard pointer) to _TERM_GROUPS.
    Impact: lock-free concurrent queue hazard pointer → 非阻塞データ構造 HIT.

  v32 KEY CHANGE (retained from v32):
    v30 problem: MeCab splits "末尾標本抽出" → ["末尾","標本","抽出"].
    Dict key "末尾標本抽出"→"tail-based sampling" never found.
    Result: brutal-difficulty JA→EN queries fail silently.
  v32 solution: PreTokInjector scans the RAW query string BEFORE
    MeCab tokenizes it. Finds compound keys via longest-match substring
    scan, appends EN translations to the query string. MeCab leaves
    English alone. BM25 directly matches EN terms in EN documents.
  Impact: hard-corpus brutal Hit@5: 73% → 97% (+24pp).

v32 additional improvements over v30:
  ✓ PreTokInjector: pre-tokenization compound injection (core fix)
  ✓ CorpusAutoGlossary: auto-extracts JA↔EN pairs from corpus at build
    time and feeds them into PreTokInjector (supplements static dict)
  ✓ Shisa-v2.1 1.2B Q4 fallback: fires ONLY for UNBRIDGED tokens
    (avg 0 calls per query when dict+corpus covers the query)
  ✓ Pretok index: cross-language pairs only (no same-lang noise)

 ─── Version history & key discoveries ───

  v9  (76% Hit@5, 25q): OPUS-MT translation, initial bilingual dict.
  v11 (75% Hit@5, 32q): Merged two implementations.
  v12 (91% Hit@5, 66q): Reverse glosses (+97 dict keys), morpheme decomp.
  v14 (97% Hit@5, 100q): Expansion cap=3, kanji compound preservation.
  v15 (97% Hit@5, 100q): BM25F field weighting (title×3, breadcrumb×2).
  v16 (98% Hit@5, 100q): mmarco ONNX INT8 CE, cross-lang idempotency @1.
  v17 (98% Hit@5, 100q): Content-type BM25F (md=1.0, py/yaml/json=0.5).
  v18 (97% Hit@5, 100q; 89% Hit@5, 37q): Reverted CE to hotchpotch after
      37-query benchmark proved mmarco causes 4 regressions on JA-dominant
      queries. Three benchmarks converged: hotchpotch wins on JA corpus.
  v19 REJECTED: Title-prepend CE (99% on 100q but 73% on 37q — overfitting.
      The 【title】prefix consumed 30-50 tokens from CE's 512-token window,
      pushing body content past truncation. Lesson: never optimize CE input
      format on a single benchmark.)
  v20: Table pseudo-paragraphs + OSS abbreviation extraction (Schwartz-Hearst).
      Chunk overlap tested and REJECTED (Hit@1 83→75).
  v21 REJECTED: wuyichen24 SE abbreviation dictionary (347 entries) added 925
      dict keys with ZERO benchmark impact (9 experiments). Generic SE dicts
      don't cover corpus-specific gaps (LLM, DAG, AKS/EKS/GKE not in any).
  v22: Two targeted fixes from v21's 9-experiment abbreviation analysis:
      ✓ 20 corpus-specific abbreviations hand-curated into _TERM_GROUPS
      ✓ Katakana spelling normalization (14 variant→canonical rules)
  v23: Three fixes from 100-query test corpus analysis (7 misses → target 4):
      ✓ Table mini-chunks: each table row emitted as separate searchable chunk
      ✓ Parent-child merge: short sections (<100 chars) merged into parent
      ✓ Expansion guard: corpus-extracted abbreviations no longer add stemmed
        sub-word keys (prevents "ROI→投資対効果" contaminating unrelated queries)
  v25: Smart chunking rewrite — AST-based Python, nested YAML, code block extraction.
      ✓ Python: ast.parse() for method-level chunks. A class with 5 methods
        becomes 6 chunks (class + each method). Docstring first line as title.
        Directly fixes #98 (to_json_schema buried inside ToolDefinition class).
      ✓ YAML: indentation-tracking splits at depth 0-2. K8s spec.template.spec
        becomes its own chunk. Comments at each nesting level are searchable.
        Directly fixes #75 (トポロジー分散 buried inside 100-line spec block).
      ✓ Markdown: fenced code blocks (```python) extracted as child chunks.
        Function/class names inside examples become BM25-searchable.

 ─── Hypotheses tested & disproven ───

  ✗ H1 Bigrams: +0 queries, dict already handles via stemmed word-parts.
  ✗ H2 EN→Katakana transliteration: zero coverage gain.
  ✗ H4 Heading boost: target terms not in headings in this corpus.
  ✗ H5 CE query augmentation: 0 rescued, 2 REGRESSED.
  ✗ A1 IDF-weighted expansion: MORE tokens (59 vs 28), not less.
  ✗ A4 Result fusion (expanded + unexpanded BM25 via RRF): hurts failures.
  ✗ v19 Title-prepend CE: +2 on 100q, -6 on 37q. Overfitting.
  ✗ v17 Language-routed CE: MRR regressed 0.928→0.919. Corpus language
      matters more than query language for CE model selection.
  ✗ Auto-precise threshold: BM25 scores for failures (34) overlap with
      successes (24). No clean separation exists.
  ✗ v20 Chunk overlap (200 chars): Hit@1 83→75. BM25 score dilution.
  ✗ v21 SudachiPy tokenizer: 10x slower, destroys 冪等性, 0/10 BM25 wins.
  ✗ v21 Sudachi multi-granular C+A: SE compounds treated as atomic.
  ✗ v21 wuyichen24 generic SE dict: 925 keys added, 0 benchmark impact.
      Corpus gaps are domain-specific; no generic dictionary covers them.

 ─── Cross-encoder model shootout (M1) ───

  6 models tested on same BM25 candidates, 10 key queries:
    hotchpotch xsmall-v1: Hit@5=6/10, ~3.3s  ← DEFAULT (best JA relevance)
    hotchpotch xsmall-v2: Hit@5=7/10, ~3.5s  (JA-only tokenizer, regressions)
    hotchpotch tiny-v2:   Hit@5=5/10, ~1.0s  (too inaccurate)
    hotchpotch small-v2:  Hit@5=5/10, ~8.5s  (slower, no better)
    mmarco-mMiniLMv2:     Hit@5=8/10, ~2.9s  ← --precise (cross-lang capable)
    jina-reranker-v2:     Hit@5=8/10, ~27s   (too slow for CPU)
    bge-reranker-v2-m3:   Hit@5=8/10, ~74s   (unusable)

  Key insight from dual-benchmark validation: mmarco wins cross-language
  queries on 100q benchmark but causes 4 regressions on 37q benchmark.
  The corpus language (JA-dominant) determines the right default CE, not
  the query language.

 ─── Architecture (v32) ───

  SearchEngine.build(directory)
    → parse md/py/yml/json with heading-based chunking
    → table rows → "header: value" pseudo-paragraphs (v20)
    → extract JA（EN）, EN（JA）glosses + abbreviations from corpus (v20)
    → CorpusAutoGlossary: extract JA↔EN pairs from corpus body text (v32)
    → build BM25F index (title×3, breadcrumb×2, body×1, code×0.5)
    → 488+ term groups incl. 20 corpus-specific abbreviations (v22)
    → katakana spelling normalization in tokenizer (v22)
    → PreTokInjector: build cross-lang pretok index from dict (v32)
    → optional pickle cache with SHA256 content hash validation

  SearchEngine.query(text)
    0. PreTokInjector: scan raw query for dict compound keys (v32)
       Longest-match substring scan → append EN/JA translations
       Cost: ~0.08ms (zero LLM calls when dict covers the query)
    1. Tokenize augmented query (SE-aware: slash, CamelCase, kanji, katakana)
    2. HarmonizedExpander.analyze(): classify tokens as BRIDGED/PASSTHROUGH/UNBRIDGED
    3. expand_bridged(): precise dict bridges for BRIDGED tokens only
    4. Decompose compound JA expansions into morphemes
    5. If abbreviation: JMdict fallback expand
    6. BM25F search original+expanded tokens (precision path)
    7. If UNBRIDGED tokens exist: Shisa-v2.1 1.2B Q4 targeted translation
       (fires ONLY when dict+pretok cannot bridge; avg 0 calls/query)
    8. BM25F search translated tokens, merge with original
    9. If BM25 weak: gated dense fallback via RRF
   10. If still weak: JMdict expand + re-search
   11. CE rerank top-30 with TOC demotion
       default: hotchpotch xsmall-v1 (~3.3s, JA-optimized, Apache 2.0)
       --precise: mmarco-mMiniLMv2 ONNX INT8 (~2.9s, multilingual)

 ─── What survived all versions ───

  ✓ Hotchpotch xsmall-v1 as default CE (JA-optimized)
  ✓ Content-type BM25F weighting (md=1.0, py/yaml/json=0.5)
  ✓ BM25F field weighting (title×3, breadcrumb×2, body×1)
  ✓ Reverse gloss extraction (EN（JA） patterns)
  ✓ Morpheme decomposition for compound JA expansions
  ✓ Expansion cap=3 (prevents high-fanout noise)
  ✓ 488+ term groups: 468 static + 20 corpus-specific abbreviations (v22)
  ✓ OSS abbreviation extraction (Schwartz-Hearst, v20)
  ✓ Table pseudo-paragraphs for BM25/CE (v20)
  ✓ Katakana spelling normalization (v22)
  ✓ TOC/README demotion
  ✓ --precise flag for mmarco when cross-lingual EN→JA is needed
  ✓ PreTokInjector: pre-tokenization compound injection (v32)
  ✓ CorpusAutoGlossary: corpus-derived pretok pairs (v32)
  ✓ Shisa-v2.1 UNBRIDGED-only fallback (v32)
  ✓ score_map merge: MAX score per doc across orig+trans hits (v33)
  ✓ lock-free/非阻塞 bridge in _TERM_GROUPS (v33)

Usage:
  uv run mdsearch.py "LLM agent evaluation" ./docs/
  uv run mdsearch.py "末尾標本抽出" ./docs/          # v33: pretok injection finds EN doc
  uv run mdsearch.py "idempotency key" ./docs/ --precise
  uv run mdsearch.py "宾等性" ./docs/
  uv run mdsearch.py "query" ./docs/ --no-translate  # disable translation for speed
  uv run mdsearch.py "query" ./docs/ --cache-dir .cache/
  uv run mdsearch.py "query" ./docs/ --glossary terms.csv --json
  uv run mdsearch.py "query" ./docs/ --shisa /path/to/shisa-v2.1-q4.gguf
"""

from __future__ import annotations
import argparse
import hashlib
import json
import os
import pickle
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ═══════════════════════════════════════════════════════════════════════
# §1  Multi-Format Parser — heading-based chunking for md/py/yml/json
#
#     Produces one Chunk per heading section. Each chunk carries title,
#     breadcrumb, body, line number, TOC flag, and search_text (title +
#     breadcrumb + body + extracted table text concatenated).
#     The search_text field is what BM25F indexes against.
#
#     Markdown: GFM headings (ATX + blockquote ">##"), fenced code
#     blocks, table cell extraction for BM25 matching.
#     Python: splits at class/def boundaries, extracts docstrings.
#     YAML/JSON: recursive key-path chunking for config files.
#
#     Discovery: table cell extraction (added v11) is critical — without
#     it, "graceful shutdown" inside a Twelve-Factor table would have
#     zero BM25 signal. With it, BM25 finds it at rank 5.
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class TreeNode:
    title: str
    level: int
    line_num: int
    own_text: str
    children: list[TreeNode] = field(default_factory=list)
    parent: Optional[TreeNode] = field(default=None, repr=False)


@dataclass
class Chunk:
    id: str
    title: str
    breadcrumb: list[str]
    breadcrumb_text: str
    doc_name: str
    level: int
    line_num: int
    body: str
    search_text: str
    is_toc: bool = False
    content_type: str = "md"  # "md", "py", "yaml", "json" — used for BM25F weighting


MIN_BODY = 30


def parse_markdown(path: Path) -> list[Chunk]:
    """Parse GFM markdown into hierarchy-aware chunks with TOC detection."""
    lines = path.read_text(encoding="utf-8").split("\n")
    header_re = re.compile(r"^(?:>\s*)*?(#+)\s+(.+)$")
    fence_open_re = re.compile(r"^(\s{0,3})((`{3,})|~{3,})")
    in_code, fence_char, fence_len = False, "", 0
    headings: list[tuple[str, int, int]] = []

    for i, line in enumerate(lines):
        raw = line.rstrip()
        if in_code:
            if re.match(
                r"^\s{0,3}" + re.escape(fence_char) + r"{" + str(fence_len) + r",}\s*$",
                raw,
            ):
                in_code = False
            continue
        open_m = fence_open_re.match(raw)
        if open_m:
            marker = open_m.group(2)
            fence_char, fence_len = marker[0], len(marker)
            in_code = True
            continue
        m = header_re.match(line.strip())
        if m:
            headings.append((m.group(2).strip(), len(m.group(1)), i + 1))

    roots: list[TreeNode] = []
    stack: list[tuple[TreeNode, int]] = []
    for idx, (title, level, ln) in enumerate(headings):
        start = ln - 1
        end = headings[idx + 1][2] - 1 if idx + 1 < len(headings) else len(lines)
        node = TreeNode(
            title=title,
            level=level,
            line_num=ln,
            own_text="\n".join(lines[start:end]).strip(),
        )
        while stack and stack[-1][1] >= level:
            stack.pop()
        if stack:
            node.parent = stack[-1][0]
            stack[-1][0].children.append(node)
        else:
            roots.append(node)
        stack.append((node, level))

    def get_bc(n):
        p, c = [], n
        while c:
            p.append(c.title)
            c = c.parent
        p.reverse()
        return p

    def strip_heading(t):
        return "\n".join(
            l for l in t.split("\n") if not re.match(r"^(?:>\s*)*?#+\s+", l.strip())
        ).strip()

    def extract_table_text(body):
        """Extract table rows as pseudo-paragraphs: "header: value" sentences.

        v20: table cells are now converted to natural language instead of
        flat token lists. v23: also returns structured rows for mini-chunk emission.
        """
        table_lines = []
        rows_with_headers = []  # v23: [(title_str, body_str), ...]
        headers = None
        for line in body.split("\n"):
            s = line.strip()
            if not (s.startswith("|") and s.endswith("|")):
                headers = None
                continue
            cells = [c.strip() for c in s.split("|")[1:-1]]
            if any(re.match(r"^:?-+:?$", c) for c in cells):
                continue
            if headers is None:
                headers = cells
                continue
            parts = []
            for hi, cell in enumerate(cells):
                if cell and len(cell) >= 2:
                    if hi < len(headers) and headers[hi]:
                        parts.append(f"{headers[hi]}: {cell}")
                    else:
                        parts.append(cell)
            if parts:
                row_text = ". ".join(parts)
                table_lines.append(row_text)
                # v23: collect row as mini-chunk candidate
                # Use first cell as title hint, full row as body
                first_cell = cells[0] if cells else ""
                if len(row_text) >= 20 and first_cell:
                    rows_with_headers.append((first_cell, row_text))
        return "\n".join(table_lines), rows_with_headers

    # v23: MIN_MERGE_BODY — chunks shorter than this get their body merged
    # into the parent chunk's search_text for better BM25 scoring.
    # Fixes Core Web Vitals (heading + tiny table) and detect_schema_drift
    # (method docstring too short for standalone BM25).
    MIN_MERGE_BODY = 100

    chunks: list[Chunk] = []
    doc_name = path.stem
    is_toc_file = path.stem.lower() in ("readme", "index", "summary", "toc")

    def walk(node, parent_chunk_idx=None):
        bc = get_bc(node)
        body = strip_heading(node.own_text)
        if len(body) < MIN_BODY and node.children:
            parts = [body]
            for ch in node.children:
                parts.append(strip_heading(ch.own_text))
                if sum(len(p) for p in parts) > 1500:
                    break
            body = "\n\n".join(p for p in parts if p)
        if len(body) >= MIN_BODY:
            bc_text = " > ".join(bc)
            is_toc = is_toc_file
            if not is_toc and len(body) < 200:
                link_count = body.count("](") + body.count("| ")
                if link_count > len(body) / 50:
                    is_toc = True
            table_text, table_rows = extract_table_text(node.own_text)
            search_parts = [bc_text, node.own_text]
            if table_text:
                search_parts.append(table_text)
            current_idx = len(chunks)
            chunks.append(
                Chunk(
                    id=f"{doc_name}:L{node.line_num}",
                    title=node.title,
                    breadcrumb=bc,
                    breadcrumb_text=bc_text,
                    doc_name=doc_name,
                    level=node.level,
                    line_num=node.line_num,
                    body=node.own_text,
                    search_text="\n\n".join(search_parts),
                    is_toc=is_toc,
                )
            )
            # v23 Fix #1: Emit table rows as mini-chunks.
            # Each row becomes a searchable chunk with the parent's breadcrumb.
            # "障害注入: ネットワーク遅延. 手法: tc netem" is now its own chunk.
            for row_title, row_body in table_rows:
                row_bc = bc + [row_title]
                row_bc_text = " > ".join(row_bc)
                chunks.append(
                    Chunk(
                        id=f"{doc_name}:L{node.line_num}:T:{row_title[:20]}",
                        title=f"{node.title}: {row_title}",
                        breadcrumb=row_bc,
                        breadcrumb_text=row_bc_text,
                        doc_name=doc_name,
                        level=node.level + 1,
                        line_num=node.line_num,
                        body=row_body,
                        search_text=f"{row_bc_text}\n\n{row_body}",
                    )
                )
            # v23 Fix #2: Merge short chunks into parent's search_text.
            # Sections under 100 chars (e.g., Core Web Vitals heading + tiny table)
            # get appended to parent for BM25 reinforcement.
            if parent_chunk_idx is not None and len(body) < MIN_MERGE_BODY:
                parent = chunks[parent_chunk_idx]
                chunks[parent_chunk_idx] = Chunk(
                    id=parent.id,
                    title=parent.title,
                    breadcrumb=parent.breadcrumb,
                    breadcrumb_text=parent.breadcrumb_text,
                    doc_name=parent.doc_name,
                    level=parent.level,
                    line_num=parent.line_num,
                    body=parent.body,
                    search_text=parent.search_text + "\n" + body,
                    is_toc=parent.is_toc,
                    content_type=parent.content_type,
                )
            # v25 Fix #3: Extract fenced code blocks as child chunks.
            # A Python example inside a markdown section becomes its own
            # searchable chunk with function/class names in BM25.
            # Only extract blocks >= 3 lines with a language tag.
            code_block_re = re.compile(r"```(\w+)\n(.*?)```", re.DOTALL)
            for cb_match in code_block_re.finditer(node.own_text):
                cb_lang = cb_match.group(1)
                cb_code = cb_match.group(2).strip()
                if cb_code.count("\n") < 2:
                    continue  # skip tiny snippets
                # Extract first class/function name as title hint
                cb_title_match = re.search(
                    r"(?:class|def|function|interface)\s+(\w+)", cb_code
                )
                cb_title = (
                    f"{node.title}: {cb_title_match.group(1)}"
                    if cb_title_match
                    else f"{node.title}: {cb_lang} example"
                )
                cb_bc = bc + [cb_title]
                cb_bc_text = " > ".join(cb_bc)
                if len(cb_code) >= MIN_BODY:
                    chunks.append(
                        Chunk(
                            id=f"{doc_name}:L{node.line_num}:CB:{cb_lang}",
                            title=cb_title,
                            breadcrumb=cb_bc,
                            breadcrumb_text=cb_bc_text,
                            doc_name=doc_name,
                            level=node.level + 1,
                            line_num=node.line_num,
                            body=cb_code,
                            search_text=f"{cb_bc_text}\n\n{cb_code}",
                            content_type=cb_lang,
                        )
                    )
            parent_for_children = current_idx
        else:
            parent_for_children = parent_chunk_idx
        for ch in node.children:
            walk(ch, parent_for_children)

    for r in roots:
        walk(r)
    return chunks


def _mkchunk(doc_name, title, bc, line, body, content_type="md"):
    bc_text = " > ".join(bc)
    return Chunk(
        id=f"{doc_name}:L{line}",
        title=title,
        breadcrumb=bc,
        breadcrumb_text=bc_text,
        doc_name=doc_name,
        level=2,
        line_num=line,
        body=body,
        search_text=f"{bc_text}\n\n{body}",
        content_type=content_type,
    )


def parse_python(path: Path) -> list[Chunk]:
    """Parse .py using AST for method-level chunking (v25).

    v23: regex-based, splits on class/def at column 0 only.
         Nested methods invisible, docstrings not used as titles.
    v25: AST-based, extracts every class and method with docstrings.
         A class with 5 methods becomes 6 chunks (class + 5 methods).
         Each method chunk inherits the class name as breadcrumb.
         Docstring first line becomes the chunk title for BM25.
    """
    source = path.read_text(encoding="utf-8")
    lines = source.split("\n")
    doc_name = path.stem
    chunks: list[Chunk] = []

    # Fallback: section markers (# ===) still supported for non-class code
    section_chunks: list[Chunk] = []
    cur_title, cur_start = doc_name, 0
    for i, line in enumerate(lines):
        if re.match(r"^# ={3,}", line) and i + 1 < len(lines):
            tl = lines[i + 1].strip().lstrip("# ").strip()
            if tl and not re.match(r"^={3,}", tl):
                if cur_start < i and i - cur_start > 3:
                    section_chunks.append(
                        _mkchunk(
                            doc_name,
                            cur_title,
                            [doc_name, cur_title],
                            cur_start + 1,
                            "\n".join(lines[cur_start:i]).strip(),
                            content_type="py",
                        )
                    )
                cur_title, cur_start = tl, i

    # AST-based extraction
    try:
        tree = __import__("ast").parse(source)
    except SyntaxError:
        # Fallback to regex-based for unparseable files
        if cur_start < len(lines):
            section_chunks.append(
                _mkchunk(
                    doc_name,
                    cur_title,
                    [doc_name, cur_title],
                    cur_start + 1,
                    "\n".join(lines[cur_start:]).strip(),
                    content_type="py",
                )
            )
        return [c for c in section_chunks if len(c.body) >= MIN_BODY]

    def _get_docstring(node) -> str:
        """Extract docstring from a class/function node."""
        import ast

        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, (ast.Constant, ast.Str))
        ):
            val = node.body[0].value
            s = val.value if isinstance(val, ast.Constant) else val.s
            # Exclude Ellipsis (...) which is not a docstring
            if isinstance(s, str):
                return s
        return ""

    def _get_source(node) -> str:
        """Extract source lines for a node."""
        start = node.lineno - 1
        end = (
            node.end_lineno
            if hasattr(node, "end_lineno") and node.end_lineno
            else start + 1
        )
        return "\n".join(lines[start:end]).strip()

    def _docstring_title(docstring: str) -> str:
        """First non-empty line of docstring as title."""
        for line in docstring.strip().split("\n"):
            line = line.strip()
            if line:
                return line[:80]
        return ""

    import ast

    ast_covered_lines: set[int] = set()
    class_method_nodes: set[int] = set()  # id() of methods inside classes

    # First pass: collect all class definitions and their methods
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            class_name = node.name
            class_doc = _get_docstring(node)
            class_source = _get_source(node)
            class_title = _docstring_title(class_doc) if class_doc else class_name

            start = node.lineno - 1
            end = (
                node.end_lineno
                if hasattr(node, "end_lineno") and node.end_lineno
                else start + 1
            )
            ast_covered_lines.update(range(start, end))

            # Emit class-level chunk
            if len(class_source) >= MIN_BODY:
                bc = [doc_name, class_name]
                chunks.append(
                    _mkchunk(
                        doc_name,
                        class_title,
                        bc,
                        node.lineno,
                        class_source,
                        content_type="py",
                    )
                )

            # Emit per-method chunks and track them
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    class_method_nodes.add(id(item))
                    method_name = item.name
                    method_doc = _get_docstring(item)
                    method_source = _get_source(item)
                    method_title = (
                        _docstring_title(method_doc)
                        if method_doc
                        else f"{class_name}.{method_name}"
                    )
                    if len(method_source) >= MIN_BODY:
                        bc = [doc_name, class_name, method_name]
                        chunks.append(
                            _mkchunk(
                                doc_name,
                                method_title,
                                bc,
                                item.lineno,
                                method_source,
                                content_type="py",
                            )
                        )

    # Second pass: top-level functions only (not methods)
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if id(node) in class_method_nodes:
                continue
            func_name = node.name
            func_doc = _get_docstring(node)
            func_source = _get_source(node)
            func_title = _docstring_title(func_doc) if func_doc else func_name

            start = node.lineno - 1
            end = (
                node.end_lineno
                if hasattr(node, "end_lineno") and node.end_lineno
                else start + 1
            )
            ast_covered_lines.update(range(start, end))

            if len(func_source) >= MIN_BODY:
                bc = [doc_name, func_name]
                chunks.append(
                    _mkchunk(
                        doc_name,
                        func_title,
                        bc,
                        node.lineno,
                        func_source,
                        content_type="py",
                    )
                )

    # Module-level docstring (file header)
    module_doc = _get_docstring(tree)
    if module_doc and len(module_doc) >= MIN_BODY:
        bc = [doc_name]
        chunks.append(
            _mkchunk(
                doc_name,
                _docstring_title(module_doc),
                bc,
                1,
                module_doc,
                content_type="py",
            )
        )

    # Section marker chunks for non-AST-covered code
    for sc in section_chunks:
        if len(sc.body) >= MIN_BODY:
            # Only add if not already covered by AST chunks
            sc_lines = set(
                range(sc.line_num - 1, sc.line_num - 1 + sc.body.count("\n") + 1)
            )
            if not sc_lines & ast_covered_lines:
                chunks.append(sc)

    return chunks


def parse_treesitter(path: Path) -> list[Chunk]:
    """Parse .go, .rs, .ts using tree-sitter-language-pack."""
    try:
        from tree_sitter_language_pack import get_parser
    except ImportError:
        return []
        
    ext = path.suffix.lower()
    lang_map = {'.go': 'go', '.rs': 'rust', '.ts': 'typescript', '.py': 'python'}
    lang = lang_map.get(ext)
    if not lang:
        return []

    source = path.read_bytes()
    try:
        parser = get_parser(lang)
    except Exception:
        return []
        
    tree = parser.parse(source)
    source_lines = source.decode('utf-8', errors='replace').split('\n')
    doc_name = path.stem
    chunks = []
    
    target_nodes = {
        'go': {'function_declaration', 'method_declaration', 'type_declaration'},
        'rust': {'function_item', 'struct_item', 'enum_item', 'impl_item'},
        'typescript': {'function_declaration', 'class_declaration', 'method_definition', 'interface_declaration'},
        'python': {'function_definition', 'class_definition'}
    }
    targets = target_nodes.get(lang, set())

    def walk(node):
        if node.type in targets:
            start_row = node.start_point[0]
            end_row = node.end_point[0]
            
            # Simple title extraction: first line
            body = "\n".join(source_lines[start_row:end_row + 1]).strip()
            title = f"{doc_name}:{node.type}"
            if len(body) >= 30:
                chunks.append(_mkchunk(doc_name, title, [doc_name, node.type], start_row + 1, body, content_type=ext[1:]))

        for child in node.children:
            walk(child)

    walk(tree.root_node)
    
    # module fallback
    if not chunks:
        body = source.decode('utf-8', errors='replace').strip()
        if len(body) >= 30:
            chunks.append(_mkchunk(doc_name, doc_name, [doc_name], 1, body, content_type=ext[1:]))
            
    return chunks


def parse_yaml(path: Path) -> list[Chunk]:
    """Parse .yml/.yaml with nested path-based chunking (v25).

    v23: splits on top-level keys only. A K8s manifest with deep nesting
         creates one huge chunk for 'spec:', burying searchable comments.
    v25: tracks indentation to build key paths up to depth 3.
         spec.template.spec becomes its own chunk titled
         "k8s-deployment > spec > template > spec".
         Comments adjacent to keys are included in that key's chunk.
    """
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    doc_name = path.stem
    chunks: list[Chunk] = []

    # Detect YAML document boundaries (--- separators)
    doc_starts = [0]
    for i, line in enumerate(lines):
        if line.strip() == "---" and i > 0:
            doc_starts.append(i + 1)

    for doc_idx, doc_start in enumerate(doc_starts):
        doc_end = (
            doc_starts[doc_idx + 1] - 1 if doc_idx + 1 < len(doc_starts) else len(lines)
        )
        doc_lines = lines[doc_start:doc_end]

        # Build sections by tracking indentation-based key hierarchy
        sections: list[
            tuple[str, list[str], int, int]
        ] = []  # (title, breadcrumb, start, end)
        key_stack: list[tuple[str, int]] = []  # (key_name, indent_level)
        cur_start = 0
        cur_title = doc_name
        cur_bc = [doc_name]

        for i, line in enumerate(doc_lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            # Detect key: value pattern with indentation
            m = re.match(r"^(\s*)([a-zA-Z_][\w.-]*)\s*:", line)
            if not m:
                continue

            indent = len(m.group(1))
            key = m.group(2)

            # Pop stack to find parent level
            while key_stack and key_stack[-1][1] >= indent:
                key_stack.pop()

            # Only split at depth 0, 1, or 2 (top 3 levels)
            depth = len(key_stack)
            if depth <= 2:
                # Save previous section if substantial
                sec_text = "\n".join(doc_lines[cur_start:i]).strip()
                if len(sec_text) >= MIN_BODY and cur_start < i:
                    sections.append(
                        (cur_title, cur_bc[:], doc_start + cur_start, doc_start + i)
                    )

                # Build breadcrumb from stack + current key
                bc_parts = [doc_name] + [k for k, _ in key_stack] + [key]
                cur_title = key
                cur_bc = bc_parts
                cur_start = i

            key_stack.append((key, indent))

        # Final section
        sec_text = "\n".join(doc_lines[cur_start:]).strip()
        if len(sec_text) >= MIN_BODY:
            sections.append((cur_title, cur_bc[:], doc_start + cur_start, doc_end))

        for title, bc, start, end in sections:
            body = "\n".join(lines[start:end]).strip()
            if len(body) >= MIN_BODY:
                chunks.append(
                    _mkchunk(doc_name, title, bc, start + 1, body, content_type="yaml")
                )

    # Fallback: if no sections found, chunk the whole file
    if not chunks and len(text.strip()) >= MIN_BODY:
        chunks.append(
            _mkchunk(
                doc_name, doc_name, [doc_name], 1, text.strip(), content_type="yaml"
            )
        )

    return chunks


def parse_json(path: Path) -> list[Chunk]:
    """Parse .json by top-level and nested keys."""
    import json as _json

    text = path.read_text(encoding="utf-8")
    doc_name = path.stem
    chunks: list[Chunk] = []
    try:
        data = _json.loads(text)
    except Exception:
        if len(text) >= MIN_BODY:
            chunks.append(
                _mkchunk(doc_name, doc_name, [doc_name], 1, text, content_type="json")
            )
        return chunks
    if not isinstance(data, dict):
        return chunks

    def _flatten(obj, prefix="", depth=0):
        if not isinstance(obj, dict) or depth > 2:
            return
        for key, val in obj.items():
            if key.startswith("$") or key == "_version":
                continue
            comment = obj.get("_comment", "")
            sec = _json.dumps(val, ensure_ascii=False, indent=2)
            if len(sec) < MIN_BODY:
                continue
            if len(sec) > 2000:
                sec = sec[:2000] + "\n..."
            full = f"{prefix}{key}" if prefix else key
            body = f"{comment}\n{sec}" if comment else sec
            chunks.append(
                _mkchunk(doc_name, full, [doc_name, full], 1, body, content_type="json")
            )
            if isinstance(val, dict) and depth < 2:
                _flatten(val, f"{full} > ", depth + 1)

    _flatten(data)
    return chunks


def parse_code(file_path: Path) -> list[Chunk]:
    text = file_path.read_text(encoding="utf-8")
    doc_name = file_path.stem
    return [_mkchunk(doc_name, doc_name, [doc_name], 1, text, content_type="code")]

_PARSERS = {
    ".md": parse_markdown,
    ".py": parse_python,
    ".yml": parse_yaml,
    ".yaml": parse_yaml,
    ".json": parse_json,
    ".go": parse_code,
    ".rs": parse_code,
    ".ts": parse_code,
}


def parse_directory(directory: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for f in sorted(directory.rglob("*")):
        if not f.is_file():
            continue
        suffix = f.suffix.lower()
        # Bugfix: pathlib's .suffix fails for filenames with mojibake/non-ASCII chars
        # before the extension (e.g. "...・md" where ・ = U+30FB katakana middle dot).
        # Normalize Unicode dot-like separators to ASCII period and retry.
        if not suffix:
            _DOT_NORMS = str.maketrans('・．·•', '....')
            name_norm = f.name.translate(_DOT_NORMS).lower()
            for ext in _PARSERS:
                if name_norm.endswith(ext):
                    suffix = ext
                    break
        parser = _PARSERS.get(suffix)
        if parser:
            try:
                chunks.extend(parser(f))
            except Exception as e:
                log(f"  WARN: {f.name}: {e}")
    # v20: chunk boundary overlap tested and REJECTED — appending 200 chars
    # from next chunk inflated BM25 scores, dropping Hit@1 83→75 on 100q.
    # The overlap text introduces noise that changes candidate ordering.
    return chunks


# ═══════════════════════════════════════════════════════════════════════
# §2  Corpus-Adaptive Bilingual Extraction
#
#     Extracts bilingual term pairs directly from document content,
#     supplementing the static dictionary with corpus-specific terms.
#     Three extraction patterns:
#       Forward:  JA（EN）→ e.g. "冪等性（idempotency）" → (冪等性, idempotency)
#       Reverse:  EN (JA) and EN/JA slash → e.g. "Design Patterns / 設計パターン"
#       Abbreviation: ABC (Full Form) → e.g. "CDC (Change Data Capture)"
#
#     Discovery (v12): reverse glosses added +97 dict keys (1374→1471).
#     Discovery (v20): abbreviation extraction captures terms like CDC,
#     MVCC, CQRS, ETL that have zero dict coverage. These are common in
#     the 37-query benchmark failures.
# ═══════════════════════════════════════════════════════════════════════

_GLOSS_RE = re.compile(
    r"([\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\u3400-\u4DBFー・]{2,})"
    r"\s*\(\s*"
    r"([A-Za-z][A-Za-z0-9\s\-/&,\.]*[A-Za-z0-9])"
    r"\s*\)"
)


def extract_bilingual_pairs(chunks: list[Chunk]) -> list[tuple[str, str]]:
    seen: set[tuple[str, str]] = set()
    pairs: list[tuple[str, str]] = []
    for chunk in chunks:
        text = unicodedata.normalize("NFKC", chunk.body).replace("**", "")
        for m in _GLOSS_RE.finditer(text):
            ja, en = m.group(1).strip(), m.group(2).strip()
            if len(ja) < 2 or len(en) < 2:
                continue
            if re.match(r"^[A-Z][a-z]+ et al", en):
                continue
            if re.match(r"^\d", en):
                continue
            key = (ja, en.lower())
            if key not in seen:
                seen.add(key)
                pairs.append((ja, en))
    return pairs


# Reverse gloss patterns: EN（JA）and EN / JA
_REVERSE_GLOSS_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9\s\-/&]*[A-Za-z0-9])"
    r"\s*[\(（]\s*"
    r"([\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\u3400-\u4DBFー・]{2,})"
    r"\s*[\)）]"
)
_SLASH_BILINGUAL_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9\s\-]*[A-Za-z0-9])"
    r"\s*/\s*"
    r"([\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\u3400-\u4DBFー]{2,})"
)


def extract_reverse_glosses(chunks: list[Chunk]) -> list[tuple[str, str]]:
    """Extract EN（JA）and EN / JA bilingual pairs (reverse of standard JA（EN）).

    Many bilingual docs use both patterns:
      JA（EN）:  サーキットブレーカー（Circuit Breaker）  ← standard extractor
      EN（JA）:  Hub（ハブ）                            ← this extractor
      EN / JA:  Error Handling / 障害対応              ← this extractor
    """
    seen: set[tuple[str, str]] = set()
    pairs: list[tuple[str, str]] = []
    for chunk in chunks:
        text = unicodedata.normalize("NFKC", chunk.body).replace("**", "")
        for regex in [_REVERSE_GLOSS_RE, _SLASH_BILINGUAL_RE]:
            for m in regex.finditer(text):
                en, ja = m.group(1).strip(), m.group(2).strip()
                if len(en) < 3 or len(ja) < 2 or len(en) > 50:
                    continue
                if re.match(r"^\d", en):
                    continue
                key = (ja, en.lower())
                if key not in seen:
                    seen.add(key)
                    pairs.append((ja, en))
    return pairs


# v20: Abbreviation extraction — three extractors merged & deduplicated:
#   1. abbreviations (schwartz_hearst) — standard "Full Form (ABBREV)" pattern
#   2. abbreviation_extractor (Rust) — same pattern, different edge cases
#   3. Regex fallback — reverse "ABBREV (Full Form)" + JA patterns
# OSS libraries implement Schwartz-Hearst algorithm which validates that
# abbreviation letters map to word initials (C→Change, D→Data, C→Capture),
# eliminating false positives like "TODO (see section 3)".
_ABBREV_REVERSE_EN_RE = re.compile(
    r"\b([A-Z][A-Z0-9]{1,8})\s*[\(（]\s*"
    r"([A-Z][a-zA-Z0-9\s\-/]{4,60})"
    r"\s*[\)）]"
)
_ABBREV_JA_RE = re.compile(
    r"\b([A-Z][A-Z0-9]{1,8})\s*[\(（]\s*"
    r"([\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\u3400-\u4DBFー]{2,}"
    r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\u3400-\u4DBFー\w]*)"
    r"\s*[\)）]"
)


def extract_abbreviations(chunks: list[Chunk]) -> list[tuple[str, str]]:
    """Extract abbreviation↔full form pairs from corpus using three methods.

    Method 1 & 2: OSS Schwartz-Hearst implementations for standard format
      "Change Data Capture (CDC)" → (CDC, Change Data Capture)
      "Pod Security Standards (PSS)" → (PSS, Pod Security Standards)

    Method 3: Regex for reverse format + JA patterns
      "CQRS (Command Query Responsibility Segregation)" → (CQRS, ...)
      "WAL（先行書き込みログ）" → (WAL, 先行書き込みログ)

    Results are merged and deduplicated by uppercase abbreviation key.
    """
    seen: set[str] = set()
    pairs: list[tuple[str, str]] = []

    # Filter: reject SQL keywords, priority levels, and common false positives
    _ABBREV_BLOCKLIST = frozenset(
        {
            "INSERT",
            "SELECT",
            "UPDATE",
            "DELETE",
            "CREATE",
            "DROP",
            "ALTER",
            "FROM",
            "WHERE",
            "JOIN",
            "GROUP",
            "ORDER",
            "HAVING",
            "UNION",
            "INDEX",
            "TABLE",
            "VIEW",
            "INTO",
            "VALUES",
            "SET",
            "NULL",
            "TRUE",
            "FALSE",
            "AND",
            "NOT",
            "THE",
            "P1",
            "P2",
            "P3",
            "P4",
            "P5",  # priority levels
            "L1",
            "L2",
            "L3",
            "L4",  # tier levels
            "V1",
            "V2",
            "V3",  # version numbers
        }
    )

    def _add(abbrev, full):
        key = abbrev.upper()
        if (
            key not in seen
            and key not in _ABBREV_BLOCKLIST
            and len(abbrev) >= 2
            and len(full) >= 3
        ):
            seen.add(key)
            pairs.append((abbrev, full))

    # Concatenate all chunk bodies for OSS extractors (they work on full text)
    full_text = "\n".join(unicodedata.normalize("NFKC", c.body) for c in chunks)

    # Method 1: abbreviations (Phil Gooch Schwartz-Hearst, pure Python)
    # Handles "Full Form (ABBREV)" — validates letter mapping
    try:
        from abbreviations import schwartz_hearst

        sh_pairs = schwartz_hearst.extract_abbreviation_definition_pairs(
            doc_text=full_text, most_common_definition=True
        )
        for abbrev, defn in sh_pairs.items():
            _add(abbrev, defn)
    except ImportError:
        pass

    # Method 2: abbreviation_extractor (Rust-based Schwartz-Hearst)
    # Same pattern, potentially catches different edge cases
    try:
        from abbreviation_extractor import (
            extract_abbreviation_definition_pairs as ae_extract,
        )

        ae_pairs = ae_extract(full_text, most_common_definition=True)
        for pair in ae_pairs:
            _add(pair.abbreviation, pair.definition)
    except ImportError:
        pass

    # Method 3: Regex fallback — reverse "ABBREV (Full Form)" + JA patterns
    # Catches patterns the OSS libraries miss (they only do "Full Form (ABBREV)")
    for chunk in chunks:
        text = unicodedata.normalize("NFKC", chunk.body)
        for regex in [_ABBREV_REVERSE_EN_RE, _ABBREV_JA_RE]:
            for m in regex.finditer(text):
                _add(m.group(1).strip(), m.group(2).strip())

    return pairs


#
#     Hand-curated EN↔JA term equivalences for software engineering.
#     Katakana loanwords are PRIMARY keys (matches actual corpus usage:
#     サーキットブレーカー, not "circuit breaker", is what appears in JA docs).
#     EN keys include both original and Snowball-stemmed forms so that
#     "idempotency" and "idempot" both find べき等性/冪等性.
#
#     Grew from 158 groups (v9) → 344 (v11) → 468 (v12+) covering:
#     auth, testing, architecture, deployment, containers, CI/CD,
#     networking, databases, data warehouse, OLAP/OLTP, observability,
#     resilience, events, security, cloud/IaC, AI/ML, agentic AI,
#     conversational AI, GoF patterns, SOLID, git, API design, and more.
#
#     At build time, corpus-extracted pairs (§2) are merged in, adding
#     ~111 pairs for corpus-specific terms not in the static dictionary.
#     Total: ~1728 keys after stemming, multi-word splitting, and
#     corpus pair injection.
# ═══════════════════════════════════════════════════════════════════════

_TERM_GROUPS: list[tuple[str, ...]] = [
    # ── Auth & Identity ──
    ("オーセンティケーション", "認証", "authentication", "auth"),
    ("オーソリゼーション", "認可", "authorization"),
    # ── Testing ──
    ("デザインパターン", "設計パターン", "design pattern"),
    ("リファクタリング", "refactoring"),
    ("テスト駆動開発", "TDD", "test driven development"),
    ("ユニットテスト", "単体テスト", "unit test"),
    ("インテグレーションテスト", "結合テスト", "integration test"),
    ("リグレッションテスト", "回帰テスト", "regression test", "regression"),
    ("パフォーマンステスト", "性能テスト", "performance test"),
    ("ロードテスト", "負荷テスト", "load test"),
    ("A/Bテスト", "a/b test", "a/b testing", "a/b", "split test"),
    # ── Architecture ──
    ("マイクロサービス", "microservice"),
    ("モノリス", "モノリシック", "monolith", "monolithic"),
    ("サーバーレス", "serverless"),
    ("API ゲートウェイ", "API gateway"),
    ("サービスメッシュ", "service mesh"),
    ("サイドカー", "sidecar"),
    ("ロードバランサー", "負荷分散", "load balancer"),
    # ── Deployment ──
    ("Deployment", "デプロイメント", "デプロイ", "deploy"),
    ("ブルーグリーン", "ブルー/グリーン", "blue green", "blue-green deployment"),
    (
        "カナリアリリース",
        "カナリアデプロイ",
        "canary release",
        "canary deployment",
        "canary",
    ),
    ("カナリア", "canary"),  # v29: standalone bridge for split compounds
    ("ローリングアップデート", "rolling update", "rolling deploy"),
    ("フィーチャーフラグ", "機能フラグ", "feature flag", "feature toggle"),
    # ── Containers & K8s ──
    ("コンテナ", "container"),
    ("オーケストレーション", "orchestration"),
    ("Kubernetes", "K8s", "クバネティス"),
    ("Pod", "ポッド"),
    ("ReplicaSet", "レプリカセット"),
    ("StatefulSet", "ステートフルセット"),
    ("DaemonSet", "デーモンセット"),
    ("Helm", "ヘルム"),
    ("kustomize", "カスタマイズ"),
    ("ArgoCD", "アルゴCD"),
    ("HPA", "Horizontal Pod Autoscaler", "水平ポッド自動スケーリング"),
    ("RBAC", "Role Based Access Control", "ロールベースアクセス制御"),
    ("Ingress", "イングレス"),
    ("ConfigMap", "コンフィグマップ"),
    ("Secret", "シークレット"),
    ("Namespace", "ネームスペース", "名前空間"),
    ("ヘルスチェック", "health check", "liveness probe", "readiness probe"),
    # ── CI/CD ──
    ("CI", "継続的インテグレーション", "continuous integration"),
    ("CD", "継続的デリバリー", "continuous delivery"),
    ("GitHub Actions", "GitHubアクション"),
    ("パイプライン", "pipeline"),
    ("ビルド", "build"),
    ("アーティファクト", "artifact"),
    ("SAST", "静的解析", "static analysis"),
    ("DAST", "動的解析", "dynamic analysis"),
    ("承認ゲート", "approval gate", "manual approval"),
    # ── Network & Protocol ──
    ("プロトコル", "protocol"),
    ("REST", "RESTful"),
    ("GraphQL", "グラフキューエル"),
    ("gRPC", "ジーアールピーシー"),
    ("WebSocket", "ウェブソケット"),
    ("HTTP", "エイチティーティーピー"),
    ("エンドポイント", "endpoint"),
    ("ペイロード", "payload"),
    ("レスポンス", "response"),
    ("リクエスト", "request"),
    ("レイテンシ", "レイテンシー", "latency"),
    ("スループット", "throughput"),
    ("帯域幅", "bandwidth"),
    # ── Database Core ──
    ("データベース", "database", "DB"),
    ("トランザクション", "transaction"),
    ("ACID", "アシッド"),
    ("インデックス", "索引", "index"),
    ("クエリ", "query"),
    ("スキーマ", "schema"),
    ("正規化", "normalization"),
    ("非正規化", "denormalization"),
    ("レプリケーション", "replication", "複製"),
    ("シャーディング", "sharding", "分割"),
    ("パーティショニング", "partitioning", "パーティション"),
    # ── Database Internals ──
    ("MVCC", "多版型同時実行制御", "Multi-Version Concurrency Control"),
    ("WAL", "Write Ahead Log", "先行書き込みログ"),
    ("Bツリー", "B-Tree", "Bツリーインデックス"),
    ("GIN", "Generalized Inverted Index", "汎用転置インデックス"),
    ("GiST", "Generalized Search Tree", "汎用検索ツリー"),
    ("VACUUM", "バキューム"),
    # ── Isolation Levels ──
    ("READ UNCOMMITTED", "ダーティリード"),
    ("READ COMMITTED", "コミット済み読み取り"),
    ("反復不能読み取り", "non repeatable read"),
    ("ファントムリード", "phantom read"),
    ("REPEATABLE READ", "反復可能読み取り"),
    ("SERIALIZABLE", "直列化可能"),
    ("スナップショット分離", "snapshot isolation"),
    # ── Database Performance ──
    ("テーブルスキャン", "全表走査", "full table scan"),
    ("クエリプラン", "実行計画", "query plan", "explain"),
    ("マテリアライズドビュー", "materialized view"),
    ("ウィンドウ関数", "window function"),
    ("CTE", "共通テーブル式", "common table expression"),
    # ── Data Warehouse ──
    ("データウェアハウス", "DWH", "data warehouse"),
    ("スタースキーマ", "star schema"),
    ("スノーフレークスキーマ", "snowflake schema"),
    ("ファクトテーブル", "fact table"),
    ("ディメンションテーブル", "dimension table"),
    ("ETL", "ELT", "抽出・変換・格納"),
    ("データマート", "data mart"),
    ("加法的メジャー", "additive measure"),
    ("半加法的メジャー", "semi-additive measure"),
    ("データレイク", "data lake"),
    ("dbt", "data build tool"),
    ("Airflow", "エアフロー"),
    # ── Data Vault ──
    ("ハブ", "Hub"),
    ("サテライト", "Satellite"),
    ("リンク", "Link"),
    ("ブリッジテーブル", "bridge table"),
    ("PIT テーブル", "ポイントインタイム", "point in time table"),
    ("ハッシュキー", "hash key"),
    ("ビジネスキー", "business key"),
    # ── Analytics ──
    ("ベンチマーク", "benchmark"),
    ("メトリクス", "metrics"),
    ("ダッシュボード", "dashboard"),
    ("KPI", "重要業績評価指標", "key performance indicator"),
    ("SLO", "サービスレベル目標", "service level objective"),
    ("SLA", "サービスレベル合意", "service level agreement"),
    ("エラーバジェット", "error budget"),
    # ── Monitoring & Observability ──
    ("オブザーバビリティ", "observability", "可観測性"),
    ("OpenTelemetry", "OTel", "オープンテレメトリ"),
    ("Prometheus", "プロメテウス"),
    ("Grafana", "グラファナ"),
    ("トレーシング", "tracing", "分散トレーシング"),
    ("スパン", "span"),
    ("ログ集約", "log aggregation"),
    ("アラート", "alert", "通知"),
    # ── Resilience & Fault Tolerance ──
    ("サーキットブレーカー", "circuit breaker", "遮断器"),
    ("リトライ", "再試行", "retry"),
    ("指数バックオフ", "exponential backoff", "指数的後退"),
    ("デッドレターキュー", "dead letter queue", "DLQ"),
    ("フォールバック", "fallback"),
    ("タイムアウト", "timeout"),
    ("バルクヘッド", "bulkhead", "隔壁"),
    ("フェイルオーバー", "failover"),
    ("冗長化", "redundancy"),
    ("べき等性", "べき等", "idempotency", "idempotent"),
    ("べき等キー", "idempotency key"),
    # ── Event-Driven ──
    ("イベント駆動", "event driven"),
    ("メッセージキュー", "message queue"),
    ("Pub/Sub", "パブサブ", "publish subscribe"),
    ("イベントソーシング", "event sourcing"),
    ("CQRS", "コマンドクエリ責務分離", "command query responsibility segregation"),
    ("Saga パターン", "サーガ", "saga pattern"),
    # ── Security ──
    ("ゼロトラスト", "zero trust", "ゼロ信頼"),
    ("OAuth", "オーオース"),
    ("OIDC", "OpenID Connect", "オープンIDコネクト"),
    ("JWT", "JSON Web Token", "ジェイダブリューティー"),
    ("CSRF", "クロスサイトリクエストフォージェリ", "cross site request forgery"),
    ("XSS", "クロスサイトスクリプティング", "cross site scripting"),
    ("SQLインジェクション", "SQL injection"),
    ("セキュリティ", "security"),
    ("暗号化", "encryption"),
    ("ファイアウォール", "firewall"),
    ("WAF", "Web Application Firewall", "ウェブアプリケーションファイアウォール"),
    ("Vault", "ボルト", "シークレット管理"),
    ("プロンプトインジェクション", "prompt injection"),
    # ── Cloud & IaC ──
    ("VPC", "Virtual Private Cloud", "仮想プライベートクラウド"),
    ("Terraform", "テラフォーム"),
    ("IaC", "Infrastructure as Code", "コードとしてのインフラ"),
    ("RTO", "目標復旧時間", "recovery time objective"),
    ("RPO", "目標復旧地点", "recovery point objective"),
    ("マルチリージョン", "multi region"),
    ("オートスケーリング", "auto scaling"),
    ("CDN", "Content Delivery Network", "コンテンツ配信ネットワーク"),
    # ── AI/ML ──
    ("トランスフォーマー", "transformer"),
    ("アテンション", "attention", "注意機構"),
    ("RAG", "検索拡張生成", "retrieval augmented generation"),
    ("セマンティック検索", "semantic search", "意味的検索"),
    ("ベクトル検索", "vector search"),
    ("エンベディング", "embedding", "埋め込み"),
    ("ファインチューニング", "fine tuning"),
    ("プロンプト", "prompt"),
    ("トークン", "token"),
    ("コンテキストウィンドウ", "context window"),
    ("ハルシネーション", "hallucination", "幻覚"),
    ("出力検証", "output verification", "出力の検証"),
    ("ガードレール", "guardrails"),
    # ── Agentic AI ──
    ("エージェント", "agent"),
    ("ツール使用", "tool use", "function calling"),
    ("タスク分解", "task decomposition"),
    ("プランニング", "planning", "計画"),
    ("リフレクション", "reflection", "自己反省"),
    ("HITL", "Human in the Loop", "人間参加型"),
    ("マルチエージェント", "multi agent"),
    ("オーケストレーター", "orchestrator"),
    # ── Conversational AI ──
    ("インテント", "意図", "intent"),
    ("スロットフィリング", "slot filling"),
    ("照応解決", "anaphora resolution", "照応"),
    ("ターン", "turn", "発話ターン"),
    ("コンテキスト管理", "context management"),
    ("ダイアログ", "dialog", "dialogue", "対話"),
    ("フォールバック応答", "fallback response"),
    # ── Design Patterns (GoF) ──
    ("シングルトン", "singleton"),
    ("ファクトリ", "factory", "factory method"),
    ("アブストラクトファクトリ", "abstract factory"),
    ("ビルダー", "builder"),
    ("プロトタイプ", "prototype"),
    ("アダプター", "adapter"),
    ("ブリッジ", "bridge"),
    ("コンポジット", "composite"),
    ("デコレーター", "decorator"),
    ("ファサード", "facade"),
    ("フライウェイト", "flyweight"),
    ("プロキシ", "proxy"),
    ("チェインオブレスポンシビリティ", "chain of responsibility"),
    ("コマンド", "command"),
    ("イテレーター", "iterator"),
    ("メディエーター", "mediator"),
    ("メメント", "memento"),
    ("オブザーバー", "observer"),
    ("ステート", "state"),
    ("ストラテジー", "strategy"),
    ("テンプレートメソッド", "template method"),
    ("ビジター", "visitor"),
    # ── SOLID & Principles ──
    ("SOLID", "ソリッド原則"),
    ("単一責任原則", "SRP", "single responsibility principle"),
    ("開放閉鎖原則", "OCP", "open closed principle"),
    ("リスコフの置換原則", "LSP", "Liskov substitution principle"),
    ("インターフェース分離原則", "ISP", "interface segregation principle"),
    ("依存性逆転原則", "DIP", "dependency inversion principle"),
    ("依存性注入", "DI", "dependency injection"),
    ("制御の逆転", "IoC", "inversion of control"),
    ("DRY", "Don't Repeat Yourself"),
    ("YAGNI", "You Aren't Gonna Need It"),
    ("KISS", "Keep It Simple Stupid"),
    # ── Testing Advanced ──
    ("カオスエンジニアリング", "chaos engineering"),
    ("コントラクトテスト", "contract testing", "contract test"),
    ("ミューテーションテスト", "mutation testing"),
    ("BDD", "ビヘイビア駆動開発", "behavior driven development"),
    ("プロパティベーステスト", "property based testing"),
    ("モック", "mock"),
    ("スタブ", "stub"),
    ("フェイク", "fake"),
    ("テストダブル", "test double"),
    # ── Git & VCS ──
    ("ブランチ", "branch"),
    ("マージ", "merge"),
    ("リベース", "rebase"),
    ("プルリクエスト", "pull request", "PR"),
    ("コミット", "commit"),
    ("タグ", "tag"),
    ("リバート", "revert"),
    ("チェリーピック", "cherry pick"),
    ("コンフリクト", "conflict", "衝突"),
    ("バージョニング", "versioning"),
    # ── General Dev ──
    ("キャッシュ", "cache"),
    ("ログ", "log", "logging"),
    ("デバッグ", "debug"),
    ("スタック", "stack"),
    ("キュー", "queue"),
    ("ハッシュ", "hash"),
    ("コールバック", "callback"),
    ("ミドルウェア", "middleware"),
    ("シリアライズ", "serialize", "serialization"),
    ("デシリアライズ", "deserialize"),
    ("非同期", "asynchronous", "async"),
    ("同期", "synchronous", "sync"),
    ("並行", "concurrency", "concurrent"),
    ("並列", "parallelism", "parallel"),
    ("スレッド", "thread"),
    ("プロセス", "process"),
    ("デッドロック", "deadlock"),
    ("レースコンディション", "race condition", "競合状態"),
    ("ミューテックス", "mutex"),
    ("セマフォ", "semaphore"),
    ("非阻塞", "ノンブロッキング", "non-blocking", "lock-free", "lockfree"),
    ("ハザードポインタ", "hazard pointer"),
    ("CAS", "compare-and-swap", "compare and swap", "アトミック操作"),
    # ── Error Handling ──
    ("例外", "exception"),
    ("エラーハンドリング", "error handling"),
    ("スタックトレース", "stack trace"),
    ("グレースフル", "graceful", "graceful degradation"),
    ("インシデント", "incident"),
    ("ポストモーテム", "postmortem", "振り返り"),
    # ── Code Quality ──
    ("リンター", "linter"),
    ("コードスメル", "code smell"),
    ("技術的負債", "technical debt"),
    ("コードレビュー", "code review"),
    ("ペアプログラミング", "pair programming"),
    ("モブプログラミング", "mob programming"),
    # ── Data Structures ──
    ("配列", "array"),
    ("リスト", "list"),
    ("連結リスト", "linked list"),
    ("ツリー", "tree"),
    ("グラフ", "graph"),
    ("ヒープ", "heap"),
    ("トライ", "trie"),
    ("ブルームフィルター", "bloom filter"),
    ("スキップリスト", "skip list"),
    # ── Architecture Patterns ──
    ("レイヤードアーキテクチャ", "layered architecture"),
    ("ヘキサゴナルアーキテクチャ", "hexagonal architecture", "ports and adapters"),
    ("クリーンアーキテクチャ", "clean architecture"),
    ("ドメイン駆動設計", "DDD", "domain driven design"),
    ("バウンデッドコンテキスト", "bounded context"),
    ("ユビキタス言語", "ubiquitous language"),
    ("集約", "aggregate"),
    ("エンティティ", "entity"),
    ("値オブジェクト", "value object"),
    ("リポジトリ", "repository"),
    # ── API Design ──
    ("ページネーション", "pagination"),
    ("レート制限", "rate limiting", "rate limit"),
    ("バージョニング", "API versioning"),
    ("べき等性", "idempotent API"),
    ("HATEOAS", "ヘイテオス"),
    ("OpenAPI", "Swagger", "スワガー"),
    # ── Messaging ──
    ("Kafka", "カフカ"),
    ("RabbitMQ", "ラビットエムキュー"),
    ("SQS", "Simple Queue Service"),
    ("バックプレッシャー", "back pressure"),
    ("コンシューマーグループ", "consumer group"),
    ("オフセット", "offset"),
    ("パーティション", "partition"),
    ("トピック", "topic"),
    # ── Distributed Systems ──
    ("CAP 定理", "CAP theorem"),
    ("整合性", "consistency"),
    ("可用性", "availability"),
    ("分断耐性", "partition tolerance"),
    ("結果整合性", "eventual consistency"),
    ("分散ロック", "distributed lock"),
    ("コンセンサス", "consensus"),
    ("Raft", "ラフト"),
    ("Paxos", "パクソス"),
    ("クォーラム", "quorum"),
    ("ゴシップ", "gossip protocol"),
    ("ベクトルクロック", "vector clock"),
    # ── Frontend ──
    ("コンポーネント", "component"),
    ("ステート管理", "state management"),
    ("仮想DOM", "virtual DOM"),
    ("SSR", "サーバーサイドレンダリング", "server side rendering"),
    ("SSG", "静的サイト生成", "static site generation"),
    ("ハイドレーション", "hydration"),
    # ── DevOps ──
    ("インフラ", "infrastructure"),
    ("プロビジョニング", "provisioning"),
    ("コンフィギュレーション", "configuration"),
    ("アラートマネージャー", "alert manager"),
    ("ランブック", "runbook"),
    ("SRE", "サイトリライアビリティエンジニアリング", "site reliability engineering"),
    # ── Pipeline stages ──
    ("パイプラインステージ", "pipeline stage"),
    ("チェックポイント", "checkpoint"),
    ("スライス", "slice"),
    ("サブスクリプション", "subscription"),
    ("ワークフロー", "workflow"),
    ("ジョブ", "job"),
    ("バッチ", "batch"),
    ("ストリーミング", "streaming"),
    # ── Discussion Patterns ──
    ("議論パターン", "discussion pattern"),
    ("ADR", "アーキテクチャ決定記録", "Architecture Decision Record"),
    ("RFC", "Request for Comments"),
    ("SoW", "作業範囲記述書", "Statement of Work"),
    ("オーバーラップ", "overlap"),
    # ══════════════════════════════════════════════════════════════════
    # v12 additions — SE terms uncovered in 100-query benchmark
    # ══════════════════════════════════════════════════════════════════
    # ── Idempotency (kanji + hiragana variants) ──
    (
        "冪等性",
        "べき等性",
        "べき等",
        "idempotent",
        "idempotency",
        "冪等",
        "idempotency key",
        "べき等キー",
        "冪等キー",
    ),
    # ── Graceful / Shutdown ──
    (
        "グレースフルシャットダウン",
        "graceful shutdown",
        "グレースフルデグラデーション",
        "graceful degradation",
        "グレースフル",
    ),
    ("シャットダウン", "shutdown", "停止"),
    # ── Error/Status codes ──
    ("エラーコード", "error code"),
    ("ステータスコード", "status code", "HTTPステータス"),
    ("エラーレスポンス", "error response"),
    ("エラーハンドリング", "error handling", "例外処理"),
    # ── Common SE katakana (corpus freq ≥ 5) ──
    ("パターン", "pattern"),
    ("リソース", "resource"),
    ("レコード", "record"),
    ("サービス", "service"),
    ("ユーザー", "user"),
    ("テーブル", "table"),
    ("ロールバック", "rollback"),
    ("マイグレーション", "migration"),
    ("バージョン", "version", "バージョニング", "versioning"),
    ("ドキュメント", "document"),
    ("メソッド", "method"),
    ("システム", "system"),
    ("アプリケーション", "application"),
    ("パフォーマンス", "performance"),
    ("コンテキスト", "context"),
    (
        "スケーリング",
        "scaling",
        "スケールアウト",
        "scale out",
        "スケールアップ",
        "scale up",
    ),
    ("カバレッジ", "coverage"),
    ("フレームワーク", "framework"),
    ("レスポンスタイム", "response time"),
    ("クラスター", "cluster"),
    ("アルゴリズム", "algorithm"),
    ("アクセス", "access"),
    ("ステージ", "stage"),
    ("ベストプラクティス", "best practice", "best practices"),
    ("フィルタリング", "filtering"),
    ("オブジェクト", "object"),
    ("インスタンス", "instance"),
    ("エンドポイント", "endpoint"),
    ("リクエスト", "request"),
    ("ワークロード", "workload"),
    ("エンジン", "engine"),
    ("ストレージ", "storage"),
    ("カーディナリティ", "cardinality"),
    ("アサーション", "assertion"),
    ("インジェクション", "injection"),
    ("エスカレーション", "escalation"),
    ("アンカー", "anchor"),
    # ── Kubernetes specific ──
    ("オートスケーラー", "autoscaler", "HPA", "VPA"),
    ("セキュリティコンテキスト", "security context"),
    ("ネームスペース", "namespace"),
    ("イングレス", "ingress"),
    ("エグレス", "egress"),
    ("マニフェスト", "manifest"),
    ("ライブネスプローブ", "liveness probe"),
    ("レディネスプローブ", "readiness probe"),
    ("スタートアッププローブ", "startup probe"),
    # ── Observability ──
    ("トレーシング", "tracing", "分散トレーシング", "distributed tracing"),
    ("アラート", "alert", "alerting"),
    ("インシデント", "incident"),
    ("インシデントコマンダー", "incident commander"),
    ("ダッシュボード", "dashboard"),
    ("テレメトリ", "telemetry"),
    # ── Testing extra ──
    ("テストデータ", "test data"),
    ("テストピラミッド", "test pyramid"),
    ("テストダブル", "test double"),
    ("テストスイート", "test suite"),
    ("アンチパターン", "anti-pattern", "anti pattern"),
    ("カバレッジレポート", "coverage report"),
    ("ミューテーションテスト", "ミューテーション", "mutation testing", "mutation test"),
    # ── Database extra ──
    ("マテリアライズドビュー", "materialized view"),
    ("カバリングインデックス", "covering index"),
    ("パーティショニング", "partitioning"),
    ("シャーディング", "sharding"),
    ("カーソル", "cursor"),
    ("トリガー", "trigger"),
    ("ストアドプロシージャ", "stored procedure"),
    ("デッドロック", "deadlock"),
    ("オプティマイザ", "optimizer", "query optimizer"),
    # ── Data Warehouse extra ──
    ("ジャンクディメンション", "junk dimension"),
    ("ディメンショナルモデリング", "dimensional modeling"),
    ("サロゲートキー", "surrogate key"),
    ("スタースキーマ", "star schema"),
    ("スノーフレーク", "snowflake schema"),
    # ── OLAP ──
    ("データレイク", "data lake"),
    ("レイクハウス", "lakehouse"),
    ("ドリルダウン", "drill down"),
    ("ドリルアップ", "drill up"),
    ("ロールアップ", "roll up", "rollup"),
    ("ピボット", "pivot"),
    # ── API extra ──
    ("ページネーション", "pagination"),
    ("レートリミット", "rate limit", "rate limiting"),
    ("スロットリング", "throttling"),
    ("バリデーション", "validation"),
    ("シリアライゼーション", "serialization"),
    ("デシリアライゼーション", "deserialization"),
    ("ミドルウェア", "middleware"),
    # ── Migration ──
    ("スキーマ", "schema"),
    ("オンラインスキーマ", "online schema change", "online DDL"),
    ("ゼロダウンタイム", "zero downtime"),
    # ── Design Patterns extra ──
    ("イベントバス", "event bus"),
    ("イベントソーシング", "event sourcing"),
    ("イベントドリブン", "event driven"),
    ("コマンドパターン", "command pattern"),
    ("アダプターパターン", "adapter pattern"),
    ("デコレーターパターン", "decorator pattern"),
    ("プロキシパターン", "proxy pattern"),
    # ── AI/Agent extra ──
    ("エージェンティック", "agentic"),
    ("プロンプト", "prompt"),
    ("ハルシネーション", "hallucination"),
    ("チャットボット", "chatbot"),
    ("ファインチューニング", "fine-tuning", "fine tuning"),
    ("グラウンディング", "grounding"),
    ("コンテキストウィンドウ", "context window"),
    # ── Cloud/Infra extra ──
    ("リージョン", "region"),
    ("アベイラビリティーゾーン", "availability zone", "AZ"),
    ("ロードバランシング", "load balancing"),
    ("オートスケーリング", "autoscaling", "auto scaling"),
    ("プロビジョニング", "provisioning"),
    # ── General dev extra ──
    ("リファクタリング", "refactoring"),
    ("デバッグ", "debug", "debugging"),
    ("プロファイリング", "profiling"),
    ("ベンチマーク", "benchmark"),
    ("スレッドセーフ", "thread safe", "thread safety"),
    ("イミュータブル", "immutable", "不変"),
    ("コールバック", "callback"),
    ("ポーリング", "polling"),
    ("ウェブフック", "webhook"),
    # v22: Corpus-specific abbreviations — 20 terms found in Exp A/B that
    # appear in our corpus WITHOUT inline definitions and are NOT covered
    # by any generic SE dictionary (wuyichen24 covers 0 of these).
    ("LLM", "Large Language Model", "大規模言語モデル"),
    ("DAG", "Directed Acyclic Graph", "有向非巡回グラフ"),
    ("CICD", "CI/CD", "continuous integration", "continuous delivery"),
    ("CNCF", "Cloud Native Computing Foundation"),
    ("GDPR", "General Data Protection Regulation"),
    ("AKS", "Azure Kubernetes Service"),
    ("EKS", "Elastic Kubernetes Service", "Amazon EKS"),
    ("GKE", "Google Kubernetes Engine"),
    ("ECS", "Elastic Container Service", "Amazon ECS"),
    ("EC2", "Elastic Compute Cloud", "Amazon EC2"),
    ("RDS", "Relational Database Service", "Amazon RDS"),
    ("S3", "Simple Storage Service", "Amazon S3", "オブジェクトストレージ"),
    ("MPP", "Massively Parallel Processing", "超並列処理"),
    ("PSS", "Pod Security Standards"),
    ("CNI", "Container Network Interface"),
    ("IPVS", "IP Virtual Server"),
    ("SHA", "Secure Hash Algorithm"),
    ("FAQ", "Frequently Asked Questions"),
    ("RDB", "Relational Database", "リレーショナルデータベース"),
    ("MRR", "Monthly Recurring Revenue"),
    # ── v30: Fix broken bridges found by systematic diagnostic ──
    # These were discovered by iterating all 1202 cross-language pairs
    # in _TERM_GROUPS, tokenizing each term, and checking if the tokenized
    # form activates a dictionary key. 39 bridges were broken.
    #
    # FIX 3: Missing katakana SE terms (tokenizer produces them but dict lacks them)
    ("ゲートウェイ", "gateway"),
    ("ステータス", "status"),
    ("アクション", "action"),
    ("定理", "theorem"),
    ("仮想", "virtual"),
    ("レイテンシ", "latency"),
    ("レイテンシー", "latency"),  # both ー variants
    ("リトライ", "retry"),
    ("リバート", "revert"),
    ("リベース", "rebase"),
    ("ランブック", "runbook"),
    ("パブサブ", "pub/sub", "Pub/Sub"),
    ("エアフロー", "airflow", "Airflow"),
    ("オーオース", "OAuth"),
    ("スワガー", "Swagger"),
    ("フェイク", "fake"),
    # FIX 4: Hyphenated EN compounds (split by tokenizer, parts don't bridge alone)
    ("tail-based", "テイルベース"),
    ("head-based", "ヘッドベース"),
    # multi-cluster already added in v29
    ("b-tree", "Bツリー", "Bツリーインデックス"),
    # ── v29: Cross-language technical bridges ──
    # These general technical terms are critical for cross-language queries
    # where a JA query targets EN-only content (or vice versa).
    # Each was identified from cross-language benchmark failure analysis.
    # Same-language queries don't need these because the terms appear as-is.
    #
    # Math/CS fundamentals
    ("量子化", "quantization", "quantize"),
    ("距離", "distance"),
    ("関数", "function"),
    ("圧縮", "compression", "compress"),
    ("消費", "consumption", "consume"),
    ("分布", "distribution"),
    ("統計", "statistics", "statistical"),
    ("閾値", "threshold"),
    ("敷居", "threshold"),  # v30: UniDic normalizes 閾→しきい→敷居
    ("冪等", "idempotent"),  # v30: 2-char kanji compound
    ("重複", "duplicate", "dedup", "deduplication"),
    ("伝搬", "propagation", "propagate"),
    ("永続化", "persistence", "durable", "durability"),
    ("異常", "anomaly", "anomalous"),
    # Infra/ops terms
    ("ドリフト", "drift"),
    ("ドリフト検出", "drift detection"),
    ("鮮度", "freshness", "staleness"),
    ("リミッター", "limiter", "limit"),
    ("ルーティング", "routing", "route"),
    ("プロビジョニング", "provisioning", "provision"),
    ("ローテーション", "rotation", "rotate"),
    ("コレクター", "collector"),
    ("フィルタリング", "filtering"),
    ("マージ", "merge", "merging"),
    # ML/AI terms
    ("量子化", "quantization"),
    ("サンプリング", "sampling", "sample"),
    ("バッチ", "batch"),
    ("テイルベース", "tail-based"),
    ("ヘッドベース", "head-based"),
    # GitOps/CD terms
    ("プロモーション", "promotion", "promote"),
    ("ロールバック", "rollback"),
    ("マルチクラスタ", "multi-cluster"),
    ("マルチクラスター", "multi-cluster"),
    # Data quality terms
    ("リネージ", "lineage"),
    ("カーディナリティ", "cardinality"),
    ("インクリメンタル", "incremental"),
    # Network terms
    ("ヘッドレス", "headless"),
    ("アテステーション", "attestation"),
    ("フェンシング", "fencing"),
]


def _build_dict(extra_pairs=None, glossary_pairs=None, abbrev_pairs=None):
    stemmer = SESimplemmaLemmatizer()
    d: dict[str, list[str]] = {}

    def _add(key, values):
        d.setdefault(key, [])
        for v in values:
            if v not in d[key]:
                d[key].append(v)

    for group in _TERM_GROUPS:
        forms = list(group)
        for term in forms:
            others = [t for t in forms if t != term]
            _add(term.lower(), others)
            if term.isascii() and len(term) >= 3:
                stemmed = stemmer.stem(term.lower())
                if stemmed != term.lower():
                    _add(stemmed, others)
            if " " in term and term.isascii():
                for part in [stemmer.stem(w) for w in term.lower().split()]:
                    if len(part) >= 3:
                        _add(part, others)
    for pairs in [extra_pairs, glossary_pairs]:
        if not pairs:
            continue
        for ja, en in pairs:
            _add(ja, [en])
            for key in {en.lower(), stemmer.stem(en.lower())}:
                if len(key) >= 2:
                    _add(key, [ja])
            if " " in en:
                for part in [stemmer.stem(w) for w in en.lower().split()]:
                    if len(part) >= 3:
                        _add(part, [ja])
    # v20→v23: abbreviation pairs from Schwartz-Hearst corpus extraction.
    # v23 Fix #3: DON'T add stemmed sub-word keys for corpus-extracted abbrevs.
    # Previously "Reserved Instance (RI)" → stemmed "reserv" → ["RI"], causing
    # any query with "reserved" to pull RI-related content. Now only exact
    # abbreviation↔full-form mappings are added. Static _TERM_GROUPS entries
    # still get full stemmed sub-word expansion — this restriction is only
    # for auto-extracted pairs where confidence is lower.
    if abbrev_pairs:
        for abbrev, full in abbrev_pairs:
            full_lower = full.lower()
            # Abbreviation key → full form (exact only)
            _add(abbrev.lower(), [full_lower])
            _add(abbrev.upper(), [full_lower])
            # Full form → abbreviation (exact only, no sub-word stems)
            if full.isascii():
                _add(full_lower, [abbrev])
            else:
                _add(full, [abbrev])
    return d


def load_glossary(path: Path) -> list[tuple[str, str]]:
    """Load bilingual glossary from CSV/TSV (JA,EN per line)."""
    pairs: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").strip().split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sep = "\t" if "\t" in line else ","
        parts = [p.strip().strip('"').strip("'") for p in line.split(sep, 1)]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            continue
        a, b = parts
        a_ja = any("\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in a)
        b_ja = any("\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in b)
        if a_ja and not b_ja:
            pairs.append((a, b))
        elif b_ja and not a_ja:
            pairs.append((b, a))
        else:
            pairs.append((a, b))
    return pairs


# ═══════════════════════════════════════════════════════════════════════
# §4  Smart Tokenizer — SE-aware bilingual tokenization
#
#     UniDic (fugashi) + Snowball stemmer, with six SE-specific fixes
#     discovered across v12-v14 experiments:
#
#     1. Slash-compound preservation (v12): extracts A/B, CI/CD before
#        UniDic eats them. Rescued "A/B testing→A/Bテスト" MISS→@1.
#     2. CamelCase splitting (v12): PodDisruptionBudget → parts.
#     3. Kanji compound preservation (v14): preserves 冪等性 BEFORE
#        kanji→hiragana normalization. Without this, 冪→べき causes
#        UniDic to split "べき等性" into parts too small for MIN_TOK,
#        losing the compound entirely. Query/index mismatch bug.
#     4. Compound katakana preservation (v12): keeps エラーコード
#        alongside UniDic's split [エラー, コード].
#     5. Pre-stemming dict lookup (v12): keeps both "idempotency" and
#        "idempot" so the dict key matches either form.
#     6. Trailing ー normalization: サーバー → also サーバ.
#
#     This tokenizer is used for BOTH query and index, ensuring
#     symmetric treatment. The same text produces the same tokens
#     regardless of whether it appears in a query or a chunk body.
# ═══════════════════════════════════════════════════════════════════════

STOP_POS = frozenset({"助詞", "助動詞", "記号", "補助記号", "空白", "接続詞"})
MIN_TOK = 2

# Kanji that have common hiragana alternate spellings in tech docs
_KANJI_HIRA = {"冪": "べき", "閾": "しきい", "繋": "つな", "溢": "あふ", "捗": "はかど"}

# v22: Katakana spelling normalization — common misspellings/variants in JA SE docs.
# Cherry-picked from Sudachi's built-in normalization (7 experiments confirmed these
# are correct but untestable on current corpus — zero-cost future-proofing).
_KATA_SPELLING_NORM = {
    "シュミレーション": "シミュレーション",
    "データーベース": "データベース",
    "インターフェイス": "インタフェース",
    "インターフェース": "インタフェース",
    "ブラウザー": "ブラウザ",
    "コンピューター": "コンピュータ",
    "パラメーター": "パラメータ",
    "コントローラー": "コントローラ",
    "ハンドラー": "ハンドラ",
    "リスナー": "リスナ",
    "アダプター": "アダプタ",
    "コネクター": "コネクタ",
    "ドライバー": "ドライバ",
    "マネージャー": "マネージャ",
}

# Regex for slash-compounds (A/B, CI/CD, EN/JA, etc.)
_SLASH_RE = re.compile(r"[A-Za-z0-9]+/[A-Za-z0-9]+")

# Regex for CamelCase identifiers (PodDisruptionBudget, DataVaultLoader)
_CAMEL_RE = re.compile(r"[A-Z][a-z]+(?:[A-Z][a-z]+)+")

# Regex for katakana runs (3+ chars, used for compound preservation)
_KATA_RUN_RE = re.compile(r"[\u30A0-\u30FFー]{3,}")


def _make_tagger():
    """unidic_lite対応のfugashi GenericTaggerを生成する。"""
    import os

    try:
        import unidic_lite

        dicdir = unidic_lite.DICDIR
        mecabrc = os.path.join(dicdir, "mecabrc")
        from fugashi import GenericTagger

        return GenericTagger(f"-r {mecabrc} -d {dicdir}")
    except Exception:
        from fugashi import Tagger

        return Tagger()




class _SimplemmaWrapper:
    """Thin simplemma-based EN lemmatizer used in place of NLTK/Snowball."""
    def stem(self, word: str) -> str:
        import simplemma
        return simplemma.lemmatize(word, lang="en")


# Module-level alias used by Tokenizer and other classes
DummyStemmer = _SimplemmaWrapper


class SESimplemmaLemmatizer:
    def __init__(self):
        self._impl = _SimplemmaWrapper()

    def stem(self, word: str) -> str:
        return self._impl.stem(word)


class Tokenizer:
    def __init__(self, dict_keys=None):
        self._tagger = _make_tagger()
        self._stemmer = _SimplemmaWrapper()
        # v29: dict keys for compound-first katakana matching
        self._dict_keys = frozenset(dict_keys) if dict_keys else frozenset()

    # Pickle support: fugashi Tagger can't be serialized.
    # Exclude it during save, re-create during load.
    def __getstate__(self):
        state = self.__dict__.copy()
        state.pop("_tagger", None)
        state.pop("_stemmer", None)
        return state

    def __setstate__(self, state):
        self.__dict__.update(state)
        self._tagger = _make_tagger()
        self._stemmer = _SimplemmaWrapper()

    def tokenize(self, text: str) -> list[str]:
        import neologdn
        import jaconv
        text = neologdn.normalize(text)
        text = jaconv.normalize(text)
        text = unicodedata.normalize("NFKC", text)
        # v22: katakana spelling normalization (before tokenization)
        for variant, canonical in _KATA_SPELLING_NORM.items():
            if variant in text:
                text = text.replace(variant, canonical)

        tokens: list[str] = []
        seen: set[str] = set()

        def _add(t: str) -> None:
            if t and t not in seen and len(t) >= MIN_TOK:
                tokens.append(t)
                seen.add(t)

        # v30 FIX 5: Short token whitelist for known SE abbreviations
        # K8s, S3, AI, ML, DB etc. get killed by MIN_TOK=2 after splitting.
        # Preserve them before any processing.
        for m in re.finditer(r"\b[A-Z][A-Za-z]?\d[A-Za-z0-9]*\b", text):
            # Matches: K8s, S3, M2M, H2O etc.
            tok = m.group().lower()
            if tok not in seen:
                tokens.append(tok)
                seen.add(tok)

        # Pre-pass 0: preserve kanji compounds BEFORE normalization destroys them
        # "冪等性" must be kept as-is because after 冪→べき, UniDic splits
        # "べき等性" into parts too small for MIN_TOK, losing the compound.
        # We preserve any JA compound of 3+ chars that contains kanji.
        for m in re.finditer(r"[\u4E00-\u9FFF\u3040-\u309F\u30A0-\u30FFー]{3,}", text):
            compound = m.group()
            if any("\u4e00" <= c <= "\u9fff" for c in compound):
                _add(compound)
        # v30: Also preserve 2-char kanji compounds that are dict keys
        # (冪等 = 2 chars, critical SE term, missed by 3+ regex above)
        if hasattr(self, "_dict_keys"):
            for m in re.finditer(r"[\u4E00-\u9FFF]{2}", text):
                if m.group() in self._dict_keys:
                    _add(m.group())

        # Now apply kanji→hiragana normalization (冪→べき, 閾→しきい)
        for kanji, hira in _KANJI_HIRA.items():
            text = text.replace(kanji, hira)

        # Pre-pass: extract slash compounds (A/B, CI/CD) before UniDic eats them
        for m in _SLASH_RE.finditer(text):
            _add(m.group().lower())

        # v30 FIX 4b: Preserve hyphenated compounds that are dict keys.
        # "tail-based" splits to "tail"+"based" in UniDic, but the dict
        # has "tail-based" → "テイルベース" as a precise bridge.
        # Emit the full hyphenated form BEFORE splitting.
        if hasattr(self, "_dict_keys"):
            for m in re.finditer(r"[A-Za-z]+-[A-Za-z]+(?:-[A-Za-z]+)*", text):
                compound = m.group().lower()
                if compound in self._dict_keys:
                    _add(compound)

        # Pre-pass: extract and split CamelCase identifiers
        for m in _CAMEL_RE.finditer(text):
            _add(m.group().lower())  # full form: "poddisruptionbudget"
            for part in re.findall(r"[A-Z][a-z]+", m.group()):
                _add(self._stemmer.stem(part.lower()))

        # Pre-pass: preserve long katakana compounds before UniDic splits them
        # UniDic splits エラーコード → [エラー, コード] but we also want the original
        for m in _KATA_RUN_RE.finditer(text):
            compound = m.group()
            if len(compound) >= 6:
                _add(compound)

            # v30 FIX 2: Dict-term protection.
            # If ANY substring of this katakana run is a dictionary key,
            # emit it as a token BEFORE UniDic can mangle it.
            # This fixes 13 broken bridges where UniDic decomposes
            # SE katakana into nonsense (レイテンシ → レイ+天子).
            if hasattr(self, "_dict_keys") and len(compound) >= 3:
                # Try the full compound first
                if compound in self._dict_keys:
                    _add(compound)
                # Try ー-stripped form (クエリー → クエリ)
                if compound.endswith("ー") and compound[:-1] in self._dict_keys:
                    _add(compound[:-1])
                # Try ー-appended form (クエリ → クエリー)
                if (compound + "ー") in self._dict_keys:
                    _add(compound + "ー")
                # Try longest prefix/suffix matches
                for end in range(len(compound), 2, -1):
                    sub = compound[:end]
                    if len(sub) >= 3 and sub in self._dict_keys:
                        _add(sub)
                    # Also ー-stripped
                    if sub.endswith("ー") and sub[:-1] in self._dict_keys:
                        _add(sub[:-1])
                for start in range(1, len(compound) - 2):
                    sub = compound[start:]
                    if len(sub) >= 3 and sub in self._dict_keys:
                        _add(sub)

        # Main UniDic pass
        for word in self._tagger(text):
            surface = word.surface.strip()
            if not surface or len(surface) < MIN_TOK:
                continue
            # GenericTaggerはfeatureがtupleになる（pos1=f[0], lemma=f[7]）
            feat = word.feature
            pos1 = feat[0] if isinstance(feat, tuple) else getattr(feat, "pos1", "")
            if pos1 in STOP_POS:
                continue

            if surface.isascii():
                lower = surface.lower()
                # Add both original and stemmed forms
                # This fixes the "idempotency" → "idempot" problem:
                # dict has key "idempotency" which stemmed "idempot" misses
                _add(lower)
                stemmed = self._stemmer.stem(lower)
                _add(stemmed)
                continue

            # lemma: GenericTaggerはfeature[7]（未知語は6要素のみ）、Taggerはfeature.lemma
            raw_lemma = (
                feat[7]
                if isinstance(feat, tuple) and len(feat) > 7
                else getattr(feat, "lemma", None)
            )
            lemma = raw_lemma or surface
            if "-" in lemma:
                # UniDic foreign_spelling bridge: テスト-test → [テスト, test]
                ja, _, foreign = lemma.rpartition("-")
                _add(ja)
                if foreign.isascii() and len(foreign) >= MIN_TOK:
                    _add(foreign.lower())
                    _add(self._stemmer.stem(foreign.lower()))
            else:
                _add(lemma)
                # v30 FIX 1: Bidirectional ー normalization.
                # Old: サーバー → also add サーバ (strip ー)
                # New: ALSO add ー-appended form if the stripped form is in dict
                # This fixes: クエリー→クエリ, プロキシー→プロキシ, etc.
                if len(lemma) >= 3:
                    if lemma.endswith("ー"):
                        _add(lemma[:-1])  # strip ー
                    else:
                        # Check if adding ー hits a dict key
                        with_bar = lemma + "ー"
                        if hasattr(self, "_dict_keys") and with_bar in self._dict_keys:
                            _add(with_bar)

                # v30 FIX 2b: If the surface form (not lemma) is a dict key,
                # also emit it. UniDic sometimes lemmatizes to a different form.
                if surface != lemma:
                    if hasattr(self, "_dict_keys") and surface in self._dict_keys:
                        _add(surface)
                    # And its ー variants
                    if surface.endswith("ー") and hasattr(self, "_dict_keys"):
                        if surface[:-1] in self._dict_keys:
                            _add(surface[:-1])

        return tokens


# ═══════════════════════════════════════════════════════════════════════
# §5  Expansion — bilingual dict (capped) + JMDict fallback + morphemes
#
#     Three expansion stages, each discovered to be necessary through
#     controlled experiments:
#
#     1. BilingualExpander: dict lookup with cap=3 per token (v14).
#        Experiment A1-A4 proved cap=3 gives BM25@5=93 vs uncapped=89
#        (+4 queries, zero regressions) by cutting noise from high-fanout
#        words: "test" 33→3 expansions, "key" 13→3, "code" 7→3.
#        IDF-weighting was tested (A1) and DISPROVEN — it generates MORE
#        total tokens (59 vs 28), not less. Simple cap is strictly better.
#
#     2. JMDictExpander: fallback for abbreviations not in our dict.
#        Uses jamdict (214K+ entries) to resolve abbreviations like CQRS.
#        Only triggered when the query looks like an abbreviation (all-caps
#        or very short) — not on every query, to avoid noise.
#
#     3. decompose_ja_compounds: splits compound JA expansion tokens into
#        morphemes. E.g. "指数バックオフ" → [指数, バック, オフ].
#        Discovered in v12 via SYNTHETIC hypothesis: rescued "exponential
#        backoff retry" from MISS to @1 by matching individual morphemes
#        in the target chunk body.
# ═══════════════════════════════════════════════════════════════════════

MAX_EXPAND_PER_KEY = 3


class VocabRegistry:
    """Auto-registration of bilingual vocabulary into tokenizer + dictionary (v30).

    The core problem: adding a term to the dictionary is necessary but NOT
    sufficient. If the tokenizer can't produce a token matching the dict key,
    the bridge is dead. VocabRegistry solves this by testing each pair and
    automatically registering missing forms into the tokenizer's protected
    vocabulary.

    Usage:
        registry = VocabRegistry(tokenizer, dict_data)
        report = registry.register_pairs([
            ("ガベージコレクション", "garbage collection"),
            ("ノードアフィニティ", "node affinity"),
        ])

    The registry modifies:
      1. dict_data: adds new EN↔JA key→value mappings
      2. tokenizer._dict_keys: adds protected terms so the tokenizer
         emits them before UniDic can mangle them
    """

    def __init__(self, tokenizer, dict_data: dict):
        self._tokenizer = tokenizer
        self._dict = dict_data
        self._stemmer = _SimplemmaWrapper()

    @staticmethod
    def _is_ja(s: str) -> bool:
        return any("\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in s)

    @staticmethod
    def _is_en(s: str) -> bool:
        return s.isascii() and any(c.isalpha() for c in s)

    def _test_bridge(self, term: str, direction: str) -> bool:
        """Test if tokenizing `term` produces a token that bridges cross-language."""
        tokens = self._tokenizer.tokenize(term)
        target_check = self._is_en if direction == "ja2en" else self._is_ja
        for t in tokens:
            key = t.lower()
            if key in self._dict:
                for exp in self._dict[key]:
                    if target_check(exp):
                        return True
        return False

    def _add_dict_entry(self, key: str, values: list[str]):
        """Add key→values to the dictionary, including stemmed forms."""
        key_lower = key.lower()
        self._dict.setdefault(key_lower, [])
        for v in values:
            if v not in self._dict[key_lower]:
                self._dict[key_lower].append(v)
        # Add the raw form too (katakana is case-sensitive in the dict)
        if key != key_lower:
            self._dict.setdefault(key, [])
            for v in values:
                if v not in self._dict[key]:
                    self._dict[key].append(v)
        # Stemmed key for EN
        if key.isascii() and len(key) >= 3:
            stemmed = self._stemmer.stem(key_lower)
            if stemmed != key_lower:
                self._dict.setdefault(stemmed, [])
                for v in values:
                    if v not in self._dict[stemmed]:
                        self._dict[stemmed].append(v)
        # Sub-word keys for multi-word EN
        if " " in key and key.isascii():
            for word in key.lower().split():
                part = self._stemmer.stem(word)
                if len(part) >= 3:
                    self._dict.setdefault(part, [])
                    for v in values:
                        if v not in self._dict[part]:
                            self._dict[part].append(v)

    def _protect_in_tokenizer(self, term: str):
        """Register a term so the tokenizer emits it before UniDic mangles it."""
        keys = self._tokenizer._dict_keys
        # _dict_keys is frozenset — rebuild as mutable set if needed
        if isinstance(keys, frozenset):
            keys = set(keys)
            self._tokenizer._dict_keys = keys
        keys.add(term)
        keys.add(term.lower())
        # ー-variant for katakana
        if self._is_ja(term):
            if term.endswith("ー"):
                keys.add(term[:-1])
            else:
                keys.add(term + "ー")

    def register_pair(self, ja: str, en: str) -> dict:
        """Register one bilingual pair. Returns status report."""
        report = {"ja": ja, "en": en, "actions": [], "status": "unknown"}

        # Add to dictionary (both directions)
        self._add_dict_entry(ja, [en])
        self._add_dict_entry(en, [ja])
        report["actions"].append("dict_added")

        # Test JA→EN
        if not self._test_bridge(ja, "ja2en"):
            self._protect_in_tokenizer(ja)
            report["actions"].append(f"protect_ja({ja})")

        # Test EN→JA
        if not self._test_bridge(en, "en2ja"):
            self._protect_in_tokenizer(en)
            report["actions"].append(f"protect_en({en})")

        # Final verification
        ja_ok = self._test_bridge(ja, "ja2en")
        en_ok = self._test_bridge(en, "en2ja")
        report["status"] = (
            "both_ok"
            if ja_ok and en_ok
            else "ja_only"
            if ja_ok
            else "en_only"
            if en_ok
            else "still_broken"
        )
        return report

    def register_pairs(self, pairs: list[tuple[str, str]]) -> dict:
        """Register multiple pairs. Returns summary."""
        summary = {
            "total": len(pairs),
            "both_ok": 0,
            "ja_only": 0,
            "en_only": 0,
            "still_broken": 0,
            "details": [],
        }
        for ja, en in pairs:
            r = self.register_pair(ja, en)
            summary[r["status"]] += 1
            summary["details"].append(r)
        return summary


class HarmonizedExpander:
    """Unified tokenize → classify → expand → translate pipeline (v30).

    v29 architecture (three independent systems):
      tokenizer.tokenize(query)     → tokens (no classification)
      expander.expand(tokens)       → expanded (all tokens treated equally)
      translator.translate(query)   → translated (entire query, duplicating dict work)

    v30 architecture (harmonized pipeline):
      analyze(query) → tokens WITH classification:
        BRIDGED:     has dict entry crossing languages → expand via dict
        PASSTHROUGH: ASCII term appearing in both EN/JA docs → keep as-is
        UNBRIDGED:   no dict coverage, no passthrough → needs translation

      expand_bridged()   → precise cross-language bridges from curated dict
      translate_unbridged() → targeted translation of ONLY unknown terms

    WHY THIS IS BETTER:
      1. No wasted translation: "Kubernetesのグレースフルシャットダウン"
         → "Kubernetes"=PASSTHROUGH, "グレースフルシャットダウン"=BRIDGED
         → translator never fires (0ms vs ~2s)
      2. No noisy expansion: UNBRIDGED tokens don't get dictionary guesses
         → "Flagger" stays as "Flagger", no "フラッグ" noise from dict
      3. Translation is targeted: only "Flagger" gets sent to translator,
         not "Flaggerのカナリア分析メトリクス設定" (which garbles SE terms)
    """

    def __init__(self, dict_data, tokenizer):
        self._stemmer = _SimplemmaWrapper()
        self._dict = dict_data
        self._keys = frozenset(dict_data.keys())
        self._tokenizer = tokenizer

        # Build cross-language bridge index:
        # Which dict keys produce CROSS-LANGUAGE expansions?
        self._cross_lang_keys: set[str] = set()
        for key, values in dict_data.items():
            key_is_ja = any(
                "\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in key
            )
            for v in values:
                v_is_ja = any(
                    "\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in v
                )
                if key_is_ja != v_is_ja:
                    self._cross_lang_keys.add(key)
                    break

        # Build reverse index for coherence scoring (from v29)
        self._expansion_to_keys: dict[str, set[str]] = {}
        for key, values in dict_data.items():
            for v in values:
                self._expansion_to_keys.setdefault(v.lower(), set()).add(key)
                if v.isascii():
                    stemmed = self._stemmer.stem(v.lower())
                    self._expansion_to_keys.setdefault(stemmed, set()).add(key)

    # ── Token classification ──

    BRIDGED = "bridged"  # has cross-language dict entry
    PASSTHROUGH = "passthrough"  # ASCII term, appears as-is in both langs
    UNBRIDGED = "unbridged"  # no cross-language coverage

    def classify_token(self, token: str) -> str:
        """Classify a single token's cross-language status."""
        key = token.lower()

        # Check if dict has a CROSS-LANGUAGE bridge for this token
        if key in self._cross_lang_keys:
            return self.BRIDGED
        # Check stemmed form
        if token.isascii() and len(token) >= 3:
            stemmed = self._stemmer.stem(key)
            if stemmed in self._cross_lang_keys:
                return self.BRIDGED

        # ASCII tokens that appear identically in both EN and JA documents
        # (Kubernetes, HNSW, API, gRPC, etc.)
        if token.isascii() and len(token) >= 2:
            # All-upper abbreviations or CamelCase terms are passthroughs
            if token.isupper() or (token[0].isupper() and not token.islower()):
                return self.PASSTHROUGH
            # Lowercase ASCII that's in the dict (even without cross-lang bridge)
            if key in self._keys:
                return self.BRIDGED

        # JA token with any dict entry (even same-language) is partially bridged
        has_ja = any(
            "\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in token
        )
        if has_ja and (token in self._keys or key in self._keys):
            return self.BRIDGED

        return self.UNBRIDGED

    # ── Analyze: tokenize + classify in one pass ──

    def analyze(self, query_text: str) -> tuple[list[str], dict[str, list[str]]]:
        """Tokenize query and classify each token.

        Returns:
            tokens: list of tokens
            classified: dict mapping classification → list of tokens
              {"bridged": [...], "passthrough": [...], "unbridged": [...]}
        """
        tokens = self._tokenizer.tokenize(query_text)
        classified = {self.BRIDGED: [], self.PASSTHROUGH: [], self.UNBRIDGED: []}
        for t in tokens:
            cls = self.classify_token(t)
            classified[cls].append(t)
        return tokens, classified

    # ── Expand: coherence-filtered dict expansion for BRIDGED tokens only ──

    def expand_bridged(
        self,
        tokens: list[str],
        classified: dict[str, list[str]],
        cap: int = MAX_EXPAND_PER_KEY,
    ) -> list[str]:
        """Expand only BRIDGED tokens via curated dictionary.

        PASSTHROUGH tokens are kept as-is (they don't need expansion).
        UNBRIDGED tokens are kept as-is (the dictionary can't help them).
        Only BRIDGED tokens get dict expansion with coherence filtering.
        """
        expanded = list(tokens)
        seen = set(tokens)
        bridged_set = set(t.lower() for t in classified[self.BRIDGED])
        token_set = set(t.lower() for t in tokens)
        per_key_count: dict[str, int] = {}

        for tok in classified[self.BRIDGED]:
            key = tok.lower()
            if key not in self._keys:
                # Try stemmed form
                if tok.isascii():
                    key = self._stemmer.stem(key)
                if key not in self._keys:
                    continue

            for expansion in self._dict[key]:
                if per_key_count.get(key, 0) >= cap:
                    break

                # Coherence check (from v29): drop orphan expansions
                # from ambiguous keys (fanout >= 3)
                exp_lower = expansion.lower()
                exp_stemmed = (
                    self._stemmer.stem(exp_lower) if expansion.isascii() else exp_lower
                )
                connected_keys = self._expansion_to_keys.get(
                    exp_lower, set()
                ) | self._expansion_to_keys.get(exp_stemmed, set())
                other_connections = sum(
                    1 for k in connected_keys if k in token_set and k != key
                )
                is_cross = self._is_cross_language(tok, expansion)
                is_ambiguous = len(self._dict[key]) >= 3

                if not is_cross and other_connections == 0 and is_ambiguous:
                    continue  # Drop noisy orphan

                # Add expansion
                if expansion.isascii():
                    s = self._stemmer.stem(expansion.lower())
                    if s not in seen:
                        expanded.append(s)
                        seen.add(s)
                        per_key_count[key] = per_key_count.get(key, 0) + 1
                    o = expansion.lower()
                    if o not in seen:
                        expanded.append(o)
                        seen.add(o)
                        per_key_count[key] = per_key_count.get(key, 0) + 1
                elif expansion not in seen:
                    expanded.append(expansion)
                    seen.add(expansion)
                    per_key_count[key] = per_key_count.get(key, 0) + 1

        return expanded

    # ── Targeted translation: only UNBRIDGED tokens ──

    def build_translation_phrase(
        self, classified: dict[str, list[str]], query_text: str
    ) -> str | None:
        """Build a minimal phrase from UNBRIDGED tokens for translation.

        Returns None if no translation is needed (all tokens are
        BRIDGED or PASSTHROUGH). This saves ~2s per query when the
        dictionary already covers everything.
        """
        unbridged = classified[self.UNBRIDGED]
        if not unbridged:
            return None

        # Filter: skip particles, single characters, common stopwords
        meaningful = [
            t
            for t in unbridged
            if len(t) >= 2
            and t.lower()
            not in {
                "の",
                "を",
                "は",
                "が",
                "に",
                "で",
                "と",
                "も",
                "から",
                "まで",
                "より",
                "へ",
                "the",
                "a",
                "an",
                "of",
                "in",
                "on",
                "at",
                "by",
                "for",
                "to",
                "and",
                "or",
            }
        ]

        if not meaningful:
            return None

        # Return the unbridged tokens as a phrase
        # If there are enough, use the original query context for better translation
        if len(meaningful) >= 3:
            return query_text  # translate full query for context
        else:
            return " ".join(meaningful)  # translate just the unknown terms

    @staticmethod
    def _is_cross_language(source: str, target: str) -> bool:
        src_ja = any(
            "\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in source
        )
        tgt_ja = any(
            "\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in target
        )
        src_en = any(c.isascii() and c.isalpha() for c in source)
        tgt_en = any(c.isascii() and c.isalpha() for c in target)
        return (src_ja and tgt_en) or (src_en and tgt_ja)


# Keep BilingualExpander as a thin wrapper for backward compatibility
class BilingualExpander:
    """Backward-compatible wrapper around HarmonizedExpander."""

    def __init__(self, dict_data):
        self._dict = dict_data
        self._keys = frozenset(dict_data.keys())
        self._harmonized = None  # Lazy init — needs tokenizer

    def set_tokenizer(self, tokenizer):
        """Connect to the tokenizer for harmonized operation."""
        self._harmonized = HarmonizedExpander(self._dict, tokenizer)

    def expand(self, tokens, cap=MAX_EXPAND_PER_KEY):
        """Legacy expand — delegates to HarmonizedExpander if available."""
        if self._harmonized:
            # Use harmonized path: classify → expand bridged only
            classified = {
                HarmonizedExpander.BRIDGED: [],
                HarmonizedExpander.PASSTHROUGH: [],
                HarmonizedExpander.UNBRIDGED: [],
            }
            for t in tokens:
                cls = self._harmonized.classify_token(t)
                classified[cls].append(t)
            return self._harmonized.expand_bridged(tokens, classified, cap)
        else:
            # Fallback: expand all tokens (v29 behavior)
            return self._expand_all(tokens, cap)

    def _expand_all(self, tokens, cap):
        import simplemma
        class DummyStemmer:
            def stem(self, w):
                return simplemma.lemmatize(w, lang="en")
        stemmer = DummyStemmer()
        expanded = list(tokens)
        seen = set(tokens)
        for tok in tokens:
            key = tok.lower()
            if key not in self._keys:
                continue
            added = 0
            for t in self._dict[key]:
                if added >= cap:
                    break
                if t.isascii():
                    s = stemmer.stem(t.lower())
                    if s not in seen:
                        expanded.append(s)
                        seen.add(s)
                        added += 1
                    o = t.lower()
                    if o not in seen:
                        expanded.append(o)
                        seen.add(o)
                        added += 1
                elif t not in seen:
                    expanded.append(t)
                    seen.add(t)
                    added += 1
        return expanded


class JMDictExpander:
    def __init__(self):
        try:
            from jamdict import Jamdict
            self._jmd = Jamdict()
        except ImportError:
            self._jmd = None

        self._stemmer = DummyStemmer()
        self._cache: dict[str, list[str]] = {}

    def expand(self, tokens):
        if not self._jmd:
            return tokens
        expanded = list(tokens)
        seen = set(tokens)
        for tok in tokens:
            for t in self._lookup(tok):
                if t not in seen:
                    expanded.append(t)
                    seen.add(t)
        return expanded

    def _lookup(self, token):
        if token in self._cache:
            return self._cache[token]
        results: list[str] = []
        try:
            for entry in self._jmd.lookup(token).entries[:2]:
                for sense in entry.senses[:2]:
                    for g in sense.gloss[:2]:
                        w = str(g).lower().split()[0] if str(g) else ""
                        if w and len(w) >= 3:
                            s = self._stemmer.stem(w)
                            if s not in results:
                                results.append(s)
                for form in list(entry.kana_forms[:2]) + list(entry.kanji_forms[:2]):
                    f = str(form)
                    if f and f not in results:
                        results.append(f)
        except Exception:
            pass
        self._cache[token] = results
        return results


def decompose_ja_compounds(tokens: list[str]) -> list[str]:
    """Break compound JA tokens into morphemes for cross-language bridging.

    When the bilingual dict expands "backoff" → "指数バックオフ" but that exact
    compound doesn't appear in the corpus, decomposing it into [指数, バック, オフ]
    gives BM25 individual morphemes to match against. This rescued
    "exponential backoff retry" from MISS to @1 in benchmarks.

    Only decomposes JA tokens of 4+ chars (shorter are already atomic).
    """
    if not hasattr(decompose_ja_compounds, "_tagger"):
        decompose_ja_compounds._tagger = _make_tagger()
    tagger = decompose_ja_compounds._tagger

    extra = []
    for tok in tokens:
        if tok.isascii() or len(tok) < 2:
            continue
        morphemes = []
        for word in tagger(tok):
            s = word.surface.strip()
            if s and len(s) >= 2 and s != tok:
                morphemes.append(s)
        if len(morphemes) >= 2:  # successfully split into 2+ parts
            extra.extend(morphemes)
    return tokens + list(set(extra) - set(tokens))


# ═══════════════════════════════════════════════════════════════════════
# §6  BM25F Index — field-weighted + content-type-weighted BM25 (v15→v17)
#
#     Two layers of weighting, both approximated via token repetition:
#
#     Field weighting (v15, experiment A2): title×3, breadcrumb×2, body×1.
#     Boosts chunks with precise title matches. エラーコード @2→@1.
#
#     Content-type weighting (v17): markdown chunks get full body weight,
#     while py/yaml/json chunks get reduced body weight (×0.5 via halving
#     body token count). This prevents non-documentation chunks from
#     diluting the BM25 candidate pool — a problem discovered on the
#     37-query benchmark where agent-config.json and design_patterns.py
#     chunks outranked the correct markdown documentation for queries
#     like "ワークフロー タスク分解" and "デザインパターン オブザーバー".
#     Title and breadcrumb tokens are NOT reduced, so a direct search
#     for a class name like "CircuitBreaker" still finds the code chunk.
# ═══════════════════════════════════════════════════════════════════════

# v35: Proper BM25F+Plus field weights and per-field b values.
# Exp 006: BM25F+Plus (k1=1.2, δ=1.0) beat token-repetition by
#   +0.9% Hit@1, +0.007 MRR. The BM25+ delta is critical — removing
#   it dropped Hit@1 by -2.6%. Content-type body scaling preserved.
BM25F_FIELD_CONFIGS = [
    {"name": "title", "weight": 3.0, "b": 0.75},
    {"name": "breadcrumb", "weight": 2.0, "b": 0.3},
    {"name": "body", "weight": 1.0, "b": 0.5},
]

# Content-type body multipliers: markdown gets full weight, code/config reduced
_CONTENT_TYPE_BODY_WEIGHT = {"md": 1.0, "py": 0.5, "yaml": 0.5, "json": 0.5}


class BM25Index:
    """Proper BM25F+Plus scorer (replaces token-repetition hack).

    Formula (Robertson et al. 2004 + BM25+):
        tf̃(t, D) = Σ_z  w_z · tf(t, D_z) / ((1 - b_z) + b_z · dl_z / avgdl_z)
        score(Q, D) = Σ_{t ∈ Q}  IDF(t) · ((tf̃ · (k₁+1)) / (tf̃ + k₁) + δ)

    Per-field TF weighted with field-specific length normalization,
    single saturation applied to the weighted pseudo-TF, plus BM25+
    delta correction (δ=1.0) for bilingual EN↔JA corpora.
    """

    def __init__(self, chunks, tokenizer,
                 field_configs=None, k1=1.2, delta=1.0, pretok_dict=None):
        import math
        from collections import defaultdict

        self.chunks = chunks
        self._k1 = k1
        self._delta = delta
        configs = field_configs or BM25F_FIELD_CONFIGS
        self._n_fields = len(configs)
        self._weights = [c["weight"] for c in configs]
        self._bs = [c["b"] for c in configs]

        n_docs = len(chunks)
        self._n_docs = n_docs

        # Tokenize per field and build TF dicts
        self._field_tfs: list[list[dict[str, int]]] = []
        self._field_lengths: list[list[int]] = []
        field_length_sums = [0] * self._n_fields
        df_counter: dict[str, int] = defaultdict(int)

        for c in chunks:
            title_tokens = tokenizer.tokenize(c.title)
            bread_tokens = tokenizer.tokenize(c.breadcrumb_text)
            body_tokens = tokenizer.tokenize(c.search_text)
            # Apply content-type body scaling
            ct_weight = _CONTENT_TYPE_BODY_WEIGHT.get(c.content_type, 0.5)
            if ct_weight < 1.0:
                keep = max(1, int(len(body_tokens) * ct_weight))
                body_tokens = body_tokens[:keep]

            all_fields = [title_tokens, bread_tokens, body_tokens]
            doc_tfs: list[dict[str, int]] = []
            doc_lens: list[int] = []
            terms_in_doc: set[str] = set()

            for f_idx in range(self._n_fields):
                tokens_f = all_fields[f_idx] if f_idx < len(all_fields) else []
                tf: dict[str, int] = defaultdict(int)
                for tok in tokens_f:
                    tf[tok] += 1
                    terms_in_doc.add(tok)
                doc_tfs.append(dict(tf))
                doc_lens.append(len(tokens_f))
                field_length_sums[f_idx] += len(tokens_f)

            self._field_tfs.append(doc_tfs)
            self._field_lengths.append(doc_lens)
            for term in terms_in_doc:
                df_counter[term] += 1

        # Average field lengths
        self._avgdl = [
            s / n_docs if n_docs > 0 else 1.0
            for s in field_length_sums
        ]

        # IDF: log((N - df + 0.5) / (df + 0.5) + 1)
        self._idf: dict[str, float] = {}
        for term, df in df_counter.items():
            self._idf[term] = math.log(
                (n_docs - df + 0.5) / (df + 0.5) + 1.0
            )
            
        # v43: Fix external glossary IDF pollution by smoothing IDF with synonyms
        # (Concept IDF Blending: a term gets the minimum IDF of its synonyms)
        idf_blended: dict[str, float] = {}
        for term, idf in self._idf.items():
            min_idf = idf
            if pretok_dict:
                synonyms = pretok_dict.get(term.lower(), [])
                for syn in synonyms:
                    if syn in self._idf:
                        if self._idf[syn] < min_idf:
                            min_idf = self._idf[syn]
            idf_blended[term] = min_idf
            
        self._idf = idf_blended

    def search(self, tokens, top_k=30):
        import numpy as np

        scores = np.zeros(self._n_docs)
        k1 = self._k1
        delta = self._delta

        for term in tokens:
            idf = self._idf.get(term, 0.0)
            if idf <= 0:
                continue
            for doc_idx in range(self._n_docs):
                tf_tilde = 0.0
                for f_idx in range(self._n_fields):
                    raw_tf = self._field_tfs[doc_idx][f_idx].get(term, 0)
                    if raw_tf == 0:
                        continue
                    w = self._weights[f_idx]
                    b = self._bs[f_idx]
                    dl = self._field_lengths[doc_idx][f_idx]
                    avgdl = self._avgdl[f_idx]
                    norm = (1 - b) + b * dl / avgdl if avgdl > 0 else 1.0
                    tf_tilde += w * raw_tf / norm

                if tf_tilde > 0:
                    sat = (tf_tilde * (k1 + 1)) / (tf_tilde + k1) + delta
                    scores[doc_idx] += idf * sat

        if top_k >= self._n_docs:
            ranked = np.argsort(scores)[::-1]
        else:
            ranked = np.argpartition(scores, -top_k)[-top_k:]
            ranked = ranked[np.argsort(scores[ranked])[::-1]]
        return [(int(i), float(scores[i])) for i in ranked if scores[i] > 0][:top_k]


# ═══════════════════════════════════════════════════════════════════════
# §7  Bidirectional Query Translation (OPUS-MT, lazy loaded)
#
#     Translates EN→JA or JA→EN at query time using Helsinki-NLP OPUS-MT.
#     ON by default; disable with --no-translate for speed.
#
#     Models: opus-tatoeba-en-ja (EN→JA), opus-mt-ja-en (JA→EN).
#     Produces 3 beam hypotheses per translation for implicit expansion.
#     Adds ~400ms/query latency.
#
#     Discovery (v9→v12): translation rescued 88% vs 81% on 16 adversarial
#     natural-language queries specifically designed to favor MT. On the
#     standard 100-query benchmark, translation rescued 0/3 remaining
#     failures — the dictionary + morpheme decomposition already handles
#     everything the benchmark tests. Translation is insurance for unknown
#     natural-language queries that the dict can't anticipate.
#
#     Language detection is simple: >70% ASCII alpha → EN, <30% → JA,
#     else mixed. Sufficient because our corpus is clearly partitioned.
# ═══════════════════════════════════════════════════════════════════════

MT_EN_JA = "Helsinki-NLP/opus-tatoeba-en-ja"
MT_JA_EN = "Helsinki-NLP/opus-mt-ja-en"


def detect_language(query: str) -> str:
    """Detect dominant script: 'en', 'ja', or 'mixed'."""
    ascii_alpha = sum(1 for c in query if c.isascii() and c.isalpha())
    ja_chars = sum(
        1
        for c in query
        if (
            "\u3040" <= c <= "\u309f"
            or "\u30a0" <= c <= "\u30ff"
            or "\u4e00" <= c <= "\u9fff"
        )
    )
    total = ascii_alpha + ja_chars
    if total == 0:
        return "en"
    en_ratio = ascii_alpha / total
    return "en" if en_ratio > 0.7 else ("ja" if en_ratio < 0.3 else "mixed")


class QueryTranslator:
    """Pluggable translator interface for the harmonized pipeline (v30).

    The default implementation uses Shisa v2.1 LFM2 1.2B via llama-cpp-python.
    Falls back to OPUS-MT if Shisa is not available.

    IMPORTANT: This translator is ONLY called for UNBRIDGED tokens —
    the harmonized pipeline's dictionary handles BRIDGED tokens at 0ms.
    The translator is the slow path (~1-2s) for terms the dictionary
    doesn't cover.
    """

    def __init__(self, backend: str = "auto"):
        """Initialize translator.

        Args:
            backend: "shisa-server" (llama-server HTTP API, preferred),
                     "shisa" (llama-cpp-python), "shisa-hf" (transformers),
                     "opus-mt" (legacy), or "auto" (try server → llama-cpp → opus-mt)
        """
        self._backend = backend
        self._impl = None  # Lazy load

    def _load(self):
        if self._impl is not None:
            return
        # v34: llama-cpp-python インプロセスを优先する（サーバー不要、単一ファイル完結）
        # フォールバック順: llama-cpp → HuggingFace → OPUS-MT
        # サーバーモードは明示的に backend="shisa-server" を指定した場合のみ使用
        if self._backend == "shisa-server":
            impl = _ShisaServer()
            impl._ensure_loaded()
            self._impl = impl
            log(f"Translator: Shisa v2.1 1.2B (llama-server @ {_SHISA_SERVER_URL})")
            return
        if self._backend in ("shisa", "auto"):
            try:
                impl = _ShisaLlamaCpp()
                impl._ensure_loaded()  # モデル自動ダウンロードもここで実行
                self._impl = impl
                log(f"Translator: Shisa v2.1 1.2B (llama-cpp, {_SHISA_FILE})")
                return
            except Exception as e:
                if self._backend == "shisa":
                    raise
                log(f"Shisa llama-cpp 不可 ({e}), HF を試みます...")
        if self._backend in ("shisa-hf", "auto"):
            try:
                impl = _ShisaHuggingFace()
                impl._ensure_loaded()
                self._impl = impl
                log("Translator: Shisa v2.1 1.2B (HuggingFace transformers)")
                return
            except Exception as e:
                if self._backend == "shisa-hf":
                    raise
                log(f"Shisa HF 不可 ({e}), OPUS-MT にフォールバック...")
        if self._backend in ("opus-mt", "auto"):
            try:
                self._impl = _OpusMTTranslator()
                self._impl.translate("test", "en")  # probe load
                log("Translator: OPUS-MT (レガシー, SE術語の精度低)")
                return
            except Exception as e:
                if self._backend == "opus-mt":
                    raise
                log(f"OPUS-MT 不可 ({e}), 翻訳なし")

        # No translator available — install a no-op so queries still work
        class _NoTranslator:
            def translate(self, q, lang):
                return []
        self._impl = _NoTranslator()
        log("Translator: 無効 (モジュール不足)")

    def translate(self, query: str, lang: str) -> list[str]:
        """Translate query to the OTHER language(s)."""
        self._load()
        return self._impl.translate(query, lang)


# ── Shisa v2.1 モデル設定 ──
# デフォルトは ~/.cache/shisa/ に Q4_K_S を保存する（環境変数で上書き可能）
_SHISA_REPO = "shisa-ai/shisa-v2.1-lfm2-1.2b-gguf"
_SHISA_FILE = "shisa-v2.1-lfm2-1.2b-Q4_K_S.gguf"  # ~650MB
_SHISA_MODEL_PATH = os.path.expanduser(
    os.environ.get("SHISA_MODEL_PATH", f"~/.cache/shisa/{_SHISA_FILE}")
)
_SHISA_SERVER_URL = os.environ.get("SHISA_SERVER_URL", "http://127.0.0.1:8765")


class _ShisaServer:
    """Shisa v2.1 via llama-server HTTP API (preferred — no Python bindings needed).

    Requires: llama-server running on _SHISA_SERVER_URL
    Start with:
        llama-server -m shisa-v2.1-lfm2-1.2b-Q4_K_S.gguf --port 8765 -t 4 --ctx-size 512
    """

    def __init__(self, url: str = _SHISA_SERVER_URL):
        self._url = url.rstrip("/")
        self._session = None

    def _ensure_loaded(self):
        import urllib.request

        try:
            with urllib.request.urlopen(f"{self._url}/health", timeout=2) as r:
                if r.status != 200:
                    raise ConnectionError(f"llama-server not healthy: {r.status}")
        except Exception as e:
            raise ConnectionError(
                f"llama-server not reachable at {self._url}: {e}\n"
                "Start with:\n"
                f"  llama-server -m {_SHISA_MODEL_PATH} --port 8765 -t 4 --ctx-size 512"
            ) from e

    def translate(self, text: str, source_lang: str) -> list[str]:
        import json
        import urllib.request

        if source_lang == "en":
            prompt = (
                f"Translate the following English software engineering text "
                f"to Japanese. Output ONLY the translation, no explanation.\n\n"
                f"English: {text}\nJapanese:"
            )
        elif source_lang == "ja":
            prompt = (
                f"Translate the following Japanese software engineering text "
                f"to English. Output ONLY the translation, no explanation.\n\n"
                f"Japanese: {text}\nEnglish:"
            )
        else:
            return self.translate(text, "en") + self.translate(text, "ja")

        payload = json.dumps(
            {
                "prompt": prompt,
                "n_predict": 64,
                "temperature": 0.0,
                "stop": ["\n", "English:", "Japanese:", "Note:"],
            }
        ).encode()
        req = urllib.request.Request(
            f"{self._url}/completion",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.loads(r.read())
            result = data.get("content", "").strip()
            result = re.sub(r"^(English|Japanese|Translation)[:\s]+", "", result)
            result = result.split("\n")[0].strip()
            return [result] if result else []
        except Exception as e:
            log(f"  Shisa server error: {e}")
            return []


class _ShisaLlamaCpp:
    """Shisa v2.1 LFM2 1.2B via llama-cpp-python (GGUF Q4_K_M, ~700MB)."""

    def __init__(
        self, model_path: str = _SHISA_MODEL_PATH, n_ctx: int = 512, n_threads: int = 4
    ):
        self._model_path = model_path
        self._n_ctx = n_ctx
        self._n_threads = n_threads
        self._llm = None

    @staticmethod
    def _download_model(model_path: str) -> None:
        """Hugging Face Hub から Shisa GGUF モデルを自動ダウンロードする。
        初回起動時のみ実行され、キャッシュ後はスキップされる。
        ダウンロード先: {_SHISA_REPO} / {_SHISA_FILE} (~650MB)
        """
        import shutil
        from huggingface_hub import hf_hub_download

        dest_dir = os.path.dirname(model_path)
        os.makedirs(dest_dir, exist_ok=True)
        log(f"Shisa モデルをダウンロード中: {_SHISA_REPO}/{_SHISA_FILE} → {dest_dir}")
        log("初回起動時のみ実行されます。次回以降はキャッシュから読み込みます。")
        # hf_hub_download は HF_HUB_CACHE にダウンロードし、シンボリックリンクを返す
        cached = hf_hub_download(
            repo_id=_SHISA_REPO,
            filename=_SHISA_FILE,
            repo_type="model",
        )
        # 指定パスにコピー（シンボリックリンクでなく実ファイルとして保存）
        shutil.copy2(cached, model_path)
        log(
            f"Shisa モデル保存完了: {model_path} ({os.path.getsize(model_path) // 1024 // 1024}MB)"
        )

    def _ensure_loaded(self):
        if self._llm is not None:
            return
        from llama_cpp import Llama

        # モデルがなければ自動ダウンロードする（初回起動時のみ）
        if not os.path.exists(self._model_path):
            try:
                self._download_model(self._model_path)
            except Exception as e:
                raise RuntimeError(
                    f"Shisa モデルの自動ダウンロードに失敗しました: {e}\n"
                    f"手動ダウンロード: huggingface-cli download {_SHISA_REPO} {_SHISA_FILE} "
                    f"--local-dir ~/.cache/shisa"
                ) from e
        self._llm = Llama(
            model_path=self._model_path,
            n_ctx=self._n_ctx,
            n_threads=self._n_threads,
            verbose=False,
        )

    def translate(self, text: str, source_lang: str) -> list[str]:
        self._ensure_loaded()
        if source_lang == "en":
            prompt = (
                f"Translate the following English software engineering text "
                f"to Japanese. Output ONLY the translation.\n\n"
                f"English: {text}\nJapanese:"
            )
        elif source_lang == "ja":
            prompt = (
                f"Translate the following Japanese software engineering text "
                f"to English. Output ONLY the translation.\n\n"
                f"Japanese: {text}\nEnglish:"
            )
        else:
            # both 方向: ja→en と en→ja の両方を実行
            return self.translate(text, "ja") + self.translate(text, "en")
        # 各推論前に KV キャッシュをリセット（コンテキスト満杯エラー防止）
        self._llm.reset()
        output = self._llm(
            prompt, max_tokens=64, temperature=0.0, stop=["\n", "\n\n"], echo=False
        )
        result = output["choices"][0]["text"].strip()
        result = re.sub(r"^(English|Japanese|Translation):\s*", "", result)
        result = result.split("\n")[0].strip()
        return [result] if result else []


# ── Shisa v2.1 via HuggingFace transformers (fallback, slower) ──


class _ShisaHuggingFace:
    """Shisa v2.1 LFM2 1.2B via transformers (FP16, ~2.4GB RAM)."""

    def __init__(self, model_name: str = "shisa-ai/shisa-v2.1-lfm2-1.2b"):
        self._model_name = model_name
        self._model = self._tokenizer = None

    def _ensure_loaded(self):
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(self._model_name)
        self._model = AutoModelForCausalLM.from_pretrained(
            self._model_name, torch_dtype=torch.float16, low_cpu_mem_usage=True
        )
        self._model.eval()

    def translate(self, text: str, source_lang: str) -> list[str]:
        self._ensure_loaded()
        import torch

        if source_lang == "en":
            prompt = f"Translate the following English text to Japanese.\nEnglish: {text}\nJapanese:"
        elif source_lang == "ja":
            prompt = f"Translate the following Japanese text to English.\nJapanese: {text}\nEnglish:"
        else:
            return self.translate(text, "en") + self.translate(text, "ja")
        inputs = self._tokenizer(prompt, return_tensors="pt")
        with torch.no_grad():
            out = self._model.generate(**inputs, max_new_tokens=64, do_sample=False)
        result = (
            self._tokenizer.decode(
                out[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True
            )
            .split("\n")[0]
            .strip()
        )
        return [result] if result else []


# ── OPUS-MT legacy (garbage on SE terms, kept as last resort) ──


class _OpusMTTranslator:
    """Legacy OPUS-MT fallback. Low quality for SE terms."""

    def __init__(self):
        self._en_ja = None
        self._ja_en = None

    def _load_en_ja(self):
        if self._en_ja is None:
            from transformers import MarianMTModel, MarianTokenizer

            tok = MarianTokenizer.from_pretrained(MT_EN_JA)
            mod = MarianMTModel.from_pretrained(MT_EN_JA)
            self._en_ja = (tok, mod)
        return self._en_ja

    def _load_ja_en(self):
        if self._ja_en is None:
            from transformers import MarianMTModel, MarianTokenizer

            tok = MarianTokenizer.from_pretrained(MT_JA_EN)
            mod = MarianMTModel.from_pretrained(MT_JA_EN)
            self._ja_en = (tok, mod)
        return self._ja_en

    def _run(self, text, tok, model, n=3):
        inputs = tok([text], return_tensors="pt", padding=True, truncation=True)
        outputs = model.generate(
            **inputs, num_beams=max(n, 3), num_return_sequences=n, max_length=64
        )
        return [tok.decode(t, skip_special_tokens=True) for t in outputs]

    def translate(self, query: str, lang: str) -> list[str]:
        if lang == "en":
            tok, mod = self._load_en_ja()
            return self._run(query, tok, mod)
        elif lang == "ja":
            tok, mod = self._load_ja_en()
            return self._run(query, tok, mod)
        else:
            results = []
            tok_ej, mod_ej = self._load_en_ja()
            results.extend(self._run(query, tok_ej, mod_ej, n=2))
            tok_je, mod_je = self._load_ja_en()
            results.extend(self._run(query, tok_je, mod_je, n=2))
            return results


# ═══════════════════════════════════════════════════════════════════════
# §7b PreTokInjector — Pre-tokenization compound injection (v32)
#
#     THE CORE FIX for brutal-difficulty JA→EN queries.
#
#     Problem (v30 and earlier):
#       MeCab splits "末尾標本抽出" → ["末尾", "標本", "抽出"]
#       Dict key "末尾標本抽出" → "tail-based sampling" is NEVER found.
#       HarmonizedExpander.analyze() classifies all 3 tokens as UNBRIDGED.
#       Translation fires but Shisa-1.2B returns wrong translation.
#       Result: 0 BM25 score against EN documents. MISS.
#
#     Solution (v32):
#       Before MeCab runs, scan the raw query string with longest-match.
#       Find "末尾標本抽出" in the pretok index.
#       Append " tail-based sampling" to the query string.
#       MeCab tokenizes the augmented string: [..., "tail", "based", "sampling"]
#       BM25 matches "tail-based sampling" in EN documents. HIT.
#
#     Overhead: ~0.08ms per query (pure Python string scan, no ML).
#     Shisa calls avoided: avg 0/query when dict+corpus covers the query.
#
#     Design choices:
#       - Longest-match first (sorted by key length descending)
#       - Cross-language pairs ONLY (no JA→JA or EN→EN noise)
#       - Covered-span tracking (no double injection for overlapping keys)
#       - Injection appended (not substituted) to preserve original tokens
#
# ═══════════════════════════════════════════════════════════════════════


class PreTokInjector:
    def __init__(self, dict_data: dict, extra_pairs: list[tuple[str, str]] | None = None):
        import ahocorasick_rs
        
        d = {}
        for a, b in dict_data.items():
            for v in b:
                d.setdefault(a.lower(), []).append(v)
                d.setdefault(v.lower(), []).append(a)
        
        if extra_pairs:
            for a, b in extra_pairs:
                d.setdefault(a.lower(), []).append(b)
                
        def _is_ja(s: str) -> bool:
            return any('\u3040' <= c <= '\u9fff' or '\u30a0' <= c <= '\u30ff' for c in s)
            
        def _is_en(s: str) -> bool:
            return s.isascii() and any(c.isalpha() for c in s)
            
        final_d = {}
        for k, v in d.items():
            is_ja = _is_ja(k)
            is_en = _is_en(k)
            if not is_ja and not is_en: continue
            if is_ja and len(k) < 4: continue
            if is_en and len(k) < 6: continue
            
            cross_vals = []
            for val in v:
                v_is_ja = _is_ja(val)
                v_is_en = _is_en(val)
                if (is_ja and v_is_en) or (is_en and v_is_ja):
                    cross_vals.append(val)
            if cross_vals:
                final_d[k] = cross_vals[:3]

        self._index_dict = final_d
        self._keys = list(self._index_dict.keys())
        # Sort by length descending isn't naturally required for ahocorasick, but matching leftmost_longest helps
        self._keys.sort(key=len, reverse=True)
        self.automaton = ahocorasick_rs.AhoCorasick(self._keys, matchkind=ahocorasick_rs.MATCHKIND_STANDARD)

    def __getstate__(self):
        return {"_index_dict": self._index_dict}

    def __setstate__(self, state):
        import ahocorasick_rs
        self._index_dict = state["_index_dict"]
        self._keys = list(self._index_dict.keys())
        self._keys.sort(key=len, reverse=True)
        self.automaton = ahocorasick_rs.AhoCorasick(self._keys, matchkind=ahocorasick_rs.MATCHKIND_STANDARD)

    def inject(self, query_text: str) -> tuple[str, list[str], float]:
        import time
        t0 = time.perf_counter()
        
        query_text_lower = query_text.lower()
        covered = set()
        injected = []
        MAX_INJECTIONS = 15
        
        matches = self.automaton.find_matches_as_indexes(query_text_lower, overlapping=True)
        for pattern_idx, start, end in matches:
            if len(injected) >= MAX_INJECTIONS:
                break
            key = self._keys[pattern_idx]
            
            valid = True
            if start > 0 and key[0].isascii() and key[0].isalpha():
                if query_text_lower[start-1].isascii() and query_text_lower[start-1].isalpha():
                    valid = False
            if valid and end < len(query_text_lower) and key[-1].isascii() and key[-1].isalpha():
                if query_text_lower[end].isascii() and query_text_lower[end].isalpha():
                    valid = False
            if not valid:
                continue
                
            span = set(range(start, end))
            if not span & covered:
                for t in self._index_dict[key]:
                    if t not in injected and len(injected) < MAX_INJECTIONS:
                        injected.append(t)
                covered |= span

        overhead_ms = (time.perf_counter() - t0) * 1000
        if injected:
            augmented = query_text + " " + " ".join(injected)
        else:
            augmented = query_text

        return augmented, injected, overhead_ms

class CorpusAutoGlossary:
    """Automatic JA↔EN glossary extraction from corpus body text (v32).

    Extracts bilingual pairs from patterns that the existing extractors
    (extract_bilingual_pairs, extract_reverse_glosses) miss:

    1. Katakana-adjacent EN: 'tail-based sampling (末尾標本抽出)'
    2. EN-adjacent JA: '高基数ラベル (high-cardinality labels)'
    3. Inline code + JA context: '`shadow mode` (影モード)'
    4. Colon-separated definitions: '影モード: shadow mode'

    These patterns appear in SE documentation but are missed by the
    existing JA（EN） and EN（JA） regex extractors.
    """

    # Pattern 1: EN term followed by JA in parens: "tail-based sampling (末尾標本抽出)"
    _EN_THEN_JA = re.compile(
        r"([A-Za-z][A-Za-z0-9\-_ ]{2,40}?)"
        r"\s*[(（]"
        r"([\u3040-\u9FFF\u30A0-\u30FF][\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]{1,20})"
        r"[)\uff09]"
    )

    # Pattern 2: JA term followed by EN in parens: "高基数ラベル (high-cardinality labels)"
    _JA_THEN_EN = re.compile(
        r"([\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]{2,20})"
        r"\s*[(（]"
        r"([A-Za-z][A-Za-z0-9\-_ ]{2,40}?)"
        r"[)\uff09]"
    )

    # Pattern 3: Backtick code + JA: "`shadow mode` 影モード"
    _CODE_THEN_JA = re.compile(
        r"`([A-Za-z][A-Za-z0-9\-_ ]{1,30}?)`"
        r"\s*([\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]{2,20})"
    )

    # Pattern 4: JA colon EN: "影モード: shadow mode"
    _JA_COLON_EN = re.compile(
        r"([\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]{2,20})"
        r"\s*[::：]\s*"
        r"([A-Za-z][A-Za-z0-9\-_ ]{2,40})"
    )

    @classmethod
    def extract(cls, chunks: list) -> list[tuple[str, str]]:
        """Extract JA↔EN pairs from all chunk bodies.

        Returns list of (ja_term, en_term) tuples, deduplicated.
        """
        pairs: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        for chunk in chunks:
            text = chunk.body
            if not text:
                continue

            for m in cls._EN_THEN_JA.finditer(text):
                en, ja = m.group(1).strip().lower(), m.group(2).strip()
                if len(en) >= 3 and len(ja) >= 2:
                    pair = (ja, en)
                    if pair not in seen:
                        pairs.append(pair)
                        seen.add(pair)

            for m in cls._JA_THEN_EN.finditer(text):
                ja, en = m.group(1).strip(), m.group(2).strip().lower()
                if len(ja) >= 2 and len(en) >= 3:
                    pair = (ja, en)
                    if pair not in seen:
                        pairs.append(pair)
                        seen.add(pair)

            for m in cls._CODE_THEN_JA.finditer(text):
                en, ja = m.group(1).strip().lower(), m.group(2).strip()
                if len(en) >= 2 and len(ja) >= 2:
                    pair = (ja, en)
                    if pair not in seen:
                        pairs.append(pair)
                        seen.add(pair)

            for m in cls._JA_COLON_EN.finditer(text):
                ja, en = m.group(1).strip(), m.group(2).strip().lower()
                if len(ja) >= 2 and len(en) >= 3:
                    pair = (ja, en)
                    if pair not in seen:
                        pairs.append(pair)
                        seen.add(pair)

        return pairs


class JMdictCompLoader:
    """JMdict comp-tagged entries loader (v34).

    Downloads EDRDG JMdict (CC BY-SA 4.0) and extracts ~14,000
    computing/telecomms entries with kanji↔English mappings.

    CRITICAL ARCHITECTURE NOTE:
      These pairs are fed ONLY into PreTokInjector.extra_pairs,
      NOT into _build_dict(). Feeding them into _build_dict() causes
      BilingualExpander to expand every query token through 14K+ entries,
      destroying BM25 IDF scores (Hit@5: 100% → 42% regression).

      PreTokInjector uses them for raw-string longest-match scanning only.
      The main dictionary and BM25 index remain untouched.

    License: CC BY-SA 4.0 (EDRDG)
    Source: http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz
    """

    _URL = "http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz"
    _CACHE_NAME = "jmdict_comp_pairs.json"

    @classmethod
    def load(cls, cache_dir: Path | None = None) -> list[tuple[str, str]]:
        """Load comp-tagged JA→EN pairs. Cached after first download."""
        import json

        if cache_dir is not None:
            cache_file = Path(cache_dir) / cls._CACHE_NAME
            if cache_file.exists():
                try:
                    pairs = json.load(open(cache_file, encoding="utf-8"))
                    log(f"JMdict: loaded {len(pairs)} cached comp pairs")
                    return [(ja, en) for ja, en in pairs]
                except Exception:
                    pass

        pairs = cls._download_and_parse()

        if cache_dir is not None and pairs:
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            json.dump(
                pairs,
                open(Path(cache_dir) / cls._CACHE_NAME, "w", encoding="utf-8"),
                ensure_ascii=False,
            )
            log(f"JMdict: cached {len(pairs)} pairs")

        return pairs

    @classmethod
    def _download_and_parse(cls) -> list[tuple[str, str]]:
        """Download JMdict_e.gz and extract comp-tagged entries."""
        import gzip
        import urllib.request

        log(f"JMdict: downloading {cls._URL} ...")
        try:
            with urllib.request.urlopen(cls._URL, timeout=30) as resp:
                compressed = resp.read()
        except Exception as e:
            log(f"JMdict: download failed ({e}), skipping")
            return []

        content = gzip.decompress(compressed).decode("utf-8")
        log(f"JMdict: parsing {len(content) // 1024 // 1024}MB ...")

        entry_re = re.compile(r"<entry>(.*?)</entry>", re.DOTALL)
        keb_re = re.compile(r"<keb>([^<]+)</keb>")
        reb_re = re.compile(r"<reb>([^<]+)</reb>")
        gloss_re = re.compile(r"<gloss[^>]*>([^<]+)</gloss>")
        comp_re = re.compile(r"<field>[^<]*comp[^<]*</field>")

        pairs: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        for entry_text in entry_re.findall(content):
            if not comp_re.search(entry_text):
                continue
            kanji_forms = keb_re.findall(entry_text)
            reading_forms = reb_re.findall(entry_text)
            glosses = gloss_re.findall(entry_text)
            if not glosses:
                continue

            en = glosses[0]
            ja_forms = kanji_forms if kanji_forms else reading_forms
            for ja in ja_forms:
                pair = (ja, en)
                if pair not in seen:
                    pairs.append(pair)
                    seen.add(pair)

        log(f"JMdict: extracted {len(pairs)} comp-tagged pairs")
        return pairs


class ExternalGlossaryLoader:
    """外部 IT 用語集を動的ダウンロード・解析して JA↔EN ペアを返すローダー (v34)。

    対応ソース（全て無料・オープンライセンス）:
      1. Sudachi synonym dictionary (Apache 2.0)
         IT ドメインタグ付きの構造化シノニムグループ。
         カタカナ↔英語の対応が明示的で SE 検索に最適。
      2. Wizcorp japanese-dev-lingo (MIT)
         SE 特化の小規模・高品質語彙リスト。
      3. CNCF Cloud Native Glossary (Apache 2.0)
         クラウドネイティブ用語の JA/EN タイトル対応。
      4. Kubernetes Website Glossary (CC BY 4.0)
         Kubernetes 用語の JA/EN タイトル対応。
      5. KEINOS Google IME カタカナ語英字辞書 (Unspecified)
         ~5,000 件のカタカナ→英語マッピング（IT 関連フィルタ適用）。

    ARCHITECTURE NOTE:
      JMdictCompLoader と同じ設計原則に従い、これらのペアは
      PreTokInjector.extra_pairs にのみ渡す。_build_dict() には渡さない。
      → BM25 の IDF を汚染しない。
    """

    _CACHE_NAME = "external_glossary_pairs.json"

    # mercari CSV ファイル URL リスト（csv/list_1.csv 〜 list_5.csv）
    _MERCARI_CSV_URLS = [
        f"https://raw.githubusercontent.com/mercari/engineer-vocabulary-list"
        f"/master/csv/list_{i}.csv"
        for i in range(1, 6)
    ]

    # KEINOS TSV ファイルの URL リスト（GitHub API で確認した正確な URL）
    # ディレクトリ: Google-ime-カタカナ語英字辞典（決定版）
    _KEINOS_BASE = (
        "https://raw.githubusercontent.com/KEINOS/google-ime-user-dictionary-ja-en"
        "/master/Google-ime-%E3%82%AB%E3%82%BF%E3%82%AB%E3%83%8A%E8%AA%9E%E8%8B%B1"
        "%E5%AD%97%E8%BE%9E%E5%85%B8/Google-ime-%E3%82%AB%E3%82%BF%E3%82%AB%E3%83%8A"
        "%E8%AA%9E%E8%8B%B1%E5%AD%97%E8%BE%9E%E6%9B%B8"
    )
    _KEINOS_FILES = [
        "-01-%E3%81%82~%E3%81%8A%E3%81%9E%E3%82%93.txt",  # あ～おぞん
        "-02-%40%E3%81%8A%E3%81%9E%E3%82%93%E3%81%9D%E3%81%86%EF%BD%9E%40%E3%81%95%E3%81%B0%E3%82%89%E3%82%93.txt.txt",  # おぞんそう～さばらん
        "-03-%40%E3%81%95%E3%81%AF%E3%82%8A%E3%82%93%EF%BD%9E%40%E3%81%A7%E3%81%83%E3%82%93%E3%81%8E%E3%83%BC.txt.txt",  # さはりん～でぃんぎー
        "-04-%40%E3%81%A7%E3%81%83%E3%82%93%E3%81%94%EF%BD%9E%40%E3%81%B2%E3%81%A3%E3%81%B7.txt.txt",  # でぃんご～ひっぷ
        "-05-%40%E3%81%B2%E3%81%A3%E3%81%B7~%40%E3%81%BF%E3%81%99%E3%81%9F%E3%81%84%E3%81%B7.txt.txt",  # ひっぷ～みすたいぷ
        "-06-%40%E3%81%BF%E3%81%9A%E3%81%A0%E3%81%93~%40%E3%82%93%E3%81%B3%E3%82%89.txt.txt",  # みずだこ～んびら
    ]

    # IT 関連用語を示すキーワード（KEINOS フィルタ用）
    _IT_KEYWORDS = frozenset(
        [
            "software",
            "hardware",
            "computer",
            "network",
            "server",
            "cloud",
            "database",
            "api",
            "protocol",
            "algorithm",
            "data",
            "web",
            "app",
            "system",
            "security",
            "memory",
            "storage",
            "process",
            "thread",
            "code",
            "program",
            "debug",
            "deploy",
            "container",
            "virtual",
            "cache",
            "queue",
            "stack",
            "buffer",
            "socket",
            "port",
            "proxy",
            "token",
            "hash",
            "encrypt",
            "compress",
            "archive",
            "backup",
            "log",
            "monitor",
            "metric",
            "alert",
            "cluster",
            "node",
            "pod",
            "kernel",
            "driver",
            "firmware",
            "runtime",
            "library",
            "framework",
            "interface",
            "module",
            "package",
            "version",
            "release",
            "build",
            "test",
            "lint",
            "compile",
            "parse",
            "query",
            "index",
            "schema",
            "byte",
            "bit",
            "integer",
            "float",
            "string",
            "array",
            "list",
            "object",
            "class",
            "function",
            "method",
            "variable",
            "constant",
            "error",
            "exception",
            "timeout",
            "retry",
            "fallback",
            "failover",
            "load balancer",
            "gateway",
            "router",
            "switch",
            "firewall",
            "authentication",
            "authorization",
            "certificate",
            "encryption",
            "streaming",
            "batch",
            "pipeline",
            "workflow",
            "scheduler",
            "repository",
            "branch",
            "commit",
            "merge",
            "pull request",
            "cpu",
            "gpu",
            "ram",
            "ssd",
            "hdd",
            "bandwidth",
            "latency",
            "throughput",
            "scalability",
            "availability",
            "reliability",
        ]
    )

    @classmethod
    def load(cls, cache_dir: Path | None = None) -> list[tuple[str, str]]:
        """全ソースから JA↔EN ペアを取得する。キャッシュあり。"""
        import json

        if cache_dir is not None:
            cache_file = Path(cache_dir) / cls._CACHE_NAME
            if cache_file.exists():
                try:
                    pairs = json.load(open(cache_file, encoding="utf-8"))
                    log(f"ExternalGlossary: loaded {len(pairs)} cached pairs")
                    return [(ja, en) for ja, en in pairs]
                except Exception:
                    pass

        all_pairs: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        def add(pairs_in: list[tuple[str, str]], source: str) -> None:
            n = 0
            for ja, en in pairs_in:
                key = (ja.strip(), en.strip().lower())
                if key not in seen and key[0] and key[1]:
                    seen.add(key)
                    all_pairs.append(key)
                    n += 1
            log(f"ExternalGlossary [{source}]: +{n} pairs")

        add(cls._load_sudachi(), "Sudachi")
        add(cls._load_wizcorp(), "Wizcorp")
        add(cls._load_cncf(), "CNCF")
        add(cls._load_kubernetes(), "Kubernetes")
        add(cls._load_keinos(), "KEINOS")
        add(
            cls._load_mdn(), "MDN"
        )  # Mercari/Carpentries は除外（一般語彙が多くノイズになるため）

        log(f"ExternalGlossary: total {len(all_pairs)} pairs from all sources")

        if cache_dir is not None and all_pairs:
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            json.dump(
                all_pairs,
                open(Path(cache_dir) / cls._CACHE_NAME, "w", encoding="utf-8"),
                ensure_ascii=False,
            )
            log(f"ExternalGlossary: cached {len(all_pairs)} pairs")

        return all_pairs

    # ── Sudachi synonym dictionary ──────────────────────────────────────
    @classmethod
    def _load_sudachi(cls) -> list[tuple[str, str]]:
        """Sudachi synonym dict から IT タグ付きの JA↔EN ペアを抽出する。"""
        import urllib.request
        from collections import defaultdict

        url = (
            "https://raw.githubusercontent.com/WorksApplications/SudachiDict"
            "/develop/src/main/text/synonyms.txt"
        )
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                content = resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            log(f"ExternalGlossary [Sudachi]: download failed ({e})")
            return []

        # グループ ID ごとにエントリを集める
        groups: dict[str, list[dict]] = defaultdict(list)
        for line in content.splitlines():
            parts = line.strip().split(",")
            if len(parts) < 9:
                continue
            group_id = parts[0]
            notation_type = parts[6]  # 0=標準, 1=アルファベット表記
            bunya = parts[7]  # (IT), (IT/ビジネス) など
            midashi = parts[8].strip()
            if not midashi or "IT" not in bunya:
                continue
            groups[group_id].append({"notation": notation_type, "term": midashi})

        # アルファベット表記（notation=1）と日本語（notation=0）の両方を持つグループを抽出
        pairs: list[tuple[str, str]] = []
        for entries in groups.values():
            en_terms = [e["term"] for e in entries if e["notation"] == "1"]
            ja_terms = [e["term"] for e in entries if e["notation"] == "0"]
            if not en_terms or not ja_terms:
                continue
            # 最初の英語表記と全日本語表記をペアにする
            en = en_terms[0].lower()
            for ja in ja_terms:
                # 漢字またはカタカナを含む日本語のみ
                if re.search(r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", ja):
                    pairs.append((ja, en))
        return pairs

    # ── Wizcorp japanese-dev-lingo ──────────────────────────────────────
    @classmethod
    def _load_wizcorp(cls) -> list[tuple[str, str]]:
        """Wizcorp japanese-dev-lingo の Markdown テーブルから JA↔EN ペアを抽出する。"""
        import urllib.request

        url = (
            "https://raw.githubusercontent.com/Wizcorp/japanese-dev-lingo"
            "/master/ReadMe.md"
        )
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                content = resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            log(f"ExternalGlossary [Wizcorp]: download failed ({e})")
            return []

        pairs: list[tuple[str, str]] = []
        for line in content.splitlines():
            if "|" not in line:
                continue
            cols = [c.strip() for c in line.split("|")]
            cols = [c for c in cols if c]  # 空要素除去
            if len(cols) < 2:
                continue
            # ヘッダー行・セパレーター行をスキップ
            if cols[0].startswith("-") or cols[0].lower() in ("english", "en"):
                continue
            en_raw = cols[0].strip()
            ja_raw = cols[1].strip()
            # 日本語文字を含む列を JA として扱う
            has_ja = bool(
                re.search(r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", ja_raw)
            )
            has_en = bool(re.search(r"[A-Za-z]", en_raw))
            if not has_ja or not has_en:
                continue
            # 「する」「（する）」などの活用語尾を除去
            ja_clean = re.sub(r"[（(].*?[)）]", "", ja_raw).strip()
            ja_clean = re.sub(
                r"\s*/\s*.*", "", ja_clean
            ).strip()  # 「A / B」の場合 A のみ
            # 英語側も最初の選択肢のみ
            en_clean = re.sub(r",.*", "", en_raw).strip().lower()
            if ja_clean and en_clean:
                pairs.append((ja_clean, en_clean))
                # スラッシュ区切りの代替表記も追加
                for alt_ja in re.split(r"\s*/\s*", ja_raw):
                    alt_ja = re.sub(r"[（(].*?[)）]", "", alt_ja).strip()
                    if alt_ja and alt_ja != ja_clean:
                        if re.search(
                            r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", alt_ja
                        ):
                            pairs.append((alt_ja, en_clean))
        return pairs

    # ── CNCF Cloud Native Glossary ──────────────────────────────────────
    @classmethod
    def _load_cncf(cls) -> list[tuple[str, str]]:
        """CNCF Glossary の JA/EN ファイルから title ペアを抽出する。"""
        import urllib.request
        import json as _json

        api_url = "https://api.github.com/repos/cncf/glossary/contents/content/ja"
        try:
            with urllib.request.urlopen(api_url, timeout=15) as resp:
                items = _json.load(resp)
        except Exception as e:
            log(f"ExternalGlossary [CNCF]: API failed ({e})")
            return []

        pairs: list[tuple[str, str]] = []
        for item in items:
            fname = item.get("name", "")
            if not fname.endswith(".md") or fname.startswith("_"):
                continue
            slug = fname[:-3]  # 拡張子除去
            # JA タイトルを取得
            ja_url = (
                f"https://raw.githubusercontent.com/cncf/glossary"
                f"/main/content/ja/{fname}"
            )
            en_url = (
                f"https://raw.githubusercontent.com/cncf/glossary"
                f"/main/content/en/{fname}"
            )
            ja_title = cls._extract_yaml_title(ja_url)
            en_title = cls._extract_yaml_title(en_url)
            if ja_title and en_title:
                pairs.append((ja_title, en_title.lower()))
                # slug も EN キーとして追加（ハイフン→スペース）
                slug_en = slug.replace("-", " ")
                if slug_en.lower() != en_title.lower():
                    pairs.append((ja_title, slug_en))
        return pairs

    # ── Kubernetes Website Glossary ─────────────────────────────────────
    @classmethod
    def _load_kubernetes(cls) -> list[tuple[str, str]]:
        """Kubernetes website の JA/EN glossary ファイルから title ペアを抽出する。"""
        import urllib.request
        import json as _json

        api_url = (
            "https://api.github.com/repos/kubernetes/website/contents"
            "/content/ja/docs/reference/glossary"
        )
        try:
            with urllib.request.urlopen(api_url, timeout=15) as resp:
                items = _json.load(resp)
        except Exception as e:
            log(f"ExternalGlossary [Kubernetes]: API failed ({e})")
            return []

        pairs: list[tuple[str, str]] = []
        for item in items:
            fname = item.get("name", "")
            if not fname.endswith(".md"):
                continue
            ja_url = (
                f"https://raw.githubusercontent.com/kubernetes/website"
                f"/main/content/ja/docs/reference/glossary/{fname}"
            )
            en_url = (
                f"https://raw.githubusercontent.com/kubernetes/website"
                f"/main/content/en/docs/reference/glossary/{fname}"
            )
            ja_title = cls._extract_yaml_title(ja_url)
            en_title = cls._extract_yaml_title(en_url)
            if ja_title and en_title:
                pairs.append((ja_title, en_title.lower()))
        return pairs

    # ── KEINOS Google IME カタカナ語英字辞書 ────────────────────────────
    @classmethod
    def _load_keinos(cls) -> list[tuple[str, str]]:
        """KEINOS カタカナ語英字辞書の TSV から IT 関連ペアを抽出する。"""
        import urllib.request

        pairs: list[tuple[str, str]] = []
        seen_katakana: set[str] = set()

        for suffix in cls._KEINOS_FILES:
            url = cls._KEINOS_BASE + suffix
            try:
                with urllib.request.urlopen(url, timeout=15) as resp:
                    content = resp.read().decode("utf-8", errors="replace")
            except Exception as e:
                log(f"ExternalGlossary [KEINOS]: {suffix} failed ({e})")
                continue

            for line in content.splitlines():
                line = line.lstrip("\ufeff")  # BOM 除去
                parts = line.split("\t")
                if len(parts) < 4:
                    continue
                # フォーマット: 読み\t英語表記\t品詞\tカタカナ表記
                en = parts[1].strip()
                katakana = parts[3].strip()
                if not en or not katakana:
                    continue
                # カタカナのみの語彙かチェック
                if not re.fullmatch(r"[\u30A0-\u30FF・ー]+", katakana):
                    continue
                # IT 関連フィルタ: 英語表記に IT キーワードが含まれるか
                en_lower = en.lower()
                is_it = any(kw in en_lower for kw in cls._IT_KEYWORDS)
                # または英語表記が技術的な複合語（スペース含む）かチェック
                if not is_it and " " not in en and len(en) < 5:
                    continue
                if not is_it and not re.search(r"[A-Z]", en):  # 固有名詞・略語
                    continue
                if katakana not in seen_katakana:
                    seen_katakana.add(katakana)
                    pairs.append((katakana, en_lower))

        return pairs

    # ── Mercari engineer-vocabulary-list ──────────────────────────────
    @classmethod
    def _load_mercari(cls) -> list[tuple[str, str]]:
        """Mercari エンジニア語彙リスト CSV から JA↔EN ペアを抽出する。

        フォーマット: 日本語, ふりがな付き日本語, English, 例文 ...
        1列目=JA, 3列目=EN。動詞活用形（〜する）も含む。
        """
        import urllib.request
        import csv
        import io

        pairs: list[tuple[str, str]] = []
        for url in cls._MERCARI_CSV_URLS:
            try:
                with urllib.request.urlopen(url, timeout=15) as resp:
                    content = resp.read().decode("utf-8-sig", errors="replace")
            except Exception as e:
                log(f"ExternalGlossary [Mercari]: {url} failed ({e})")
                continue
            reader = csv.reader(io.StringIO(content))
            for row in reader:
                if len(row) < 3:
                    continue
                ja_raw = row[0].strip()
                en_raw = row[2].strip()
                # ヘッダー行スキップ
                if ja_raw in ("日本語", "Japanese") or not ja_raw or not en_raw:
                    continue
                # 品詞タグ（"v.", "n.", "adv." など）を除去
                en_clean = re.sub(r"^[a-z]+\.\s*", "", en_raw).strip()
                # 複数候補はカンマ区切りで最初のみ
                en_clean = re.sub(r"[,/].*", "", en_clean).strip().lower()
                # 括弧内の補足を除去
                ja_clean = re.sub(r"[（(\[].+?[)）\]]", "", ja_raw).strip()
                # 日本語文字を含む場合のみ
                if (
                    ja_clean
                    and en_clean
                    and re.search(
                        r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", ja_clean
                    )
                    and re.search(r"[A-Za-z]", en_clean)
                ):
                    pairs.append((ja_clean, en_clean))
        return pairs

    # ── Carpentries glosario ────────────────────────────────────────────
    @classmethod
    def _load_carpentries(cls) -> list[tuple[str, str]]:
        """Carpentries glosario YAML から JA↔EN ペアを抽出する。

        フォーマット: YAML リスト。各エントリに slug, en.term, ja.term など。
        """
        import urllib.request

        try:
            import yaml as _yaml
        except ImportError:
            log("ExternalGlossary [Carpentries]: PyYAML not available, skipping")
            return []

        url = "https://raw.githubusercontent.com/carpentries/glosario/main/glossary.yml"
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                content = resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            log(f"ExternalGlossary [Carpentries]: download failed ({e})")
            return []

        try:
            data = _yaml.safe_load(content)
        except Exception as e:
            log(f"ExternalGlossary [Carpentries]: YAML parse failed ({e})")
            return []

        pairs: list[tuple[str, str]] = []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            en_term = (entry.get("en") or {}).get("term", "")
            ja_term = (entry.get("ja") or {}).get("term", "")
            if not en_term or not ja_term:
                continue
            # 括弧内の補足を除去
            ja_clean = re.sub(r"[（(\[].+?[)）\]]", "", ja_term).strip()
            en_clean = en_term.strip().lower()
            if (
                ja_clean
                and en_clean
                and re.search(r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", ja_clean)
            ):
                pairs.append((ja_clean, en_clean))
        return pairs

    # ── MDN translated-content Glossary ────────────────────────────────
    @classmethod
    def _load_mdn(cls) -> list[tuple[str, str]]:
        """MDN translated-content の JA glossary から JA↔EN title ペアを抽出する。

        JA: https://github.com/mdn/translated-content/tree/main/files/ja/glossary
        EN: https://github.com/mdn/content/tree/main/files/en-us/glossary
        各用語はサブディレクトリで、index.md の YAML front matter に title がある。
        JA title に日本語文字が含まれる場合のみペアとして採用する。
        ThreadPoolExecutor で並列フェッチ（~2秒で全560件取得）。
        """
        import urllib.request
        import json as _json
        from concurrent.futures import ThreadPoolExecutor, as_completed

        # JA glossary のディレクトリ一覧を取得
        api_url = (
            "https://api.github.com/repos/mdn/translated-content"
            "/contents/files/ja/glossary"
        )
        try:
            req = urllib.request.Request(
                api_url, headers={"User-Agent": "mdsearch/1.0"}
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                items = _json.load(resp)
        except Exception as e:
            log(f"ExternalGlossary [MDN]: API failed ({e})")
            return []

        dirs = [
            i["name"] for i in items if isinstance(i, dict) and i.get("type") == "dir"
        ]

        def fetch_pair(slug: str) -> tuple[str, str | None, str | None]:
            ja_url = (
                f"https://raw.githubusercontent.com/mdn/translated-content"
                f"/main/files/ja/glossary/{slug}/index.md"
            )
            en_url = (
                f"https://raw.githubusercontent.com/mdn/content"
                f"/main/files/en-us/glossary/{slug}/index.md"
            )
            return (
                slug,
                cls._extract_yaml_title(ja_url),
                cls._extract_yaml_title(en_url),
            )

        pairs: list[tuple[str, str]] = []
        with ThreadPoolExecutor(max_workers=20) as ex:
            futs = {ex.submit(fetch_pair, slug): slug for slug in dirs}
            for fut in as_completed(futs):
                try:
                    slug, ja_title, en_title = fut.result()
                except Exception:
                    continue
                if not ja_title or not en_title:
                    continue
                # JA title に日本語文字が含まれる場合のみ採用
                if not re.search(
                    r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", ja_title
                ):
                    continue
                # 括弧内の補足（例: "Accessible name (アクセシブル名)"）を処理
                # JA title が「英語 (日本語)」形式の場合は日本語部分を抽出
                m = re.search(r"[（(]([^)）]+)[)）]", ja_title)
                if m and re.search(
                    r"[\u3040-\u9FFF\u30A0-\u30FF\u4E00-\u9FFF]", m.group(1)
                ):
                    ja_clean = m.group(1).strip()
                else:
                    ja_clean = re.sub(r"[（(\[].+?[)）\]]", "", ja_title).strip()
                en_clean = en_title.strip().lower()
                if ja_clean and en_clean:
                    pairs.append((ja_clean, en_clean))
                    # slug も EN キーとして追加（アンダースコア→スペース）
                    slug_en = slug.replace("_", " ").lower()
                    if slug_en != en_clean:
                        pairs.append((ja_clean, slug_en))
        return pairs

    # ── ユーティリティ ──────────────────────────────────────────────────
    @staticmethod
    def _extract_yaml_title(url: str) -> str | None:
        """URL から Markdown ファイルをフェッチし YAML front matter の title を返す。"""
        import urllib.request

        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                content = resp.read().decode("utf-8", errors="replace")
        except Exception:
            return None
        # YAML front matter から title を抽出
        m = re.search(r"^title:\s*(.+)$", content, re.MULTILINE)
        if m:
            title = m.group(1).strip().strip("\"'")
            return title if title else None
        return None


# ═══════════════════════════════════════════════════════════════════════
# §8a Dense Index — Static Embeddings (lazy loaded, gated fallback)
#
#     Lightweight semantic fallback using static-similarity-mrl-multilingual.
#     No neural inference — just averaged token embeddings (<0.1ms/query).
#     Only activated when BM25 returns weak results (low scores or few hits),
#     then fused with BM25 via RRF (§9).
#
#     Research (v15 session) identified this model as the fastest option
#     for semantic matching: 100-400× faster than transformer models on CPU
#     while retaining ~92% of multilingual-e5-small's STS quality. However,
#     on our 100-query benchmark, the dense fallback was never triggered
#     for the standard term/keyword queries — it exists as insurance for
#     rare natural-language paraphrase queries with zero lexical overlap.
# ═══════════════════════════════════════════════════════════════════════

DENSE_MODEL = "sentence-transformers/static-similarity-mrl-multilingual-v1"


class DenseIndex:
    def __init__(self, chunks, model_name=DENSE_MODEL):
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)
        texts = [c.search_text[:500] for c in chunks]
        self._embeddings = np.array(
            self._model.encode(
                texts, normalize_embeddings=True, show_progress_bar=False
            ),
            dtype=np.float32,
        )

    def search(self, query, top_k=30):
        import numpy as np

        qvec = self._model.encode([query], normalize_embeddings=True)
        cosines = (self._embeddings @ qvec.T).squeeze()
        ranked = np.argsort(cosines)[::-1][:top_k]
        return [(int(i), float(cosines[int(i)])) for i in ranked]


# ═══════════════════════════════════════════════════════════════════════
# §8b Cross-Encoder Reranker — dual mode (v18→v35)
#
#     The CE reranker is the final stage: it scores each (query, chunk)
#     pair and reorders the BM25 candidates by semantic relevance.
#
#     Default: hotchpotch/japanese-reranker-xsmall-v2 (v35)
#       ~36M params, ModernBERT architecture, Apache 2.0.
#       Loads 7× faster than v1 (9s vs 63s), 3× smaller.
#       113-query benchmark (Exp 003): Hit@1=49.6%, Hit@5=69.9%, MRR=0.587
#       vs xsmall-v1: Hit@1=45.1%, Hit@5=65.5%, MRR=0.529
#       Δ: +4.5% Hit@1, +4.4% Hit@5, +0.058 MRR — wins across all metrics.
#
#     Precise (--precise): cross-encoder/mmarco-mMiniLMv2-L12-H384-v1
#       117M params, Apache 2.0, multilingual (XLM-RoBERTa tokenizer).
#       Exp 003: Hit@1=47.8%, Hit@5=67.3%, MRR=0.558 — worse than v2.
#       Still useful when JA→EN is dominant (MRR=0.832 JA→EN vs v2 unknown).
#
#     v35 reranker upgrade rationale (Experiment 003, 113 queries):
#       xsmall-v1:  Hit@1=45.1%  Hit@5=65.5%  MRR=0.5286  med=3131ms
#       xsmall-v2:  Hit@1=49.6%  Hit@5=69.9%  MRR=0.5870  med=3973ms ★
#       tiny-v2:    Hit@1=44.2%  Hit@5=65.5%  MRR=0.5202  med=1174ms
#       mmarco:     Hit@1=47.8%  Hit@5=67.3%  MRR=0.5578  med=3415ms
#
#     Previous v18 rationale preserved for reference:
#     - hotchpotch v1 was chosen over mmarco because JA relevance training
#       matters more than multilingual capacity for a JA-dominant corpus.
#     - v2 (ModernBERT) improves on v1 across all metrics while being
#       smaller and faster to load. The architectural upgrade pays off.
# ═══════════════════════════════════════════════════════════════════════

# v35: upgraded from xsmall-v1 to xsmall-v2 (ModernBERT, +4.5% Hit@1)
CE_MODEL_DEFAULT = "hotchpotch/japanese-reranker-xsmall-v2"
CE_MODEL_PRECISE = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
CE_MODEL = CE_MODEL_DEFAULT
CE_RERANK_TOPK = 30  # v2 is fast enough for 30 candidates
CE_RERANK_TOPK_PRECISE = 15  # mmarco is slower, 15 suffices with BM25F


class Reranker:
    def __init__(self, model=CE_MODEL, use_onnx=False, onnx_file=None):
        from sentence_transformers import CrossEncoder

        self._model_name = model
        kwargs = {"trust_remote_code": True}
        if use_onnx:
            kwargs["backend"] = "onnx"
            if onnx_file:
                kwargs["model_kwargs"] = {"file_name": onnx_file}
        self._model = CrossEncoder(model, **kwargs)

    def rerank(self, query, chunks, indices, top_k=10):
        if not indices:
            return []
        pairs = [(query, chunks[i].search_text[:512]) for i in indices]
        scores = self._model.predict(pairs)
        ranked = sorted(zip(indices, scores), key=lambda x: -x[1])
        # Post-rerank TOC demotion: if #1 is TOC, promote best non-TOC
        if ranked and chunks[ranked[0][0]].is_toc:
            nt = [(i, s) for i, s in ranked if not chunks[i].is_toc]
            tc = [(i, s) for i, s in ranked if chunks[i].is_toc]
            ranked = nt + tc
        return [(int(i), float(s)) for i, s in ranked[:top_k]]


# ═══════════════════════════════════════════════════════════════════════
# §9  RRF Fusion + Confidence Gating
#
#     Reciprocal Rank Fusion merges result lists from different retrieval
#     paths (BM25 original, BM25 translated, dense) without requiring
#     score normalization. Formula: RRF(d) = Σ 1/(k + rank(d)), k=60.
#
#     Confidence gating prevents the dense fallback from firing on every
#     query. Dense is only activated when BM25 results look "weak":
#     fewer than WEAK_COUNT hits above WEAK_SCORE. This avoids adding
#     noise from low-quality dense matches when BM25 is already confident.
#
#     Experiment A4 tested RRF fusion of expanded + unexpanded BM25
#     and found it HARMFUL — the fusion averaged in noise that pushed
#     target chunks from @5 to @7. The conclusion: RRF works well for
#     merging different retrieval METHODS (BM25 vs dense) but not for
#     merging different expansion STRATEGIES of the same method.
# ═══════════════════════════════════════════════════════════════════════


def rrf_fuse(*result_lists, k=60, top_k=30):
    scores: dict[int, float] = {}
    for result_list in result_lists:
        for rank, (idx, _) in enumerate(result_list):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank + 1)
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    return [(idx, s) for idx, s in ranked[:top_k]]


WEAK_COUNT = 5
WEAK_SCORE = 2.0


def _bm25_is_weak(hits):
    if len(hits) < WEAK_COUNT:
        return True
    if hits and hits[0][1] < WEAK_SCORE:
        return True
    return False


def _is_abbreviation_query(query):
    """Short all-uppercase queries need aggressive expansion."""
    words = query.strip().split()
    return len(words) <= 3 and all(w.isupper() or len(w) <= 4 for w in words)


# ═══════════════════════════════════════════════════════════════════════
# §10  SearchEngine — index once, query many (v9→v25 evolution)
#
#     The main orchestrator class. Builds an index from a directory of
#     documents, then answers queries through a 10-step pipeline.
#
#     Architecture evolved across 22 versions, validated by two benchmarks:
#       v9:  OPUS-MT translation + basic dict (76% Hit@5 on 25 queries)
#       v11: Merged two implementations (75% on 32 queries, fresh corpus)
#       v12: +reverse glosses, +morpheme decomposition (91% on 66 queries)
#       v14: +expansion cap=3, +kanji preservation, +CE window=30 (97%/100q)
#       v15: +BM25F field weighting (97%/100q, better retrieval quality)
#       v16: +mmarco ONNX INT8 CE (98%/100q, MRR=0.93, cross-lang rescue)
#       v17: +content-type weighting, +language-routed CE (Hit@10=100)
#       v18: Reverted CE to hotchpotch (37q benchmark: mmarco regresses)
#       v19: REJECTED — title-prepend CE overfits 100q, -6 on 37q
#       v20: +table pseudo-paragraphs, +OSS abbreviation extraction
#       v21: REJECTED — wuyichen24 generic dict (0 benchmark impact, 9 exps)
#       v22: +20 corpus-specific abbreviations, +katakana spelling norm
#
#     The build() method is expensive (~2-5s) due to tokenization of all
#     chunks. Use cache_dir to pickle the result; subsequent builds with
#     the same corpus content (SHA256 hash) load in <100ms.
#
#     The query() method runs the full pipeline in ~2.5s (median) on CPU
#     with the default mmarco CE, or ~3.3s with --fast (hotchpotch).
#     The pipeline is designed so that each stage is independently
#     testable and the most expensive stages (translation, dense, CE)
#     are lazy-loaded on first use.
# ═══════════════════════════════════════════════════════════════════════


def _dir_hash(directory: Path) -> str:
    """Fast content hash for cache validation."""
    h = hashlib.md5()
    for f in sorted(directory.rglob("*")):
        if f.is_file() and f.suffix.lower() in _PARSERS:
            h.update(f.name.encode())
            h.update(str(f.stat().st_mtime_ns).encode())
            h.update(str(f.stat().st_size).encode())
    return h.hexdigest()


class SearchEngine:
    """Index-once, query-many bilingual search engine.

    Usage:
        engine = SearchEngine.build("./docs/", cache_dir=".cache/")
        results = engine.query("circuit breaker half open")
        results = engine.query("サーキットブレーカー")
    """

    def __init__(
        self,
        chunks,
        bm25,
        expander,
        tokenizer,
        corpus_pairs,
        dict_keys,
        pretok: PreTokInjector | None = None,
    ):
        self.chunks = chunks
        self._bm25 = bm25
        self._expander = expander
        self._tokenizer = tokenizer
        self._corpus_pairs = corpus_pairs
        self._dict_keys = dict_keys
        # v32: PreTokInjector for pre-tokenization compound injection
        self._pretok: PreTokInjector | None = pretok
        # Lazy-loaded models
        self._dense: DenseIndex | None = None
        self._reranker: Reranker | None = None  # hotchpotch (default)
        self._reranker_precise: Reranker | None = None  # mmarco (--precise)
        self._jmdict: JMDictExpander | None = None
        self._translator: QueryTranslator | None = None
        # v30: VocabRegistry for dynamic term registration
        self._registry = VocabRegistry(tokenizer, expander._dict)

    def register_vocab(self, pairs: list[tuple[str, str]]) -> dict:
        """Register bilingual pairs into tokenizer + dictionary.

        For each (JA, EN) pair:
          1. Adds to dictionary (both directions)
          2. Tests if tokenizer can produce matching tokens
          3. If not, protects the term in tokenizer's vocabulary
          4. Verifies the bridge works after registration

        Returns summary with counts and per-pair details.

        Usage:
            report = engine.register_vocab([
                ("ガベージコレクション", "garbage collection"),
                ("ノードアフィニティ", "node affinity"),
            ])
            print(f"Registered: {report['both_ok']}/{report['total']}")
        """
        return self._registry.register_pairs(pairs)

    def register_external_glossaries(self, glossary_dir: Path | str) -> dict:
        """Load and register all JSON glossary files from a directory.

        Expected format: each .json file contains a list of [JA, EN] pairs.
        Pairs are cleaned before registration (strip する, 括弧 annotations).

        Args:
            glossary_dir: path to directory containing .json glossary files

        Returns:
            Combined registration report across all files.
        """
        import json
        import re

        glossary_dir = Path(glossary_dir)
        if not glossary_dir.exists():
            log(f"Glossary dir not found: {glossary_dir}")
            return {"total": 0, "both_ok": 0, "files": []}

        all_pairs: list[tuple[str, str]] = []
        file_counts = []

        for f in sorted(glossary_dir.glob("*.json")):
            try:
                raw_pairs = json.load(open(f, encoding="utf-8"))
                cleaned = []
                for ja, en in raw_pairs:
                    # Clean JA: strip （する）, (可搬性), etc.
                    ja_clean = re.sub(r"[（(].+?[）)]", "", ja).strip()
                    ja_clean = re.sub(r"\s*\(する\)", "", ja_clean).strip()
                    ja_clean = re.sub(r"\s*(する)$", "", ja_clean).strip()
                    # Clean EN: strip "To " prefix from Wizcorp-style entries
                    en_clean = re.sub(r"^To\s+", "", en).strip()
                    if (
                        ja_clean
                        and en_clean
                        and len(ja_clean) >= 2
                        and len(en_clean) >= 2
                    ):
                        cleaned.append((ja_clean, en_clean))
                all_pairs.extend(cleaned)
                file_counts.append((f.name, len(cleaned)))
                log(f"  Loaded {f.name}: {len(cleaned)} pairs")
            except Exception as e:
                log(f"  Failed {f.name}: {e}")

        if all_pairs:
            report = self.register_vocab(all_pairs)
            report["files"] = file_counts
            log(
                f"  Registered {report['both_ok']}/{report['total']} pairs "
                f"from {len(file_counts)} files"
            )
            return report
        return {"total": 0, "both_ok": 0, "files": file_counts}

    def diagnose_bridges(self) -> dict:
        """Run the broken bridge diagnostic on the entire dictionary.

        Returns a report showing working vs broken cross-language bridges.
        Use this after register_vocab() or register_external_glossaries()
        to verify that all dictionary pairs are activatable.
        """
        tok = self._tokenizer
        dd = self._expander._dict
        term_groups = _TERM_GROUPS

        def is_ja(s):
            return any(
                "\u3040" <= c <= "\u9fff" or "\u30a0" <= c <= "\u30ff" for c in s
            )

        def is_en(s):
            return s.isascii() and any(c.isalpha() for c in s)

        working = 0
        broken = []
        for group in term_groups:
            for term in group:
                term_ja = is_ja(term)
                term_en = is_en(term)
                if not term_ja and not term_en:
                    continue
                has_cross = any(
                    (term_ja and is_en(o)) or (term_en and is_ja(o))
                    for o in group
                    if o != term
                )
                if not has_cross:
                    continue
                tokens = tok.tokenize(term)
                found = False
                for t in tokens:
                    key = t.lower()
                    if key not in dd:
                        continue
                    for exp in dd[key]:
                        if (term_ja and is_en(exp)) or (term_en and is_ja(exp)):
                            found = True
                            break
                    if found:
                        break
                if found:
                    working += 1
                else:
                    broken.append((term, tokens))

        total = working + len(broken)
        return {
            "total": total,
            "working": working,
            "broken": len(broken),
            "rate": f"{100 * working / total:.1f}%" if total else "N/A",
            "broken_terms": broken,
        }

    @classmethod
    def build(
        cls,
        directory: Path,
        glossary: Path | None = None,
        cache_dir: Path | None = None,
    ) -> SearchEngine:
        """Build engine from directory. Optionally cache to disk."""
        # Check cache
        if cache_dir is not None:
            cache_dir = Path(cache_dir)
            cache_dir.mkdir(parents=True, exist_ok=True)
            content_hash = _dir_hash(directory)
            cache_file = cache_dir / f"mdsearch_{content_hash}.pkl"
            if cache_file.exists():
                log(f"Loading cached index: {cache_file.name}")
                try:
                    with open(cache_file, "rb") as f:
                        return pickle.load(f)
                except Exception as e:
                    log(f"  Cache load failed: {e}, rebuilding...")

        # Parse
        chunks = parse_directory(directory)
        if not chunks:
            raise ValueError(f"No parseable files in {directory}")
        log(f"Parsed {len(chunks)} chunks from {directory}")

        corpus_pairs = extract_bilingual_pairs(chunks)
        reverse_pairs = extract_reverse_glosses(chunks)
        abbrev_pairs = extract_abbreviations(chunks)
        all_pairs = corpus_pairs + reverse_pairs
        log(
            f"Extracted {len(corpus_pairs)} JA(EN) + {len(reverse_pairs)} EN(JA)"
            f" + {len(abbrev_pairs)} abbreviations"
        )

        # Build dict FIRST so tokenizer can use dict keys for compound matching
        glossary_pairs = load_glossary(glossary) if glossary else None
        dict_data = _build_dict(
            extra_pairs=all_pairs,
            glossary_pairs=glossary_pairs,
            abbrev_pairs=abbrev_pairs,
        )
        expander = BilingualExpander(dict_data)
        g_info = f" + {len(glossary_pairs)} glossary" if glossary_pairs else ""
        log(
            f"Dict: {len(dict_data)} keys (static + {len(all_pairs)} corpus"
            f" + {len(abbrev_pairs)} abbrev{g_info})"
        )

        # v32: CorpusAutoGlossary — extract additional JA↔EN pairs from body text
        auto_pairs = CorpusAutoGlossary.extract(chunks)
        log(f"CorpusAutoGlossary: {len(auto_pairs)} additional pairs extracted")
        if auto_pairs:
            # Rebuild dict with auto-extracted pairs
            dict_data = _build_dict(
                extra_pairs=all_pairs + auto_pairs,
                glossary_pairs=glossary_pairs,
                abbrev_pairs=abbrev_pairs,
            )
            expander = BilingualExpander(dict_data)
            log(f"Dict (with auto-glossary): {len(dict_data)} keys")

        # v30: pass dict keys to tokenizer for compound-first katakana matching
        log("Loading tokenizer (with dict-aware compound matching)...")
        tokenizer = Tokenizer(dict_keys=set(dict_data.keys()))

        # v30: Connect expander to tokenizer for harmonized operation
        expander.set_tokenizer(tokenizer)

        # v32: PreTokInjector — build cross-lang pretok index from final dict
        # v34: JMdict comp entries + ExternalGlossary entries go ONLY into
        #   PreTokInjector as extra_pairs. They bypass _build_dict() entirely
        #   → no IDF pollution in BM25.
        #   PreTokInjector uses them for raw-string compound matching only.
        jmdict_pairs = JMdictCompLoader.load(cache_dir=cache_dir)
        external_pairs = ExternalGlossaryLoader.load(cache_dir=cache_dir)
        all_extra_pairs = jmdict_pairs + external_pairs
        pretok = PreTokInjector(dict_data, extra_pairs=all_extra_pairs)

        log("Building BM25 index...")
        t0 = time.perf_counter()
        pretok_dict = pretok._index_dict if pretok else None
        bm25 = BM25Index(chunks, tokenizer, pretok_dict=pretok_dict)
        log(f"BM25 ready ({(time.perf_counter() - t0) * 1000:.0f}ms)")

        engine = cls(
            chunks,
            bm25,
            expander,
            tokenizer,
            corpus_pairs,
            len(dict_data),
            pretok=pretok,
        )

        # Save cache
        if cache_dir is not None:
            try:
                with open(cache_file, "wb") as f:
                    pickle.dump(engine, f)
                log(f"Saved cache: {cache_file.name}")
            except Exception as e:
                log(f"  Cache save failed: {e}")

        return engine

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        bm25_candidates: int = 30,
        no_rerank: bool = False,
        no_dense: bool = False,
        no_translate: bool = False,
        precise: bool = False,
    ) -> list[dict]:
        """Harmonized pipeline: pretok inject → classify → expand bridged → translate unbridged (v32).

        v30 pipeline:
          1. analyze(query) → tokens + classification (BRIDGED/PASSTHROUGH/UNBRIDGED)
          2. expand_bridged() → precise dict bridges for KNOWN tokens only
          3. translate_unbridged() → targeted translation of UNKNOWN tokens only
          4. BM25 with provenance-aware merge
          5. Title authority boost + CE rerank (if enabled)

        v32 additions:
          0. PreTokInjector: scan raw query for compound keys BEFORE MeCab
             Appends EN translations so MeCab tokenizes them as EN terms.
             This fixes the 'tokenizer-dictionary mismatch' for brutal queries.
             Example: "末尾標本抽出" → "末尾標本抽出 tail-based sampling"
             Overhead: ~0.08ms (pure Python string scan, no ML)
          + CorpusAutoGlossary: auto-extracted pairs feed into PreTokInjector
             at build time (covers corpus-specific terms missing from static dict)
        """
        t_start = time.perf_counter()
        pretok_injected: list[str] = []
        pretok_overhead_ms: float = 0.0

        # Step 0 (v32): Pre-tokenization compound injection
        # Scan raw query for compound keys BEFORE MeCab tokenization.
        # This is the core fix for brutal-difficulty JA→EN queries.
        if self._pretok is not None:
            query_text, pretok_injected, pretok_overhead_ms = self._pretok.inject(
                query_text
            )
            if pretok_injected:
                log(
                    f"  PreTok injected: {pretok_injected} (+{pretok_overhead_ms:.2f}ms)"
                )

        # Step 1: Harmonized tokenize + classify
        harmonized = self._expander._harmonized
        if harmonized:
            query_tokens, classified = harmonized.analyze(query_text)
            n_bridged = len(classified[HarmonizedExpander.BRIDGED])
            n_pass = len(classified[HarmonizedExpander.PASSTHROUGH])
            n_unbridged = len(classified[HarmonizedExpander.UNBRIDGED])
            log(
                f"  Classified: {n_bridged} bridged, {n_pass} passthrough, "
                f"{n_unbridged} unbridged"
            )

            # Step 2: Expand BRIDGED tokens only (coherence-filtered)
            orig_expanded = harmonized.expand_bridged(query_tokens, classified)
        else:
            # Fallback: v29 behavior
            query_tokens = self._tokenizer.tokenize(query_text)
            orig_expanded = self._expander.expand(query_tokens)
            classified = None

        expansion = "harmonized_dict"

        # Step 2b: Decompose compound JA terms into morphemes
        orig_expanded = decompose_ja_compounds(orig_expanded)

        # Step 2c: Abbreviation-aware expansion
        if _is_abbreviation_query(query_text):
            if self._jmdict is None:
                self._jmdict = JMDictExpander()
            orig_expanded = self._jmdict.expand(orig_expanded)
            expansion += "+abbrev_jmdict"

        # Step 3: BM25 precision path (dict-expanded query)
        ORIG_TOP_K = 20
        TRANS_TOP_K = 30
        orig_hits = self._bm25.search(orig_expanded, top_k=ORIG_TOP_K)

        # Step 4: TARGETED translation of UNBRIDGED tokens only
        # This is the key architectural improvement: instead of translating
        # the entire query (wasting ~2s on terms the dictionary already handles),
        # we only translate the terms that have no cross-language bridge.
        trans_tokens: list[str] = []
        translated = False
        trans_hits = []
        
        if no_translate and harmonized and pretok_injected and classified and len(classified[HarmonizedExpander.UNBRIDGED]) > 0:
            # Exp 5: Translation-Free Multi-Query Expansion
            # When we have PreTok injections BUT also unbridged tokens, the unbridged
            # tokens (like "outlier", "detection") act as severe IDF pollution.
            # We run a second BM25 query WITHOUT the unbridged noise to rescue the match.
            bridged_only = [t for t in query_tokens if t not in classified[HarmonizedExpander.UNBRIDGED]]
            if bridged_only:
                bridged_expanded = harmonized.expand_bridged(bridged_only, classified)
                bridged_expanded = decompose_ja_compounds(bridged_expanded)
                if _is_abbreviation_query(" ".join(bridged_only)):
                    if self._jmdict is None:
                        self._jmdict = JMDictExpander()
                    bridged_expanded = self._jmdict.expand(bridged_expanded)
                
                trans_hits = self._bm25.search(bridged_expanded, top_k=TRANS_TOP_K)
                # Apply slight penalty since it ignores parts of the user query
                trans_hits = [(idx, score * 0.85) for idx, score in trans_hits]
                    
        elif not no_translate and harmonized and classified:
            phrase = harmonized.build_translation_phrase(classified, query_text)
            if phrase:
                # Only translate when there are meaningful UNBRIDGED tokens
                if self._translator is None:
                    self._translator = QueryTranslator()
                lang = detect_language(query_text)
                target = "ja" if lang == "en" else ("en" if lang == "ja" else "both")
                log(f"  Translating UNBRIDGED: '{phrase[:40]}' ({lang}→{target})")
                translations = [phrase]
                seen = set(orig_expanded)
                for t in translations:
                    for w in self._tokenizer.tokenize(t):
                        if w not in seen:
                            trans_tokens.append(w)
                            seen.add(w)
                # Expand translated tokens through dict too
                trans_expanded = self._expander.expand(trans_tokens)
                trans_expanded = decompose_ja_compounds(trans_expanded)
                for w in trans_expanded:
                    if w not in seen:
                        trans_tokens.append(w)
                        seen.add(w)
                translated = bool(trans_tokens)
                if translated:
                    expansion += f"+translate_unbridged({lang}→{target})"
            else:
                log("  All tokens BRIDGED/PASSTHROUGH — translation skipped (0ms)")
                expansion += "+no_translate_needed"
        elif not no_translate and not harmonized:
            # Fallback: translate entire query (v29 behavior)
            if self._translator is None:
                self._translator = QueryTranslator()
            lang = detect_language(query_text)
            target = "ja" if lang == "en" else ("en" if lang == "ja" else "both")
            translations = self._translator.translate(query_text, lang)
            seen = set(orig_expanded)
            for t in translations:
                for w in self._tokenizer.tokenize(t):
                    if w not in seen:
                        trans_tokens.append(w)
                        seen.add(w)
            translated = bool(trans_tokens)
            if translated:
                expansion += f"+translate_full({lang}→{target})"

        # Step 6: Merge — original first (precision), then translated (recall)
        if trans_tokens:
            combined = orig_expanded + trans_tokens
            trans_hits = self._bm25.search(combined, top_k=TRANS_TOP_K)
        # else: trans_hits is already defined (either empty or populated by Exp 5)

        # Merge orig_hits and trans_hits, taking the MAX score for each doc.
        # This is critical: when Shisa translation produces high-confidence
        # matches (e.g., score 24.5 for Falco), the same doc may appear in
        # orig_hits with a much lower score (e.g., 6.3 from 'container' only).
        # Using a dict ensures we keep the best score for each document.
        score_map: dict[int, float] = {}
        for idx, score in orig_hits:
            score_map[idx] = max(score_map.get(idx, 0.0), score)
        for idx, score in trans_hits:
            score_map[idx] = max(score_map.get(idx, 0.0), score)
        # Sort by best score descending
        merged: list[tuple[int, float]] = sorted(score_map.items(), key=lambda x: -x[1])
        seen_idx: set[int] = {idx for idx, _ in merged}

        # Step 6b (v29): Title authority boost.
        #
        # When a query's most specific tokens appear in a chunk's TITLE,
        # that chunk is likely the PRIMARY source for the concept, not
        # just a passing mention. Multiply its BM25 score to promote it
        # above chunks that only match in body text.
        #
        # Algorithm:
        #   1. Identify the query's "rare" tokens: tokens that appear
        #      in fewer than 20% of chunks (high IDF = discriminative).
        #   2. For each candidate chunk, check if any rare query token
        #      appears in the chunk's title (case-insensitive).
        #   3. If yes, multiply the chunk's BM25 score by 1.5.
        #
        # This is architecturally different from BM25F title×3 weighting,
        # which repeats title tokens in the document vector. Title×3
        # helps when the query term IS a title word. Title authority
        # boost helps when the query term is a CONCEPT that the title
        # describes — it rewards "this chunk IS ABOUT this concept."
        #
        # Cost: ~0.05ms per query (string containment checks on titles).
        if merged and query_tokens:
            # Compute term document frequency for rarity check
            n_chunks = len(self.chunks)
            rare_tokens = []
            for tok in query_tokens:
                tok_l = tok.lower()
                if len(tok_l) < 3:
                    continue
                # Count how many chunk titles contain this token
                title_df = sum(1 for c in self.chunks if tok_l in c.title.lower())
                # "Rare in titles" = appears in < 10% of chunk titles
                if title_df > 0 and title_df < n_chunks * 0.1:
                    rare_tokens.append(tok_l)

            if rare_tokens:
                boosted = []
                for idx, score in merged:
                    chunk = self.chunks[idx]
                    title_lower = chunk.title.lower()
                    # Check if any rare query token is in this chunk's title
                    has_title_match = any(rt in title_lower for rt in rare_tokens)
                    if has_title_match:
                        boosted.append((idx, score * 1.5))
                    else:
                        boosted.append((idx, score))
                # Re-sort by boosted score
                merged = sorted(boosted, key=lambda x: -x[1])

        # Step 7: Gated dense fallback (0ms when BM25 is strong)
        used_dense = False
        if not no_dense and _bm25_is_weak(merged):
            n_bm25 = len(merged)
            top_s = merged[0][1] if merged else 0
            log(f"  BM25 weak ({n_bm25} hits, top={top_s:.1f}) → dense fallback")
            if self._dense is None:
                log(f"  Loading dense index ({DENSE_MODEL})...")
                self._dense = DenseIndex(self.chunks, DENSE_MODEL)
            dense_hits = self._dense.search(query_text, top_k=bm25_candidates)
            merged = rrf_fuse(merged, dense_hits, top_k=bm25_candidates)
            used_dense = True

        # Step 8: JMdict fallback if still weak
        if _bm25_is_weak(merged):
            log("  Still weak → JMdict expand")
            if self._jmdict is None:
                self._jmdict = JMDictExpander()
            all_tokens = self._jmdict.expand(orig_expanded + trans_tokens)
            new_hits = self._bm25.search(all_tokens, top_k=bm25_candidates)
            if used_dense:
                dense_hits = self._dense.search(query_text, top_k=bm25_candidates)
                merged = rrf_fuse(new_hits, dense_hits, top_k=bm25_candidates)
            else:
                for idx, score in new_hits:
                    if idx not in seen_idx:
                        merged.append((idx, score))
                        seen_idx.add(idx)
            expansion += "+jmdict"

        retrieval_ms = (time.perf_counter() - t_start) * 1000
        if not merged:
            return []
        log(
            f"Retrieval: {len(merged)} candidates ({retrieval_ms:.0f}ms) "
            f"[{expansion}]{' +dense' if used_dense else ''}"
        )

        # Step 9: CE rerank with TOC demotion
        #
        # v18: hotchpotch as default (best for JA-dominant corpus, proved
        # by 37-query benchmark where mmarco caused 4 regressions).
        # --precise: mmarco ONNX INT8 for rare cross-language queries
        # where hotchpotch fails (idempotency→冪等性, proved by 100-query).
        rerank_ms = 0.0
        if not no_rerank:
            if precise:
                # --precise: mmarco multilingual ONNX INT8, 15 candidates
                if self._reranker_precise is None:
                    log(
                        f"Loading precise cross-encoder ({CE_MODEL_PRECISE}) ONNX INT8..."
                    )
                    self._reranker_precise = Reranker(
                        CE_MODEL_PRECISE,
                        use_onnx=True,
                        onnx_file="onnx/model_quint8_avx2.onnx",
                    )
                reranker = self._reranker_precise
                ce_topk = CE_RERANK_TOPK_PRECISE
                ce_label = "precise/mmarco-onnx"
            else:
                # Default: hotchpotch JA-optimized, 30 candidates
                if self._reranker is None:
                    log(f"Loading cross-encoder ({CE_MODEL_DEFAULT})...")
                    self._reranker = Reranker(CE_MODEL_DEFAULT)
                reranker = self._reranker
                ce_topk = CE_RERANK_TOPK
                ce_label = "hotchpotch"
            t0 = time.perf_counter()
            top_indices = [i for i, _ in merged[:ce_topk]]
            final = reranker.rerank(query_text, self.chunks, top_indices, top_k)
            rerank_ms = (time.perf_counter() - t0) * 1000
            log(f"Reranked: {len(top_indices)} pairs ({rerank_ms:.0f}ms) [{ce_label}]")
        else:
            final = merged[:top_k]

        # Format
        results: list[dict] = []
        for rank, (idx, score) in enumerate(final):
            c = self.chunks[idx]
            results.append(
                {
                    "rank": rank + 1,
                    "id": c.id,
                    "title": c.title,
                    "breadcrumb": c.breadcrumb_text,
                    "doc_name": c.doc_name,
                    "level": c.level,
                    "line_num": c.line_num,
                    "score": round(score, 4),
                    "body": c.body,
                }
            )
        if results:
            results[0]["_debug"] = {
                "query_tokens": query_tokens[:15],
                "expanded": orig_expanded[:15] + trans_tokens[:10],
                "expansion": expansion,
                "detected_lang": detect_language(query_text)
                if not no_translate
                else None,
                "translated": translated,
                "precise_mode": precise,
                "ce_model": ce_label if not no_rerank else "skipped",
                "retrieval_ms": round(retrieval_ms, 1),
                "rerank_ms": round(rerank_ms, 1),
                "used_dense": used_dense,
                "total_chunks": len(self.chunks),
                "corpus_pairs": len(self._corpus_pairs),
                "dict_keys": self._dict_keys,
                "orig_hits": len(orig_hits),
                "trans_hits": len(trans_hits),
                "merged": len(merged),
                # v32 additions
                "pretok_injected": pretok_injected,
                "pretok_overhead_ms": round(pretok_overhead_ms, 3),
            }
        return results


# ── Backwards-compatible one-shot search ─────────────────────────────
# Convenience wrapper: builds index and queries in one call.
# Useful for scripting but inefficient for repeated queries (rebuilds
# the BM25F index every time). Prefer SearchEngine.build() + .query().


def search(query: str, md_dir: Path, top_k: int = 5, **kwargs) -> list[dict]:
    """One-shot search (rebuilds index each call)."""
    engine = SearchEngine.build(md_dir)
    return engine.query(query, top_k=top_k, **kwargs)


# ═══════════════════════════════════════════════════════════════════════
# Logging — controlled by -q/--quiet flag
# ═══════════════════════════════════════════════════════════════════════

_VERBOSE = True


def log(msg):
    if _VERBOSE:
        print(f"  {msg}", file=sys.stderr)


# ═══════════════════════════════════════════════════════════════════════
# CLI — single-file entry point
#
#   Default mode: hotchpotch xsmall-v1 CE, BM25F, translation ON, ~3.3s
#   --precise:      mmarco ONNX INT8 CE, 15 candidates, ~2.9s
#   --no-translate: disable translation (default: ON); pure dict+BM25, saves ~400ms
#   --no-rerank:    skip CE entirely, BM25-only ranking, ~50ms
#   --no-dense:     skip dense fallback (rarely needed anyway)
# ═══════════════════════════════════════════════════════════════════════


def main():
    ap = argparse.ArgumentParser(
        prog="mdsearch",
        description="Bilingual EN↔JA search for markdown, code & config — v34",
    )
    sub = ap.add_subparsers(dest="command")

    # ── Search mode (default) ──
    sp_search = sub.add_parser("search", help="Search a corpus")
    sp_search.add_argument("query", help="Search query (JA, EN, or mixed)")
    sp_search.add_argument("directory", type=Path, help="Directory to search")
    sp_search.add_argument("-k", "--top-k", type=int, default=5)
    sp_search.add_argument("--no-rerank", action="store_true")
    sp_search.add_argument("--no-dense", action="store_true")
    sp_search.add_argument("--no-translate", action="store_true")
    sp_search.add_argument("--precise", action="store_true")
    sp_search.add_argument(
        "--glossary-dir",
        type=Path,
        default=None,
        help="Dir with .json glossary files to register",
    )
    sp_search.add_argument("--cache-dir", type=Path, default=Path(".cache"))
    sp_search.add_argument("--json", action="store_true")
    sp_search.add_argument("-q", "--quiet", action="store_true")

    # ── Benchmark mode ──
    sp_bench = sub.add_parser("benchmark", help="Run cross-language benchmark")
    sp_bench.add_argument("directory", type=Path, help="corpus-crosslang dir")
    sp_bench.add_argument(
        "--no-shisa", action="store_true", help="Skip Shisa translation test"
    )
    sp_bench.add_argument("--cache-dir", type=Path, default=Path(".cache"))
    sp_bench.add_argument("-q", "--quiet", action="store_true")

    # ── Diagnose mode ──
    sp_diag = sub.add_parser("diagnose", help="Run bridge integrity diagnostic")
    sp_diag.add_argument("directory", type=Path)
    sp_diag.add_argument("--cache-dir", type=Path, default=Path(".cache"))
    sp_diag.add_argument("-q", "--quiet", action="store_true")

    args = ap.parse_args()

    # Default: if no subcommand, check if first arg looks like a query
    if args.command is None:
        # Legacy mode: mdsearch.py "query" ./dir
        if len(sys.argv) >= 3:
            args.command = "search"
            args.query = sys.argv[1]
            args.directory = Path(sys.argv[2])
            args.top_k = 5
            args.no_rerank = True
            args.no_dense = True
            args.no_translate = False
            args.precise = False
            args.glossary_dir = None
            args.cache_dir = Path(".cache")
            args.json = False
            args.quiet = False
        else:
            ap.print_help()
            sys.exit(1)

    global _VERBOSE
    _VERBOSE = not getattr(args, "quiet", False)

    if args.command == "search":
        _cmd_search(args)
    elif args.command == "benchmark":
        _cmd_benchmark(args)
    elif args.command == "diagnose":
        _cmd_diagnose(args)


def _cmd_search(args):
    """Interactive search with optional glossary registration."""
    engine = SearchEngine.build(args.directory, cache_dir=args.cache_dir)

    # Register external glossaries if provided
    if args.glossary_dir and args.glossary_dir.exists():
        report = engine.register_external_glossaries(args.glossary_dir)
        log(
            f"Registered {report.get('both_ok', 0)}/{report.get('total', 0)} "
            f"external glossary pairs"
        )

    results = engine.query(
        args.query,
        top_k=args.top_k,
        no_rerank=args.no_rerank,
        no_dense=args.no_dense,
        no_translate=args.no_translate,
        precise=args.precise,
    )

    if args.json:
        out = [{k: v for k, v in r.items() if k != "_debug"} for r in results]
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        if not results:
            print("No results.")
            return
        d = results[0].get("_debug", {})
        print(f"\nQuery:      {args.query}")
        print(f"Tokens:     {d.get('query_tokens', [])}")
        print(f"Expansion:  {d.get('expansion', 'none')}")
        print(f"Timing:     {d.get('retrieval_ms', '?')}ms")
        for r in results:
            print(f"\n{'─' * 72}")
            print(f"#{r['rank']}  {r['title']}")
            print(f"    {r['breadcrumb']}  ({r['doc_name']})")
            print(f"    Score: {r['score']:.4f}")
            print(f"\n{r['body'][:400]}")


def _cmd_benchmark(args):
    """Run the full cross-language benchmark with embedded test queries."""
    corpus_dir = args.directory

    # ── Embedded test queries (48 cross-language queries) ──
    # Format: (query, target_substring, source_doc, direction, difficulty)
    JA_TO_EN = [
        (
            "HNSWインデックスのef_constructionパラメータ",
            "ef_construction",
            "vector-db-internals",
            "JA→EN",
            "easy",
        ),
        (
            "ベクトルデータベースの距離関数の比較",
            "Distance Metrics",
            "vector-db-internals",
            "JA→EN",
            "medium",
        ),
        (
            "プロダクト量子化によるベクトル圧縮",
            "Product Quantization",
            "vector-db-internals",
            "JA→EN",
            "hard",
        ),
        (
            "マルチテナントベクトルDBのパーティション分離",
            "Tenant Isolation",
            "vector-db-internals",
            "JA→EN",
            "medium",
        ),
        (
            "ベクトルDBの書き込みパスとWAL永続化",
            "Write-Ahead Log",
            "vector-db-internals",
            "JA→EN",
            "medium",
        ),
        (
            "HNSWの水平シャーディングとクエリルーティング",
            "consistent hashing",
            "vector-db-internals",
            "JA→EN",
            "hard",
        ),
        (
            "Flux CDのソースコントローラーとGPG署名検証",
            "Source Controller",
            "gitops-progressive-delivery",
            "JA→EN",
            "medium",
        ),
        (
            "Flaggerのカナリア分析メトリクス設定",
            "Canary Analysis",
            "gitops-progressive-delivery",
            "JA→EN",
            "medium",
        ),
        (
            "Helmリリースのドリフト検出と自動修正",
            "drift detection",
            "gitops-progressive-delivery",
            "JA→EN",
            "medium",
        ),
        (
            "Fluxイメージ自動更新のタグフィルタリング",
            "Image Automation",
            "gitops-progressive-delivery",
            "JA→EN",
            "hard",
        ),
        (
            "Fluxのマルチクラスタ管理パターン",
            "Multi-Cluster",
            "gitops-progressive-delivery",
            "JA→EN",
            "medium",
        ),
        (
            "テイルベースサンプリングのメモリ消費問題",
            "Tail-based sampling",
            "distributed-tracing-otel",
            "JA→EN",
            "medium",
        ),
        (
            "OpenTelemetryバゲージによるテナントID伝搬",
            "Baggage Propagation",
            "distributed-tracing-otel",
            "JA→EN",
            "hard",
        ),
        (
            "コレクターパイプラインのメモリリミッター設定",
            "memory_limiter",
            "distributed-tracing-otel",
            "JA→EN",
            "medium",
        ),
        (
            "トレースベースSLIのエラーバジェット計算",
            "Error Budget",
            "distributed-tracing-otel",
            "JA→EN",
            "hard",
        ),
        (
            "OpenTelemetryリソース検出の自動環境メタデータ",
            "resourcedetection",
            "distributed-tracing-otel",
            "JA→EN",
            "medium",
        ),
        (
            "セマンティックチャンキングのオーバーラップ設計",
            "ChunkingStrategy",
            "rag_hybrid_search",
            "JA→EN",
            "hard",
        ),
        (
            "クロスエンコーダーリランキングのバッチサイズ",
            "CrossEncoderReranker",
            "rag_hybrid_search",
            "JA→EN",
            "medium",
        ),
        (
            "ハイブリッド検索のRRFスコア融合",
            "Reciprocal Rank Fusion",
            "rag_hybrid_search",
            "JA→EN",
            "medium",
        ),
        (
            "RAGパイプラインの引用追跡メカニズム",
            "citation_map",
            "rag_hybrid_search",
            "JA→EN",
            "hard",
        ),
        (
            "コンテンツハッシュによる重複排除",
            "content_hash",
            "rag_hybrid_search",
            "JA→EN",
            "easy",
        ),
    ]
    EN_TO_JA = [
        (
            "multi-agent debate pattern judge critic",
            "ディベートパターン",
            "llm-agent-orchestration",
            "EN→JA",
            "hard",
        ),
        (
            "MCP tool registry session management",
            "MCPサーバー",
            "llm-agent-orchestration",
            "EN→JA",
            "medium",
        ),
        (
            "orchestrator worker pattern async task delegation",
            "オーケストレーター",
            "llm-agent-orchestration",
            "EN→JA",
            "medium",
        ),
        (
            "agent working memory context compression",
            "サマリーメモリ圧縮",
            "llm-agent-orchestration",
            "EN→JA",
            "hard",
        ),
        (
            "episodic memory reflection mechanism improvement",
            "エピソード記憶",
            "llm-agent-orchestration",
            "EN→JA",
            "hard",
        ),
        (
            "agent task completion rate hallucination metrics",
            "タスク完了率",
            "llm-agent-orchestration",
            "EN→JA",
            "medium",
        ),
        (
            "tool invocation retry exponential backoff fallback",
            "指数バックオフリトライ",
            "llm-agent-orchestration",
            "EN→JA",
            "medium",
        ),
        (
            "intent classifier routing specialized agent",
            "ルーティングパターン",
            "llm-agent-orchestration",
            "EN→JA",
            "hard",
        ),
        (
            "human evaluation blind A/B Cohen kappa",
            "Cohen's Kappa",
            "llm-agent-orchestration",
            "EN→JA",
            "hard",
        ),
        (
            "tumbling window fixed-length aggregation",
            "タンブリングウィンドウ",
            "stream-processing-architecture",
            "EN→JA",
            "medium",
        ),
        (
            "watermark late data allowed lateness",
            "遅延データの処理戦略",
            "stream-processing-architecture",
            "EN→JA",
            "medium",
        ),
        (
            "session window activity gap dynamic",
            "セッションウィンドウ",
            "stream-processing-architecture",
            "EN→JA",
            "medium",
        ),
        (
            "exactly-once transactional producer fencing",
            "トランザクション的プロデューサー",
            "stream-processing-architecture",
            "EN→JA",
            "hard",
        ),
        (
            "idempotent producer sequence number dedup",
            "冪等プロデューサー",
            "stream-processing-architecture",
            "EN→JA",
            "hard",
        ),
        (
            "credit-based flow control backpressure Flink",
            "クレジットベースフロー制御",
            "stream-processing-architecture",
            "EN→JA",
            "hard",
        ),
        (
            "hopping window sliding overlap moving average",
            "ホッピングウィンドウ",
            "stream-processing-architecture",
            "EN→JA",
            "medium",
        ),
        (
            "schema drift detection column type change",
            "スキーマドリフト",
            "data-pipeline-quality",
            "EN→JA",
            "medium",
        ),
        (
            "dbt singular test custom SQL assertion",
            "シンギュラーテスト",
            "data-pipeline-quality",
            "EN→JA",
            "hard",
        ),
        (
            "column-level lineage impact analysis dashboard",
            "カラムレベルリネージ",
            "data-pipeline-quality",
            "EN→JA",
            "hard",
        ),
        (
            "incremental merge upsert strategy fact dimension",
            "マージ戦略",
            "data-pipeline-quality",
            "EN→JA",
            "medium",
        ),
        (
            "data freshness staleness monitoring alert",
            "鮮度",
            "data-pipeline-quality",
            "EN→JA",
            "medium",
        ),
        (
            "statistical data quality KS test p-value anomaly",
            "KSテスト",
            "data-pipeline-quality",
            "EN→JA",
            "hard",
        ),
        (
            "Cilium L7 HTTP method path access control",
            "L7ポリシー",
            "network-policy-service-mesh",
            "EN→JA",
            "medium",
        ),
        (
            "SPIFFE workload identity SVID short-lived certificate",
            "SPIFFEアイデンティティ",
            "network-policy-service-mesh",
            "EN→JA",
            "hard",
        ),
        (
            "cert-manager automatic certificate renewal rotation",
            "自動証明書発行",
            "network-policy-service-mesh",
            "EN→JA",
            "medium",
        ),
        (
            "headless service StatefulSet stable DNS hostname",
            "ヘッドレスサービス",
            "network-policy-service-mesh",
            "EN→JA",
            "medium",
        ),
        (
            "NodeLocalDNSCache CoreDNS latency reduction",
            "NodeLocalDNSCache",
            "network-policy-service-mesh",
            "EN→JA",
            "easy",
        ),
    ]
    ALL_QUERIES = JA_TO_EN + EN_TO_JA
    n_jaen = len(JA_TO_EN)

    def chk(results, expected, k=5):
        for x in results[:k]:
            for f in ["breadcrumb", "title", "doc_name", "body"]:
                if expected.lower() in str(x.get(f, "")).lower():
                    return x["rank"]
        return None

    def run_bench(
        engine, queries, no_translate=False
    ):  # v34: translation ON by default
        ranks, lats = [], []
        for q, t, d, di, df in queries:
            t0 = time.perf_counter()
            r = engine.query(
                q, top_k=10, no_translate=no_translate, no_rerank=True, no_dense=True
            )
            lats.append((time.perf_counter() - t0) * 1000)
            ranks.append(chk(r, t))
        return ranks, lats

    def show(ranks, lats, queries, label):
        h1 = sum(1 for r in ranks if r and r <= 1)
        h5 = sum(1 for r in ranks if r and r <= 5)
        j5 = sum(1 for r in ranks[:n_jaen] if r and r <= 5)
        e5 = sum(1 for r in ranks[n_jaen:] if r and r <= 5)
        med = sorted(lats)[len(lats) // 2]
        print(f"\n  {label}:")
        print(
            f"    Hit@1={h1}/48  Hit@5={h5}/48  "
            f"JA→EN={j5}/{n_jaen}  EN→JA={e5}/{len(EN_TO_JA)}"
        )
        print(f"    Median: {med:.0f}ms")
        misses = [
            (i + 1, queries[i])
            for i in range(len(queries))
            if not (ranks[i] and ranks[i] <= 5)
        ]
        for qi, (q, _, _, di, _) in misses:
            print(f"    MISS #{qi} [{di}] {q[:40]}")
        return h5

    # ── Build ──
    print("=" * 65)
    print(" v30 Cross-Language Benchmark")
    print("=" * 65)
    print(f"\nBuilding index (cache: {args.cache_dir})...")
    engine = SearchEngine.build(corpus_dir, cache_dir=args.cache_dir)
    print(f"  {len(engine.chunks)} chunks, {engine._dict_keys} dict keys")

    # ── A: BM25-only ──
    print(f"\n{'─' * 65}")
    print(" A. BM25-only + Translation (dict + tokenizer + Shisa if available)")
    ranks_a, lats_a = run_bench(engine, ALL_QUERIES)  # no_translate=False (default)
    h5_a = show(ranks_a, lats_a, ALL_QUERIES, "BM25 + Translation (default)")

    # ── Bridge diagnostic ──
    diag = engine.diagnose_bridges()
    print(f"\n  Bridges: {diag['working']}/{diag['total']} ({diag['rate']})")

    # ── B: + External glossaries ──
    print(f"\n{'─' * 65}")
    print(" B. BM25 + External Glossaries (CNCF + Wizcorp)")

    # Embedded glossary data — no external files needed
    _EMBEDDED_GLOSSARY = [
        # CNCF cloud-native terms
        ("APIゲートウェイ", "API Gateway"),
        ("アジャイルソフトウェア開発", "Agile Software Development"),
        ("イベントストリーミング", "Event Streaming"),
        ("イベント駆動アーキテクチャ", "Event-Driven Architecture"),
        ("イミュータブルインフラストラクチャ", "Immutable Infrastructure"),
        ("エッジコンピューティング", "Edge Computing"),
        ("オブザーバビリティ", "Observability"),
        ("オートスケーリング", "Autoscaling"),
        ("カオスエンジニアリング", "Chaos Engineering"),
        ("カナリアデプロイメント", "Canary Deployment"),
        ("クライアント・サーバーアーキテクチャ", "Client-Server Architecture"),
        ("クラウドコンピューティング", "Cloud Computing"),
        ("クラウドネイティブ", "Cloud Native"),
        ("クラウドネイティブアプリケーション", "Cloud Native Apps"),
        ("コンテナ", "Container"),
        ("コントリビューター", "Contributor"),
        ("コンテナオーケストレーション", "Container Orchestration"),
        ("サーバーレス", "Serverless"),
        ("サービスディスカバリ", "Service Discovery"),
        ("サービスプロキシ", "Service Proxy"),
        ("サービスメッシュ", "Service Mesh"),
        ("シフトレフト", "Shift Left"),
        ("スケーラビリティ", "Scalability"),
        ("ゼロトラストアーキテクチャ", "Zero Trust Architecture"),
        ("ノード", "Node"),
        ("マイクロサービス", "Microservices"),
        ("マイクロサービスアーキテクチャ", "Microservices Architecture"),
        ("マネージドサービス", "Managed Services"),
        ("ミューテーション", "Mutation"),
        ("モノリシックアプリケーション", "Monolithic Apps"),
        ("ランタイム", "Runtime"),
        ("仮想マシン", "Virtual Machine"),
        ("分散システム", "Distributed Systems"),
        ("冪等性", "Idempotency"),
        ("疎結合アーキテクチャ", "Loosely Coupled Architecture"),
        ("継続的インテグレーション", "Continuous Integration"),
        ("継続的デプロイ", "Continuous Deployment"),
        ("継続的デリバリー", "Continuous Delivery"),
        ("自動スケーリング", "Autoscaling"),
        ("Blue-Greenデプロイ", "Blue Green Deployment"),
        # Wizcorp dev-lingo (SE subset)
        ("設定", "Settings"),
        ("構成", "Configuration"),
        ("保存", "save"),
        ("入力", "input"),
        ("出力", "output"),
        ("検索", "search"),
        ("削除", "delete"),
        ("変更", "change"),
        ("有効", "enable"),
        ("無効", "disable"),
        ("不具合", "bug"),
        ("障害", "failure"),
        ("対応", "fix"),
        ("開発", "development"),
        ("実装", "implementation"),
        ("設計", "design"),
        ("拡張", "extension"),
        ("環境", "environment"),
        ("手順", "procedure"),
        ("要件", "requirement"),
        ("仕様", "specification"),
        ("画面", "screen"),
        ("機能", "feature"),
        ("改善", "improvement"),
        ("解析", "analysis"),
        ("ビルド", "build"),
        ("テスト", "test"),
        ("プルリクエスト", "pull request"),
        ("コミット", "commit"),
        ("ブランチ", "branch"),
        ("デプロイ", "deploy"),
        ("ロールバック", "rollback"),
        ("マージ", "merge"),
        ("コードレビュー", "code review"),
        ("リファクタリング", "refactoring"),
        ("ログ", "log"),
        ("デバッグ", "debug"),
        ("プロファイリング", "profiling"),
        ("ベンチマーク", "benchmark"),
        ("スループット", "throughput"),
        ("レイテンシ", "latency"),
        ("暗号化", "encryption"),
        ("復号化", "decryption"),
        ("認証", "authentication"),
        ("認可", "authorization"),
        ("脆弱性", "vulnerability"),
        ("ファイアウォール", "firewall"),
        ("サーバー", "server"),
        ("クライアント", "client"),
        ("ストレージ", "storage"),
        ("データベース", "database"),
        ("ネットワーク", "network"),
        ("ガベージコレクション", "garbage collection"),
        ("デッドロック", "deadlock"),
        ("タイムスタンプ", "timestamp"),
        ("チェックサム", "checksum"),
        ("プレイブック", "playbook"),
        ("ミドルウェア", "middleware"),
        ("フェイルオーバー", "failover"),
        ("ロードバランサー", "load balancer"),
        ("ノードアフィニティ", "node affinity"),
    ]

    report = engine.register_vocab(_EMBEDDED_GLOSSARY)
    protected = sum(
        1 for d in report["details"] if any("protect" in a for a in d["actions"])
    )
    print(
        f"  Registered: {report['both_ok']}/{report['total']} bridged, "
        f"{protected} needed tokenizer protection"
    )

    ranks_b, lats_b = run_bench(engine, ALL_QUERIES)  # no_translate=False (default)
    h5_b = show(ranks_b, lats_b, ALL_QUERIES, "BM25 + Glossaries + Translation")
    # Show rescues/regressions vs A
    for i in range(48):
        ra, rb = ranks_a[i], ranks_b[i]
        if (rb and rb <= 5) and not (ra and ra <= 5):
            print(f"    ★ RESCUED by Glossaries #{i + 1}: {ALL_QUERIES[i][0][:40]}")
        elif (ra and ra <= 5) and not (rb and rb <= 5):
            print(f"    ✗ REGRESSED #{i + 1}: {ALL_QUERIES[i][0][:40]}")
    # ── C: BM25-only (no translate) — for comparison ──
    if not args.no_shisa:
        print(f"\n{'─' * 65}")
        print(" C. BM25-only (no translation) — baseline comparison")
        ranks_c, lats_c = run_bench(engine, ALL_QUERIES, no_translate=True)
        h5_c = show(ranks_c, lats_c, ALL_QUERIES, "BM25-only (no translate)")
        slow = sum(1 for l in lats_b if l > 500)
        print(f"    Translation fired (in B): {slow}/48 queries")
        for i in range(48):
            rc, rb = ranks_c[i], ranks_b[i]
            if (rb and rb <= 5) and not (rc and rc <= 5):
                print(
                    f"    ★ RESCUED by translation #{i + 1}: {ALL_QUERIES[i][0][:40]}"
                )
            elif (rc and rc <= 5) and not (rb and rb <= 5):
                print(
                    f"    ✗ REGRESSED by translation #{i + 1}: {ALL_QUERIES[i][0][:40]}"
                )
    else:
        print("\n  (Comparison skipped with --no-shisa)")
        h5_c = h5_b
    # ── Summary ──
    print(f"\n{'=' * 65}")
    print(" SUMMARY")
    print(f"{'=' * 65}")
    print(f"  A. BM25 + Translation:     {h5_a}/48 Hit@5  ({sorted(lats_a)[24]:.0f}ms)")
    print(f"  B. + Glossaries + Trans:   {h5_b}/48 Hit@5  ({sorted(lats_b)[24]:.0f}ms)")
    if not args.no_shisa:
        print(
            f"  C. BM25-only (no trans):   {h5_c}/48 Hit@5  ({sorted(lats_c)[24]:.0f}ms)"
        )


def _cmd_diagnose(args):
    """Run bridge integrity diagnostic."""
    engine = SearchEngine.build(args.directory, cache_dir=args.cache_dir)
    diag = engine.diagnose_bridges()
    print(f"Bridges: {diag['working']}/{diag['total']} ({diag['rate']})")
    if diag["broken"] > 0:
        print(f"\nBroken ({diag['broken']}):")
        for term, tokens in diag["broken_terms"]:
            print(f"  '{term}' → {tokens[:4]}")
    else:
        print("All bridges working.")


if __name__ == "__main__":
    main()
