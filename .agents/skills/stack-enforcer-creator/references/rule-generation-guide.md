# Rule Generation Guide

How the created enforcer skill generates `.agents/rules/` files for
stack compliance. This reference covers activation mode selection,
size constraints, and rule content patterns.

## What Rules the Enforcer Generates

The enforcer's `generate_rules.py` script scans a project for
tooling config files and produces rules based on detected tools.
It only generates rules for categories that exist — a project
without a Dockerfile gets no container rules.

The standard rule set covers five categories. Makefile conventions
(Always On, ~1,800 chars) enforcing .PHONY declarations, target
documentation, naming, and cross-reference safety. Git commit format
(Always On, ~1,200 chars) enforcing Conventional Commits. Code
quality baseline (Always On, ~1,200 chars) requiring linter config,
editorconfig, and no secrets in git. CI pipeline standards (Glob
Pattern on `.github/workflows/*.yml`, ~2,200 chars) enforcing action
pinning, permissions, and concurrency. Git hooks policy (Model
Decision, ~1,500 chars) enforcing glob filters and parallel execution.

## Activation Mode Selection

The script assigns modes based on clear criteria. Universal
constraints that must never be violated get Always On — makefile
conventions, commit format, and code quality are in this group
because they apply regardless of which files the agent is editing.

CI pipeline standards use Glob Pattern scoped to workflow YAML files
because CI rules are only relevant when editing CI configs, and the
file path is deterministic. This is more precise than Model Decision
and has zero context cost when the agent works on non-CI files.

Git hooks policy uses Model Decision because hooks interact with
multiple file types (lefthook.yml, Makefile targets called by hooks,
linter configs used by hooks), so no single glob pattern captures
all relevant contexts.

## Size Budget

The script enforces a 12,000-character ceiling per rule file as a
conservative safety limit. In practice, generated rules are much
smaller — the largest is the CI rule at ~2,200 characters.

The cumulative Always On budget matters more than individual file
sizes. The three Always On rules total ~4,200 characters, which is
comfortable. Community guidance suggests keeping total Always On
context under 3,000 words across the entire project — if the user
already has other Always On rules from non-stack sources, the
enforcer's rules add to that total.

When the user already has many Always On rules, consider converting
the makefile-conventions rule to Model Decision. Commit format and
code quality baseline are the hardest to downgrade because they
genuinely apply to every prompt.

## Customizing Generated Rules

The enforcer's `generate_rules.py` contains template functions for
each rule category. To customize what the enforcer generates when
installed in a new project, edit these functions directly in the
created skill's `scripts/generate_rules.py`. Common customizations
include adding project-specific naming conventions to the Makefile
rule, adding extra commit types to the commit format rule, and
adding framework-specific linter requirements to the code quality
rule.

To add a completely new rule category, add a new template function
and call it from `generate_rules()` with an appropriate stack
detection condition.
