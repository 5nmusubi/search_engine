# Analysis Guide

How to review, enrich, and verify the output of the reverse-engineer
script. This reference is for Phase 3 of the creation process.

## What the Script Captures vs. What It Misses

The reverse-engineer script performs structural analysis — it parses
file formats, extracts named entities (targets, jobs, hooks), detects
patterns (caching, matrix strategy, parallelism), and maps cross-file
references (CI calling make targets, hooks running linters). This
gives you the skeleton of the stack.

What it cannot capture is intent, design decisions, and institutional
knowledge. It sees that `test: lint` creates a dependency chain, but
it doesn't know the team made this choice because a CI minutes budget
requires lint to fail fast before expensive test runs. It sees that
lefthook uses `parallel: true` for pre-commit, but it doesn't know
this was a deliberate performance optimization after hooks took 30
seconds serially.

The enrichment phase is where you fill this gap.

## Reviewing stack-anatomy.md

The stack anatomy is the most important generated file. Check three
things in order.

First, verify the directory map lists all relevant files. The script
only recognizes files in its taxonomy (100+ types). If the project
has custom config files (e.g., a `tooling.yaml` that drives a custom
build system), they will be missing. Add them manually.

Second, verify the cross-reference section. The script detects
explicit references (CI calling `make lint`, hooks running scripts)
but may miss implicit ones (a linter config affecting editor plugins,
a git-town config influencing branch filter patterns in CI). Walk
through each file mentally and ask: "what else reads or depends on
this file?" Add any missing connections.

Third, verify the scaffold order. The default order follows a
dependency heuristic (packages first, then linting, then build,
then hooks, then CI). If the project has unusual dependencies (e.g.,
CI generates configs that local development reads), adjust the order.

## Reviewing Category References

Each category reference (build.md, ci.md, git-hooks.md, etc.) lists
files, their targets, commands, and detected patterns. Enrichment
means adding three types of information.

**Design rationale** — For each target or job, explain why it exists
and why it's structured this way. "The `lint` target runs golangci-lint
with the project-level `.golangci.yml` config, not inline flags,
because the same config is shared by CI and editor plugins. Changing
lint behavior must happen in `.golangci.yml`, not in the Makefile."

**Gotchas** — Things that would surprise someone new to the stack.
"The `deploy` target calls `scripts/deploy.sh` with the environment
as an argument. If you rename the script, you must also update the
Makefile AND the CI workflow's deploy step."

**Conventions** — Patterns that are not enforced by tooling but are
expected by the team. "We always add new make targets alphabetically
after existing ones. The `help` target must remain last."

## Reviewing Templates

Templates in `resources/templates/` are literal copies of the source
files with a header comment. For them to be reusable, you must
replace project-specific values with placeholders.

Common replacements:
- Repository or application name → `{{PROJECT_NAME}}`
- Team or organization name → `{{ORG_NAME}}`
- Language version numbers → `{{GO_VERSION}}`, `{{NODE_VERSION}}`
- Binary output paths → `{{OUTPUT_DIR}}`
- Docker image names → `{{IMAGE_NAME}}`
- Deployment targets → `{{DEPLOY_ENV}}`

A template that still says `myapp:latest` instead of `{{IMAGE_NAME}}`
defeats the purpose of templatization.

## Quality Checklist

Before considering Phase 3 complete, verify every item:

1. stack-anatomy.md has complete cross-references (no missing edges)
2. Every category reference explains WHY, not just WHAT
3. Templates have placeholders, not hardcoded project values
4. The scaffold plan JSON matches the actual file structure
5. The selective reading table covers all generated references
6. At least one gotcha or design note exists per category reference
