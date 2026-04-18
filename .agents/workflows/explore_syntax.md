---
description: Find correct syntax and design patterns for writing code — checks official docs (Context7), real code samples (GitHub), then validates with web search (Exa)
---

## Goal

Given a question about a **specific library, framework, or API**, find the **correct syntax and recommended design patterns** so you can write accurate, idiomatic code.

This workflow is for questions like:
- "How do I use `useOptimistic` in React 19?"
- "What are the parameters for FastAPI's `Depends`?"
- "Show me the correct middleware pattern in Hono"
- "What changed in Prisma 6 for relations?"
- "What's the idiomatic way to handle errors in Rust with `thiserror`?"

For **open-ended research questions** not tied to a specific library, use `/web_research` instead.

---

## Step 1: Identify the Library

Before searching, extract from the user's question:

- **Library/framework name** (e.g. React, FastAPI, Prisma)
- **Specific API or feature** (e.g. `useOptimistic`, `Depends`, middleware)
- **Version constraint** if mentioned (e.g. "React 19", "Prisma 6", "since v2.1")

If the library is ambiguous, ask the user to clarify before proceeding.

---

## Step 2: Official Docs (Context7) — Primary Source

Context7 is your **first and primary tool** for syntax and pattern questions.

1. **Resolve the library ID:**
   Call `resolve-library-id` with the library name.
   Select the best match based on: exact name match, high source reputation, good snippet coverage, high benchmark score.

2. **Query the documentation:**
   Call `query-docs` with the resolved library ID and a focused query about the specific API/feature.

**What to extract:**
- Exact function signatures, parameter names and types
- Default values and required vs optional params
- Recommended patterns from the docs (how the maintainers intend you to use it)
- Version-specific behavior notes

**Limit:** Do not call either Context7 tool more than 3 times. Use the best result you have.

**Stop here if:** the docs give a clear, complete answer with code examples you can use directly. Otherwise continue to Step 3.

---

## Step 3: Real Code Samples (GitHub) — Patterns + Validation

Use GitHub to find how the API is actually used in production and to confirm the docs are accurate for the target version.

**Sequence:**
1. `search_code` — search for the exact function/class/method name across repositories. This reveals real usage patterns, common configurations, and idiomatic approaches.
2. `get_file_contents` — inspect 1-2 of the most relevant results for full context around the usage.
3. `search_repositories` — if you need the official repo (for source code, tests, or examples directory).
4. `get_latest_release` — if the question is version-specific, confirm which version introduced or changed the feature.

**What to extract:**
- Idiomatic patterns that extend what the docs show
- Edge cases visible in test files or production code
- Common argument combinations people actually pass
- Whether real usage matches the docs or reveals undocumented workarounds

**Stop here if:** your answer is consistent between official docs (Step 2) and real usage (Step 3). Otherwise continue.

---

## Step 4: Web Validation (Exa) — Fill Gaps + Resolve Conflicts

Use Exa **only** when Context7 + GitHub leave gaps, conflicts, or version ambiguity.

**Pick the right tool:**
- `web_search_exa` — find migration guides, release notes, or maintainer blog posts that clarify behavior
- `get_code_context_exa` — find additional code examples from tutorials and documentation sites

**Common reasons to reach this step:**
- Context7 docs are outdated or missing the specific feature
- GitHub shows a pattern that contradicts the docs (possible breaking change)
- The user asked about a very recent version and you need changelog or release notes
- You found the feature but need to confirm which version introduced it

**Optional Firecrawl escalation:**
If Exa points to a specific page that needs deep extraction, use `firecrawl_scrape` to get the full content. Use `firecrawl_map` with `search` first if the docs site is large.

---

## Step 5: Assemble the Response

Structure every response as:

1. **Answer** — the correct syntax and recommended pattern, directly
2. **Code example** — minimal, runnable snippet with correct imports
3. **Source** — where this was confirmed (docs URL, repo link)
4. **Version note** — which version(s) this applies to; flag if behavior differs across versions
5. **Gotchas** — common mistakes, edge cases, or breaking changes spotted in real code

**Quality checks before responding:**
- The code example matches the official docs signature
- If GitHub usage differs from docs, explain why (version difference, workaround, or docs error)
- Version is explicitly stated — never assume "latest" without checking
- If uncertain, say so: "The docs show X but real usage suggests Y — verify against version Z"