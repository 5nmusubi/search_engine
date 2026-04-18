---
trigger: model_decision
---

# Debugging Memory

When debugging, troubleshooting, investigating errors, or fixing bugs:

## Before debugging — RECALL via TOC

1. Check the **Memory TOC** in the conscience rule for topics under
   `debugging-findings` matching this subsystem.
2. Use **Read** on `.memory/debugging-findings/_index.md` — the Quick
   Reference may already have the root cause and fix. Stop if it does.
3. Use **Read** on only the matching topic file (e.g., `docker.md`).
4. Fallback: use **Grep** across `.memory/` if the TOC has no match.

## After resolving — SAVE with native tools

1. Use **Edit** to append a formatted entry to the end of the topic file:
   ```markdown
   ### <Root cause title> — YYYY-MM-DD

   **Context:** <How discovered>
   **Finding:** <Root cause + fix, 2-5 sentences>
   **Tags:** <tech, subsystem, error-type>
   ```
2. If the topic file doesn't exist, use **Write** to create it with
   heading `# <Topic Title>\n\n`, then append the entry.
3. Use **Edit** to update the topic's row in
   `.memory/debugging-findings/_index.md` (entry count + latest date).
4. Use **Edit** to update the Memory TOC in the conscience rule.

## Save: root causes, misleading errors, env-specific issues, race conditions, silent failures
## Skip: typos, WIP bugs, issues already in docs
