# rules-guardian

Creates, modifies, and ensures the order (秩序) of project rules in the .agents/rules/ directory. Use this skill to keep rules unified, consistent, and strictly non-redundant. It guarantees that new workflow adjustments do not conflict with existing boundaries (like GitOps or CICD workflows) while minimizing duplication.

## Skill Level

**Level 4 — Deterministic Scripts**

## Contents

- SKILL.md (instructions)
- resources/ (templates, static assets)
- examples/ (golden input→output pairs)
- scripts/ (validation, generation)
- evals/ (trigger test prompts)

## Testing

Run trigger tests to verify the description activates correctly:

```bash
python scripts/test_triggers.py . --prompts evals/trigger_prompts.json
```

Run structural validation:

```bash
python scripts/validate_skill.py .
```

## Installation

Copy this directory to your agent's skill path:

| Platform | Path |
|----------|------|
| Antigravity | `.agents/skills/rules-guardian/` |
| Claude Code | `.claude/skills/rules-guardian/` |
| Gemini CLI | `.gemini/skills/rules-guardian/` |
| Codex | `.agents/skills/rules-guardian/` |
