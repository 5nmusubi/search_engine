---
trigger: model_decision
---

# Memory Maintenance

When the Memory TOC in the conscience rule shows high entry counts,
when memory feels stale, or after creating/deleting memory files:

## TOC-driven pruning (agent-native)

Check the **Memory TOC**. If any topic shows 10+ entries, prune it:

1. Use **Read** to open the topic file.
2. Identify entries with duplicate titles — keep only the most recent.
3. Identify entries older than 30 days that are no longer relevant.
4. Use **Edit** to rewrite the file without the removed entries.
5. Use **Edit** to update the entry count in the category `_index.md`.
6. Use **Edit** to update the Memory TOC in the conscience rule.

## Rebuild all indexes (script — after bulk changes only)

After creating or deleting multiple files, or if indexes seem out of
sync with the TOC, run the rebuild script:

```bash
python .agents/skills/memory-guardian/scripts/rebuild_indexes.py rebuild-indexes
```

This is the ONE operation that uses a script because it must walk
the entire `.memory/` tree and regenerate all `_index.md` files
plus the conscience rule's TOC atomically.

## Update session context (agent-native)

Before ending a session, use **Write** to overwrite
`.memory/active-context.md` with the current focus and next steps.

## Deep refactoring or repair — use @memory-guardian
