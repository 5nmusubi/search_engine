---
name: memory-guardian
description: >-
  Setup, maintain, and refactor the .memory/ persistent memory system
  and its .agents/rules/ files. Use when initializing memory for the
  first time, when the user says "setup memory," "refactor memory,"
  "clean up memory," "prune memory," "memory guardian," or when
  auto-pruning hasn't kept .memory/ under control. Also use to
  generate or improve learned-rules from past mistakes.
---

# Memory Guardian

Single skill for the entire memory lifecycle. Creates `.memory/`
directory, generates all `.agents/rules/memory-*.md` rules, handles
explicit maintenance, structural refactoring, and learned-rule
generation from mistakes.

All commands auto-create `.memory/` and rules if they don't exist.
No manual setup needed — just start using any command.

## Commands

```bash
S=.agents/skills/memory-guardian/scripts/memory_manager.py

# First-time setup (or force-regenerate rules)
python $S setup
python $S setup-rules

# Save a finding
python $S append <category> <topic> "<title>" "<content>" --tags "t1,t2"

# Search
python $S search "<query>"

# Learn from a mistake → generates a Model Decision rule
python $S learn "<domain>" "<mistake>" "<correct>" --triggers "verb,noun,cmd"

# Sync all learned-* rules from .memory/mistakes/
python $S generate-rules

# Session bridge
python $S update-context "<summary>"

# Health check
python $S stats

# Force-prune
python $S prune <category> [<topic>]

# Structural refactor (.memory/ + learned-* rules)
python $S refactor --dry-run
python $S refactor

# Rebuild all _index.md routing tables
python $S rebuild-indexes
```

## What `setup` creates

- `.memory/` with category subdirectories, indexes, active-context
- `.agents/rules/memory-conscience.md` (Always-On)
- `.agents/rules/memory-debugging.md` (Model Decision)
- `.agents/rules/memory-conventions.md` (Model Decision)
- `.agents/rules/memory-api-quirks.md` (Model Decision)
- `.agents/rules/memory-architecture.md` (Model Decision)
- `.agents/rules/memory-maintenance.md` (Model Decision)
- `.agents/rules/learned-*.md` (Model Decision, per mistake domain)

## When to use

- First-time setup
- User asks to refactor/reorganize/clean/prune memory
- `stats` shows ⚠ warnings auto-compact hasn't resolved
- Generate or improve learned-rules from mistakes
- Rules are stale, missing, or not triggering

## When NOT to use

- Routine save/recall (handled by the rules this skill creates)
- Simple search (run the script directly per the conscience rule)

## Constraints

- NEVER delete entries without `--dry-run` first
- NEVER make a rule exceed 12,000 characters
- ALWAYS rebuild indexes after structural changes
