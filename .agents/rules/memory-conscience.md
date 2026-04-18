---
trigger: always_on
---

# Memory Protocol

You have persistent memory at `.memory/`. This TOC shows what's stored.
Rules govern when to save and recall. Use @memory-guardian for setup,
refactoring, or deep maintenance.

## Memory TOC (auto-updated)

| Category | Topics (entries) | Total |
|----------|-----------------|-------|
| `debugging-findings` | corpus-coverage-gap(2) | 2 |
| `project-conventions` | _(empty)_ | 0 |
| `api-quirks` | _(empty)_ | 0 |
| `architecture-decisions` | _(empty)_ | 0 |
| `mistakes` | corpus-indexing(1), qwen-translation-hallucination(1), search-optimization(3), yaml-formatting(1) | 6 |

_Total: 8 entries_


## How to RECALL (selective reading, NOT search)

1. Check the TOC above — find the category and topic matching your task.
2. Read `.memory/<category>/_index.md` — the Quick Reference section
   may answer your question immediately. Stop if it does.
3. Follow the Topics table to read ONLY the matching topic file.
4. **FALLBACK ONLY** — if you cannot determine the right category or
   topic from the TOC, then use search:
   ```bash
   python .agents/skills/memory-guardian/scripts/memory_manager.py search "<query>"
   ```

**Never load all memory files. Never search when the TOC shows the path.**

## How to SAVE (automatic, never ask)

After discovering a finding, run the append or learn command. The script
automatically updates all `_index.md` files AND this TOC.

```bash
python .agents/skills/memory-guardian/scripts/memory_manager.py \
  append <category> <topic> "<title>" "<content>" --tags "t1,t2"
```

Save when you:
- Discover a bug root cause or non-obvious fix
- Learn undocumented or surprising API/SDK behavior
- Observe or establish a project convention
- Make or encounter an architecture decision
- Receive a user correction
- Make a mistake:
  ```bash
  python .agents/skills/memory-guardian/scripts/memory_manager.py \
    learn "<domain>" "<mistake>" "<correct>" --triggers "verb phrases"
  ```

## --triggers for Learned Rules

Include CLI commands, filenames, action verbs, error keywords.
5–15 phrases, comma-separated, developer vocabulary.

**Bad:** `--triggers "database stuff"`
**Good:** `--triggers "prisma migrate, prisma db push, schema.prisma, drop column"`

## Categories

`debugging-findings`, `project-conventions`, `api-quirks`,
`architecture-decisions`, `mistakes`
