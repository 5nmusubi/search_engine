---
trigger: model_decision
description: memory pruning, memory compaction, indexes rebuild, refactor memory
---

# Maintenance

To prune old memory:
`python .agents/skills/memory-guardian/scripts/memory_manager.py prune <category>`
To refactor:
`python .agents/skills/memory-guardian/scripts/memory_manager.py refactor`
