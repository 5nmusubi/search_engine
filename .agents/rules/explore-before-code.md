---
trigger: model_decision
description: write code, implement, add function, create class, new feature
---

## Purpose

Before writing code that uses a new library, API, or pattern, always run the `/explore_syntax` workflow to confirm correct syntax, version-specific APIs, and recommended patterns.

> "Verify first, then write" — never code from memory alone.

---

## Required Steps (Before Writing Code)

### Step 0: Syntax Check First (Before Any Code)

Run `/explore_syntax` **before writing any code** if any of the following apply:

| Situation | Example |
|---|---|
| Using a library for the first time | `langchain-google-genai`, `pydantic v2` |
| API changed after a version upgrade | Pydantic v1 → v2, LangGraph 0.1 → 0.2 |
| Complex patterns | StateGraph checkpoint, human-in-the-loop |
| Feature likely absent from training data | Latest LangChain LCEL, Gemini API |

### Step 1: Identify the Library and Target API

Before running `/explore_syntax`, clarify:

- **Library name and version** (e.g., `langgraph==0.2.x`)
- **Specific API / function name** (e.g., `add_conditional_edges`)
- **Version constraints** (e.g., "Python 3.11+", "LangGraph 0.2+")

### Step 2: Write Code Using Verified Syntax

Extract the following from `/explore_syntax` results before writing any code:

```
Verified syntax: [function signature / parameter names]
Version:         [applicable version]
Source:          [docs URL or GitHub link]
Notes:           [version differences, deprecations]
```

### Step 3: Implement Following TDD

Per the TDD Mandate in `principle.md`:
1. Write a **failing test** based on the verified syntax first
2. Confirm the test fails
3. Write the minimum code to make it pass

---

## When You May Skip This Rule

`/explore_syntax` may be skipped only when:

- **Config files or pure type definitions** (e.g., `pyproject.toml`, `Dockerfile`, plain type stubs)
- **Already-verified syntax** — confirmed in the same conversation moments earlier
- **Standard library basics** (e.g., `os.path.join`)

---

## Constraints

- Starting an implementation without knowing the API signature is **prohibited**.
- Coding purely from memory ("I think it was like this") is **prohibited**.
- If code written without verification fails, run `/explore_syntax` first, then fix.
- This rule is independent of `require-grounded-web-research.md` (general research). Apply this rule specifically for library syntax verification.
