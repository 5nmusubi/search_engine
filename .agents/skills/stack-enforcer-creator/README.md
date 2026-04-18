# stack-enforcer-creator

Creates self-contained stack-enforcer skills from existing projects.
Point it at a codebase with Makefiles, CI workflows, git hooks,
linters, Docker configs, or any dev tooling — it reverse-engineers
the stack and produces a portable skill that can scaffold, explain,
self-repair, and generate compliance rules.

Like `rag-skill-forge` creates skills with built-in RAG retrieval,
this creator produces skills with built-in stack knowledge.

## Version

**v1.0.0** — March 2026

## Quick Start

```bash
# Create an enforcer skill from a project:
python scripts/create_enforcer.py \
  --name gitops-enforcer \
  --source ./my-project \
  --output .agents/skills/

# Analyze only specific files:
python scripts/create_enforcer.py \
  --name gitops-enforcer \
  --source ./my-project \
  --source-paths Makefile .github/ lefthook.yml
```

The output is a complete, self-contained skill at
`.agents/skills/gitops-enforcer/` with:

- **SKILL.md** — 4-mode workflow (scaffold, context, self-repair, rules)
- **references/** — stack anatomy + per-category deep references
- **resources/templates/** — templatized config files ready to reuse
- **scripts/** — validate_stack.py, generate_rules.py, diagnose_error.py
- **evals/** — trigger test prompts
- **AGENTS_MD_SNIPPET.md** — paste into your AGENTS.md for trigger boost

## What the Created Skill Can Do

The created enforcer skill operates in four modes:

**Mode A: Scaffold** — Creates, edits, or deletes stack config files.
Uses templates from resources/ and conventions from references/.

**Mode B: Context** — Answers questions about the stack. Explains
cross-references (CI calls Makefile, hooks run linters, etc.).

**Mode C: Self-Repair** — When a stack change breaks something, the
enforcer diagnoses the error, identifies the root cause, and fixes
it. Never applies the same fix twice.

**Mode D: Rules** — Generates `.agents/rules/` files that enforce
stack conventions even when the enforcer isn't active. Supports all
four activation modes (Always On, Glob Pattern, Model Decision,
Manual), keeps each rule under 12,000 chars.

## What It Recognizes

The reverse-engineer analyzes 100+ config file types across 15
categories: build (Make, Just, Task, Bazel, CMake), CI (GitHub
Actions, GitLab CI, CircleCI, Jenkins), git hooks (lefthook, husky,
pre-commit, commitlint), linting (golangci-lint, ESLint, Prettier,
Biome), testing (Jest, Vitest, Playwright, pytest), packages (npm,
Cargo, go.mod, pip, uv, Nix, mise), containers (Docker, Compose),
Kubernetes (Kustomize, Helm), and more.

## Contents

- SKILL.md — 6-phase creation workflow
- scripts/create_enforcer.py — main orchestrator
- scripts/reverse_engineer.py — project analysis engine
- references/ — creator guidance (architecture, analysis, rules, customization)
- resources/skill-scripts/ — scripts copied into created skills
- evals/ — trigger test prompts for the creator itself

## Installation

Copy to your agent's skill path:

| Platform | Path |
|----------|------|
| Antigravity | `.agents/skills/stack-enforcer-creator/` |
| Claude Code | `.claude/skills/stack-enforcer-creator/` |
| Gemini CLI | `.gemini/skills/stack-enforcer-creator/` |

## Dependencies

Four scripts (create_enforcer, reverse_engineer, validate_stack,
diagnose_error) use Python 3.11+ stdlib only — no pip installs.

The `search_refs.py` script (inherited by created skills) uses PEP 723
inline metadata with dependencies including `rank-bm25`, `nltk`,
`sentence-transformers`, `torch`, `fugashi`, and `jamdict`. Running via
`uv run search_refs.py` auto-installs everything on first execution.
This is the full bilingual EN↔JA search engine (mdsearch v34) with
BM25 + translation support — not a stripped-down reimplementation.
