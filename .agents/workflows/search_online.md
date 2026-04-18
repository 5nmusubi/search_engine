---
description: Research an open-ended question using web search tools (Exa, Firecrawl, BrightData) and produce a grounded answer with citations
---

---
description: Research an open-ended question using web search tools (Exa, Firecrawl, BrightData) and produce a grounded answer with citations
---

## Goal

Given an **open-ended question** — one where the answer is not about a specific library's syntax — produce a grounded answer with citations, evidence links, and explicit assumptions.

This workflow is for questions like:
- "What's the best approach to implement rate limiting?"
- "How do companies handle database migrations at scale?"
- "What happened with the recent OpenAI API changes?"
- "Compare approaches X vs Y for solving Z"

For questions about **specific library syntax or API usage**, use `/syntax_explore` instead.

---

## Step 1: Plan Your Search

Before calling any tool, decide what you need:

- What is the core question?
- What kind of sources would be authoritative? (official docs, blog posts, research papers, news)
- Is this time-sensitive? (breaking news vs established patterns)
- How many sources do you need? (single fact = 1 search, comparison = 3-5 searches)

---

## Step 2: Initial Discovery (Exa)

Use Exa to get high-signal sources fast.

**Pick the right Exa tool:**
- `web_search_exa` — general discovery, canonical docs pages, credible secondary sources, release notes
- `get_code_context_exa` — when you need code patterns and real implementation examples
- `company_research_exa` — when the question is about a company, product, or service

**Extract from results:**
- Authoritative URLs (official sites, maintainer blogs, specs)
- Key terminology, names, version numbers
- Conflicting claims that need deeper verification

**Stop here if:** you have the authoritative source URL(s) and enough context for a confident answer. Otherwise continue.

---

## Step 3: Deepen with Page Extraction (Firecrawl)

Use Firecrawl when Exa snippets are insufficient and you need precise details from a specific page.

**Choose by situation:**
- **Known exact URL** → `firecrawl_scrape` with JSON format for structured data, markdown for full content
- **Large site, unknown page** → `firecrawl_map` with `search` param to locate the right page, then `firecrawl_scrape`
- **Need structured fields** (params, options, pricing) → `firecrawl_extract` with JSON schema
- **Broad web discovery** → `firecrawl_search` across multiple sites

**If scrape returns empty/minimal content:**
1. Add `waitFor: 5000` for JavaScript-heavy pages
2. Use `firecrawl_map` with `search` to find the real content page
3. Fall back to BrightData (Step 4)

**Stop here if:** you have the exact details you need with citable sources. Otherwise continue.

---

## Step 4: Scraping Fallback (BrightData)

Use **only** when Firecrawl fails due to bot detection, CAPTCHA, or heavy SPA rendering.

- `search_engine` — confirm which pages have the information
- `scrape_as_markdown` — primary scraping tool
- `scrape_as_html` — when page structure matters
- For interactive content (tabs, accordions, login walls): `scraping_browser_navigate` → `scraping_browser_snapshot` → `scraping_browser_click_ref`

---

## Step 5: Cross-Validate if Needed

For claims that appear in only one source, or for controversial/fast-changing topics:

- Run a second Exa search with different query terms
- Check GitHub (`search_code`, `search_repositories`) for real-world usage confirming the claim
- If the question involves a library, optionally use Context7 (`resolve-library-id` → `query-docs`) to check official docs

---

## Step 6: Assemble the Response

Structure every response as:

1. **Answer** — direct, minimal, lead with the conclusion
2. **Evidence** — each claim paired with its source URL
3. **Example** — minimal working snippet if code-related
4. **Notes** — version constraints, edge cases, caveats, conflicting sources
5. **Next steps** — optional: what to test, pitfalls to watch

**Quality checks before responding:**
- Every factual claim has at least one authoritative source
- No uncited claims for unstable facts (APIs, defaults, versions)
- If something cannot be verified, say so explicitly and label the assumption
- Prefer "the docs state..." over "it is known that..."