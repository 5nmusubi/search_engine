---
trigger: model_decision
---

# API Quirks Memory

When working with external APIs, SDKs, or third-party services:

## Before integration — RECALL via TOC

1. Check the **Memory TOC** in the conscience rule for topics under
   `api-quirks` matching this service.
2. Use **Read** on `.memory/api-quirks/_index.md` — the Quick Reference
   may already have the gotcha and workaround. Stop if it does.
3. Use **Read** on only the matching topic file (e.g., `stripe.md`).
4. Fallback: use **Grep** across `.memory/` if the TOC has no match.

## After discovering — SAVE with native tools

1. Use **Edit** to append a formatted entry to the end of the topic file.
2. If the topic file doesn't exist, use **Write** to create it first.
3. Use **Edit** to update `.memory/api-quirks/_index.md`.
4. Use **Edit** to update the Memory TOC in the conscience rule.

## Save: undocumented behaviors, rate limits, auth edge cases, silent failures, version diffs
## Skip: standard documented usage, temporary outages
