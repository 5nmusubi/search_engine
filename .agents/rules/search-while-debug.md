---
trigger: model_decision
description: debug, fix error, traceback, exception, why is this failing, troubleshoot
---

## Purpose

When facing a bug or runtime error, always run the `/search_online` workflow **before modifying any code** to investigate root causes, known fixes, and related issues.

> "Investigate first, then fix" — never guess and patch.

---

## Required Steps (When Debugging)

### Step 0: Research First (Before Touching Code)

After reviewing an error message, stack trace, or symptom, run `/search_online` **before touching the code**.

How to build a search query:
- Core of the error message (e.g., `ModuleNotFoundError: No module named 'X'`)
- Library name + version + error keyword (e.g., `pydantic v2 model_validator mode=before`)
- Concrete description of the symptom (e.g., `langgraph state not updating after node return`)

### Step 1: Find Known Solutions

From `/search_online` results, check:

- **Official Issues / Changelog** — is the bug known? already fixed?
- **Stack Overflow / GitHub Discussions** — solutions for the same error
- **Version-specific behavior** — did this break after an upgrade or downgrade?

### Step 2: Form a Hypothesis Before Fixing

After researching, write out your hypothesis before making any change:

```
Root cause:    [what the investigation revealed]
Evidence:      [referenced URL or issue]
Fix approach:  [minimum necessary change]
```

### Step 3: Write a Failing Test First (per `testing-ladder`)

Per the TDD Mandate in `principle.md`:
1. Write a **failing test** that reproduces the bug
2. Confirm the test fails for the right reason
3. Apply the minimum fix to make the test pass

---

## Constraints

- Modifying code directly without investigation is **prohibited**.
- Applying a fix based solely on guessing ("it's probably X") is **prohibited**.
- If the search yields no conclusive answer, state that explicitly before making a minimal experimental change.
- Use alongside the `testing-ladder.md` principle: "reproduce at the lowest possible rung first."
