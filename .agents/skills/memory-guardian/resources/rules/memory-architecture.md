---
trigger: model_decision
---

# Architecture Decisions Memory

When making structural choices, evaluating trade-offs, or selecting tools:

## Before deciding — RECALL via TOC

1. Check the **Memory TOC** in the conscience rule for topics under
   `architecture-decisions` matching this domain.
2. Use **Read** on `.memory/architecture-decisions/_index.md` — the
   Quick Reference may already have prior rationale. Stop if it does.
3. Use **Read** on only the matching topic file if needed.
4. Fallback: use **Grep** across `.memory/` if the TOC has no match.

## After deciding — SAVE with native tools

1. Use **Edit** to append a formatted entry to the end of the topic file.
2. If the topic file doesn't exist, use **Write** to create it first.
3. Use **Edit** to update `.memory/architecture-decisions/_index.md`.
4. Use **Edit** to update the Memory TOC in the conscience rule.

## Save: tech selection rationale, data model decisions, service boundaries, trade-offs
## Skip: implementation details for code comments, existing ADR docs
